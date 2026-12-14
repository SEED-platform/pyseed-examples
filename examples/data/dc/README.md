The DC data upload is driven by `examples/upload_dc_data.ipynb`, which calls the functions in
`examples/dc/upload.py`. The files and mapping profiles are listed in `examples/dc/datasets.py`.

- Raw downloads from the DC open data portal (`Building_Energy_*`, `Unique_Building_Identifier.*`,
  `Building_Footprints.geojson.zip`, `output_metric_definitions.pdf`, `sf-compliance-rate.csv`,
  `block_summaries.xlsx`) are kept here as the source for the preprocessing scripts.
- `mappings-*.csv` in this folder map source columns to SEED fields.
- `to_upload/` holds the preprocessed inputs the notebook reads: yearly
  `dc_data_no_meters_<year>.xlsx` files, `dc_meters_data_*.json`,
  `ASHRAEClimateZones_eGridSubregion.csv`,
  `swap_lat_long.csv`, and `block_extents_ubid_subselection.geojson`
  (uploaded manually, see the notebook).
- Regenerate `to_upload/` from the raw downloads with `uv run --project . python -m examples.dc.preprocess`.
  `tests/test_dc_preprocess.py` checks that the regenerated files match the committed ones.
- Upload progress for meters is saved to `upload_receipts/dc_meters_receipt.json` (git-ignored).
  Delete it to re-upload all meters.
- The uncompressed `Building_Footprints.geojson` (127 MB) and `Unique_Building_Identifier.geojson`
  (221 MB) are not committed because they exceed GitHub's 100 MB file limit. Use the `.zip` files.
  Extract them into this folder to run the preprocessing. CI extracts the UBID file before running tests.

