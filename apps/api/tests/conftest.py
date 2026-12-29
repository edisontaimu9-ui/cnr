import pytest

from cnr_api.auth import gate

REAL_CHECK = gate.check


@pytest.fixture(autouse=True)
def open_gate(monkeypatch):
    """Route tests are about the routes. test_auth.py puts the real check back."""
    monkeypatch.setattr(gate, "check", lambda request: None)
