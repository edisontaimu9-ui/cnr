"""As-you-type suggestions: Malawi foods, then packaged foods, then local-name synonyms.

The old API's last tier (FatSecret, a third party) is deliberately not ported.
"""

from cnr_api.foods import matching


def local_foods(store, prefix, limit):
    staple = matching.implied_defaults_for(prefix)
    width = min(limit * 3, 30) if staple else limit
    rows = list(store.autocomplete_foods(prefix, width))
    if len(rows) < width:
        fuzzy = matching.search_ranked(
            lambda term, n: store.fuzzy(term, n, 0.3, ""), prefix, width - len(rows)
        )
        seen = {r["id"] for r in rows}
        rows += [r for r in fuzzy if r["id"] not in seen]
    if staple:
        rows = matching.prefer_default_staple(rows, prefix)[:limit]
    return rows


def run(store, q, max_results):
    suggestions, seen = [], set()

    def add(name, match_type, **extra):
        key = (name or "").strip().lower()
        if key and key not in seen:
            seen.add(key)
            suggestions.append({"name": name.strip(), "_match_type": match_type, **extra})

    for food in local_foods(store, q, max_results):
        add(food["food_name"], "local_fct", id=food["id"], category=food.get("category"))

    if len(suggestions) < max_results:
        for hit in store.autocomplete_packaged(q, max_results - len(suggestions)):
            product = hit.get("packaged_food") or {}
            add(
                product.get("product_name"),
                "local_packaged",
                id=product.get("id"),
                brand=product.get("brand"),
                matched_field=hit.get("matched_field"),
            )

    expanded = store.synonyms(q)
    for term in expanded:
        if len(suggestions) >= max_results:
            break
        for food in local_foods(store, term, max_results - len(suggestions)):
            add(
                food["food_name"],
                "synonym",
                id=food["id"],
                category=food.get("category"),
                matched_term=term,
            )

    body = {"status": "success", "query": q}
    if expanded:
        body["expanded_terms"] = expanded
    body["data"] = suggestions[:max_results]
    return body
