import itertools
import json
from pathlib import Path

from fastapi.testclient import TestClient

from cnr_api.clinical.nfpe import index_rows
from cnr_api.fhir import nutrition_assessment, questionnaire
from cnr_api.fhir.growth import Refused, outcome
from cnr_api.main import app

DATA = Path(__file__).parent / "fixtures"
FIXTURE = json.loads((DATA / "fhir_nutrition_assessment.json").read_text())
NFPE = index_rows(FIXTURE["rows"])
BASE, NOW = "https://example.test", "2026-01-01T00:00:00.000Z"


def run(function, *args, **options):
    try:
        return 200, function(*args, **options)
    except Refused as error:
        return error.status, getattr(error, "outcome", None) or outcome(error.message, error.code)


def assess(body):
    count = itertools.count()
    return run(nutrition_assessment.assess, body, BASE, NOW, NFPE,
               new_uuid=lambda: f"u{next(count)}")


def test_assessment_matches_the_old_api():
    for case in FIXTURE["cases"]:
        assert assess(case["body"]) == (case["status"], case["out"]), json.dumps(case["body"])


def test_validate_matches_the_old_api():
    for case in FIXTURE["validations"]:
        got = run(nutrition_assessment.validate_response, case["body"], BASE, NOW)
        assert got == (case["status"], case["out"]), json.dumps(case["body"])


def test_forms_match_the_old_api():
    assert questionnaire.search_bundle(BASE) == FIXTURE["forms"]


def test_a_normal_site_does_not_hide_a_severe_one():
    def observation(code, value):
        return {"name": "observation", "part": [
            {"name": "code", "valueString": code}, {"name": "value", "valueString": value}]}

    body = {"resourceType": "Parameters", "parameter": [
        {"name": "subject", "valueString": "Patient/1"},
        {"name": "encounter", "valueString": "Encounter/1"},
        {"name": "interpretNfpe", "valueBoolean": True},
        {"name": "nfpeContext", "valueString": "chronic"},
        observation("temple-muscle", "normal"), observation("clavicle-muscle", "severe"),
    ]}
    alone = {**body, "parameter": [p for p in body["parameter"]
                                   if p.get("part", [{}])[0].get("valueString")
                                   != "temple-muscle"]}

    def status(request):
        entries = assess(request)[1]["entry"]
        found = next(e["resource"] for e in entries
                     if e["resource"].get("code", {}).get("text", "").startswith("NFPE"))
        return [c for c in found["component"] if "characteristics" in c["code"]["text"]]

    assert status(body) == status(alone)


def test_endpoints():
    client = TestClient(app)
    body = {"resourceType": "Parameters", "parameter": [
        {"name": "subject", "valueString": "Patient/1"},
        {"name": "encounter", "valueString": "Encounter/1"}]}
    assert client.post("/fhir/Bundle/$nutrition-assessment", json=body).status_code == 200
    assert client.post("/fhir/QuestionnaireResponse/$validate", json=body).status_code == 400
    assert client.get("/fhir/Questionnaire").json()["total"] == 3
    assert client.get("/fhir/Questionnaire/nfpe").json()["name"] == "Nfpe"
    assert client.get("/fhir/Questionnaire/none").status_code == 404
