"""Micronutrient assessment against chakudya-api's own answers, with made-up intakes."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.main import app

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "micronutrients.json").read_text())
client = TestClient(app)


def check(response, expected):
    assert response.status_code == expected["status"], response.json()
    if expected["status"] == 200:
        assert response.json()["data"] == expected["data"]
    else:
        assert response.json()["message"] == expected["message"]


@pytest.mark.parametrize("case", FIXTURES["assess"],
                         ids=lambda c: json.dumps(c["body"])[:90])
def test_assess(case):
    check(client.post("/micronutrients/assess", json=case["body"]), case["expected"])


@pytest.mark.parametrize("case", FIXTURES["requirements"], ids=lambda c: json.dumps(c["query"]))
def test_requirements(case):
    check(client.get("/micronutrients/requirements", params=case["query"]), case["expected"])


def test_reference():
    check(client.get("/micronutrients/reference"),
          {"status": 200, "data": FIXTURES["reference"]})
