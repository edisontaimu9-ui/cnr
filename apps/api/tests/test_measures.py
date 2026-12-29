import json
from pathlib import Path

from conftest import REAL_CHECK
from fastapi.testclient import TestClient

from cnr_api.auth import gate
from cnr_api.clinical import measure_catalog
from cnr_api.main import app

# The old API's own answers. Its printed tables and printed text are left out on purpose.
DATA = json.loads((Path(__file__).parent / "fixtures" / "measures.json").read_text())


def test_conversion_matches_the_old_api():
    for case in DATA["cases"]:
        status, body = measure_catalog.convert_units(case["params"])
        assert (status, body) == (case["status"], case["out"]), case["params"]


def test_catalog_matches_the_old_api():
    data = measure_catalog.catalog(None)[1]["data"]
    units = [{k: v for k, v in u.items() if k != "note"} for u in data["units"]]
    assert units == DATA["catalog"]["units"]
    assert data["scoop_sizes"] == DATA["catalog"]["scoop_sizes"]
    assert data["sources"] == DATA["catalog"]["sources"]
    assert "reference_tables" not in data


def test_sections():
    assert measure_catalog.catalog("units")[0] == 200
    for section in ("note", "reference_tables", "nonsense"):
        assert measure_catalog.catalog(section)[0] == 400


def test_routes():
    client = TestClient(app)
    assert client.get("/measures?section=units").json()["data"][0]["id"] == "g"
    body = client.get("/measures/convert?from=cup&to=ml&amount=2").json()
    assert body["data"]["results"][0]["quantity"] == 500


def test_routes_need_a_key(monkeypatch):
    monkeypatch.setattr(gate, "check", REAL_CHECK)
    client = TestClient(app)
    for path in ("/measures", "/measures/convert?from=cup"):
        assert client.get(path).status_code in (401, 403)
