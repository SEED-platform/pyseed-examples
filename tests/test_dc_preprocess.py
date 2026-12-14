import json

import pandas as pd
import pytest

from examples.dc import preprocess

NO_METER_FILES = sorted(preprocess.TO_UPLOAD_DIR.glob("dc_data_no_meters_*.xlsx"))
METER_FILES = sorted(preprocess.TO_UPLOAD_DIR.glob("dc_meters_data_*.json"))


@pytest.fixture(scope="module")
def regenerated_dir(tmp_path_factory):
    out_dir = tmp_path_factory.mktemp("to_upload")
    preprocess.generate(out_dir=out_dir)
    return out_dir


@pytest.mark.parametrize("committed", NO_METER_FILES, ids=lambda p: p.name)
def test_no_meter_workbooks_match_committed_to_upload(regenerated_dir, committed):
    regenerated = pd.read_excel(regenerated_dir / committed.name)
    expected = pd.read_excel(committed)

    pd.testing.assert_frame_equal(regenerated, expected, check_dtype=False)


@pytest.mark.parametrize("committed", METER_FILES, ids=lambda p: p.name)
def test_meter_json_matches_committed_to_upload(regenerated_dir, committed):
    regenerated = json.loads((regenerated_dir / committed.name).read_text())

    assert regenerated == json.loads(committed.read_text())
