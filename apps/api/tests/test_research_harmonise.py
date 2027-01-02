"""The old API's own answers for made-up records and made-up NCP terms."""

import json
from pathlib import Path

from edition import in_2020
from fastapi.testclient import TestClient

from cnr_api.main import app
from cnr_api.research import harmonise as h
from cnr_api.research import routes

FIXTURE = in_2020(json.loads(
    (Path(__file__).parent / "fixtures" / "research_harmonise.json").read_text()))
client = TestClient(app)


def check(response, out, what):
    body = response.json()
    if out["ok"]:
        assert response.status_code == 200, (what, body)
        assert body["data"] == out["data"], what
    else:
        assert (response.status_code, body["message"]) == (400, out["error"]), what


def test_harmonise_matches_the_old_api(monkeypatch):
    monkeypatch.setattr(routes, "read_terms", lambda: (FIXTURE["terms"], None))
    for case in FIXTURE["harmonise"]:
        assert h.needs_terms(case["sent"]) == case["needs"], case["sent"]
        check(client.post("/research/harmonise", json=case["sent"]), case["out"], case["sent"])


def test_unreadable_terms_are_reported(monkeypatch):
    monkeypatch.setattr(routes, "read_terms", lambda: (None, "query failed"))
    body = client.post("/research/harmonise", json={"records": [{"dx": "NI-5.2"}]}).json()
    assert "could not be read" in body["data"]["warnings"][-1]
    assert body["data"]["records"][0]["diagnoses"][0]["ncp"]["term"] is None


def test_reference_matches_the_old_api():
    for case in FIXTURE["reference"]:
        params = {"section": case["section"]} if case["section"] else {}
        check(client.get("/research/reference", params=params), case["out"], case["section"])


def test_a_halfway_conversion_rounds_as_the_old_api_did():
    sent = {"variable": "weight-change-interval", "value": 3, "from": "mo"}
    body = client.post("/research/convert", json=sent).json()
    assert body["data"]["results"][0]["output"]["value"] == 91.313


def test_impossible_numbers_do_not_break_the_request():
    sent = {"records": [{"weight": 60, "height": 0, "waist": 80},
                        {"weight": 1e300, "height": 1e300}]}
    response = client.post("/research/harmonise", json=sent)
    assert response.status_code == 200
    first, second = response.json()["data"]["records"]
    assert first["derived"] == {}
    assert [f["code"] for f in second["flags"]] == ["not_numeric", "not_numeric"]
