from conftest import REAL_CHECK
from fastapi.testclient import TestClient

from cnr_api.auth import gate
from cnr_api.main import app

client = TestClient(app)


def test_preflight_needs_no_key(monkeypatch):
    monkeypatch.setattr(gate, "check", REAL_CHECK)
    for path in ("/meal-plan/reference", "/fhir/Condition/$diagnose", "/admin/keys"):
        response = client.options(path, headers={"Origin": "https://example.test"})
        assert response.status_code == 204
        assert response.headers["Access-Control-Allow-Origin"] == "*"
        assert "Authorization" in response.headers["Access-Control-Allow-Headers"]


def test_refusals_can_be_read_by_a_browser(monkeypatch):
    monkeypatch.setattr(gate, "check", REAL_CHECK)
    monkeypatch.setattr(gate.limits, "retry_after", lambda bucket, limit: None)
    response = client.get("/meal-plan/reference")
    assert response.status_code == 401
    assert response.headers["Access-Control-Allow-Origin"] == "*"
    assert client.get("/health").headers["Access-Control-Allow-Origin"] == "*"
