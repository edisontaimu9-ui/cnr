"""The NFPE endpoint and the care plan's use of it, with the database stubbed."""

import json
from contextlib import nullcontext
from pathlib import Path

from fastapi.testclient import TestClient

from cnr_api.careplan import routes as care_routes
from cnr_api.clinical import refeeding, reference
from cnr_api.clinical import routes as clinical_routes
from cnr_api.main import app

ROWS = json.loads((Path(__file__).parent / "fixtures" / "nfpe.json").read_text())["rows"]
SITES = [{"site": "orbital", "grade": "severe"}, {"site": "temple", "grade": "severe"}]
client = TestClient(app)


def stub_rows(monkeypatch, rows):
    monkeypatch.setattr(clinical_routes, "database", lambda: nullcontext())
    monkeypatch.setattr(reference, "nfpe_rows", lambda conn: rows)


def test_interpret(monkeypatch):
    stub_rows(monkeypatch, ROWS)
    response = client.post("/nfpe/interpret", json={"context": "chronic", "sites": SITES})
    assert response.status_code == 200
    assert response.json()["data"]["aspen"]["status"] == "severe_malnutrition_criteria_met"


def test_bad_request(monkeypatch):
    stub_rows(monkeypatch, ROWS)
    assert client.post("/nfpe/interpret", json={}).status_code == 400


def test_no_rows_is_unavailable(monkeypatch):
    stub_rows(monkeypatch, [])
    assert client.post("/nfpe/interpret", json={"sites": SITES}).status_code == 503


def test_care_plan_passes_its_context_to_the_examination(monkeypatch):
    def no_refeeding():
        raise refeeding.ReferenceError_("not in this test")

    stub_rows(monkeypatch, ROWS)
    monkeypatch.setattr(care_routes, "load_refeeding", no_refeeding)
    monkeypatch.setattr(care_routes, "load_terminology",
                        lambda: {"edition": "2006", "error": "not in this test"})
    response = client.post("/care-plan/adime", json={
        "patient": {"sex": "female", "age_years": 34},
        "anthropometry": {"weight_kg": 41, "height_cm": 160},
        "clinical": {"context": "chronic"},
        "nfpe": {"sites": SITES},
    })
    assert response.status_code == 200
    assert "severe_malnutrition_criteria_met" in json.dumps(response.json())
