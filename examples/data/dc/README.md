The DC data upload is driven by `examples/upload_dc_data.ipynb`. Only the mapping
files live in this repo.

The notebook reads its input from `examples/data/dc/to_upload/`, which is git-ignored.
Those files are not stored here because they contain non-public building data
(owner names, addresses, and meter readings). Copy them locally from the private
DC data repository before running the notebook:

- `dc_data_no_meters_<year>.xlsx`
- `ASHRAEClimateZones_eGridSubregion.csv`
- `swap_lat_long.csv`
- `dc_meters_data_*.json` and `dc_meters_receipt.json`
- `block_extents_ubid_subselection.geojson` (uploaded manually, see notebook)
