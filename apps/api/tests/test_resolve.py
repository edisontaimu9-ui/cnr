"""Dietary assessment by food name against the old API's own answers, on made-up foods."""

import json
from contextlib import nullcontext
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.clinical import dietary, resolve
from cnr_api.clinical import routes as clinical_routes
from cnr_api.foods import store as food_store
from cnr_api.main import app

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "resolve.json").read_text())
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


def richest(column):
    return sorted((r for r in ROWS if r.get(column) is not None), key=lambda r: -r[column])[:5]


def answer(body):
    out = dietary.assess_request(body, richest, lambda items: resolve.ingredients(items, Table()))
    if "unresolved" in out:
        return {"status": 422, "body": {"status": "error", "message": out["error"],
                                        "unresolved_ingredients": out["unresolved"]}}
    if not out["ok"]:
        return {"status": out["status"], "body": {"status": "error", "message": out["error"]}}
    return {"status": 200, "body": {"status": "success", "data": out["data"]}}


def wording(value):
    """The one intended difference: there are no external sources to have checked."""
    text = json.dumps(value, sort_keys=True)
    return text.replace("checked local data and external sources", "checked local data")


@pytest.mark.parametrize("case", FIXTURES["cases"], ids=range(len(FIXTURES["cases"])))
def test_matches_the_old_api(case):
    assert wording(answer(case["body"])) == wording(case["out"])


def test_endpoint_looks_foods_up(monkeypatch):
    monkeypatch.setattr(clinical_routes, "database", lambda: nullcontext())
    monkeypatch.setattr(clinical_routes, "suggest_foods", richest)
    monkeypatch.setattr(food_store, "Store", Table)
    body = {"age": 30, "sex": "female",
            "ingredients": [{"food_name": "beans", "quantity": 1, "unit": "cup"}]}
    found = client.post("/dietary-assessment", json=body)
    assert found.status_code == 200
    assert found.json()["data"]["unresolved_ingredients"] == []
    body["ingredients"] = [{"food_name": "zzz", "quantity": 1}]
    missed = client.post("/dietary-assessment", json=body)
    assert missed.status_code == 422
    assert missed.json()["unresolved_ingredients"][0]["day"] == "day 1"
