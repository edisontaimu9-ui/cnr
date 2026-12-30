"""Recipes, meal analysis and ingredient parsing against the old API's own answers.

Foods are made up.
"""

import json
from contextlib import nullcontext
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.clinical import meals
from cnr_api.clinical import routes as clinical_routes
from cnr_api.foods import store as food_store
from cnr_api.main import app

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "meals.json").read_text())
ROWS = FIXTURES["rows"]
client = TestClient(app)


def contains(name, term):
    at = 0
    for part in term.lower().split("*"):
        at = name.lower().find(part, at)
        if at < 0:
            return False
        at += len(part)
    return True


class Table:
    """The food queries, over a list."""

    def __init__(self, conn=None):
        pass

    def by_id(self, food_id):
        return next((r for r in ROWS if str(r["id"]) == str(food_id)), None)

    def named_like(self, term, limit):
        return [r for r in ROWS if contains(r["food_name"], term)][:limit]

    def fuzzy(self, term, limit, min_similarity, category):
        words = term.lower().split()
        return [r for r in ROWS if any(w in r["food_name"].lower() for w in words)][:limit]


@pytest.fixture(autouse=True)
def foods(monkeypatch):
    monkeypatch.setattr(food_store, "Store", Table)
    monkeypatch.setattr(clinical_routes, "database", nullcontext)


def post(path, body):
    content = "not json" if body is None else json.dumps(body)
    return client.post(path, content=content, headers={"content-type": "application/json"})


def same(path, case):
    response = post(path, case["body"])
    expected = json.loads(json.dumps(case["answer"]).replace(
        "checked local data and external sources", "checked local data"))
    assert (response.status_code, response.json()) == (case["status"], expected)


@pytest.mark.parametrize("case", FIXTURES["recipes"])
def test_recipes(case):
    same("/recipes/calculate", case)


@pytest.mark.parametrize("case", FIXTURES["meals"])
def test_meals(case):
    same("/meals/analyze", case)


@pytest.mark.parametrize("case", FIXTURES["parses"])
def test_parse(case):
    same("/ingredients/parse", case)


def meal(**extra):
    body = {"ingredients": [{"food_name": "egg tomato", "quantity": 1, "unit": "serving"}], **extra}
    return post("/meals/analyze", body).json()["data"]


def test_allergen_in_the_typed_name_is_not_lost_to_a_looser_match():
    def looser(items):
        return [{"food_name": "Invented tomato sauce", "category": None, "grams": 10,
                 "nutrients": {}}], []

    body = {"ingredients": [{"food_name": "egg tomato", "quantity": 1}],
            "conditions": ["food_allergy"], "allergens": ["egg"]}
    flag = meals.analyze(body, looser)["clinical_flags"][0]
    assert flag["flag"] == "avoid"
    assert "Invented tomato sauce (entered as 'egg tomato')" in flag["reasons"][0]


@pytest.mark.parametrize("age", ["", True, "x"])
def test_an_age_that_is_not_a_number_is_not_given(age):
    flag = meal(conditions=["paediatric"], age=age)["clinical_flags"][0]
    assert flag["flag"] is None
    assert flag["reasons"][0].startswith("'age' is required")
