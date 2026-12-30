"""Weight management calculators against chakudya-api's own answers, with made-up tables."""

import json
from contextlib import nullcontext
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.clinical import reference
from cnr_api.clinical import routes as clinical_routes
from cnr_api.main import app

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "weight.json").read_text("utf-8"))
client = TestClient(app)


def stub(monkeypatch, rows):
    monkeypatch.setattr(clinical_routes, "database", lambda: nullcontext())
    monkeypatch.setattr(reference, "condition_rows", lambda conn, condition: rows)


def check(response, case):
    assert response.status_code == case["status"], response.json()
    if case["status"] == 200:
        assert response.json()["data"] == case["data"]
    else:
        assert response.json()["message"] == case["message"]


@pytest.mark.parametrize("case", FIXTURES["cases"],
                         ids=lambda c: f"{c['name']}-{json.dumps(c['body'])[:90]}")
def test_calculator(monkeypatch, case):
    stub(monkeypatch, FIXTURES["rows"])
    # Children here carry their percentile, so the WHO tables are not read.
    monkeypatch.setattr(clinical_routes.energy, "needs_percentile", lambda body: None)
    path = f"/weight-management/{case['name']}"
    if case["name"] == "bariatric":
        check(client.get(path, params=case["body"]), case)
    else:
        check(client.post(path, json=case["body"]), case)


@pytest.mark.parametrize("case", FIXTURES["reference"], ids=lambda c: str(c["section"]))
def test_reference(monkeypatch, case):
    stub(monkeypatch, FIXTURES["rows"])
    params = {} if case["section"] is None else {"section": case["section"]}
    check(client.get("/weight-management/reference", params=params), case)


def test_book_tables_missing(monkeypatch):
    stub(monkeypatch, [])
    assert client.get("/weight-management/reference").status_code == 503
    assert client.get("/weight-management/bariatric?procedure=rygb").status_code == 503
    body = {"sex": "female", "age_years": 40, "weight_kg": 90, "height_cm": 165,
            "maintenance_kcal": 2200}
    assert client.post("/weight-management/assess", json=body).status_code == 200
    assert client.post("/weight-management/loss-plan", json=body).status_code == 200
    with_waist = client.post("/weight-management/assess", json=body | {"waist_cm": 95})
    assert with_waist.status_code == 503


def test_booleans_are_not_numbers(monkeypatch):
    stub(monkeypatch, [])
    body = {"sex": "female", "age_years": 40, "weight_kg": True, "height_cm": 165}
    response = client.post("/weight-management/assess", json=body)
    assert response.json()["message"] == "'weight_kg' must be a number"


@pytest.mark.parametrize("name", ["loss-plan", "gain-plan"])
def test_activity_log_is_not_ported(monkeypatch, name):
    stub(monkeypatch, [])
    response = client.post(f"/weight-management/{name}", json={"activity_log": [{}]})
    assert response.status_code == 400
    assert "not ported yet" in response.json()["message"]


def test_bad_json_and_unknown_name():
    bad = client.post("/weight-management/assess", content=b"{")
    assert bad.json()["message"] == "Invalid JSON body"
    assert client.post("/weight-management/nope", json={}).status_code == 404
