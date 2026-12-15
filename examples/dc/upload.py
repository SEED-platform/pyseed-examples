"""Upload the DC building, location, meter, and label data to SEED.

The functions take a connected ``SeedClient`` so they can run from the
``upload_dc_data.ipynb`` notebook or be tested with a fake client. The file
names and mapping profiles come from :mod:`examples.dc.datasets`.
"""

import copy
import json
from datetime import date
from pathlib import Path

from examples.dc import datasets

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "dc"
RECEIPT_FILE = DATA_DIR / "upload_receipts" / "dc_meters_receipt.json"


def get_cycle(client, year):
    return client.get_or_create_cycle(year, date(year, 1, 1), date(year, 12, 31), set_cycle_id=True)


def upload_dc_file(client, year, upload, file, mapping_file):
    """Upload a file into the cycle for ``year``, without re-importing meters."""
    get_cycle(client, year)
    return client.upload_and_match_datafile(
        upload.source_type,
        file,
        upload.mapping_profile,
        mapping_file,
        import_meters_if_exist=False,
    )


def discover_reporting_years(data_dir=DATA_DIR):
    files = sorted(data_dir.glob(datasets.BUILDING_DATA_GLOB))
    return [int(f.stem[-4:]) for f in files]


def import_building_data(client, data_dir=DATA_DIR, reporting_years=None):
    results = {}
    for year in reporting_years or discover_reporting_years(data_dir):
        file = data_dir / datasets.BUILDING_DATA_TEMPLATE.format(year=year)
        if not file.exists():
            print(f"File {file} does not exist")
            continue

        print(f"Importing {file} for {year}")
        results[year] = upload_dc_file(client, year, datasets.BUILDING_DATA, file, data_dir / datasets.BUILDING_DATA.mapping_file)
        print(results[year])
    return results


def import_additional_data(client, data_dir=DATA_DIR, reporting_years=None):
    upload = datasets.ADDITIONAL_DATA
    results = {}
    for year in reporting_years or discover_reporting_years(data_dir):
        if year < datasets.ADDITIONAL_DATA_MIN_YEAR:
            print(f"skipping year {year}")
            continue

        print(f"Importing location data for {year}")
        results[year] = upload_dc_file(client, year, upload, data_dir / upload.file, data_dir / upload.mapping_file)
        print(results[year])
    return results


def load_receipt(receipt_file):
    """Return the saved upload progress, or an empty dict when there is none."""
    if not receipt_file.exists() or receipt_file.stat().st_size == 0:
        return {}
    return json.loads(receipt_file.read_text())


def _save_receipt(receipt_data, receipt_file):
    receipt_file.parent.mkdir(parents=True, exist_ok=True)
    receipt_file.write_text(json.dumps(receipt_data, indent=2))


def import_meter_data(client, data_dir=DATA_DIR, receipt_file=RECEIPT_FILE):
    """Upload the meter readings in ``dc_meters_data_*.json``.

    Progress is saved to ``receipt_file`` after each property, so an interrupted
    run resumes where it stopped. Delete the receipt to re-upload everything.
    """
    receipt_data = load_receipt(receipt_file)

    client.create_extra_data_column(
        "meter_count",
        "Meter Count",
        "Property",
        "Number of meters manually calculated and pushed to SEED. Null and zero are equivalent.",
        "integer",
    )
    get_cycle(client, datasets.METER_CYCLE_YEAR)

    for file in sorted(data_dir.glob(datasets.METER_DATA_GLOB)):
        print(f"Processing {file}")
        data = json.loads(file.read_text())
        for datum in data:
            if receipt_data.get(datum, {}).get("processed"):
                continue
            receipt_data[datum] = {"processed": False}

            property_obj = client.search_buildings(identifier_exact=datum)
            if len(property_obj) > 1:
                print(f"more than one obj found: {datum}")
                receipt_data[datum].update(processed=True, status="more_than_one_property")
                _save_receipt(receipt_data, receipt_file)
                continue
            if len(property_obj) == 0:
                receipt_data[datum].update(processed=True, status="no_property_found")
                _save_receipt(receipt_data, receipt_file)
                continue

            property_view_id = property_obj[0]["id"]
            meter_count = 0
            for meter_name, value in data[datum].items():
                if not value["data"]:
                    continue
                print(f"Data found -- processing {meter_name} for {property_view_id}")
                meter_count += 1
                meter = client.get_or_create_meter(
                    property_view_id,
                    meter_type=value["meter_type"],
                    source=value["source"],
                    source_id=value["source_id"],
                )
                client.upsert_meter_readings_bulk(property_view_id, meter["id"], copy.deepcopy(value["data"]))

            if meter_count > 0:
                client.update_building(property_view_id, {"state": {"extra_data": {"meter_count": meter_count}}})

            receipt_data[datum].update(processed=True, meter_count=meter_count)
            _save_receipt(receipt_data, receipt_file)

    print("Finished")
    return receipt_data


def fix_lat_long(client, data_dir=DATA_DIR):
    """Apply the lat/long fix to the 76 properties that have them backwards."""
    cycle = client.get_cycle_by_name(str(datasets.FIX_CYCLE_YEAR), set_cycle_id=True)
    print(f"Uploading to cycle: {cycle['name']}")
    fix = datasets.FIX_DATA
    return client.upload_and_match_datafile(
        fix.source_type,
        data_dir / fix.file,
        fix.mapping_profile,
        data_dir / fix.mapping_file,
        import_meters_if_exist=False,
    )


def create_geojson_mapping(client, data_dir=DATA_DIR):
    """Create the GeoJSON mapping profile.

    The geojson file itself must be uploaded manually in the SEED UI. Uploading
    it through the API does not work for these files.
    """
    get_cycle(client, datasets.FIX_CYCLE_YEAR)
    return client.create_or_update_column_mapping_profile_from_file(
        datasets.GEOJSON_MAPPING_PROFILE, data_dir / datasets.GEOJSON_MAPPING_FILE
    )


def label_block_buildings(client, label_dict=datasets.BLOCK_LABELS):
    """Create the block labels and apply them to the matching buildings."""
    label_dict = dict(label_dict)
    label_dict["Block Extents"] = [pm_id for ids in label_dict.values() for pm_id in ids]

    get_cycle(client, datasets.FIX_CYCLE_YEAR)

    for label in label_dict:
        color = "light blue"
        if label == "Block Extents":
            color = "blue"
        elif label == "Block 1":
            color = "green"
        client.get_or_create_label(label, color, True)

    for block_label, pm_ids in label_dict.items():
        property_view_ids = []
        for pm_id in pm_ids:
            property_obj = client.search_buildings(identifier_exact=pm_id)
            if len(property_obj) > 1:
                print(f"more than one obj found: {pm_id}")
                continue
            if len(property_obj) == 0:
                print(f"no property found for {pm_id}")
                continue
            property_view_ids.append(property_obj[0]["id"])

        print(f"Adding {block_label} to {property_view_ids}")
        client.update_labels_of_buildings([block_label], [], property_view_ids)
