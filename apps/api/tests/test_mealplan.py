"""The meal plan generator against the old API's own answers, on made-up foods."""

import datetime
import json
from contextlib import nullcontext
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.careplan import routes as care_routes
from cnr_api.clinical import mealplan, refeeding, reference
from cnr_api.clinical import routes as clinical_routes
from cnr_api.main import app

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "mealplan.json").read_text())
ROWS = FIXTURES["rows"]
client = TestClient(app)


def answer(case):
    rows = ROWS if "rows" not in case else [ROWS[i] for i in case["rows"]]
    now = datetime.datetime.fromisoformat(case["now"])
    try:
        return {"ok": True, "data": mealplan.generate(case["body"], rows, now)}
    except mealplan.Refused as error:
        return {"ok": False, "error": str(error)}


@pytest.mark.parametrize("case", FIXTURES["cases"], ids=lambda case: json.dumps(case["body"])[:80])
def test_matches_the_old_api(case):
    assert json.dumps(answer(case), sort_keys=True) == json.dumps(case["expected"], sort_keys=True)


def test_reference_matches_the_old_api():
    ours = json.loads(json.dumps(mealplan.reference()))
    assert ours == FIXTURES["reference"]


def stub_foods(monkeypatch):
    monkeypatch.setattr(clinical_routes, "database", lambda: nullcontext())
    monkeypatch.setattr(reference, "meal_foods", lambda conn: ROWS)


def test_endpoints(monkeypatch):
    stub_foods(monkeypatch)
    made = client.post("/meal-plan/generate", json={"energy_kcal": 2000, "days": 1})
    assert made.status_code == 200
    assert len(made.json()["data"]["plan"]) == 1
    assert client.post("/meal-plan/generate", json={}).status_code == 400
    assert client.get("/meal-plan/reference").status_code == 200


def care_plan(monkeypatch, age_years, weight_kg):
    def no_refeeding():
        raise refeeding.ReferenceError_("not in this test")

    stub_foods(monkeypatch)
    monkeypatch.setattr(care_routes, "load_refeeding", no_refeeding)
    monkeypatch.setattr(care_routes, "load_terminology",
                        lambda: {"edition": "2006", "error": "not in this test"})
    response = client.post("/care-plan/adime", json={
        "patient": {"sex": "female", "age_years": age_years},
        "anthropometry": {"weight_kg": weight_kg, "height_cm": 160},
        "meal_plan": True,
    })
    assert response.status_code == 200
    return response.json()["data"]


def test_care_plan_includes_a_meal_plan(monkeypatch):
    data = care_plan(monkeypatch, 34, 55)
    assert len(data["adime"]["intervention"]["meal_plan"]["plan"]) == 3


def test_care_plan_holds_the_meal_plan_back_at_refeeding_risk(monkeypatch):
    data = care_plan(monkeypatch, 34, 32)
    assert data["adime"]["assessment"]["refeeding_risk"]
    assert "meal_plan" not in data["adime"]["intervention"]
    assert "refeeding risk" in json.dumps(data)
