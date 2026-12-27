"""Replays the recorded refeeding answers, using the old API's seed values as the reference rows."""

import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.clinical import refeeding, routes
from cnr_api.main import app

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))

from golden import CASES, RECORDED, clean, differences

SEED = json.loads((Path(__file__).parent / "data" / "refeeding_reference_seed.json").read_text())
CALCULATOR_CASES = [(c[0], c[2], c[3]) for c in CASES if c[2].startswith("/refeeding/")]


@pytest.mark.parametrize(("case_id", "path", "body"), CALCULATOR_CASES)
def test_matches_old_api(case_id, path, body, monkeypatch):
    monkeypatch.setattr(routes, "load_refeeding", lambda: refeeding.Reference(SEED))
    response = TestClient(app).post(path, json=body)
    new = {"status": response.status_code, "body": clean(response.json())}
    assert differences(json.loads((RECORDED / f"{case_id}.json").read_text()), new) == []
