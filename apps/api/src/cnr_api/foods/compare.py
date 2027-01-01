"""GET /foods/substitutes and GET /foods/compare. Ported from index.js.

Unlike the old API, substitutes come from the whole group. It searched only the first six words
of each group, a limit of its host, so beans and fish never came up for chicken. A word inside
another no longer counts either: goat is not a starch for holding "oat".
"""

from fastapi import APIRouter, Request

from cnr_api.clinical.measures import CATEGORY_KEYWORDS, category_of
from cnr_api.foods import external, lookup, manage
from cnr_api.foods.label import rounded
from cnr_api.foods.packaged import number
from cnr_api.foods.store import like_literal
from cnr_api.research import jsvalues as js

router = APIRouter(prefix="/foods", tags=["foods"])
WORDS = {category: tuple(words.split()) for category, words in CATEGORY_KEYWORDS}
# Cassava and potatoes are vegetables by category, but staples on the plate
STAPLES = ("cassava", "sweet potato", "irish potato", "potato")
PROTEIN = ("Protein / body-building foods", "protein_g", ("Protein", "Legumes"), ())
GROUPS = {"Protein": PROTEIN, "Legumes": PROTEIN,
          "Grains": ("Starches / staples", "carbs_g", ("Grains",), STAPLES)}
RANKED_BY = {"Vegetables": "fiber_g", "Fruits": "vitc_mg", "Dairy": "calcium_mg"}
NUTRIENT = {"protein_g": "protein", "carbs_g": "carbohydrate", "fiber_g": "fiber",
            "vitc_mg": "vitamin C", "calcium_mg": "calcium", "kcal": "calories"}
SHOWN = ("kcal", "protein_g", "carbs_g", "fat_g", "iron_mg", "calcium_mg")
LABELS = {
    "energy_kcal": "Energy (kcal)", "protein_g": "Protein (g)", "carbs_g": "Carbohydrate (g)",
    "fiber_g": "Fiber (g)", "fat_g": "Fat (g)", "vita_rae_mcg": "Vitamin A (\u00b5g RAE)",
    "vitc_mg": "Vitamin C (mg)", "vitd_mcg": "Vitamin D (\u00b5g)",
    "vitb12_mcg": "Vitamin B12 (\u00b5g)", "folate_mcg": "Folate (\u00b5g)",
    "calcium_mg": "Calcium (mg)", "iron_mg": "Iron (mg)", "zinc_mg": "Zinc (mg)",
    "magnesium_mg": "Magnesium (mg)", "potassium_mg": "Potassium (mg)", "sodium_mg": "Sodium (mg)",
    "iodine_mcg": "Iodine (\u00b5g)"}
GLYCAEMIC = ("gi_value", "gi_category", "gl_value", "reference_carb_g", "population", "method",
             "source", "notes")
SUBSTITUTES_NOTE = (
    "Values are per 100g (Malawi FCT convention). Ranked purely on nutritional closeness within a "
    "Malawi-relevant substitution group \u2014 doesn't know about cost, local availability, taste, or "
    "portion size, and 'closeness' is a single primary nutrient, not a full dietary equivalence.")
COMPARE_NOTE = (
    "Values are per 100g (Malawi FCT convention where locally sourced; per 100g/100ml as normalized "
    "for external-lookup results otherwise). Glycaemic figures are only shown where a published, "
    "sourced value exists in glycaemic_index_data \u2014 see GET /glycaemic-index to browse what's "
    "covered and POST /glycaemic-index/bulk (admin) to add more.")
MEASURED = (
    "Measured GI/GL from published sources \u2014 see entries[].source. Multiple entries mean "
    "multiple processing methods/studies exist; pick the one that matches how the food is actually "
    "prepared.")
WHICH_FOODS = ("'foods' query param is required \u2014 a comma-separated list of 2-6 food names, e.g. "
               "?foods=nsima,rice,potatoes")


def name_of(food, asked):
    return food.get("food_name") or food.get("product_name") or asked


def energy(food):
    """Local foods call it kcal, outside ones energy_kcal."""
    value = food.get("kcal")
    return food.get("energy_kcal") if value is None else value


def credits(names):
    found = {s: external.ATTRIBUTION[s] for s in names if s in external.ATTRIBUTION}
    return {"attribution": found} if found else {}


# ── substitutes ─────────────────────────────────────────────────────────────

def group_of(category):
    """(label, nutrient to rank by, categories, extra words), or None."""
    if category in GROUPS:
        return GROUPS[category]
    return (category, RANKED_BY.get(category, "kcal"), (category,), ()) if category else None


def amounts(food):
    return {k: number(energy(food) if k == "kcal" else food.get(k)) for k in SHOWN}


def candidates(conn, categories, extra):
    words = [*(w for c in categories for w in WORDS[c]), *extra]
    rows = conn.execute("select to_jsonb(f) from public.foods f where f.food_name ilike any(%s) "
                        "order by f.id", ([f"%{like_literal(w)}%" for w in words],))
    return [r[0] for r in rows if category_of(r[0]["food_name"]) in categories
            or any(w in r[0]["food_name"].lower() for w in extra)]


def substitutes(conn, asked, limit, sources):
    found = lookup.find(conn, sources, asked)
    if not found:
        return manage.error(f"Food matching '{asked}' not found", 404)
    food, source = found["food"], found["source"]
    name = name_of(food, asked)
    category = category_of(name)
    original = {"food_name": name, "matched_source": source, "category": category}
    group = group_of(category)
    if not group:
        return {"status": "success", "data": {
            "original": original, "substitution_group": None, "substitutes": [],
            "note": f"Couldn't classify '{name}' into a known food category, so no substitution "
                    "group applies."}}
    title, nutrient, categories, extra = group
    have = amounts(food)
    target = number(food.get(nutrient)) if nutrient not in SHOWN else have[nutrient]

    def distance(row):
        value = number(energy(row) if nutrient == "kcal" else row.get(nutrient))
        return float("inf") if None in (target, value) else abs(value - target)

    def shown(row):
        per = amounts(row)
        return {"food_name": row["food_name"], "category": category_of(row["food_name"]),
                "per_100g": per, "comparison_vs_original": {
                    k: None if None in (have[k], per[k]) else
                    {"substitute": per[k], "original": have[k],
                     "difference": rounded(per[k] - have[k])} for k in SHOWN}}

    pool = [r for r in candidates(conn, categories, extra)
            if r["food_name"].lower() != name.lower()]
    return {"status": "success", "data": {
        "original": {**original, "per_100g": have}, "substitution_group": title,
        "ranked_by": f"closeness in {NUTRIENT[nutrient]} per 100g",
        "substitutes": [shown(r) for r in sorted(pool, key=distance)[:limit]],
        "note": SUBSTITUTES_NOTE, **credits([source])}}


@router.get("/substitutes")
def substitutes_route(request: Request):
    params = request.query_params
    asked = (params.get("food_name") or params.get("food") or "").strip()
    if not asked:
        return manage.error("'food_name' query param is required")
    limit = min(max(manage.whole(params, "limit", 5), 1), 15)
    return manage.with_database(substitutes, asked, limit, external.Sources())


# ── compare ─────────────────────────────────────────────────────────────────

def glycaemic(rows, name):
    """Published values for a food, never estimated ones."""
    entries = [r for r in rows if any(
        k and str(k).lower() in name.lower() for k in r.get("match_keywords") or ())]
    return {"entries": [{
        "matched_as": r["food_name"], **{k: r.get(k) for k in GLYCAEMIC},
        "gi_range": None if r.get("gi_low") is None and r.get("gi_high") is None else
        {"low": r.get("gi_low"), "high": r.get("gi_high")}} for r in entries]} if entries else None


def guess(carbs, fiber):
    """What can be said without a measured value. In words only, never as a number."""
    if carbs is None:
        return ("No GI/GL data on file, and carbohydrate content is unknown, so no glycaemic "
                "comment can be made.")
    if carbs == 0:
        return ("No GI/GL data on file, but this food carries no carbohydrate per 100g, so "
                "glycaemic impact is negligible.")
    base = ("No published GI/GL data on file for this food (see /glycaemic-index for what is "
            "covered).")
    if fiber is None:
        return (f"{base} Fiber content is also unknown, so even a fiber-based heuristic isn't "
                "possible.")
    amount = f"({js.number(fiber)}g fiber / {js.number(carbs)}g carb per 100g)"
    if fiber / carbs < 0.1:
        return (f"{base} Fiber is low relative to carbohydrate {amount} \u2014 foods like this tend "
                "toward a faster glycaemic response, but this is a general heuristic, not a "
                "measured GI.")
    return (f"{base} Fiber is reasonable relative to carbohydrate {amount}, which tends to blunt "
            "glycaemic response \u2014 again, a heuristic, not a measured GI.")


def one(food, source, asked, measured):
    name = name_of(food, asked)
    per = {k: rounded(food.get(k)) for k in LABELS}
    if per["energy_kcal"] is None:
        per["energy_kcal"] = rounded(food.get("kcal"))
    values = glycaemic(measured, name)
    return {"requested_as": asked, "food_name": name, "matched_source": source,
            "category": category_of(name), "per_100g": per, "glycaemic": values,
            "glycaemic_note": MEASURED if values else guess(per["carbs_g"], per["fiber_g"])}


def side_by_side(foods, nutrient):
    values = {f["food_name"]: f["per_100g"][nutrient] for f in foods}
    known = [name for name, value in values.items() if value is not None]
    return {"label": LABELS[nutrient], "values": values,
            "highest": max(known, key=values.get, default=None),
            "lowest": min(known, key=values.get, default=None)}


def compare(conn, names, sources):
    measured = [r[0] for r in conn.execute(
        "select to_jsonb(g) from public.glycaemic_index_data g order by g.id")]
    foods, missing = [], []
    for asked in names:
        found = lookup.find(conn, sources, asked)
        if found:
            foods.append(one(found["food"], found["source"], asked, measured))
        else:
            missing.append(asked)
    down = {"not_checked": sources.down} if sources.down and missing else {}
    if len(foods) < 2:
        got = ", ".join(f["food_name"] for f in foods) or "none"
        return manage.error(f"Could not resolve enough foods to compare (resolved: {got}; "
                            f"unresolved: {', '.join(missing) or 'none'}) \u2014 need at least 2")
    return {"status": "success", "data": {
        "foods": foods, "nutrient_comparison": {k: side_by_side(foods, k) for k in LABELS},
        **({"unresolved": missing} if missing else {}), **down, "note": COMPARE_NOTE,
        **credits([f["matched_source"] for f in foods])}}


@router.get("/compare")
def compare_route(request: Request):
    params = request.query_params
    listed = params.get("foods") or params.get("food_names") or ""
    names = [name.strip() for name in listed.split(",") if name.strip()]
    if len(names) < 2:
        return manage.error(WHICH_FOODS)
    if len(names) > 6:
        return manage.error("Maximum 6 foods per comparison")
    return manage.with_database(compare, names, external.Sources())
