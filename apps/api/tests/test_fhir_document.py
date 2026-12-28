import itertools
import json
from pathlib import Path

from fastapi.testclient import TestClient

from cnr_api.fhir import document, r4
from cnr_api.fhir.growth import Refused, outcome
from cnr_api.main import app

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "fhir_document.json").read_text())
BASE, NOW = "https://example.test", "2026-01-01T00:00:00.000Z"


def run(function, *args, **options):
    try:
        return 200, function(*args, **options)
    except Refused as error:
        return error.status, getattr(error, "outcome", None) or outcome(error.message, error.code)


def build(body):
    count = itertools.count()
    return run(document.document, body, BASE, NOW,
               new_uuid=lambda: f"00000000-0000-4000-8000-{next(count):012d}")


def matches(function, cases):
    for case in cases:
        assert function(case["body"]) == (case["status"], case["out"]), json.dumps(case["body"])


def test_documents_match_the_old_api():
    matches(build, FIXTURE["documents"])


def test_document_checks_match_the_old_api():
    matches(lambda body: run(document.validate_document, body, BASE), FIXTURE["checks"])


def test_validation_matches_the_old_api():
    matches(lambda body: run(r4.validate, body, BASE), FIXTURE["validations"])


def test_endpoints():
    client = TestClient(app)
    body = {"resourceType": "Parameters", "parameter": [
        {"name": "subject", "valueString": "Patient/1"},
        {"name": "author", "valueString": "Practitioner/1"},
        {"name": "resource", "resource": {
            "resourceType": "Observation", "status": "final", "code": {"text": "x"}}}]}
    made = client.post("/fhir/Bundle/$ncp-document", json=body)
    assert made.status_code == 200
    check = {"resourceType": "Parameters",
             "parameter": [{"name": "resource", "resource": made.json()}]}
    for path in ("/fhir/Bundle/$validate-document", "/fhir/$validate"):
        assert client.post(path, json=check).json()["resourceType"] == "OperationOutcome"
