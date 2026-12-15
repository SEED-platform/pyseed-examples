The DC data upload is driven by `examples/upload_dc_data.ipynb`, which calls the functions in
`examples/dc/upload.py`. The files and mapping profiles are listed in `examples/dc/datasets.py`.

- Raw downloads from the DC open data portal (`Building_Energy_*`, `Unique_Building_Identifier.*`,
  `Building_Footprints.geojson.zip`, `output_metric_definitions.pdf`, `sf-compliance-rate.csv`,
  `block_summaries.xlsx`) are kept here as the source for the preprocessing scripts.
- `mappings-*.csv` in this folder map source columns to SEED fields.
- `to_upload/` is **generated and git-ignored**. It holds the inputs the notebook reads: yearly
  `dc_data_no_meters_<year>.xlsx` files, `dc_meters_data_*.json`, and
  `block_extents_ubid_subselection.geojson` (uploaded manually, see the notebook). SEED cannot
  ignore columns on upload, break cycles out of a column (e.g., year 2020, 2021, 2022), or take
  meter files without preprocessing, so these files are built from the raw downloads.
  Generate it with `uv run --project . python -m examples.dc.preprocess`. The block extents
  file needs the extracted `Unique_Building_Identifier.geojson` (see below) and is skipped without it.
- `to_upload_static/` holds committed upload inputs that cannot be generated from the raw downloads:
  `ASHRAEClimateZones_eGridSubregion.csv`, `swap_lat_long.csv`, and `block_1_ubid_subselection.geojson`.
- Upload progress for meters is saved to `upload_receipts/dc_meters_receipt.json` (git-ignored).
  Delete it to re-upload all meters.
- The uncompressed `Building_Footprints.geojson` (127 MB) and `Unique_Building_Identifier.geojson`
  (221 MB) are not committed because they exceed GitHub's 100 MB file limit. Use the `.zip` files.
  Extract them into this folder to run the preprocessing. CI extracts the UBID file before running tests.

