"""Foods by name to scaled nutrients, as the old API's dietary assessment did it.

Also used by recipes and meals. Looks only in the foods table: an exact id, then names
containing the words, then the fuzzy search. The old API's external lookups (USDA, FatSecret) and AI form hint are not ported.
"""

import math

from cnr_api.clinical import measures, muac
from cnr_api.clinical.biochemistry import _plain
from cnr_api.clinical.dietary import _round
from cnr_api.foods import matching

NUTRIENT_FIELDS = (
    "kcal", "energy_kcal", "kj", "protein_g", "carbs_g", "fat_g", "fiber_g", "safa_g",
    "sugar_total_g", "vita_rae_mcg", "vitc_mg", "vitd_mcg", "vitb12_mcg", "folate_mcg",
    "calcium_mg", "iron_mg", "zinc_mg", "magnesium_mg", "potassium_mg", "sodium_mg", "iodine_mcg",
    "thiamin_mg", "riboflavin_mg", "niacin_mg", "vitb6_mg", "vite_mg", "pantothenic_acid_mg",
    "biotin_mcg", "phosphorus_mg", "selenium_mcg", "copper_mg", "manganese_mcg",
)
MATCH_WIDTH = 25
FUZZY_RESULTS = 8
MIN_SIMILARITY = 0.35


def _quantity(value):
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return value
    return muac._number(value) if isinstance(value, str) else math.nan


def _find(store, item):
    """(food row or None, how it matched, what was wrong with the request or None)."""
    if item.get("food_id") is not None:
        return store.by_id(item["food_id"]), "food_id", None
    name = item.get("food_name")
    if not name:
        return None, None, "provide either 'food_id' or 'food_name'"
    name = str(name)
    rows = store.named_like(name, MATCH_WIDTH)
    if rows:
        query = name.strip().lower()
        exact = next(
            (r for r in rows if (r.get("food_name") or "").strip().lower() == query), None)
        return exact or matching.score_candidates(rows, name)[0][2], "local", None

    def fetch(term, width):
        return store.fuzzy(term, width, MIN_SIMILARITY, "")

    ranked = matching.search_ranked(fetch, name, FUZZY_RESULTS)
    if not ranked:
        return None, None, None
    food = ranked[0]
    energy_kcal = food.get("energy_kcal")
    return ({**food, "energy_kcal": food.get("kcal") if energy_kcal is None else energy_kcal},
            "local_fuzzy", None)


def ingredients(items, store, fields=NUTRIENT_FIELDS, detail=False):
    """(resolved, unresolved) for an ingredient list.

    `detail` adds how each food matched and the quantity asked for, as recipes and meals show.
    """
    resolved, unresolved = [], []
    for item in items:
        asked = item if isinstance(item, dict) else {}
        quantity = _quantity(asked.get("quantity"))
        if not (math.isfinite(quantity) and quantity > 0):
            unresolved.append({"input": item, "reason": "missing or invalid 'quantity'"})
            continue
        food, matched, problem = _find(store, asked)
        if not food:
            unresolved.append(
                {"input": item, "reason": problem or "food not found (checked local data)"})
            continue
        grams, how = measures.to_grams(food, quantity, asked.get("unit"))
        if grams is None:
            unresolved.append({"input": item, "reason": how})
            continue
        nutrients = {}
        for field in fields:
            if food.get(field) not in (None, ""):
                value = muac._number(str(food[field])) * (grams / 100)
                nutrients[field] = _round(value, 2) if math.isfinite(value) else None
        extra = {} if not detail else {
            "matched_source": matched,
            "quantity": _plain(quantity),
            "unit": asked.get("unit") or "g",
        }
        resolved.append({
            "food_name": food.get("food_name") or asked.get("food_name"),
            **extra,
            "category": measures.category_of(food.get("food_name") or ""),
            "grams": _round(grams, 2),
            "grams_basis": how,
            "nutrients": nutrients,
        })
    return resolved, unresolved
