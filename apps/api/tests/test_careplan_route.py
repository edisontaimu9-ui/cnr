"""The endpoint against the old API's recorded adult answer, with the database stubbed."""

import json
import sys
from contextlib import nullcontext
from pathlib import Path

from fastapi.testclient import TestClient

from cnr_api.careplan import routes
from cnr_api.clinical import refeeding
from cnr_api.main import app

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests" / "golden")]
import golden
from cases import CASES

client = TestClient(app)


def recorded(name):
    return json.loads((ROOT / "tests" / "golden" / "recorded" / f"{name}.json").read_text())


def sent(name):
    return next(params for case_id, _, _, params in CASES if case_id == name)


def test_adult_matches_the_recorded_answer(monkeypatch):
    old = recorded("careplan-adult-hiv")
    statements = old["body"]["data"]["adime"]["diagnosis"]["statements"]
    terms = {d["code"]: {"term": d["term"], "domain": d["domain"]} for d in statements}
    seed = json.loads(
        (Path(__file__).parent / "data" / "refeeding_reference_seed.json").read_text()
    )
    rows = seed if isinstance(seed, list) else seed["rows"]
    monkeypatch.setattr(routes, "load_refeeding", lambda: refeeding.Reference(rows))
    monkeypatch.setattr(routes, "load_terminology",
                        lambda: {"edition": "2006", "terms": terms})
    monkeypatch.setattr(routes, "database", lambda: nullcontext())
    response = client.post("/care-plan/adime", json=sent("careplan-adult-hiv"))
    new = {"status": response.status_code, "body": golden.clean(response.json())}
    assert golden.differences(old, new) == []


def test_missing_sex_matches_the_recorded_error():
    response = client.post("/care-plan/adime", json=sent("error-careplan-no-sex"))
    old = recorded("error-careplan-no-sex")
    assert golden.differences(old, {"status": response.status_code,
                                    "body": golden.clean(response.json())}) == []


def test_engines_not_ported_are_refused():
    body = sent("careplan-adult-hiv") | {
        "biochemistry": [{"analyte": "potassium", "value": 2.1, "unit": "mmol/L"}]
    }
    response = client.post("/care-plan/adime", json=body)
    assert response.status_code == 400
    assert "biochemistry" in response.json()["message"]
