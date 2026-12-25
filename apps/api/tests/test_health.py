from fastapi.testclient import TestClient

from cnr_api.core import checks
from cnr_api.main import app

client = TestClient(app)


def test_health():
    assert client.get("/health").json() == {"status": "ok"}


def test_ready(monkeypatch):
    monkeypatch.setattr(checks, "database_ok", lambda: True)
    monkeypatch.setattr(checks, "cache_ok", lambda: True)
    assert client.get("/ready").status_code == 200


def test_not_ready_when_database_is_down(monkeypatch):
    monkeypatch.setattr(checks, "database_ok", lambda: False)
    monkeypatch.setattr(checks, "cache_ok", lambda: True)
    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json() == {"database": False, "cache": True}
