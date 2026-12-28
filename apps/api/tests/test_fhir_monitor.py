import itertools
import json
from pathlib import Path

from fastapi.testclient import TestClient

from cnr_api.fhir import monitoring
from cnr_api.fhir.growth import Refused, outcome
from cnr_api.main import app

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "fhir_monitor.json").read_text())
BASE, NOW = "https://example.test", "2026-01-01T00:00:00.000Z"


def run(function, body):
    count = itertools.count()
    try:
        return 200, function(body, BASE, NOW, new_uuid=lambda: f"u{next(count)}")
    except Refused as error:
        return error.status, getattr(error, "outcome", None) or outcome(error.message, error.code)


def matches(function, cases):
    for case in cases:
        assert run(function, case["body"]) == (case["status"], case["out"]), json.dumps(
            case["body"])


def test_goal_evaluation_matches_the_old_api():
    matches(monitoring.evaluate_goals, FIXTURE["goals"])


def test_monitoring_matches_the_old_api():
    matches(monitoring.monitor, FIXTURE["visits"])


def test_endpoints():
    client = TestClient(app)
    goal = {"name": "goal", "part": [
        {"name": "description", "valueString": "Aim"},
        {"name": "direction", "valueString": "increase"},
        {"name": "current", "valueQuantity": {"value": 1}},
        {"name": "target", "valueQuantity": {"value": 2}}]}
    body = {"resourceType": "Parameters", "parameter": [
        {"name": "subject", "valueString": "Patient/1"},
        {"name": "encounter", "valueString": "Encounter/1"}, goal]}
    assert client.post("/fhir/Goal/$evaluate", json=body).status_code == 200
    assert client.post("/fhir/CarePlan/$monitor", json=body).status_code == 200
    refused = client.post("/fhir/CarePlan/$monitor",
                          json={"resourceType": "Parameters", "parameter": []})
    assert refused.status_code == 400
    assert len(refused.json()["issue"]) > 1
