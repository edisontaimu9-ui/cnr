"""Diabetes nutrition against chakudya-api's own answers, with made-up book tables."""

import json
from contextlib import nullcontext
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from cnr_api.clinical import reference
from cnr_api.clinical import routes as clinical_routes
from cnr_api.main import app

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "diabetes.json").read_text())
client = TestClient(app)


def stub(monkeypatch, rows):
    monkeypatch.setattr(clinical_routes, "database", lambda: nullcontext())
    monkeypatch.setattr(reference, "diabetes_rows", lambda conn: rows)
    monkeypatch.setattr(reference, "exchange_rows", lambda conn: FIXTURES["exchange"])
    monkeypatch.setattr(reference, "glycaemic_rows", lambda conn: FIXTURES["gi"])


def check(response, expected):
    if expected["ok"]:
        assert response.status_code == 200, response.json()
        assert response.json()["data"] == expected["data"]
    else:
        assert response.status_code == 400
        assert response.json()["message"] == expected["error"]


@pytest.mark.parametrize("case", FIXTURES["cases"],
                         ids=lambda c: f"{c['name']}-{json.dumps(c['body'])[:80]}")
def test_calculator(monkeypatch, case):
    stub(monkeypatch, FIXTURES["rows"])
    check(client.post(f"/diabetes/{case['name']}", json=case["body"]), case["expected"])


@pytest.mark.parametrize("case", FIXTURES["reference"], ids=lambda c: str(c["section"]))
def test_reference(monkeypatch, case):
    stub(monkeypatch, FIXTURES["rows"])
    params = {} if case["section"] is None else {"section": case["section"]}
    check(client.get("/diabetes/reference", params=params), case["expected"])


def test_without_the_private_rows(monkeypatch):
    stub(monkeypatch, [])
    assert client.get("/diabetes/reference?section=sick_day").status_code == 503
    assert client.get("/diabetes/reference?section=hypoglycemia").status_code == 200
    low = client.post("/diabetes/hypoglycemia", json={"glucose_mg_dl": 60}).json()["data"]
    assert low["notes"] == []


def test_unreadable_food_tables(monkeypatch):
    stub(monkeypatch, [])

    def broken(conn):
        raise psycopg.OperationalError("no table")

    monkeypatch.setattr(reference, "exchange_rows", broken)
    monkeypatch.setattr(reference, "glycaemic_rows", broken)
    assert client.post("/diabetes/exchange-plan", json={}).status_code == 502
    body = {"foods": [{"food": "a", "carbs_g": 10, "gi": 50}]}
    data = client.post("/diabetes/glycemic-load", json=body).json()["data"]
    assert len(data["warnings"]) == 1
