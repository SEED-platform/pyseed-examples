The DC data upload is driven by `examples/upload_dc_data.ipynb`.

- `mappings-*.csv` in this folder map source columns to SEED fields.
- `to_upload/` holds the source inputs the notebook reads: yearly
  `dc_data_no_meters_<year>.xlsx` files, `dc_meters_data_*.json` with
  `dc_meters_receipt.json`, `ASHRAEClimateZones_eGridSubregion.csv`,
  `swap_lat_long.csv`, and `block_extents_ubid_subselection.geojson`
  (uploaded manually, see the notebook).
