"""The old API's own answers for made-up participants and made-up reference rows."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.main import app
from cnr_api.research import longitudinal

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "longitudinal.json").read_text())
client = TestClient(app)


def fetch_many(table, sex, column, values, measured):
    wanted = {float(x) for x in values}
    return [r for r in FIXTURE["rows"].get(table, [])
            if r["sex"] == sex and float(r[column]) in wanted
            and (not measured or r["measured"] == measured)]


def down(*_):
    raise RuntimeError("down")


@pytest.mark.parametrize("case", FIXTURE["analyses"])
def test_matches_the_old_api(case):
    work = {"analyse": longitudinal.analyse, "cohort": longitudinal.cohort}[case["path"]]
    fetch = fetch_many if case["fetch"] == "rows" else down
    out = case["out"]
    if not out["ok"]:
        with pytest.raises(longitudinal.Refused) as refused:
            work(case["sent"], fetch)
        assert str(refused.value) == out["error"]
        return
    assert work(case["sent"], fetch) == out["data"]


def test_reference_matches_the_old_api():
    for case in FIXTURE["reference"]:
        params = {"section": case["section"]} if case["section"] else {}
        response = client.get("/longitudinal/reference", params=params)
        if case["out"]["ok"]:
            assert response.json()["data"] == case["out"]["data"]
        else:
            assert response.json()["message"] == case["out"]["error"]


def test_a_bad_request_is_refused_before_the_database():
    response = client.post("/longitudinal/cohort", json={"participants": []})
    assert response.status_code == 400


def test_a_huge_number_is_refused_not_a_server_error():
    body = {"visits": [{"date": "2025-01-01", "measures": {"a": 1e308}}]}
    with pytest.raises(longitudinal.Refused):
        longitudinal.analyse(body, down)
