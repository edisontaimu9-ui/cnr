"""Enteral nutrition against chakudya-api's own answers, with made-up formulas."""

import json
from contextlib import nullcontext
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from cnr_api.clinical import reference
from cnr_api.clinical import routes as clinical_routes
from cnr_api.main import app

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "enteral.json").read_text())
client = TestClient(app)


@pytest.fixture(autouse=True)
def formulas(monkeypatch):
    rows = FIXTURES["rows"]
    monkeypatch.setattr(clinical_routes, "database", lambda: nullcontext())
    monkeypatch.setattr(reference, "enteral_formulas", lambda conn: rows)
    monkeypatch.setattr(reference, "enteral_formula",
                        lambda conn, key: next((r for r in rows if r["id"] == key), None))


def check(response, expected):
    assert response.status_code == expected["status"], response.json()
    key = "data" if expected["status"] == 200 else "message"
    assert response.json()[key] == expected[key]


@pytest.mark.parametrize("case", FIXTURES["cases"], ids=lambda c: json.dumps(c["body"])[:90])
def test_calculate(case):
    check(client.post("/enteral-nutrition/calculate", json=case["body"]), case["expected"])


@pytest.mark.parametrize("case", FIXTURES["lookups"], ids=lambda c: str(c["section"]))
def test_reference(case):
    params = {} if case["section"] is None else {"section": case["section"]}
    check(client.get("/enteral-nutrition/reference", params=params), case["expected"])


def test_unreadable_table(monkeypatch):
    def broken(conn):
        raise psycopg.OperationalError

    monkeypatch.setattr(reference, "enteral_formulas", broken)
    body = {"formula_name": "x", "kcal_needs": 1500}
    assert client.post("/enteral-nutrition/calculate", json=body).status_code == 502
