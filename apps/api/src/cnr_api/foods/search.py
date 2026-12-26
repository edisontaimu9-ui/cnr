"""The search flow: ranked fuzzy search, then local-name synonyms if there is room."""

from cnr_api.foods import matching


def run(store, q, category, max_results, min_similarity, brand="", ingredient=""):
    def fuzzy(term, limit, rank_query="", aliases=()):
        def fetch(value, width):
            return store.fuzzy(value, width, min_similarity, category)

        if not term:
            return fetch("", limit)
        return matching.search_ranked(fetch, term, limit, rank_query, aliases)

    results = [
        {**row, "_source": "foods", "_match_type": "fuzzy" if q else "category"}
        for row in (fuzzy(q, max_results) if q or category else [])
    ]
    expanded = []
    if q and len(results) < max_results:
        expanded = store.synonyms(q)
        via_words = False
        if not expanded and (not results or matching.has_stated_attributes(q)):
            words = [w for w in matching.retrieval_term_for(q).split(" ") if len(w) >= 3][:3]
            expanded = list(dict.fromkeys(t for w in words for t in store.synonyms(w, exact=True)))
            via_words = bool(expanded)
        seen = {row["id"] for row in results}
        for term in expanded:
            if len(results) >= max_results:
                break
            room = max_results - len(results)
            rows = fuzzy(term, room, q, expanded) if via_words else fuzzy(term, room)
            for row in rows:
                if row["id"] not in seen:
                    seen.add(row["id"])
                    results.append(
                        {**row, "_source": "foods", "_match_type": "synonym", "_matched_term": term}
                    )

    # Each source is capped on its own, so one does not use up another's room.
    for term, field, match_type in ((brand, "brand", "brand"), (ingredient, "ingredients", "ingredient")):
        if not term:
            continue
        for hit in store.packaged(term, max_results, min_similarity, field):
            results.append(
                {
                    **hit["packaged_food"],
                    "_source": "packaged_foods",
                    "_match_type": match_type,
                    "_score": hit["score"],
                }
            )

    body = {"status": "success", "count": len(results)}
    if q:
        body["query"] = q
    if category:
        body["category"] = category
    if brand:
        body["brand"] = brand
    if ingredient:
        body["ingredient"] = ingredient
    if expanded:
        body["expanded_terms"] = expanded
    body["data"] = results
    return body
