"""Manifest of the DC files uploaded to SEED.

Paths are relative to ``examples/data/dc``. Each upload names the SEED data
source type, the mapping profile name, and the mapping CSV that maps the source
columns to SEED fields.
"""

from dataclasses import dataclass

TO_UPLOAD = "to_upload"

BUILDING_DATA_TEMPLATE = f"{TO_UPLOAD}/dc_data_no_meters_{{year}}.xlsx"
METER_DATA_GLOB = f"{TO_UPLOAD}/dc_meters_data_*.json"
BUILDING_DATA_GLOB = f"{TO_UPLOAD}/dc_data_no_meters_*.xlsx"

# The meter upload attaches to this cycle, as it has the most data.
METER_CYCLE_YEAR = 2022
# The lat/long fix is only applied to this cycle for now.
FIX_CYCLE_YEAR = 2022
# Location data is only uploaded for reporting years from this year on.
ADDITIONAL_DATA_MIN_YEAR = 2018


@dataclass(frozen=True)
class Upload:
    source_type: str
    file: str
    mapping_profile: str
    mapping_file: str


BUILDING_DATA = Upload(
    source_type="dc-building-data",
    file=BUILDING_DATA_TEMPLATE,
    mapping_profile="building data mappings",
    mapping_file="mappings-base-dc-data.csv",
)

ADDITIONAL_DATA = Upload(
    source_type="dc-additional-data",
    file=f"{TO_UPLOAD}/ASHRAEClimateZones_eGridSubregion.csv",
    mapping_profile="building data mappings",
    mapping_file="mappings-ashrae-egrid.csv",
)

FIX_DATA = Upload(
    source_type="dc-fix-data",
    file=f"{TO_UPLOAD}/swap_lat_long.csv",
    mapping_profile="fix data mappings",
    mapping_file="mappings-fix-data.csv",
)

GEOJSON_MAPPING_FILE = "mappings-geojson.csv"
GEOJSON_MAPPING_PROFILE = "GeoJSON mappings"

# Labels applied to the buildings in each block, keyed by label name.
BLOCK_LABELS = {
    "Block 1": ["PM1597342", "PM1423276", "PM1356880", "PM2896787", "PM3016235", "PM1641990", "PM4327667", "PM6768"],
    "Block 2": ["PM3337685", "PM4376473", "PM4735934", "PM2256973", "PM2729439", "PM3983712", "PM6182219", "PM4014135", "PM20412410"],
    "Block 3": ["PM3231831", "PM2015806", "DC01650017", "PM3761920", "PM9961603", "PM3993869"],
    "Block 4": ["PM1390727", "PM3281658", "PM4548725", "DC01862006", "PM1495502"],
    "Block 5": ["PM1229423", "PM1330640", "PM6016533", "PM3306991", "DC01850824", "PM3989931", "PM1423975"],
    "Block 6": [
        "PM1205203",
        "PM1423627",
        "PM14089450",
        "PM9960919",
        "PM1411897",
        "DC01841875",
        "PM14836118",
        "PM6723153",
        "PM4096712",
        "PM1409873",
    ],
    "Block 7": ["PM1257639", "PM6182213", "PM9960920", "DC01640036"],
    "Block 8": ["PM19516868", "PM4045690", "PM4008037", "PM1994306", "PM4743813"],
}
