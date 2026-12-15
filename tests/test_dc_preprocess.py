import json
import sys

import pandas as pd
import pytest
from pyseed.utils import geojson_area

from examples.dc import preprocess

YEAR = preprocess.DEFAULT_INPUT_YEAR
REAL_UBID_FILE = preprocess.DATA_DIR / "Unique_Building_Identifier.geojson"
SQUARE = {"type": "Polygon", "coordinates": [[[-77.04, 38.90], [-77.04, 38.9001], [-77.0399, 38.9001], [-77.0399, 38.90], [-77.04, 38.90]]]}


def _benchmarking_row(pid, year=YEAR, property_type="Office", ssl="0127 0843", **values):
    columns = [*preprocess.NG_COLUMNS, *preprocess.ELEC_COLUMNS, *preprocess.ANNUAL_COLUMNS]
    return {
        "PID": pid,
        "REPORTINGYEAR": year,
        "PRIMARYPROPERTYTYPE_SELFSELECT": property_type,
        "SSL": ssl,
        **dict.fromkeys(columns, 0),
        **values,
    }


def _energy_row(pid, year, **values):
    columns = preprocess.NG_COLUMNS + preprocess.ELEC_COLUMNS + preprocess.OTHER_ENERGY_COLUMNS
    return {"PID": pid, "REPORTINGYEAR": year, **dict.fromkeys(columns, 0), **values}


def _non_zero_readings(data):
    return [(d["start_time"], d["reading"]) for d in data if d["reading"]]


def _ubid_feature(ssl, geometry=SQUARE):
    return {"type": "Feature", "properties": {"SSL": ssl, "UBID": f"ubid-{ssl}"}, "geometry": geometry}


@pytest.fixture
def raw_data_dir(tmp_path):
    """A small stand-in for the raw DC exports read by ``preprocess.load_inputs``."""
    data_dir = tmp_path / "dc"
    data_dir.mkdir()
    beps = pd.DataFrame(
        {
            "PID": ["PM1", "PM2"],
            "BEPS": [60, 80],
            "BEPS_METRIC_TYPE": ["ENERGYSTARSCORE", "WEATHERNORMALZEDSOUREUI_KBTUFT"],
            "PROPERTY_BEPS_METRIC_YEAR": [2021, 2021],
        }
    )
    beps.to_csv(data_dir / f"Building_Energy_Performance_{YEAR}.csv", index=False)
    benchmarking = pd.DataFrame(
        [
            _benchmarking_row("PM1", 2021, ELECTRICITYUSE_KBTU_JANUARY=10),
            _benchmarking_row("PM1", 2022, ELECTRICITYUSE_KBTU_JANUARY=20, DISTRSTEAM_KBTU=5),
            _benchmarking_row("PM2", 2022, property_type="Hotel", ssl="0163 0055"),
            _benchmarking_row("PM3", 2022, property_type=None),
        ]
    )
    benchmarking.to_excel(data_dir / f"Building_Energy_Benchmarking_{YEAR}.xlsx", index=False)
    return data_dir


def test_group_property_type_maps_known_types_and_defaults_to_other():
    assert preprocess.group_property_type("Hotel") == "Hospitality"
    assert preprocess.group_property_type("K-12 School") == "Education"
    assert preprocess.group_property_type("Not A Real Type") == "Other"


def test_each_property_type_belongs_to_one_group():
    types = [t for group_types in preprocess.GROUPS.values() for t in group_types]

    assert len(types) == len(set(types))


def test_merge_beps_adds_beps_and_group_and_drops_unusable_rows():
    df_beps = pd.DataFrame(
        {"PID": ["PM1", None], "BEPS": [60, 1], "BEPS_METRIC_TYPE": ["ENERGYSTARSCORE", "x"], "PROPERTY_BEPS_METRIC_YEAR": [2021, 2021]}
    )
    df_benchmarking = pd.DataFrame(
        [
            _benchmarking_row("PM1"),
            _benchmarking_row("PM2", property_type="Hotel"),
            _benchmarking_row("PM3", property_type=None),
            _benchmarking_row(None),
        ]
    )

    result = preprocess.merge_beps(df_beps, df_benchmarking).set_index("PID")

    assert list(result.index) == ["PM1", "PM2"]
    assert result["Property Type Grouped"].to_dict() == {"PM1": "Office", "PM2": "Hospitality"}
    assert result.loc["PM1", "BEPS"] == 60
    assert pd.isna(result.loc["PM2", "BEPS"])


def test_split_energy_separates_monthly_energy_and_splits_beps_by_metric():
    df_all = pd.DataFrame(
        [
            _benchmarking_row("PM1", ELECTRICITYUSE_KBTU_JANUARY=10, UBID="old", BEPS=60, BEPS_METRIC_TYPE="ENERGYSTARSCORE"),
            _benchmarking_row("PM2", BEPS=80, BEPS_METRIC_TYPE="WEATHERNORMALZEDSOUREUI_KBTUFT"),
        ]
    )

    df_energy, df_less_energy = preprocess.split_energy(df_all)

    assert list(df_energy.columns) == [
        "PID",
        "REPORTINGYEAR",
        *preprocess.NG_COLUMNS,
        *preprocess.ELEC_COLUMNS,
        *preprocess.OTHER_ENERGY_COLUMNS,
    ]
    assert df_energy.loc[0, "ELECTRICITYUSE_KBTU_JANUARY"] == 10
    assert not set(preprocess.NG_COLUMNS + preprocess.ELEC_COLUMNS) & set(df_less_energy.columns)
    assert not {"UBID", "BEPS"} & set(df_less_energy.columns)
    assert df_less_energy["BEPS_ENERGYSTAR"].iloc[0] == 60
    assert pd.isna(df_less_energy["BEPS_ENERGYSTAR"].iloc[1])
    assert df_less_energy["BEPS_SOURCEEUI"].iloc[1] == 80


def test_write_no_meters_writes_each_year_and_future_years_without_annual_columns(tmp_path):
    df = pd.DataFrame([_benchmarking_row("PM1", 2021), _benchmarking_row("PM1", 2022), _benchmarking_row("PM2", 2022)])
    df = df.drop(columns=preprocess.NG_COLUMNS + preprocess.ELEC_COLUMNS)

    preprocess.write_no_meters(df, YEAR, tmp_path)

    assert sorted(p.name for p in tmp_path.iterdir()) == [f"dc_data_no_meters_{y}.xlsx" for y in (2021, 2022, 2023, 2024)]
    actual = pd.read_excel(tmp_path / "dc_data_no_meters_2022.xlsx")
    assert list(actual["PID"]) == ["PM1", "PM2"]
    assert set(preprocess.ANNUAL_COLUMNS) <= set(actual.columns)
    for year in preprocess.FUTURE_YEARS:
        future = pd.read_excel(tmp_path / f"dc_data_no_meters_{year}.xlsx")
        assert set(future["REPORTINGYEAR"]) == {year}
        assert list(future["PID"]) == ["PM1", "PM2"]
        assert not set(preprocess.ANNUAL_COLUMNS) & set(future.columns)


def test_build_meter_data_creates_every_meter_with_its_type():
    df_energy = pd.DataFrame(
        [
            _energy_row(
                "PM1",
                2020,
                ELECTRICITYUSE_KBTU_JANUARY=10,
                NATURALGAS_KBTU_FEBRUARY=3,
                DISTRCHILLEDWATER_KBTU=7,
                FUELOILANDDIESELFUELUSEKBTU=2,
            )
        ]
    )

    meters = preprocess.build_meter_data(df_energy, df_energy)["PM1"]

    assert {name: m["meter_type"] for name, m in meters.items()} == {
        "electricity": "Electric - Grid",
        "natural_gas": "Natural Gas",
        "district_chilled_water": "District Chilled Water",
        "district_hot_water": "District Hot Water",
        "district_steam": "District Steam",
        "fuel_oil_and_diesel": "Custom Meter",
    }
    assert meters["fuel_oil_and_diesel"]["alias"] == "Fuel Oil and Diesel"
    assert all(m["source"] == "Manual Entry" and m["source_id"] == "PM1" for m in meters.values())
    # a monthly meter with any non-zero month keeps all 12 months
    assert len(meters["electricity"]["data"]) == 12
    assert meters["electricity"]["data"][0]["end_time"] == "2020-01-31"
    assert _non_zero_readings(meters["electricity"]["data"]) == [("2020-01-01", 10)]
    assert _non_zero_readings(meters["natural_gas"]["data"]) == [("2020-02-01", 3)]
    assert meters["district_chilled_water"]["data"] == [
        {"start_time": "2020-01-01", "end_time": "2020-12-31", "reading": 7, "source_unit": "kBtu (Thousand BTU)", "conversion_factor": 1}
    ]
    assert meters["district_hot_water"]["data"] == []


def test_build_meter_data_accumulates_monthly_readings_across_years():
    df_energy = pd.DataFrame(
        [
            _energy_row("PM1", 2020, ELECTRICITYUSE_KBTU_JANUARY=10),
            _energy_row("PM1", 2021, ELECTRICITYUSE_KBTU_JANUARY=20),
        ]
    )

    meter_data = preprocess.build_meter_data(df_energy, df_energy)

    data = meter_data["PM1"]["electricity"]["data"]
    assert len(data) == 24
    assert _non_zero_readings(data) == [("2020-01-01", 10), ("2021-01-01", 20)]


def test_annual_meters_start_at_first_non_zero_year():
    df_energy = pd.DataFrame(
        [
            _energy_row("PM1", 2020, DISTRSTEAM_KBTU=0),
            _energy_row("PM1", 2021, DISTRSTEAM_KBTU=5),
            _energy_row("PM1", 2022, DISTRSTEAM_KBTU=0),
        ]
    )

    meter_data = preprocess.build_meter_data(df_energy, df_energy)

    steam = meter_data["PM1"]["district_steam"]
    assert steam["first_non_zero_data_year"] == 2021
    assert [(d["start_time"], d["reading"]) for d in steam["data"]] == [("2021-01-01", 5), ("2022-01-01", 0)]
    assert meter_data["PM1"]["electricity"]["data"] == []


def test_write_meter_files_splits_properties_across_files_without_loss(tmp_path):
    meter_data = {f"PM{i}": {"electricity": {"data": []}} for i in range(5)}

    preprocess.write_meter_files(meter_data, tmp_path, num_files=2)

    files = sorted(tmp_path.glob("dc_meters_data_*.json"))
    assert [f.name for f in files] == ["dc_meters_data_0.json", "dc_meters_data_1.json"]
    assert [len(json.loads(f.read_text())) for f in files] == [3, 2]
    assert {pid for f in files for pid in json.loads(f.read_text())} == set(meter_data)


def test_build_block_extents_keeps_mapped_block_buildings_with_pm_id_and_area(tmp_path, capsys):
    ubid_file = tmp_path / "ubid.geojson"
    features = [
        _ubid_feature("0127  0843"),  # extra whitespace is cleaned before matching
        _ubid_feature("9999 9999"),  # not a block building
        _ubid_feature("0163 0055"),  # block building without a PM ID in the reporting year
        _ubid_feature("0127 0051"),  # block building whose SSL is ambiguous
    ]
    ubid_file.write_text(json.dumps({"features": features}))
    df_all = pd.DataFrame(
        [
            _benchmarking_row("PM1", YEAR, ssl="0127 0843"),
            _benchmarking_row("PM9", 2021, ssl="0163 0055"),
            _benchmarking_row("PM2", YEAR, ssl="0127 0051;0127 0052"),
        ]
    )
    out_file = tmp_path / "block_extents.geojson"

    preprocess.build_block_extents(ubid_file, df_all, out_file)

    result = json.loads(out_file.read_text())
    assert result["type"] == "FeatureCollection"
    assert len(result["features"]) == 1
    properties = result["features"][0]["properties"]
    assert properties["SSL"] == "0127 0843"
    assert properties["PM Property ID"] == "PM1"
    assert properties["Footprint Area"] == pytest.approx(geojson_area(SQUARE) * 10.7639)
    assert result["features"][0]["geometry"] == SQUARE
    assert "No PM Property ID found for SSL 0163 0055" in capsys.readouterr().out


def test_generate_writes_workbooks_and_meters_and_skips_block_extents_without_ubid(raw_data_dir, tmp_path, capsys):
    out_dir = tmp_path / "nested" / "to_upload"

    preprocess.generate(raw_data_dir, out_dir)

    assert sorted(p.name for p in out_dir.glob("dc_data_no_meters_*.xlsx")) == [
        f"dc_data_no_meters_{y}.xlsx" for y in (2021, 2022, 2023, 2024)
    ]
    meters = {pid: by_meter for f in out_dir.glob("dc_meters_data_*.json") for pid, by_meter in json.loads(f.read_text()).items()}
    assert set(meters) == {"PM1", "PM2"}
    assert _non_zero_readings(meters["PM1"]["electricity"]["data"]) == [("2021-01-01", 10), ("2022-01-01", 20)]
    assert meters["PM1"]["district_steam"]["first_non_zero_data_year"] == 2022
    assert not (out_dir / "block_extents_ubid_subselection.geojson").exists()
    assert "Skipping block extents" in capsys.readouterr().out


def test_generate_writes_block_extents_when_ubid_is_present(raw_data_dir, tmp_path):
    (raw_data_dir / "Unique_Building_Identifier.geojson").write_text(json.dumps({"features": [_ubid_feature("0127 0843")]}))
    out_dir = tmp_path / "to_upload"

    preprocess.generate(raw_data_dir, out_dir)

    features = json.loads((out_dir / "block_extents_ubid_subselection.geojson").read_text())["features"]
    assert [f["properties"]["PM Property ID"] for f in features] == ["PM1"]


def test_main_passes_cli_arguments_to_generate(raw_data_dir, tmp_path, monkeypatch):
    out_dir = tmp_path / "cli_out"
    monkeypatch.setattr(sys, "argv", ["preprocess", "--data-dir", str(raw_data_dir), "--out-dir", str(out_dir), "--input-year", str(YEAR)])

    preprocess.main()

    assert (out_dir / "dc_data_no_meters_2022.xlsx").exists()


@pytest.fixture(scope="module")
def generated_from_raw_downloads(tmp_path_factory):
    out_dir = tmp_path_factory.mktemp("to_upload")
    preprocess.generate(out_dir=out_dir)
    return out_dir


def test_raw_downloads_produce_contiguous_years_through_future_years(generated_from_raw_downloads):
    years = [int(f.stem[-4:]) for f in sorted(generated_from_raw_downloads.glob("dc_data_no_meters_*.xlsx"))]

    assert years == list(range(years[0], years[-1] + 1))
    assert {YEAR, *preprocess.FUTURE_YEARS} <= set(years)


def test_raw_downloads_produce_every_meter_once_per_property(generated_from_raw_downloads):
    files = sorted(generated_from_raw_downloads.glob("dc_meters_data_*.json"))
    meter_data = [json.loads(f.read_text()) for f in files]
    pids = [pid for chunk in meter_data for pid in chunk]

    assert len(files) == preprocess.METER_FILES
    assert len(pids) == len(set(pids))
    assert all(set(by_meter) == set(preprocess.METERS) for chunk in meter_data for by_meter in chunk.values())


@pytest.mark.skipif(not REAL_UBID_FILE.exists(), reason="extract Unique_Building_Identifier.geojson.zip to run")
def test_raw_downloads_produce_block_extents_with_pm_ids_and_area(generated_from_raw_downloads):
    features = json.loads((generated_from_raw_downloads / "block_extents_ubid_subselection.geojson").read_text())["features"]

    assert features
    for feature in features:
        properties = feature["properties"]
        assert properties["SSL"] in preprocess.BLOCK_EXTENT_SSLS
        assert properties["PM Property ID"]
        assert properties["Footprint Area"] > 0
