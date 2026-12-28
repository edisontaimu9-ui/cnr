"""The dietary endpoint and the care plan's use of it, with the database stubbed."""

from contextlib import nullcontext

from fastapi.testclient import TestClient

from cnr_api.careplan import routes as care_routes
from cnr_api.clinical import refeeding, reference
from cnr_api.clinical import routes as clinical_routes
from cnr_api.main import app

DAYS = [{"intake": {"kcal": 900, "iron_mg": 3, "protein_g": 30}}]
client = TestClient(app)


def stub_foods(monkeypatch):
    monkeypatch.setattr(clinical_routes, "database", lambda: nullcontext())
    monkeypatch.setattr(reference, "richest_foods", lambda conn, column: [
        {"id": 1, "food_name": "Beans", column: 9}])


def test_assessment(monkeypatch):
    stub_foods(monkeypatch)
    response = client.post("/dietary-assessment", json={"age": 34, "sex": "female", "days": DAYS})
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["life_stage"] == "female_31_50"
    assert data["suggested_foods"][0]["foods"][0]["food_name"] == "Beans"


def test_bad_request():
    assert client.post("/dietary-assessment", json={}).status_code == 400


def care_plan(monkeypatch, diet):
    def no_refeeding():
        raise refeeding.ReferenceError_("not in this test")

    stub_foods(monkeypatch)
    monkeypatch.setattr(care_routes, "load_refeeding", no_refeeding)
    monkeypatch.setattr(care_routes, "load_terminology",
                        lambda: {"edition": "2006", "error": "not in this test"})
    return client.post("/care-plan/adime", json={
        "patient": {"sex": "female", "age_years": 34},
        "anthropometry": {"weight_kg": 41, "height_cm": 160},
        "diet": diet,
    })


def test_care_plan_includes_the_assessment(monkeypatch):
    response = care_plan(monkeypatch, {"days": DAYS})
    assert response.status_code == 200
    assert "Average of 1 day" in response.text


def test_care_plan_assesses_foods_by_name(monkeypatch):
    def beans(items):
        return [{"category": "Legumes", "nutrients": {"kcal": 200, "iron_mg": 2}}], []

    monkeypatch.setattr(care_routes, "resolve_foods", beans)
    response = care_plan(monkeypatch, {"days": [{"ingredients": [{"food_name": "beans"}]}]})
    assert response.status_code == 200
    assert "diet" not in response.json()["data"].get("errors", {})
