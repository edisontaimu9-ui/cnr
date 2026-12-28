"""The old API's answers for /fhir/Observation/$evaluate-growth, with made-up reference rows."""

import datetime
import json
from contextlib import nullcontext
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.clinical import reference
from cnr_api.fhir import growth, routes
from cnr_api.main import app

CASES = json.loads((Path(__file__).parent / "fixtures" / "fhir_growth.json").read_text())
BASE = "https://api.chakudya.xyz"
NOW = datetime.datetime(2026, 12, 28, tzinfo=datetime.UTC)
PATH = "/fhir/Observation/$evaluate-growth"
client = TestClient(app)


def fetch(table, filters, limit):
    age = filters.get("age_months", filters.get("length_height_cm", 1))
    m = 10 + float(age) / 10
    row = {"sd_neg3": m * 0.7, "sd_neg2": m * 0.8, "sd_neg1": m * 0.9, "median": m,
           "sd_pos1": m * 1.1, "sd_pos2": m * 1.2, "sd_pos3": m * 1.3,
           "lms_l": 1, "lms_m": m, "lms_s": 0.1}
    measured = [filters["measured"]] if "measured" in filters else ["lying", "standing"]
    return [row | {"measured": value} for value in measured]


def fenton_row(year, sex, metric, days):
    if days < 3:
        return None
    return {"l": 0.5, "m": 400 + days * 20 if metric == "weight" else 25 + days / 10, "s": 0.11}


def run(body):
    try:
        return 200, growth.evaluate(body, BASE, fetch, fenton_row, NOW)
    except growth.Refused as error:
        return error.status, growth.outcome(error.message, error.code)


@pytest.mark.parametrize("case", CASES)
def test_same_answer_as_the_old_api(case):
    status, answer = run(case["body"])
    assert (status, json.loads(json.dumps(answer))) == (case["status"], case["answer"])


def preterm(value):
    return {"resourceType": "Parameters", "parameter": [
        {"name": "sex", "valueCode": "female"},
        {"name": "gestationalAgeWeeks", "valueInteger": 30},
        {"name": "measurement", "part": [
            {"name": "type", "valueCode": "weight"},
            {"name": "value", "valueQuantity": {"value": value, "unit": "g"}},
        ]},
    ]}


@pytest.mark.parametrize("value", [0, -500])
def test_a_weight_that_is_not_positive_is_refused(value):
    status, answer = run(preterm(value))
    assert status == 400
    assert "greater than zero" in answer["issue"][0]["diagnostics"]


def test_route_answers_in_fhir_json(monkeypatch):
    monkeypatch.setattr(routes, "database", lambda: nullcontext())
    monkeypatch.setattr(reference, "fetcher", lambda conn: fetch)
    monkeypatch.setattr(reference, "fenton_row", lambda conn: fenton_row)
    response = client.post(PATH, json=preterm(1500))
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/fhir+json")
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["resourceType"] == "Observation"


@pytest.mark.parametrize("content", [b"{", b'{"a": NaN}'])
def test_invalid_json(content):
    response = client.post(PATH, content=content)
    assert response.status_code == 400
    assert response.json()["resourceType"] == "OperationOutcome"
