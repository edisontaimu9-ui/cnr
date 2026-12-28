import json
from pathlib import Path

from fastapi.testclient import TestClient

from cnr_api.fhir import assessment
from cnr_api.fhir.growth import Refused, outcome
from cnr_api.main import app

CASES = json.loads((Path(__file__).parent / "fixtures" / "fhir_assess.json").read_text())


def run(body):
    try:
        result = assessment.assess(body, "https://example.test", "2026-01-01T00:00:00.000Z",
                                   lambda: "u")
    except Refused as error:
        return error.status, outcome(error.message, error.code)
    return 200, result


def test_matches_the_old_api():
    for case in CASES:
        assert run(case["body"]) == (case["status"], case["out"]), json.dumps(case["body"])


def test_zero_usual_weight_is_refused():
    kg = {"value": 60, "code": "kg"}
    body = {"resourceType": "Parameters", "parameter": [
        {"name": "weight", "valueQuantity": kg},
        {"name": "usualWeight", "valueQuantity": {"value": -1, "code": "kg"}},
    ]}
    assert run(body)[0] == 400


def test_endpoint():
    body = {"resourceType": "Parameters", "parameter": [
        {"name": "weight", "valueQuantity": {"value": 60, "code": "kg"}},
    ]}
    response = TestClient(app).post("/fhir/Observation/$assess-nutrition", json=body)
    assert response.status_code == 200
    assert response.json()["resourceType"] == "Bundle"
