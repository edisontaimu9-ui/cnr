import itertools
import json
from pathlib import Path

from fastapi.testclient import TestClient

from cnr_api.fhir import intervention
from cnr_api.fhir.growth import Refused, outcome
from cnr_api.main import app

CASES = json.loads((Path(__file__).parent / "fixtures" / "fhir_intervene.json").read_text())


def run(body):
    counter = itertools.count(1)
    try:
        result = intervention.intervene(body, "https://example.test", "2026-01-01T12:00:00.000Z",
                                        lambda: f"u{next(counter)}")
    except intervention.RefusedAll as error:
        return error.status, error.outcome
    except Refused as error:
        return error.status, outcome(error.message, error.code)
    return 200, result


def test_matches_the_old_api():
    for case in CASES:
        assert run(case["body"]) == (case["status"], case["out"]), json.dumps(case["body"])


def test_a_part_without_nested_parts_is_refused():
    body = {"resourceType": "Parameters", "parameter": [
        {"name": "subject", "valueString": "Patient/1"},
        {"name": "goal", "valueString": "eat more"},
    ]}
    assert run(body)[0] == 400


def test_endpoint():
    body = {"resourceType": "Parameters", "parameter": [
        {"name": "subject", "valueString": "Patient/1"},
        {"name": "education", "part": [{"name": "topic", "valueString": "Fortification"}]},
    ]}
    response = TestClient(app).post("/fhir/CarePlan/$intervene", json=body)
    assert response.status_code == 200
    assert response.json()["entry"][0]["resource"]["resourceType"] == "CarePlan"
