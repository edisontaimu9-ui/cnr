import json
from pathlib import Path

import pytest

from cnr_api.clinical.dietary import _plain, assess, assess_request, life_stage

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "dietary.json").read_text())


def same(left, right):
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


@pytest.mark.parametrize("case", FIXTURES["cases"])
def test_matches_the_javascript(case):
    assert same(assess_request(case["body"]), case["out"])


def test_food_groups_and_coverage_match_the_javascript():
    for case in FIXTURES["foods"]:
        p = case["p"]
        out = assess(p["stage"], p["ageYears"], p["sex"], p["weightKg"], p["days"], p["energy"],
                     coverage=p["coverage"], skipped=p["skippedDays"])
        assert same(_plain(out), case["out"])


@pytest.mark.parametrize("age,code", [
    (3.5, "child_1_3"), (8.5, "child_4_8"), (13.5, "female_9_13"), (18.5, "female_14_18"),
    (30.5, "female_19_30"), (70.5, "female_51_70"), (71.2, "female_71_plus"),
])
def test_ages_between_birthdays_use_completed_years(age, code):
    assert life_stage(age, "female", "normal")["code"] == code


def test_foods_by_name_need_a_food_table():
    body = {"age": 30, "sex": "male", "ingredients": [{"food_name": "nsima", "quantity": 1}]}
    assert "need the foods table" in assess_request(body)["error"]


def test_suggestions_name_the_richest_foods():
    body = {"age": 30, "sex": "female", "intake": {"iron_mg": 2}}
    data = assess_request(body, lambda column: [{"id": 1, "food_name": "Beans", column: 7}])
    assert data["data"]["suggested_foods"][0]["foods"][0]["amount_per_100g"] == 7
