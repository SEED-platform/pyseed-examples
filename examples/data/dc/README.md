The DC data upload is driven by `examples/upload_dc_data.ipynb`.

- Raw downloads from the DC open data portal (`Building_Energy_*`, `Unique_Building_Identifier.*`,
  `Building_Footprints.geojson.zip`, `output_metric_definitions.pdf`, `sf-compliance-rate.csv`,
  `block_summaries.xlsx`) are kept here as the source for the preprocessing scripts.
- `mappings-*.csv` in this folder map source columns to SEED fields.
- `to_upload/` holds the preprocessed inputs the notebook reads: yearly
  `dc_data_no_meters_<year>.xlsx` files, `dc_meters_data_*.json` with
  `dc_meters_receipt.json`, `ASHRAEClimateZones_eGridSubregion.csv`,
  `swap_lat_long.csv`, and `block_extents_ubid_subselection.geojson`
  (uploaded manually, see the notebook).
- The uncompressed `Building_Footprints.geojson` (127 MB) and `Unique_Building_Identifier.geojson`
  (221 MB) are not committed because they exceed GitHub's 100 MB file limit. Use the `.zip` files.
