"""The biochemistry endpoint and the care plan's use of it, with the database stubbed."""

import json
from contextlib import nullcontext
from pathlib import Path

from fastapi.testclient import TestClient

from cnr_api.careplan import routes as care_routes
from cnr_api.clinical import biochemistry, refeeding, reference
from cnr_api.clinical import routes as clinical_routes
from cnr_api.main import app

ROWS = json.loads((Path(__file__).parent / "fixtures" / "biochemistry.json").read_text())["rows"]
LABS = [{"analyte": "potassium", "value": 1, "unit": "mmol/L"}]
client = TestClient(app)


def stub_rows(monkeypatch, rows):
    monkeypatch.setattr(clinical_routes, "database", lambda: nullcontext())
    monkeypatch.setattr(reference, "biochemistry_rows", lambda conn: rows)


def test_interpret(monkeypatch):
    stub_rows(monkeypatch, ROWS)
    body = {"age_years": 30, "sex": "female", "results": LABS}
    response = client.post("/biochemistry/interpret", json=body)
    assert response.status_code == 200
    assert response.json()["data"] == biochemistry.interpret(
        body, biochemistry.index_rows(ROWS))["data"]


def test_bad_request(monkeypatch):
    stub_rows(monkeypatch, ROWS)
    response = client.post("/biochemistry/interpret", json={})
    assert response.status_code == 400
    assert "exactly one of" in response.json()["message"]


def test_no_rows_is_unavailable(monkeypatch):
    stub_rows(monkeypatch, [])
    response = client.post("/biochemistry/interpret", json={"age_years": 30, "results": LABS})
    assert response.status_code == 503


def care_plan(monkeypatch):
    def no_refeeding():
        raise refeeding.ReferenceError_("not in this test")

    monkeypatch.setattr(care_routes, "load_refeeding", no_refeeding)
    monkeypatch.setattr(care_routes, "load_terminology",
                        lambda: {"edition": "2006", "error": "not in this test"})
    response = client.post("/care-plan/adime", json={
        "patient": {"sex": "female", "age_years": 34},
        "anthropometry": {"weight_kg": 41, "height_cm": 160},
        "biochemistry": LABS,
    })
    assert response.status_code == 200
    return response.json()["data"]


def test_care_plan_includes_the_results(monkeypatch):
    stub_rows(monkeypatch, ROWS)
    plan = care_plan(monkeypatch)
    flags = plan["adime"]["assessment"]["biochemical"]["outside_range"]
    assert [f["analyte"] for f in flags] == ["potassium"]


def test_care_plan_reports_unreadable_ranges(monkeypatch):
    stub_rows(monkeypatch, [])
    assert "no biochemistry rows" in json.dumps(care_plan(monkeypatch))
