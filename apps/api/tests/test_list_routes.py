"""The NFPE and biochemistry lists against chakudya-api's own answers for made-up rows."""

import json
from contextlib import nullcontext
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from urea import as_one

from cnr_api.clinical import reference
from cnr_api.clinical import routes as clinical_routes
from cnr_api.main import app

FIXTURES = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIXTURES / f"{name}.json").read_text())


LISTS = load("list_routes")
ROWS = {"nfpe": load("nfpe")["rows"] + LISTS["nfpe_extra_rows"],
        "biochemistry": load("biochemistry")["rows"]}
client = TestClient(app)


def stub_rows(monkeypatch, rows):
    monkeypatch.setattr(clinical_routes, "database", lambda: nullcontext())
    monkeypatch.setattr(reference, "nfpe_rows", lambda conn: rows["nfpe"])
    monkeypatch.setattr(reference, "biochemistry_rows", lambda conn: rows["biochemistry"])


@pytest.mark.parametrize("case", LISTS["cases"],
                         ids=lambda c: f"{c['group']}-{c['name']}-{c['query']}")
def test_matches_the_old_api(monkeypatch, case):
    stub_rows(monkeypatch, ROWS)
    response = client.get(f"/{case['group']}/{case['name']}", params=case["query"])
    expected = case["expected"]
    if expected["ok"]:
        assert response.status_code == 200
        assert as_one(response.json()["data"]) == expected["data"]
    else:
        assert response.status_code == expected["status"]
        assert response.json()["message"] == expected["error"]


@pytest.mark.parametrize("path", ["/nfpe/sites", "/biochemistry/analytes"])
def test_no_rows_is_unavailable(monkeypatch, path):
    stub_rows(monkeypatch, {"nfpe": [], "biochemistry": []})
    assert client.get(path).status_code == 503


@pytest.mark.parametrize("path", ["/nfpe/nope", "/biochemistry/nope"])
def test_unknown_list(path):
    assert client.get(path).status_code == 404
