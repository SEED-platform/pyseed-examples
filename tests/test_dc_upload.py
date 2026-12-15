import json
import subprocess

import pytest

from examples.dc import datasets, upload


class FakeClient:
    def __init__(self, buildings_by_pm_id=None):
        # a list value simulates several properties matching one PM ID
        self.buildings_by_pm_id = buildings_by_pm_id or {}
        self.datafile_uploads = []
        self.cycles = []
        self.cycle_lookups = []
        self.mapping_profiles = []
        self.labels = {}
        self.label_updates = []
        self.extra_data_columns = []
        self.meter_readings = []
        self.building_updates = []

    def get_or_create_cycle(self, name, start, end, set_cycle_id=False):
        self.cycles.append(name)
        return {"name": name}

    def get_cycle_by_name(self, name, set_cycle_id=False):
        self.cycle_lookups.append(name)
        return {"name": name}

    def upload_and_match_datafile(self, source_type, file, mapping_profile, mapping_file, import_meters_if_exist=True):
        self.datafile_uploads.append(
            {
                "source_type": source_type,
                "file": file.name,
                "directory": file.parent.name,
                "mapping_profile": mapping_profile,
                "mapping_file": mapping_file.name,
                "import_meters_if_exist": import_meters_if_exist,
            }
        )
        return {"status": "success"}

    def create_extra_data_column(self, *args, **kwargs):
        self.extra_data_columns.append(args)
        return {}

    def create_or_update_column_mapping_profile_from_file(self, profile_name, mapping_file):
        self.mapping_profiles.append((profile_name, mapping_file.name))
        return {"name": profile_name}

    def get_or_create_label(self, name, color, show_in_menu):
        self.labels[name] = color

    def update_labels_of_buildings(self, add_labels, remove_labels, property_view_ids):
        self.label_updates.append((add_labels, remove_labels, property_view_ids))

    def search_buildings(self, identifier_exact):
        view_ids = self.buildings_by_pm_id.get(identifier_exact, [])
        if not isinstance(view_ids, list):
            view_ids = [view_ids]
        return [{"id": view_id} for view_id in view_ids]

    def get_or_create_meter(self, property_view_id, meter_type, source, source_id):
        return {"id": f"{property_view_id}-{meter_type}"}

    def upsert_meter_readings_bulk(self, property_view_id, meter_id, payload):
        self.meter_readings.append((property_view_id, meter_id, payload))

    def update_building(self, property_view_id, payload):
        self.building_updates.append((property_view_id, payload))


def _make_data_dir(tmp_path, years, meters):
    to_upload = tmp_path / datasets.TO_UPLOAD
    to_upload.mkdir()
    for year in years:
        (to_upload / f"dc_data_no_meters_{year}.xlsx").write_bytes(b"")
    (to_upload / "dc_meters_data_0.json").write_text(json.dumps(meters))
    static = tmp_path / datasets.TO_UPLOAD_STATIC
    static.mkdir()
    (static / "ASHRAEClimateZones_eGridSubregion.csv").write_text("a,b\n")
    return tmp_path


def _meter(value):
    return {"meter_type": "Electric", "source": "DC", "source_id": "1", "data": value}


def test_manifest_files_exist_in_committed_dc_data():
    data_dir = upload.DATA_DIR

    # to_upload is generated, so only the static inputs and mappings are committed
    for upload_spec in (datasets.ADDITIONAL_DATA, datasets.FIX_DATA):
        assert (data_dir / upload_spec.file).exists()
    for upload_spec in (datasets.ADDITIONAL_DATA, datasets.FIX_DATA, datasets.BUILDING_DATA):
        assert (data_dir / upload_spec.mapping_file).exists()
    assert (data_dir / datasets.GEOJSON_MAPPING_FILE).exists()


def test_building_data_is_uploaded_for_each_year_without_meters(tmp_path):
    data_dir = _make_data_dir(tmp_path, [2021, 2022], {})
    client = FakeClient()

    upload.import_building_data(client, data_dir)

    assert [u["file"] for u in client.datafile_uploads] == [
        "dc_data_no_meters_2021.xlsx",
        "dc_data_no_meters_2022.xlsx",
    ]
    assert all(u["source_type"] == "dc-building-data" for u in client.datafile_uploads)
    assert all(u["import_meters_if_exist"] is False for u in client.datafile_uploads)
    assert client.cycles == [2021, 2022]


def test_additional_data_skips_years_before_2018(tmp_path):
    data_dir = _make_data_dir(tmp_path, [2017, 2018, 2019], {})
    client = FakeClient()

    upload.import_additional_data(client, data_dir)

    assert len(client.datafile_uploads) == 2
    assert all(u["source_type"] == "dc-additional-data" for u in client.datafile_uploads)


def test_meter_import_records_status_and_meter_count(tmp_path):
    meters = {
        "PM1": {"electric": _meter([{"x": 1}]), "gas": _meter([])},
        "PM2": {"electric": _meter([{"x": 1}])},
    }
    data_dir = _make_data_dir(tmp_path, [], meters)
    receipt_file = tmp_path / "receipt.json"
    # PM1 is found, PM2 is missing
    client = FakeClient({"PM1": 10})

    receipt = upload.import_meter_data(client, data_dir, receipt_file)

    assert receipt["PM1"] == {"processed": True, "meter_count": 1}
    assert receipt["PM2"] == {"processed": True, "status": "no_property_found"}
    assert client.building_updates == [(10, {"state": {"extra_data": {"meter_count": 1}}})]
    assert json.loads(receipt_file.read_text()) == receipt


def test_meter_import_resumes_from_receipt_without_reuploading(tmp_path):
    meters = {"PM1": {"electric": _meter([{"x": 1}])}}
    data_dir = _make_data_dir(tmp_path, [], meters)
    receipt_file = tmp_path / "receipt.json"
    receipt_file.write_text(json.dumps({"PM1": {"processed": True, "meter_count": 1}}))
    client = FakeClient({"PM1": 10})

    upload.import_meter_data(client, data_dir, receipt_file)

    assert client.meter_readings == []
    assert client.building_updates == []


def test_meter_import_uploads_non_empty_meters_in_meter_cycle_and_creates_receipt_dir(tmp_path):
    meters = {"PM1": {"electric": _meter([{"x": 1}]), "gas": _meter([])}}
    data_dir = _make_data_dir(tmp_path, [], meters)
    receipt_file = tmp_path / "upload_receipts" / "receipt.json"
    client = FakeClient({"PM1": 10})

    upload.import_meter_data(client, data_dir, receipt_file)

    assert client.cycles == [datasets.METER_CYCLE_YEAR]
    assert client.extra_data_columns[0][0] == "meter_count"
    assert client.meter_readings == [(10, "10-Electric", [{"x": 1}])]
    assert receipt_file.exists()


def test_meter_import_flags_properties_matching_more_than_one_record(tmp_path):
    data_dir = _make_data_dir(tmp_path, [], {"PM1": {"electric": _meter([{"x": 1}])}})
    client = FakeClient({"PM1": [10, 11]})

    receipt = upload.import_meter_data(client, data_dir, tmp_path / "receipt.json")

    assert receipt["PM1"] == {"processed": True, "status": "more_than_one_property"}
    assert client.meter_readings == []
    assert client.building_updates == []


@pytest.mark.parametrize("content", [None, ""])
def test_load_receipt_is_empty_for_missing_or_empty_file(tmp_path, content):
    receipt_file = tmp_path / "receipt.json"
    if content is not None:
        receipt_file.write_text(content)

    assert upload.load_receipt(receipt_file) == {}


def test_discover_reporting_years_reads_years_from_workbook_names(tmp_path):
    data_dir = _make_data_dir(tmp_path, [2022, 2019, 2021], {})

    assert upload.discover_reporting_years(data_dir) == [2019, 2021, 2022]


def test_building_data_uses_generated_files_and_building_mappings(tmp_path):
    data_dir = _make_data_dir(tmp_path, [2022], {})
    client = FakeClient()

    upload.import_building_data(client, data_dir)

    [uploaded] = client.datafile_uploads
    assert (uploaded["directory"], uploaded["mapping_profile"], uploaded["mapping_file"]) == (
        datasets.TO_UPLOAD,
        "building data mappings",
        "mappings-base-dc-data.csv",
    )


def test_building_data_skips_requested_years_without_a_file(tmp_path, capsys):
    data_dir = _make_data_dir(tmp_path, [2021], {})
    client = FakeClient()

    results = upload.import_building_data(client, data_dir, reporting_years=[2021, 2030])

    assert list(results) == [2021]
    assert [u["file"] for u in client.datafile_uploads] == ["dc_data_no_meters_2021.xlsx"]
    assert "dc_data_no_meters_2030.xlsx does not exist" in capsys.readouterr().out


def test_additional_data_uses_static_file_and_ashrae_mappings(tmp_path):
    data_dir = _make_data_dir(tmp_path, [2022], {})
    client = FakeClient()

    upload.import_additional_data(client, data_dir)

    [uploaded] = client.datafile_uploads
    assert (uploaded["directory"], uploaded["file"], uploaded["mapping_file"]) == (
        datasets.TO_UPLOAD_STATIC,
        "ASHRAEClimateZones_eGridSubregion.csv",
        "mappings-ashrae-egrid.csv",
    )


def test_fix_lat_long_uploads_static_file_into_fix_cycle(tmp_path):
    client = FakeClient()

    result = upload.fix_lat_long(client, tmp_path)

    assert result == {"status": "success"}
    assert client.cycle_lookups == [str(datasets.FIX_CYCLE_YEAR)]
    [uploaded] = client.datafile_uploads
    assert uploaded == {
        "source_type": "dc-fix-data",
        "file": "swap_lat_long.csv",
        "directory": datasets.TO_UPLOAD_STATIC,
        "mapping_profile": "fix data mappings",
        "mapping_file": "mappings-fix-data.csv",
        "import_meters_if_exist": False,
    }


def test_create_geojson_mapping_creates_profile_in_fix_cycle(tmp_path):
    client = FakeClient()

    upload.create_geojson_mapping(client, tmp_path)

    assert client.cycles == [datasets.FIX_CYCLE_YEAR]
    assert client.mapping_profiles == [("GeoJSON mappings", "mappings-geojson.csv")]


def test_label_block_buildings_labels_found_buildings_and_adds_block_extents():
    labels = {"Block 1": ["PM1", "PM2"], "Block 2": ["PM3", "PM4"]}
    # PM2 has no property and PM4 matches two
    client = FakeClient({"PM1": 1, "PM3": 3, "PM4": [4, 5]})

    upload.label_block_buildings(client, labels)

    assert client.labels == {"Block 1": "green", "Block 2": "light blue", "Block Extents": "blue"}
    assert client.label_updates == [(["Block 1"], [], [1]), (["Block 2"], [], [3]), (["Block Extents"], [], [1, 3])]
    assert list(labels) == ["Block 1", "Block 2"]


def test_block_labels_assign_each_property_to_one_block():
    pm_ids = [pm_id for ids in datasets.BLOCK_LABELS.values() for pm_id in ids]

    assert len(pm_ids) == len(set(pm_ids))


def _git_ignored(path):
    try:
        result = subprocess.run(
            ["git", "check-ignore", "-q", "--no-index", str(path)], check=False, cwd=upload.DATA_DIR, capture_output=True
        )
    except FileNotFoundError:
        pytest.skip("git is not available")
    if result.returncode not in (0, 1):
        pytest.skip("not a git checkout")
    return result.returncode == 0


def test_generated_to_upload_is_git_ignored_but_static_inputs_are_not():
    assert _git_ignored(upload.DATA_DIR / datasets.TO_UPLOAD / "dc_data_no_meters_2022.xlsx")
    assert not _git_ignored(upload.DATA_DIR / datasets.TO_UPLOAD_STATIC / "swap_lat_long.csv")
