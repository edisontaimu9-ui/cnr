import sys
from pathlib import Path

import pytest

from cnr_api.auth import gate
from cnr_api.clinical import routes
from cnr_api.core import health
from cnr_api.core.config import settings
from cnr_api.foods import external

# Where edition.py is, which reads the old API's answers as they are in the 2020 NCP edition
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tests" / "golden"))
REAL_CHECK = gate.check
REAL_HEALTH = health.current


@pytest.fixture(autouse=True)
def open_gate(monkeypatch):
    """Route tests are about the routes. test_auth.py puts the real check back."""
    monkeypatch.setattr(gate, "check", lambda request: None)
    monkeypatch.setattr(settings, "fhir_audit_store", False)
    monkeypatch.setattr(settings, "request_log_store", False)
    monkeypatch.setattr(external, "call", lambda *_, **__: None)  # see test_food_lookup.py
    monkeypatch.setattr(health, "current", lambda: {"status": "healthy"})  # see test_health.py


@pytest.fixture(autouse=True)
def no_handbook_tables(monkeypatch):
    """Tests run as if the private paediatric tables are not loaded, unless they load made-up ones."""
    monkeypatch.setattr(routes, "paediatric_tables", dict)
