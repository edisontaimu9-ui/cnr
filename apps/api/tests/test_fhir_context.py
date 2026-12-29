import itertools
import json
from pathlib import Path

from fastapi.testclient import TestClient

from cnr_api.fhir import context, terminology
from cnr_api.fhir.growth import Refused, outcome
from cnr_api.main import app

DATA = Path(__file__).parent / "fixtures"
CONTEXTS = json.loads((DATA / "fhir_context.json").read_text())
TERMS = json.loads((DATA / "fhir_translate.json").read_text())
BASE, NOW = "https://example.test", "2026-01-01T00:00:00.000Z"


def run(function, *args, **options):
    try:
        return 200, function(*args, **options)
    except Refused as error:
        return error.status, getattr(error, "outcome", None) or outcome(error.message, error.code)


def test_care_context_matches_the_old_api():
    for case in CONTEXTS:
        count = itertools.count()
        got = run(context.care_context, case["body"], BASE, NOW,
                  new_uuid=lambda count=count: f"00000000-0000-4000-8000-{next(count):012d}")
        assert got == (case["status"], case["out"]), json.dumps(case["body"])


def test_translation_matches_the_old_api():
    for case in TERMS["translations"]:
        got = run(terminology.translate, case["body"], BASE)
        assert got == (case["status"], case["out"]), json.dumps(case["body"])
    assert [terminology.concept_map(BASE, n) for n in terminology.MAPS] == TERMS["maps"]


def test_endpoints():
    client = TestClient(app)
    body = {"resourceType": "Parameters", "parameter": [
        {"name": "organization", "part": [{"name": "name", "valueString": "Clinic"}]}]}
    assert client.post("/fhir/Bundle/$care-context", json=body).status_code == 200
    flat = {"resourceType": "Parameters",
            "parameter": [{"name": "organization", "valueString": "x"}]}
    assert client.post("/fhir/Bundle/$care-context", json=flat).status_code == 400
    assert client.post("/fhir/ConceptMap/$translate", json=body).status_code == 400
    assert client.get("/fhir/ConceptMap/growth-metric-to-loinc").status_code == 200
    assert client.get("/fhir/ConceptMap/none").status_code == 404
