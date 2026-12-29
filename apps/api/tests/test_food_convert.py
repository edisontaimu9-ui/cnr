import json
from pathlib import Path

from cnr_api.foods import convert

DATA = json.loads((Path(__file__).parent / "fixtures" / "food_convert.json").read_text())


class FakeStore:
    def by_id(self, food_id):
        return next((f for f in DATA["foods"] if str(f["id"]) == str(food_id)), None)

    def named_like(self, term, limit):
        return [f for f in DATA["foods"] if term.lower() in f["food_name"].lower()][:limit]

    def fuzzy(self, term, limit, min_similarity, category):
        return DATA["fuzzy"].get(term, [])[:limit]


def test_matches_the_old_api():
    for case in DATA["cases"]:
        status, body = convert.run(FakeStore(), case["params"], case["id"])
        assert (status, body) == (case["status"], case["out"]), (case["params"], case["id"])
