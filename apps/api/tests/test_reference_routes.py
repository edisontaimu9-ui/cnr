"""The /reference routes, compared with the old code on made-up rows."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.clinical import biochemistry, nfpe, refeeding, routes
from cnr_api.main import app

DATA = json.loads((Path(__file__).parent / "fixtures/reference_routes.json").read_text())
LOADERS = {
    "nfpe": lambda: nfpe.index_rows(DATA["rows"]["nfpe"]),
    "biochemistry": lambda: biochemistry.index_rows(DATA["rows"]["biochemistry"]),
    "refeeding": lambda: refeeding.Reference(DATA["rows"]["refeeding"]),
}
client = TestClient(app)


@pytest.mark.parametrize(("name", "case"),
                         [(name, case) for name in LOADERS for case in DATA[name]])
def test_matches_the_old_route(name, case, monkeypatch):
    monkeypatch.setattr(routes, f"load_{name}", LOADERS[name])
    response = client.get(f"/{name}/reference", params=case["query"])
    result = case["result"]
    assert response.status_code == (200 if result["ok"] else 400), response.text
    if result["ok"]:
        assert response.json()["data"] == result["data"]
    else:
        assert response.json()["message"] == result["error"]


@pytest.mark.parametrize("name", ["care-plan", "dietary-assessment"])
def test_text_references(name):
    response = client.get(f"/{name}/reference")
    assert response.status_code == 200
    assert response.json()["data"] == routes.REFERENCE_TEXT[name]


@pytest.mark.parametrize("name", list(LOADERS))
def test_says_so_when_rows_cannot_be_loaded(name, monkeypatch):
    def fail():
        raise refeeding.ReferenceError_("not loaded")
    monkeypatch.setattr(routes, f"load_{name}", fail)
    assert client.get(f"/{name}/reference").status_code == 503
