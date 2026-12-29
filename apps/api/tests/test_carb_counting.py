"""Carb counting against chakudya-api's own answers, with made-up rows."""

import json
from contextlib import nullcontext
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.clinical import reference
from cnr_api.clinical import routes as clinical_routes
from cnr_api.main import app

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "carb_counting.json").read_text())
client = TestClient(app)


def stub(monkeypatch, rows):
    monkeypatch.setattr(clinical_routes, "database", lambda: nullcontext())
    monkeypatch.setattr(reference, "carb_counting_rows", lambda conn: rows)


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
    check(client.post(f"/carb-counting/{case['name']}", json=case["body"]), case["expected"])


@pytest.mark.parametrize("case", FIXTURES["lookups"],
                         ids=lambda c: f"{c['name']}-{json.dumps(c['params'])}")
def test_lookup(monkeypatch, case):
    stub(monkeypatch, FIXTURES["rows"])
    check(client.get(f"/carb-counting/{case['name']}", params=case["params"]), case["expected"])


def test_without_the_private_rows(monkeypatch):
    stub(monkeypatch, [])
    assert client.get("/carb-counting/foods").status_code == 503
    body = {"total_carb_g": 30, "icr_units_per_10g": 1}
    assert client.post("/carb-counting/insulin-dose", json=body).status_code == 503
