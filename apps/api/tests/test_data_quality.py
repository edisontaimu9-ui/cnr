"""The old API's own answers for made-up records and made-up reference rows."""

import datetime
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.main import app
from cnr_api.research import quality

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "data_quality.json").read_text())
TODAY = datetime.date(2027, 1, 1)
client = TestClient(app)


def fetch_many(table, sex, column, values, measured):
    wanted = {float(x) for x in values}
    return [r for r in FIXTURE["rows"].get(table, [])
            if r["sex"] == sex and float(r[column]) in wanted
            and (not measured or r["measured"] == measured)]


@pytest.mark.parametrize("case", FIXTURE["audits"])
def test_audit_matches_the_old_api(case):
    out = case["out"]
    if not out["ok"]:
        with pytest.raises(quality.Refused) as refused:
            quality.audit(case["sent"], fetch_many, TODAY)
        assert str(refused.value) == out["error"]
        return
    assert quality.audit(case["sent"], fetch_many, TODAY) == out["data"]


def test_reference_matches_the_old_api():
    for case in FIXTURE["reference"]:
        params = {"section": case["section"]} if case["section"] else {}
        response = client.get("/data-quality/reference", params=params)
        if case["out"]["ok"]:
            assert response.json()["data"] == case["out"]["data"]
        else:
            assert response.json()["message"] == case["out"]["error"]


def test_a_failed_lookup_is_reported_not_fatal():
    def broken(*args):
        raise RuntimeError("down")

    data = quality.audit(
        {"records": [{"sex": "f", "age_months": 12, "weight": 9}]}, broken, TODAY)
    assert "lookup(s) failed" in data["warnings"][-1]


def test_a_bad_request_is_refused_before_the_database():
    response = client.post("/data-quality/audit", json={"records": []})
    assert response.status_code == 400
