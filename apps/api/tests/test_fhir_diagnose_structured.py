import itertools
import json
from pathlib import Path

from edition import in_2020
from fastapi.testclient import TestClient

from cnr_api.fhir.diagnosis_structured import diagnose_structured
from cnr_api.fhir.growth import Refused, outcome
from cnr_api.main import app

FIXTURE = in_2020(json.loads(
    (Path(__file__).parent / "fixtures" / "fhir_diagnose_structured.json").read_text()))


def run(body):
    count = itertools.count()
    try:
        result = diagnose_structured(body, "https://example.test", "2026-01-01T00:00:00.000Z",
                                     FIXTURE["terms"], new_uuid=lambda: f"u{next(count)}")
    except Refused as error:
        return error.status, getattr(error, "outcome", None) or outcome(error.message, error.code)
    return 200, result


def test_matches_the_old_api():
    for case in FIXTURE["cases"]:
        assert run(case["body"]) == (case["status"], case["out"]), json.dumps(case["body"])


def test_endpoint_reports_every_problem():
    body = {"resourceType": "Parameters", "parameter": [
        {"name": "subject", "valueString": "Patient/1"},
        {"name": "encounter", "valueString": "nope"},
        {"name": "source", "valueString": "notes"},
        {"name": "diagnosis", "part": []},
    ]}
    response = TestClient(app).post("/fhir/Condition/$diagnose", json=body)
    assert response.status_code == 400
    assert len(response.json()["issue"]) == 2
