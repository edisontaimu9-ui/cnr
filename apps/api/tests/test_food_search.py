from cnr_api.foods import search
from cnr_api.foods.store import like_literal


class FakeStore:
    def __init__(self, foods, synonyms=None):
        self.foods, self.groups = foods, synonyms or {}

    def fuzzy(self, term, limit, min_similarity, category):
        return [f for f in self.foods if term.lower() in f["food_name"].lower()][:limit]

    def synonyms(self, term, exact=False):
        return self.groups.get(term, [])


FOODS = [{"id": 1, "food_name": "Cassava, raw"}, {"id": 2, "food_name": "Rice, boiled"}]


def test_local_name_falls_back_to_its_synonym():
    body = search.run(FakeStore(FOODS, {"chinangwa": ["cassava"]}), "chinangwa", "", 5, 0.35)
    assert body["expanded_terms"] == ["cassava"]
    assert [(r["id"], r["_match_type"], r["_matched_term"]) for r in body["data"]] == [(1, "synonym", "cassava")]


def test_direct_match_shape():
    body = search.run(FakeStore(FOODS), "rice", "", 5, 0.35)
    assert (body["status"], body["count"], body["query"]) == ("success", 1, "rice")
    assert "expanded_terms" not in body


def test_like_wildcards_are_escaped():
    assert like_literal("50%_a") == "50\\%\\_a"
