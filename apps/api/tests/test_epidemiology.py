"""The old API's own answers for made-up participants and tables."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.main import app
from cnr_api.research import epidemiology, two_by_two

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "epidemiology.json").read_text())
client = TestClient(app)


def check(work, case):
    out = case["out"]
    if out["ok"]:
        assert work(case["sent"]) == out["data"]
        return
    with pytest.raises(epidemiology.Refused) as refused:
        work(case["sent"])
    assert str(refused.value) == out["error"]


@pytest.mark.parametrize("case", FIXTURE["analyses"])
def test_analyse_matches_the_old_api(case):
    check(epidemiology.analyse, case)


@pytest.mark.parametrize("case", FIXTURE["counts"])
def test_counts_match_the_old_api(case):
    check(epidemiology.counts, case)


def test_reference_matches_the_old_api():
    for case in FIXTURE["reference"]:
        params = {"section": case["section"]} if case["section"] else {}
        response = client.get("/epidemiology/reference", params=params)
        if case["out"]["ok"]:
            assert response.json()["data"] == case["out"]["data"]
        else:
            assert response.json()["message"] == case["out"]["error"]


def test_a_huge_table_skips_the_exact_test():
    assert two_by_two.fisher_exact(10**8, 10**8, 10**8, 10**8) is None
