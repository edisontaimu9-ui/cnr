"""DRI routes against chakudya-api's own answers, with made-up intakes."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.main import app

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "dri.json").read_text())
client = TestClient(app)


def check(response, expected):
    assert response.status_code == expected["status"], response.json()
    if expected["status"] == 200:
        assert response.json()["data"] == expected["data"]
    else:
        assert response.json()["message"] == expected["message"]


def test_life_stages():
    check(client.get("/dri/life-stages"), {"status": 200, "data": FIXTURES["life_stages"]})


@pytest.mark.parametrize("case", FIXTURES["lookups"], ids=lambda c: json.dumps(c["query"]))
def test_lookup(case):
    check(client.get("/dri", params=case["query"]), case["expected"])


@pytest.mark.parametrize("case", FIXTURES["compares"],
                         ids=lambda c: json.dumps(c["body"])[:90])
def test_compare(case):
    check(client.post("/dri/compare", content=json.dumps(case["body"])), case["expected"])


@pytest.mark.parametrize("blank", [None, "", "  ", True])
def test_compare_leaves_out_a_value_that_is_not_there(blank):
    body = {"age": 30, "sex": "male", "intake": {"iron_mg": blank, "calcium_mg": 500}}
    data = client.post("/dri/compare", json=body).json()["data"]
    assert [r["nutrient"] for r in data["results"]] == ["calcium_mg"]


def test_compare_blank_age_is_missing():
    response = client.post("/dri/compare", json={"age": "", "intake": {"iron_mg": 1}})
    assert response.status_code == 400
