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


class PackagedStore(FakeStore):
    def packaged(self, term, limit, min_similarity, field):
        return [{"packaged_food": {"id": 7, "brand": term}, "matched_field": field, "score": 0.5}]


def test_brand_only_search_returns_packaged_foods_only():
    body = search.run(PackagedStore(FOODS), "", "", 5, 0.35, brand="mill")
    assert body["brand"] == "mill" and body["count"] == 1
    assert body["data"][0]["_source"] == "packaged_foods"
    assert (body["data"][0]["_match_type"], body["data"][0]["_score"]) == ("brand", 0.5)


def test_foods_and_ingredient_matches_are_combined():
    body = search.run(PackagedStore(FOODS), "rice", "", 5, 0.35, ingredient="rice")
    assert [r["_source"] for r in body["data"]] == ["foods", "packaged_foods"]
