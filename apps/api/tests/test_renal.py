"""Renal nutrition against chakudya-api's own answers, with made-up book tables."""

import json
from contextlib import nullcontext
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from cnr_api.clinical import reference
from cnr_api.clinical import routes as clinical_routes
from cnr_api.main import app

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "renal.json").read_text())
client = TestClient(app)


def stub(monkeypatch, rows, exchange=(), renal=()):
    monkeypatch.setattr(clinical_routes, "database", lambda: nullcontext())
    monkeypatch.setattr(reference, "renal_rows", lambda conn: rows)
    monkeypatch.setattr(reference, "exchange_rows", lambda conn: list(exchange))
    monkeypatch.setattr(reference, "renal_food_rows", lambda conn: list(renal))


def check(response, expected):
    if expected["ok"]:
        assert response.status_code == 200
        assert response.json()["data"] == expected["data"]
    else:
        assert response.status_code == 400
        assert response.json()["message"] == expected["error"]


@pytest.mark.parametrize("case", FIXTURES["cases"],
                         ids=lambda c: f"{c['name']}-{json.dumps(c['body'])[:80]}")
def test_calculator(monkeypatch, case):
    stub(monkeypatch, FIXTURES["rows"])
    check(client.post(f"/renal-nutrition/{case['name']}", json=case["body"]), case["expected"])


@pytest.mark.parametrize("case", FIXTURES["link"], ids=lambda c: json.dumps(c["body"])[:80])
def test_food_plan(monkeypatch, case):
    stub(monkeypatch, FIXTURES["rows"], case["exchange"], case["renal"])
    check(client.post("/renal-nutrition/food-plan", json=case["body"]), case["expected"])


@pytest.mark.parametrize("case", FIXTURES["reference"], ids=lambda c: str(c["section"]))
def test_reference(monkeypatch, case):
    stub(monkeypatch, FIXTURES["rows"])
    params = {} if case["section"] is None else {"section": case["section"]}
    check(client.get("/renal-nutrition/reference", params=params), case["expected"])


def test_emergency_diet(monkeypatch):
    stub(monkeypatch, FIXTURES["rows"])
    check(client.get("/renal-nutrition/emergency-diet"), FIXTURES["emergency"])


def test_without_the_private_rows(monkeypatch):
    stub(monkeypatch, [])
    assert client.get("/renal-nutrition/emergency-diet").status_code == 503
    assert client.post("/renal-nutrition/labs", json={"sodium_meq_l": 140}).status_code == 503
    body = {"status": "hd", "weight_kg": 60, "labs": {"sodium_meq_l": 140}}
    plan = client.post("/renal-nutrition/plan", json=body).json()["data"]
    assert plan["requirements"]["legacy_krause"] == []
    assert "labs" in plan["errors"]
    listing = client.get("/renal-nutrition/reference").json()["data"]
    assert listing["labs"] is None


def test_unreadable_food_lists_are_reported(monkeypatch):
    stub(monkeypatch, [])

    def broken(conn):
        raise psycopg.OperationalError("no table")

    monkeypatch.setattr(reference, "exchange_rows", broken)
    response = client.post("/renal-nutrition/food-plan", json={"status": "hd", "weight_kg": 60})
    assert "exchange_lists could not be read." in response.json()["data"]["warnings"]
