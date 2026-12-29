"""Stress factor calculators against chakudya-api's own answers, with made-up rows."""

import json
from contextlib import nullcontext
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.clinical import reference
from cnr_api.clinical import routes as clinical_routes
from cnr_api.main import app

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "stress_factors.json").read_text())
client = TestClient(app)


def stub(monkeypatch, rows):
    monkeypatch.setattr(clinical_routes, "database", lambda: nullcontext())
    monkeypatch.setattr(reference, "stress_factor_rows", lambda conn: rows)


def check(response, expected):
    assert response.status_code == expected["status"], response.json()
    if expected["status"] != 200:
        assert response.json()["message"] == expected["message"]
        return
    data, wanted = response.json()["data"], expected["data"]
    if "note" in wanted and "counts" in wanted:
        data, wanted = {**data, "note": None}, {**wanted, "note": None}
    assert data == wanted


@pytest.mark.parametrize("case", FIXTURES["cases"],
                         ids=lambda c: f"{c['name']}-{json.dumps(c['body'])[:90]}")
def test_calculator(monkeypatch, case):
    stub(monkeypatch, FIXTURES["rows"])
    check(client.post(f"/stress-factors/{case['name']}", json=case["body"]), case["expected"])


@pytest.mark.parametrize("case", FIXTURES["lookups"],
                         ids=lambda c: f"{c['name']}-{json.dumps(c['query'])}")
def test_lookup(monkeypatch, case):
    stub(monkeypatch, FIXTURES["rows"])
    check(client.get(f"/stress-factors/{case['name']}", params=case["query"]), case["expected"])


def test_without_the_private_rows(monkeypatch):
    stub(monkeypatch, [])
    assert client.get("/stress-factors/conditions").status_code == 503
    assert client.post("/stress-factors/fever", json={}).status_code == 503
