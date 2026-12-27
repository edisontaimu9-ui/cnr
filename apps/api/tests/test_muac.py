"""The new MUAC endpoint must answer exactly as recorded from the old API."""

import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.main import app

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))

from golden import CASES, RECORDED, clean, differences

MUAC_CASES = [(case[0], case[3]) for case in CASES if case[2] == "/muac/classify"]
client = TestClient(app)


@pytest.mark.parametrize(("case_id", "params"), MUAC_CASES)
def test_matches_old_api(case_id, params):
    recorded = RECORDED / f"{case_id}.json"
    if not recorded.exists():
        pytest.skip("not recorded yet")
    response = client.get("/muac/classify", params=params)
    new = {"status": response.status_code, "body": clean(response.json())}
    assert differences(json.loads(recorded.read_text()), new) == []
