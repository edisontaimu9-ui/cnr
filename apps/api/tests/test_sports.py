"""Sports nutrition calculators against chakudya-api's own answers, with made-up tables."""

import json
from contextlib import nullcontext
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.clinical import reference, sports
from cnr_api.clinical import routes as clinical_routes
from cnr_api.main import app

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "sports.json").read_text("utf-8"))
client = TestClient(app)


def stub(monkeypatch, rows):
    monkeypatch.setattr(clinical_routes, "database", lambda: nullcontext())
    monkeypatch.setattr(reference, "condition_rows", lambda conn, condition: rows)


@pytest.mark.parametrize("case", FIXTURES["cases"],
                         ids=lambda c: f"{c['name']}-{json.dumps(c['body'])[:90]}")
def test_calculator(monkeypatch, case):
    stub(monkeypatch, FIXTURES["rows"])
    response = client.post(f"/sports/{case['name']}", json=case["body"])
    assert response.status_code == case["status"], response.json()
    if case["status"] == 200:
        assert response.json()["data"] == case["data"]
    else:
        assert response.json()["message"] == case["message"]


@pytest.mark.parametrize("case", FIXTURES["logged"])
def test_energy_with_an_activity_log(case):
    tables = sports.Reference(FIXTURES["rows"])
    found = sports.energy_requirement(case["body"], tables, case["activity_log"])
    assert found == case["data"]


def test_reference(monkeypatch):
    stub(monkeypatch, FIXTURES["rows"])
    assert client.get("/sports/reference").json()["data"] == FIXTURES["reference"]


def test_book_tables_missing(monkeypatch):
    stub(monkeypatch, [])
    assert client.get("/sports/reference").status_code == 503
    body = {"weight_kg": 70, "age_years": 25, "profile": "endurance"}
    assert client.post("/sports/macros", json=body).status_code == 200
    assert client.post("/sports/supplement-dose", json=body).status_code == 503
    teen = client.post("/sports/supplement-dose", json=body | {"age_years": 15})
    assert teen.json()["data"]["doses_given"] is False


@pytest.mark.parametrize("name", ["energy", "plan"])
def test_activity_log_is_not_ported(monkeypatch, name):
    stub(monkeypatch, [])
    response = client.post(f"/sports/{name}", json={"activity_log": [{}]})
    assert response.status_code == 400
    assert "not ported yet" in response.json()["message"]


def test_bad_json_and_unknown_name():
    bad = client.post("/sports/macros", content=b"{")
    assert bad.json()["message"] == "Invalid JSON body"
    assert client.post("/sports/nope", json={}).status_code == 404
