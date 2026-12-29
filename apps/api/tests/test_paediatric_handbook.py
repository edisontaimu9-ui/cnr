"""Velocity and feeding routes, compared with the old code running on the same made-up tables."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.clinical import paediatric, routes
from cnr_api.main import app

DATA = json.loads((Path(__file__).parent / "fixtures/paediatric_handbook.json").read_text())
client = TestClient(app)


@pytest.fixture(autouse=True)
def made_up_tables(monkeypatch, no_handbook_tables):
    tables = paediatric.handbook_tables(DATA["rows"])
    monkeypatch.setattr(routes, "paediatric_tables", lambda: tables)


def check(name, case):
    result = case["result"]
    response = client.post(f"/paediatric/{name}", json=case["body"])
    assert response.status_code == (200 if result["ok"] else 400), response.text
    if result["ok"]:
        assert response.json()["data"] == result["data"]
    else:
        assert response.json()["message"] == result["error"]


@pytest.mark.parametrize("case", DATA["velocity"])
def test_growth_velocity(case):
    check("growth-velocity", case)


@pytest.mark.parametrize("case", DATA["enteral"])
def test_enteral_feeds(case):
    check("enteral-feeds", case)


@pytest.mark.parametrize("case", DATA["plan"])
def test_plan_with_feeds(case):
    check("plan", case)


@pytest.mark.parametrize("case", DATA["catch_up"])
def test_catch_up_with_velocity(case):
    check("catch-up", case)


@pytest.mark.parametrize("section", ["growth_velocity", "enteral_feeds"])
def test_reference_sections(section):
    data = client.get("/paediatric/reference", params={"section": section}).json()["data"]
    assert data[section] == DATA["reference"][section]


@pytest.mark.parametrize(("name", "body"), [
    ("growth-velocity", {"sex": "boy", "age_months": 8, "weight_gain_g_per_day": 9}),
    ("enteral-feeds", {"age_months": 8, "weight_kg": 8}),
])
def test_says_so_when_tables_are_not_loaded(name, body, monkeypatch):
    monkeypatch.setattr(routes, "paediatric_tables", dict)
    assert client.post(f"/paediatric/{name}", json=body).status_code == 503
