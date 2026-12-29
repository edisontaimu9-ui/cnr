"""Energy factors and food energy against chakudya-api's own answers for made-up input."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.main import app

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "energy_tools.json").read_text())
client = TestClient(app)


def test_factors():
    response = client.get("/energy/factors")
    assert response.status_code == 200
    assert response.json()["data"] == FIXTURES["factors"]


@pytest.mark.parametrize("case", FIXTURES["food_energy"], ids=lambda c: json.dumps(c["body"]))
def test_food_energy(case):
    response = client.post("/energy/food-energy", json=case["body"])
    expected = case["expected"]
    if expected["ok"]:
        assert response.status_code == 200
        assert response.json()["data"] == expected["data"]
    else:
        assert response.status_code == 400
        assert response.json()["message"] == expected["error"]


def test_food_energy_needs_json():
    response = client.post("/energy/food-energy", content="{")
    assert response.status_code == 400
    assert response.json()["message"] == "Invalid JSON body"
