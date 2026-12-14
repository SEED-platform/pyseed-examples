import json

from examples.dc import datasets, upload


class FakeClient:
    def __init__(self, buildings_by_pm_id=None):
        self.buildings_by_pm_id = buildings_by_pm_id or {}
        self.datafile_uploads = []
        self.cycles = []
        self.meter_readings = []
        self.building_updates = []

    def get_or_create_cycle(self, name, start, end, set_cycle_id=False):
        self.cycles.append(name)
        return {"name": name}

    def upload_and_match_datafile(self, source_type, file, mapping_profile, mapping_file, import_meters_if_exist=True):
        self.datafile_uploads.append(
            {
                "source_type": source_type,
                "file": file.name,
                "mapping_profile": mapping_profile,
                "import_meters_if_exist": import_meters_if_exist,
            }
        )
        return {"status": "success"}

    def create_extra_data_column(self, *args, **kwargs):
        return {}

    def search_buildings(self, identifier_exact):
        view_id = self.buildings_by_pm_id.get(identifier_exact)
        return [{"id": view_id}] if view_id else []

    def get_or_create_meter(self, property_view_id, meter_type, source, source_id):
        return {"id": f"{property_view_id}-{meter_type}"}

    def upsert_meter_readings_bulk(self, property_view_id, meter_id, payload):
        self.meter_readings.append((property_view_id, meter_id, payload))

    def update_building(self, property_view_id, payload):
        self.building_updates.append((property_view_id, payload))


def _make_data_dir(tmp_path, years, meters):
    to_upload = tmp_path / "to_upload"
    to_upload.mkdir()
    for year in years:
        (to_upload / f"dc_data_no_meters_{year}.xlsx").write_bytes(b"")
    (to_upload / "ASHRAEClimateZones_eGridSubregion.csv").write_text("a,b\n")
    (to_upload / "dc_meters_data_0.json").write_text(json.dumps(meters))
    return tmp_path


def _meter(value):
    return {"meter_type": "Electric", "source": "DC", "source_id": "1", "data": value}


def test_manifest_files_exist_in_committed_dc_data():
    data_dir = upload.DATA_DIR

    for upload_spec in (datasets.ADDITIONAL_DATA, datasets.FIX_DATA):
        assert (data_dir / upload_spec.file).exists()
    assert (data_dir / datasets.BUILDING_DATA_TEMPLATE.format(year=2022)).exists()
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
