"""Burn calculators against chakudya-api's own answers, with made-up rows."""

import json
from contextlib import nullcontext
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.clinical import reference
from cnr_api.clinical import routes as clinical_routes
from cnr_api.main import app

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "burns.json").read_text())
client = TestClient(app)


def stub(monkeypatch, rows):
    monkeypatch.setattr(clinical_routes, "database", lambda: nullcontext())
    monkeypatch.setattr(reference, "burn_rows", lambda conn: rows)


def check(response, expected):
    assert response.status_code == expected["status"], response.json()
    if expected["status"] == 200:
        assert response.json()["data"] == expected["data"]
    elif expected["status"] == 400:
        assert response.json()["message"] == expected["message"]


@pytest.mark.parametrize("case", FIXTURES["cases"],
                         ids=lambda c: f"{c['name']}-{json.dumps(c['body'])[:80]}")
def test_calculator(monkeypatch, case):
    stub(monkeypatch, FIXTURES["rows"])
    check(client.post(f"/burns/{case['name']}", json=case["body"]), case["expected"])


@pytest.mark.parametrize("case", FIXTURES["lookups"], ids=lambda c: str(c["section"]))
def test_reference(monkeypatch, case):
    stub(monkeypatch, FIXTURES["rows"])
    params = {} if case["section"] is None else {"section": case["section"]}
    check(client.get("/burns/reference", params=params), case["expected"])


def test_without_the_private_rows(monkeypatch):
    stub(monkeypatch, [])
    assert client.get("/burns/reference").status_code == 503
    assert client.post("/burns/pharmacology", json={}).status_code == 503
