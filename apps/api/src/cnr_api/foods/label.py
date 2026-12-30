"""Serving sizes with their nutrients, and the Codex-style nutrition label. Pure.

Ported from buildServingSizes and buildNutritionLabel (chakudya-api).
"""

import math

from cnr_api.clinical import measures

SCALE_FIELDS = (
    "kcal", "energy_kcal", "kj", "protein_g", "carbs_g", "fat_g", "fiber_g", "safa_g",
    "sugar_total_g", "vita_rae_mcg", "vitc_mg", "vitd_mcg", "vitb12_mcg", "folate_mcg",
    "calcium_mg", "iron_mg", "zinc_mg", "magnesium_mg", "potassium_mg", "sodium_mg",
    "iodine_mcg",
)
MICRONUTRIENTS = {
    "vita_rae_mcg": "Vitamin A (mcg RAE)", "vitc_mg": "Vitamin C (mg)",
    "vitd_mcg": "Vitamin D (mcg)", "vitb12_mcg": "Vitamin B12 (mcg)",
    "folate_mcg": "Folate (mcg)", "calcium_mg": "Calcium (mg)", "iron_mg": "Iron (mg)",
    "zinc_mg": "Zinc (mg)", "magnesium_mg": "Magnesium (mg)",
    "potassium_mg": "Potassium (mg)", "iodine_mcg": "Iodine (mcg)",
}
# The names used in foods.data_quality_flags.
FLAG_NAMES = {
    "kcal": "energy_kcal", "kj": "energy_kj", "carbs_g": "carbohydrate_available_g",
    "sugar_total_g": "total_sugar_g", "vita_rae_mcg": "vitamin_a_rae_mcg",
    "vitc_mg": "vitamin_c_mg", "vitd_mcg": "vitamin_d_mcg", "vitb12_mcg": "vitamin_b12_mcg",
    **{name: name for name in (
        "protein_g", "fat_g", "safa_g", "fiber_g", "sodium_mg", "folate_mcg", "calcium_mg",
        "iron_mg", "zinc_mg", "magnesium_mg", "potassium_mg", "iodine_mcg")},
}
DECLARED = (
    ("protein_g", "protein_g"), ("carbohydrate_g", "carbs_g"),
    ("total_sugars_g", "sugar_total_g"), ("total_fat_g", "fat_g"),
    ("saturated_fat_g", "safa_g"), ("dietary_fibre_g", "fiber_g"), ("sodium_mg", "sodium_mg"),
)
LEGACY = (
    ("total_fat_g", "fat_g"), ("saturated_fat_g", "safa_g"), ("carbohydrates_g", "carbs_g"),
    ("fiber_g", "fiber_g"), ("sugars_g", "sugar_total_g"), ("protein_g", "protein_g"),
    ("sodium_mg", "sodium_mg"),
)


def rounded(value):
    """Two places, halves upward, as the old API rounds."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    out = math.floor(number * 100 + 0.5) / 100
    return int(out) if out.is_integer() else out


def scaled(food, factor):
    return {f: rounded(float(food[f]) * factor) for f in SCALE_FIELDS
            if food.get(f) not in (None, "")}


def serving_sizes(food):
    return [{**s, "nutrients": scaled(food, s["grams"] / 100)}
            for s in measures.serving_sizes(food)]


def quality_flags(text):
    out = {}
    for pair in text.split(";") if isinstance(text, str) else []:
        key, _, value = pair.partition(":")
        if key.strip():
            out[key.strip()] = value.split(":")[0].strip()
    return out


def _status(field, value, flags):
    if value is None:
        return "not_available"
    flag = flags.get(FLAG_NAMES.get(field, ""), "")
    return "estimated" if flag.lower() in ("assumed", "estimated", "low_confidence") \
        else "available"


def build(serving, reference, flags):
    """The label for one serving. `reference` is the food's own per-100g values."""
    n, grams, source = serving["nutrients"], serving["grams"], serving["source"]
    named = {name: n[f] for f, name in MICRONUTRIENTS.items() if n.get(f) is not None}
    kcal = n.get("kcal") if n.get("kcal") is not None else n.get("energy_kcal")
    kj, kj_status = n.get("kj"), None
    if kj is not None:
        kj_status = _status("kj", kj, flags)
    elif kcal is not None:
        kj, kj_status = rounded(kcal * 4.184), "estimated"
    label = {
        "serving_size": serving["label"],
        "serving_grams": grams,
        "calories": kcal,
        **{name: n.get(field) for name, field in LEGACY},
        "vitamins_minerals": named,
        "standard": "codex_stan_1-1985",
        "labelling_standard": "CXS 1-1985",
        "nutrition_labelling_guideline": "CXG 2-1985",
        "energy_kcal": kcal,
        "energy_kj": kj,
        "nutrition_declaration": {
            "energy": {"kcal": kcal, "kj": kj, "kcal_status": _status("kcal", kcal, flags),
                       "kj_status": kj_status or "not_available"},
            **{name: {"value": n.get(f), "status": _status(f, n.get(f), flags)}
               for name, f in DECLARED},
        },
        "vitamins_minerals_detail": {
            name: {"value": n.get(f), "status": _status(f, n.get(f), flags)}
            for f, name in MICRONUTRIENTS.items()},
        "calculation": {
            "serving_weight_grams": grams,
            "serving_weight_source": "measured" if source in ("fct", "reference")
            else "estimated" if source else None,
            "serving_weight_basis": source,
            "value_basis": "direct_from_database" if grams == 100
            else "calculated_from_per_100g_reference",
        },
    }
    if reference:
        label["per_100g_reference"] = {
            "calories": reference.get("kcal"), "energy_kj": reference.get("kj"),
            **{name: reference.get(f) for name, f in LEGACY},
            "vitamins_minerals": {name: reference[f] for f, name in MICRONUTRIENTS.items()
                                  if reference.get(f) is not None},
        }
    missing = [name for name in (
        "calories", "total_fat_g", "saturated_fat_g", "carbohydrates_g", "sugars_g",
        "protein_g", "sodium_mg") if label[name] is None]
    if missing:
        label["missing_fields"] = missing
    return label


def for_food(food, wanted=""):
    """The /foods/{id}/label answer, or None if no serving has a usable weight."""
    servings = serving_sizes(food)
    match = next((s for s in servings if wanted.lower() in s["label"].lower()),
                 None) if wanted else None
    chosen = match or servings[0]
    if not chosen["grams"] > 0:
        return None
    label = build(chosen, scaled(food, 1), quality_flags(food.get("data_quality_flags")))
    return {
        "status": "success",
        "food_id": food.get("id"),
        "food_name": food.get("food_name"),
        "serving_source": chosen["source"],
        "alternate_servings": [{k: s[k] for k in ("label", "grams", "source")}
                               for s in servings if s is not chosen],
        "requested_serving": {"requested": wanted or None,
                              "matched": not wanted or bool(match),
                              "resolved_label": chosen["label"]},
        "data": label,
    }
