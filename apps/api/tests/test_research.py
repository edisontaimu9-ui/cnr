"""The old API's own answers for made-up values."""

import json
from pathlib import Path

from edition import in_2020
from fastapi.testclient import TestClient

from cnr_api.main import app

FIXTURE = in_2020(json.loads((Path(__file__).parent / "fixtures" / "research.json").read_text()))
client = TestClient(app)


def check(response, out, what):
    body = response.json()
    if out["ok"]:
        assert response.status_code == 200, (what, body)
        assert body["data"] == out["data"], what
    else:
        assert (response.status_code, body["message"]) == (400, out["error"]), what


def test_convert_matches_the_old_api():
    for case in FIXTURE["convert"]:
        check(client.post("/research/convert", json=case["sent"]), case["out"], case["sent"])


def test_variables_match_the_old_api():
    for case in FIXTURE["variables"]:
        check(client.get("/research/variables", params=case["q"]), case["out"], case["q"])
