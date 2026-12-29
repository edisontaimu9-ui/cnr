import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.datastructures import QueryParams

from cnr_api.auth import gate, keys
from cnr_api.core.config import settings
from cnr_api.fhir import audit
from cnr_api.main import app

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "fhir_audit.json").read_text())
client = TestClient(app)


@pytest.fixture
def events(monkeypatch):
    kept = []
    monkeypatch.setattr(audit, "record", lambda event, duration: kept.append(event))
    return kept


def test_events_match_the_old_api():
    for case in FIXTURE["events"]:
        assert audit.build(**case["input"]) == case["out"], case["input"]
    for ip, short in FIXTURE["ips"]:
        assert audit.truncate_ip(ip) == short, ip


def test_clinical_requests_are_audited_without_their_contents(events):
    response = client.post("/fhir/$validate?secret=1", json={"note": "private words"})
    assert [e["id"] for e in events] == [response.headers["X-Request-Id"]]
    assert events[0]["outcome"] == "4"
    assert "private" not in json.dumps(events) and "secret" not in json.dumps(events)
    assert len(events[0]["entity"]) == 1


def test_public_reads_and_other_routes_are_not_audited(events):
    client.get("/fhir/ConceptMap/growth-metric-to-loinc")
    client.get("/fhir/Questionnaire")
    client.get("/health")
    client.get("/meal-plan/reference")
    assert not events
    client.get("/fhir/ConceptMap/none")  # a failure is audited, public or not
    assert [e["outcome"] for e in events] == ["4"]


def test_a_refusal_names_the_caller_and_reason(events, monkeypatch):
    real = __import__("conftest").REAL_CHECK
    monkeypatch.setattr(gate, "check", real)
    monkeypatch.setattr(gate, "resolve",
                        lambda token: keys.Caller("Ward app", "reviewer", 1) if token else None)
    client.post("/fhir/Condition/$diagnose", headers={"Authorization": "Bearer k"}, json={})
    assert events[0]["agent"][0]["name"] == "Ward app"
    assert events[0]["outcomeDesc"].startswith("HTTP 403: The credential lacks")


def test_the_patient_is_kept_only_if_asked_for(events, monkeypatch):
    body = {"resourceType": "Parameters",
            "parameter": [{"name": "subject", "valueString": "Patient/9"}]}
    client.post("/fhir/ConceptMap/$translate", json=body)
    monkeypatch.setattr(settings, "fhir_audit_include_patient", True)
    response = client.post("/fhir/ConceptMap/$translate", json=body)
    assert response.status_code == 400  # the route still read the body
    assert "Patient/9" not in json.dumps(events[0])
    assert events[1]["entity"][1]["what"] == {"reference": "Patient/9"}


def test_search_parameters():
    where, values, limit, offset = audit.search_query(QueryParams(
        "date=ge2026-10-01&date=lt2026-11-01T00:00:00Z&outcome=4&agent-name=a&operation=x'%25"
        "&_count=999&_offset=-4"))
    assert where.count(" and ") == 4
    assert values == ["2026-10-01T00:00:00Z", "2026-11-01T00:00:00Z", "4", "a", "x"]
    assert (limit, offset) == (200, 0)
    for bad in ("date=soon", "date=2026-13-01", "outcome=1"):
        with pytest.raises(audit.BadSearch):
            audit.search_query(QueryParams(bad))


def test_reading_is_off_without_storage():
    assert client.get("/fhir/AuditEvent").status_code == 501
