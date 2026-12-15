"""Generate the DC files in ``examples/data/dc/to_upload`` from the raw DC open data exports.

``to_upload`` is git-ignored and not committed. Inputs that cannot be generated live in
``examples/data/dc/to_upload_static``.

Run from the repository root:

    uv run python -m examples.dc.preprocess

The Unique Building Identifier geojson is too large to commit. Download it first
(see ``examples/data/dc/README.md``) and extract it to
``examples/data/dc/Unique_Building_Identifier.geojson``. Without it, only the
energy and no-meter files are regenerated.
"""

import argparse
import copy
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from pyseed.utils import geojson_area

from examples.lib.helpers import chunks, map_months_to_date

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "dc"
TO_UPLOAD_DIR = DATA_DIR / "to_upload"
DEFAULT_INPUT_YEAR = 2022
# Years without a benchmarking export are copied from the input year (no annual columns).
FUTURE_YEARS = [2023, 2024]
METER_FILES = 10

# Groups used to make building types comparable. Types not listed fall into "Other".
GROUPS = {
    "Data Center": ["Data Center"],
    "Education": [
        "Adult Education",
        "College/University",
        "College/University (Campus-Level)",
        "K-12 School",
        "Other - Education",
        "Pre-school/Daycare",
    ],
    "Financial": ["Bank Branch", "Bank/Financial Institution", "Credit Union", "Financial Office"],
    "Grocery": ["Supermarket/Grocery Store"],
    "Hospital": [
        "Hospital (General Medical & Surgical)",
        "Hospital (General Medical and Surgical)",
        "Other - Specialty Hospital",
        "Other/Specialty Hospital",
    ],
    "Hospitality": ["Hotel", "Other - Lodging/Residential"],
    "Industrial": ["Manufacturing/Industrial Plant"],
    "Laboratory": ["Laboratory"],
    "Mall": ["Enclosed Mall", "Other - Mall", "Strip Mall"],
    "Medical Outpatient": [
        "Ambulatory Surgical Center",
        "Outpatient Rehabilitation/Physical Therapy",
        "Urgent Care/Clinic/Other Outpatient",
    ],
    "Multifamily": [
        "Multifamily Housing",
        "Residence Hall/Dormitory",
        "Residential Care Facility",
        "Senior Care Community",
        "Senior Living Community",
    ],
    "Office": ["Medical Office", "Office", "Other - Office", "Veterinary Office"],
    "Other": [
        "Mixed Use Property",
        "Other",
        "Other -Utility",
        "Parking",
        "Repair Services (Vehicle, Shoe, Locksmith, etc.)",
        "Other - Utility",
    ],
    "Public Assembly": [
        "Convention Center",
        "Movie Theater",
        "Other - Entertainment/Public Assembly",
        "Social/Meeting Hall",
        "Stadium (Closed)",
        "Stadium (Open)",
    ],
    "Public Services": [
        "Courthouse",
        "Fire Station",
        "Other - Public Services",
        "Police Station",
        "Post Office",
        "Prison/Incarceration",
        "Service (Vehicle Repair/Service, Postal Service)",
    ],
    "Recreation": [
        "Fitness Center/Health Club/Gym",
        "Ice/Curling Rink",
        "Indoor Arena",
        "Indoor Swimming Pool",
        "Library",
        "Museum",
        "Other - Recreation",
        "Performing Arts",
        "Recreation",
        "Swimming Pool",
    ],
    "Religious": ["Worship Facility"],
    "Restaurant": ["Bar/Nightclub", "Food Sales", "Food Sales & Service", "Food Service", "Other - Restaurant/Bar", "Restaurant"],
    "Retail": [
        "Other - Services",
        "Retail",
        "Retail Store",
        "Repair Services (Vehicle, Shoe, Locksmith, etc)",
        "Wholesale Club/Supercenter",
    ],
    "Single Family": ["Single Family Home"],
    "Treatment Plants": ["Drinking Water Treatment & Distribution", "Wastewater Treatment Plant", "Water Treatment Plant"],
    "Warehouse": [
        "Distribution Center",
        "Non-Refrigerated Warehouse",
        "Refrigerated Warehouse",
        "Self-Storage Facility",
        "Warehouse (Refrigerated)",
        "Warehouse (Unrefrigerated)",
    ],
}
_TYPE_TO_GROUP = {}
for _group, _types in GROUPS.items():
    for _type in _types:
        _TYPE_TO_GROUP.setdefault(_type, _group)

MONTHS = ["JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY", "AUGUST", "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER"]
NG_COLUMNS = [f"NATURALGAS_KBTU_{month}" for month in MONTHS]
ELEC_COLUMNS = [f"ELECTRICITYUSE_KBTU_{month}" for month in MONTHS]
OTHER_ENERGY_COLUMNS = [
    "DISTRCHILLEDWATER_KBTU",
    "DISTRHOTWATER_KBTU",
    "DISTRSTEAM_KBTU",
    "NATURALGASUSE_THERMS",
    "FUELOILANDDIESELFUELUSEKBTU",
    "ELECTRICITYUSE_RENEWABLE_KWH",
    "ELECTRICITYUSE_GRID_KWH",
]
ANNUAL_COLUMNS = [
    *OTHER_ENERGY_COLUMNS,
    "ENERGYSTARSCORE",
    "SITEEUI_KBTU_FT",
    "WEATHERNORMALZEDSITEEUI_KBTUFT",
    "SOURCEEUI_KBTU_FT",
    "WEATHERNORMALZEDSOUREUI_KBTUFT",
    "TOTGHGEMISSIONS_METRICTONSCO2E",
    "TOTGHGEMISSINTENSITY_KGCO2EFT",
    "WATERSCORE_MFPROPERTIES",
    "WATERUSE_ALLWATERSOURCES_KGAL",
]

# Buildings (by SSL) around Farragut Square that get block extents in SEED.
BLOCK_EXTENT_SSLS = [
    "0127 0843",
    "0163 0055",
    "0127 0051",
    "0165 0017",
    "0186 0042",
    "0165 0026",
    "0184 1875",
    "0126 0830",
    "0126 0062",
    "0165 0028",
    "0127 0053",
    "0165 0814",
    "0127 0048",
    "0163 0849",
    "0184 0856",
    "0163 0052",
    "0185 0830",
    "0164 0003",
    "0127 0853",
    "0164 0001",
    "0184 0830",
    "0127 0055",
    "0164 0036",
    "0186 2006",
    "0164 0035",
    "0185 0828",
    "0186 0043",
    "0184 0849",
    "0184 0074",
    "0184 0069",
    "0186 0040",
    "0126 0058",
    "0126 0852",
    "0126 0059",
    "0126 0061",
    "0186 0041",
    "0185 0812",
    "0127 0851",
    "0185 0823",
    "0165 0029",
    "0163 0056",
    "0184 0071",
    "0185 0829",
    "0185 0042",
    "0127 0854",
    "0126 0060",
    "0184 0075",
    "0184 0804",
    "0165 0813",
    "0184 0805",
    "0163 0051",
    "0127 0050",
    "0126 0057",
]

METERS = [
    "electricity",
    "natural_gas",
    "district_chilled_water",
    "district_hot_water",
    "district_steam",
    "fuel_oil_and_diesel",
]
# Annual (non-monthly) meters: meter name -> (SEED meter type, source column, extra fields).
ANNUAL_METERS = {
    "fuel_oil_and_diesel": ("Custom Meter", "FUELOILANDDIESELFUELUSEKBTU", {"alias": "Fuel Oil and Diesel"}),
    "district_chilled_water": ("District Chilled Water", "DISTRCHILLEDWATER_KBTU", {}),
    "district_hot_water": ("District Hot Water", "DISTRHOTWATER_KBTU", {}),
    "district_steam": ("District Steam", "DISTRSTEAM_KBTU", {}),
}


def group_property_type(property_type):
    return _TYPE_TO_GROUP.get(property_type, "Other")


def load_inputs(data_dir=DATA_DIR, input_year=DEFAULT_INPUT_YEAR):
    """Read the BEPS CSV and the benchmarking XLSX exports for ``input_year``."""
    df_beps = pd.read_csv(data_dir / f"Building_Energy_Performance_{input_year}.csv")
    df_benchmarking = pd.read_excel(data_dir / f"Building_Energy_Benchmarking_{input_year}.xlsx")
    return df_beps, df_benchmarking


def merge_beps(df_beps, df_benchmarking):
    """Attach the BEPS metric to each benchmarking row and add the property type group."""
    df_beps = df_beps[df_beps["PID"].notna()]
    df_all = df_benchmarking[df_benchmarking["PID"].notna()]
    columns_to_add = ["PID", "BEPS", "BEPS_METRIC_TYPE", "PROPERTY_BEPS_METRIC_YEAR"]
    df_all = df_all.merge(df_beps[columns_to_add], on="PID", how="left")

    df_all = df_all[df_all["PRIMARYPROPERTYTYPE_SELFSELECT"].notna()].copy()
    df_all["Property Type Grouped"] = df_all["PRIMARYPROPERTYTYPE_SELFSELECT"].apply(group_property_type)
    return df_all


def split_energy(df_all):
    """Return (monthly energy by PID/year, the dataset without monthly energy columns)."""
    if "UBID" in df_all.columns:
        df_all = df_all.drop(columns=["UBID"])  # will be added with another dataset

    df_all = df_all.copy()
    df_all["BEPS_ENERGYSTAR"] = df_all[df_all["BEPS_METRIC_TYPE"] == "ENERGYSTARSCORE"]["BEPS"]
    df_all["BEPS_SOURCEEUI"] = df_all[df_all["BEPS_METRIC_TYPE"] == "WEATHERNORMALZEDSOUREUI_KBTUFT"]["BEPS"]
    df_all = df_all.drop(columns=["BEPS"])

    df_energy = df_all[["PID", "REPORTINGYEAR", *NG_COLUMNS, *ELEC_COLUMNS, *OTHER_ENERGY_COLUMNS]].fillna(0)
    df_less_energy = df_all.drop(columns=NG_COLUMNS + ELEC_COLUMNS)
    return df_energy, df_less_energy


def write_no_meters(df_less_energy, input_year, out_dir):
    """Write one ``dc_data_no_meters_<year>.xlsx`` per reporting year, plus the future years."""
    for year in np.sort(df_less_energy["REPORTINGYEAR"].unique()):
        df_less_energy[df_less_energy["REPORTINGYEAR"] == year].to_excel(out_dir / f"dc_data_no_meters_{year}.xlsx", index=False)

    for year in FUTURE_YEARS:
        df_out = df_less_energy[df_less_energy["REPORTINGYEAR"] == input_year].copy()
        df_out["REPORTINGYEAR"] = year
        df_out.drop(columns=ANNUAL_COLUMNS).to_excel(out_dir / f"dc_data_no_meters_{year}.xlsx", index=False)


def _annual_entry(year, value):
    return {
        "start_time": f"{year}-01-01",
        "end_time": f"{year}-12-31",
        "reading": value,
        "source_unit": "kBtu (Thousand BTU)",
        "conversion_factor": 1,
    }


def build_meter_data(df_energy, df_less_energy):
    """Build the meter payload keyed by PID, in the format expected by SEED's meter upload."""
    meter_data = {}
    for raw_year in np.sort(df_less_energy["REPORTINGYEAR"].unique()):
        year = int(raw_year)
        for _, row in df_energy[df_energy["REPORTINGYEAR"] == year].iterrows():
            pid = row["PID"]
            by_meter = meter_data.setdefault(pid, {})
            for meter in METERS:
                entry = by_meter.setdefault(meter, {})
                entry["source"] = "Manual Entry"
                entry["source_id"] = pid
                entry.setdefault("first_non_zero_data_year", None)
                entry.setdefault("data", [])

                if meter == "electricity":
                    entry.update(meter_type="Electric - Grid", source_units="kBtu", conversion_factor=1)
                    entry["data"] += map_months_to_date(year, row[ELEC_COLUMNS].to_dict())
                elif meter == "natural_gas":
                    entry.update(meter_type="Natural Gas", source_units="kBtu", conversion_factor=1)
                    entry["data"] += map_months_to_date(year, row[NG_COLUMNS].to_dict())
                else:
                    meter_type, column, extra = ANNUAL_METERS[meter]
                    entry.update(meter_type=meter_type, **extra, source_units="kBtu", conversion_factor=1)
                    value = row[column]
                    # Annual meters start recording at the first year with a non-zero value.
                    if entry["first_non_zero_data_year"] is None and value != 0:
                        entry["first_non_zero_data_year"] = year
                    if entry["first_non_zero_data_year"] is not None:
                        entry["data"].append(_annual_entry(year, value))
    return meter_data


def write_meter_files(meter_data, out_dir, num_files=METER_FILES):
    for i, item in enumerate(chunks(meter_data, math.ceil(len(meter_data) / num_files))):
        with open(out_dir / f"dc_meters_data_{i}.json", "w") as outfile:
            json.dump(item, outfile, indent=2)


def build_block_extents(ubid_file, df_all, out_file):
    """Write the UBID features for the Farragut Square blocks, with PM IDs and footprint area."""
    with open(ubid_file) as f:
        gj_ubids = json.load(f)

    df_2022 = df_all[df_all["REPORTINGYEAR"] == DEFAULT_INPUT_YEAR]
    mappings = {}
    for _, row in df_2022.iterrows():
        # SSLs with several values separated by ";" cannot be mapped to one property.
        if ";" not in row["SSL"]:
            mappings[" ".join(row["SSL"].split())] = row["PID"]

    features = []
    for source_feature in gj_ubids["features"]:
        clean_ssl = " ".join(source_feature["properties"]["SSL"].split())
        if clean_ssl not in BLOCK_EXTENT_SSLS:
            continue
        if clean_ssl not in mappings:
            print(f"No PM Property ID found for SSL {clean_ssl}; skipping")
            continue
        feature = copy.deepcopy(source_feature)
        feature["properties"]["SSL"] = clean_ssl
        feature["properties"]["Footprint Area"] = geojson_area(feature["geometry"]) * 10.7639  # square feet
        feature["properties"]["PM Property ID"] = mappings[clean_ssl]
        features.append(feature)

    gj_small = {
        "type": "FeatureCollection",
        "name": "Unique_Building_Identifier",
        "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}},
        "features": features,
    }
    with open(out_file, "w") as outfile:
        json.dump(gj_small, outfile, indent=2)


def generate(data_dir=DATA_DIR, out_dir=TO_UPLOAD_DIR, input_year=DEFAULT_INPUT_YEAR):
    """Generate every file in ``to_upload`` that is derived from the DC exports."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    df_beps, df_benchmarking = load_inputs(data_dir, input_year)
    df_all = merge_beps(df_beps, df_benchmarking)
    df_energy, df_less_energy = split_energy(df_all)

    write_no_meters(df_less_energy, input_year, out_dir)
    write_meter_files(build_meter_data(df_energy, df_less_energy), out_dir)

    ubid_file = data_dir / "Unique_Building_Identifier.geojson"
    if ubid_file.exists():
        build_block_extents(ubid_file, df_all, out_dir / "block_extents_ubid_subselection.geojson")
    else:
        print(f"Skipping block extents: {ubid_file} not found (see the README to download it)")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--out-dir", type=Path, default=TO_UPLOAD_DIR)
    parser.add_argument("--input-year", type=int, default=DEFAULT_INPUT_YEAR)
    args = parser.parse_args()
    generate(args.data_dir, args.out_dir, args.input_year)


if __name__ == "__main__":
    main()
