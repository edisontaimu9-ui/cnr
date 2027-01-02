import json
from pathlib import Path

from edition import in_2020
from fastapi.testclient import TestClient

from cnr_api.fhir import diagnosis
from cnr_api.fhir.growth import Refused, outcome
from cnr_api.main import app

FIXTURE = in_2020(json.loads((Path(__file__).parent / "fixtures" / "fhir_diagnose.json").read_text()))


def run(body, **options):
    try:
        result = diagnosis.diagnose(body, "https://example.test", "2026-01-01T00:00:00.000Z",
                                    new_uuid=lambda: "u", **options)
    except Refused as error:
        return error.status, outcome(error.message, error.code)
    return 200, result


def request(*parts):
    return {"resourceType": "Parameters", "parameter": [
        {"name": "subject", "valueString": "Patient/1"},
        {"name": "diagnosis", "part": [
            *({"name": name, "valueString": value} for name, value in parts),
            {"name": "etiology", "valueString": "poor appetite"},
            {"name": "signsSymptoms", "valueString": "intake 50%"},
        ]},
    ]}


def test_matches_the_old_api():
    for case in FIXTURE["cases"]:
        body = case["body"]
        assert diagnosis.codes_requested(body) == case["codes"], json.dumps(body)
        assert run(body, terms=FIXTURE["terms"]) == (case["status"], case["out"]), json.dumps(body)


def test_malnutrition_shortcut_is_not_a_diabetes_code():
    body = request(("domain", "clinical"), ("problem", "Malnutrition"),
                   ("problemCode", "malnutrition"))
    coding = run(body)[1]["entry"][0]["resource"]["code"]["coding"]
    assert [c["code"] for c in coding] == ["E46"]


def test_failed_lookup_is_reported():
    assert run(request(("problemCode", "NI-1.1")), terms_error="query failed")[0] == 503


def test_endpoint():
    body = request(("domain", "intake"), ("problem", "Inadequate oral intake"))
    response = TestClient(app).post("/fhir/Condition/$diagnose", json=body)
    assert response.status_code == 200
    assert response.json()["entry"][0]["resource"]["resourceType"] == "Condition"
