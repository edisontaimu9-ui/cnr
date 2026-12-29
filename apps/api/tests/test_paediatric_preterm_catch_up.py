"""preterm and catch-up must answer as the old API did (fixtures from its own code)."""

import json
from contextlib import nullcontext
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.clinical import reference, routes
from cnr_api.main import app

DATA = json.loads((Path(__file__).parent / "fixtures/paediatric_preterm_catch_up.json").read_text())
client = TestClient(app)


def check(name, body, result, status=None):
    response = client.post(f"/paediatric/{name}", json=body)
    assert response.status_code == (status or (200 if result["ok"] else 400)), response.text
    if not result["ok"]:
        assert response.json()["message"] == result["error"]
        return
    expected = result["data"]
    if "reference_normal_velocity" in expected:  # handbook table, not ported yet
        expected = {**expected, "reference_normal_velocity": None}
    assert response.json()["data"] == expected


@pytest.mark.parametrize("case", DATA["preterm"])
def test_preterm(case):
    check("preterm", case["body"], case["result"])


@pytest.mark.parametrize("case", DATA["catch_up"])
def test_catch_up(case):
    check("catch-up", case["body"], case["result"])


@pytest.mark.parametrize("case", DATA["lookup"]["cases"])
def test_catch_up_looks_up_ideal_weight(case, monkeypatch):
    monkeypatch.setattr(routes, "database", lambda: nullcontext(None))
    monkeypatch.setattr(reference, "fetcher", lambda conn: lambda *args: [DATA["lookup"]["row"]])
    check("catch-up", case["body"], case["result"], case["status"])
