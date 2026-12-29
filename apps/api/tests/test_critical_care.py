"""Critical care calculators against chakudya-api's own answers, with made-up patients."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.main import app

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "critical_care.json").read_text())
client = TestClient(app)


def check(response, expected):
    assert response.status_code == expected["status"], response.json()
    key = "data" if expected["status"] == 200 else "message"
    assert response.json()[key] == expected[key]


@pytest.mark.parametrize("case", FIXTURES["cases"],
                         ids=lambda c: f"{c['name']}-{json.dumps(c['body'])[:80]}")
def test_calculator(case):
    check(client.post(f"/critical-care/{case['name']}", json=case["body"]), case["expected"])


@pytest.mark.parametrize("case", FIXTURES["gets"], ids=lambda c: f"{c['name']}-{c['section']}")
def test_lookup(case):
    params = {} if case["section"] is None else {"section": case["section"]}
    check(client.get(f"/critical-care/{case['name']}", params=params), case["expected"])
