"""Pregnancy calculators against chakudya-api's own answers, with made-up tables."""

import json
from contextlib import nullcontext
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.clinical import reference
from cnr_api.clinical import routes as clinical_routes
from cnr_api.main import app

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "pregnancy.json").read_text("utf-8"))
client = TestClient(app)


def stub(monkeypatch, rows):
    monkeypatch.setattr(clinical_routes, "database", lambda: nullcontext())
    monkeypatch.setattr(reference, "pregnancy_rows", lambda conn: rows)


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
    body = case["body"]
    # The JavaScript was run with this date as today.
    if isinstance(body, dict) and "reference_date" not in body:
        body = {**body, "reference_date": FIXTURES["today"]}
    check(client.post(f"/pregnancy/{case['name']}", json=body), case)


@pytest.mark.parametrize("case", FIXTURES["reference"], ids=lambda c: str(c["section"]))
def test_reference(monkeypatch, case):
    stub(monkeypatch, FIXTURES["rows"])
    params = {} if case["section"] is None else {"section": case["section"]}
    check(client.get("/pregnancy/reference", params=params), case)


def test_without_the_private_rows(monkeypatch):
    stub(monkeypatch, [])
    assert client.get("/pregnancy/reference").status_code == 503
    body = {"pre_pregnancy_weight_kg": 60, "height_cm": 165}
    assert client.post("/pregnancy/weight-gain", json=body).status_code == 503
    assert client.post("/pregnancy/gestational-age", json={"ga_weeks": 20}).status_code == 200


def test_altitude_between_two_bands(monkeypatch):
    """1219 m is 3999.3 ft: it belongs to the 3000 ft band, not to sea level."""
    stub(monkeypatch, FIXTURES["rows"])
    bands = [r["value"] for r in FIXTURES["rows"] if r["topic"] == "altitude"]
    body = {"trimester": 2, "hemoglobin_g_dl": 12, "altitude_m": 1219}
    data = client.post("/pregnancy/assess", json=body).json()["data"]
    assert data["sections"]["anemia"]["altitude"]["band"] == bands[1]["label"]
