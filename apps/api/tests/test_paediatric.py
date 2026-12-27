"""The new energy, protein and fluid endpoints must answer exactly as recorded from the old API."""

import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.main import app

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))

from golden import CASES, RECORDED, clean, differences

PORTED = ("/paediatric/energy", "/paediatric/protein", "/paediatric/fluid",
          "/energy/requirements")
client = TestClient(app)


@pytest.mark.parametrize(("case_id", "path", "body"),
                         [(c[0], c[2], c[3]) for c in CASES if c[2] in PORTED])
def test_matches_old_api(case_id, path, body):
    response = client.post(path, json=body)
    new = {"status": response.status_code, "body": clean(response.json())}
    assert differences(json.loads((RECORDED / f"{case_id}.json").read_text()), new) == []
