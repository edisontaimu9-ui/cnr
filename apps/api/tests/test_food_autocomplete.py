from cnr_api.foods import autocomplete


class FakeStore:
    def __init__(self, foods=(), packaged=(), synonyms=None):
        self.foods, self.packaged, self.groups = list(foods), list(packaged), synonyms or {}

    def autocomplete_foods(self, prefix, limit):
        return [f for f in self.foods if prefix in f["food_name"].lower()][:limit]

    def fuzzy(self, term, limit, min_similarity, category):
        return []

    def autocomplete_packaged(self, prefix, limit):
        return self.packaged[:limit]

    def synonyms(self, term, exact=False):
        return self.groups.get(term, [])


def test_foods_then_packaged_then_synonyms_without_repeats():
    store = FakeStore(
        foods=[{"id": 1, "food_name": "Mbatata, raw"}, {"id": 2, "food_name": "Sweet potato, raw"}],
        packaged=[{"packaged_food": {"id": 9, "product_name": "Mbatata crisps"},
                   "matched_field": "product"}],
        synonyms={"mbatata": ["sweet potato"]},
    )
    body = autocomplete.run(store, "mbatata", 4)
    assert [(s["id"], s["_match_type"]) for s in body["data"]] == [
        (1, "local_fct"), (9, "local_packaged"), (2, "synonym")
    ]
    assert body["expanded_terms"] == ["sweet potato"]
    assert body["data"][0]["category"] is None


def test_limit_applies():
    store = FakeStore(foods=[{"id": i, "food_name": f"rice {i}"} for i in range(5)])
    assert len(autocomplete.run(store, "rice", 2)["data"]) == 2
