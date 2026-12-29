"""plan and reference must answer as the old API did (fixtures from its own code)."""

import json
from contextlib import nullcontext
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.clinical import reference, routes
from cnr_api.main import app

DATA = json.loads((Path(__file__).parent / "fixtures/paediatric_plan_reference.json").read_text())
CHILD = {"sex": "boy", "age_months": 30, "weight_kg": 11, "height_cm": 88}
client = TestClient(app)


@pytest.mark.parametrize("case", DATA["plan"])
def test_plan(case):
    result = case["result"]
    response = client.post("/paediatric/plan", json=case["body"])
    assert response.status_code == (200 if result["ok"] else 400), response.text
    if result["ok"]:
        assert response.json()["data"] == result["data"]
    else:
        assert response.json()["message"] == result["error"]


@pytest.mark.parametrize("case", DATA["reference"], ids=lambda c: c["section"] or "all")
def test_reference(case):
    response = client.get("/pediatric/reference", params={"section": case["section"]})
    data = response.json()["data"]
    expected = dict(case["data"])
    if not case["section"]:
        assert sorted(data.pop("sections")) == sorted(expected.pop("sections"))
    assert data == expected


@pytest.mark.parametrize("section", ["growth_velocity", "enteral_feeds"])
def test_handbook_sections_are_left_out(section):
    response = client.get("/paediatric/reference", params={"section": section})
    assert response.status_code == 400


def test_plan_says_feeds_are_not_calculated():
    data = client.post("/paediatric/plan", json={**CHILD, "feeding_route": "bolus"}).json()["data"]
    assert "enteral_feeds" not in data
    assert data["notes"][-1].startswith("Enteral feeds not calculated")


def test_plan_looks_up_ideal_weight(monkeypatch):
    monkeypatch.setattr(routes, "database", lambda: nullcontext(None))
    monkeypatch.setattr(reference, "fetcher", lambda conn: lambda *args: [{"lms_m": 12.5}])
    response = client.post("/paediatric/plan", json={**CHILD, "catch_up": True})
    assert response.json()["data"]["catch_up"]["ideal_weight_kg"] == 12.5
