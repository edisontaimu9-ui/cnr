"""GET /foods/convert: one food, one amount, household and standard measures.

Ported from the old API. Foods come from the local tables only: the old API's external
sources (USDA, Open Food Facts, FatSecret) are not used. Pure apart from `store`.
tests/fixtures/food_convert.json holds the old API's answers.
"""

import math
import re

from cnr_api.clinical import measures
from cnr_api.clinical.resolve import MATCH_WIDTH
from cnr_api.foods import matching
from cnr_api.foods.label import SCALE_FIELDS

FUZZY_RESULTS = 8
MIN_SIMILARITY = 0.35
FRACTIONS = (
    (0, ""), (1 / 8, "⅛"), (1 / 4, "¼"), (1 / 3, "⅓"), (3 / 8, "⅜"), (1 / 2, "½"),
    (5 / 8, "⅝"), (2 / 3, "⅔"), (3 / 4, "¾"), (7 / 8, "⅞"), (1, ""),
)
# unit id: (one, many), in the order household equivalents are listed.
HOUSEHOLD = {
    "tsp": ("teaspoon", "teaspoons"),
    "tbsp": ("tablespoon", "tablespoons"),
    "dsp": ("dessertspoon", "dessertspoons"),
    "cup": ("cup", "cups"),
    "us_cup": ("US cup", "US cups"),
    "fl_oz": ("fluid ounce", "fluid ounces"),
}
METRIC = {"g", "kg", "mg", "ml", "l"}
METRIC_HOUSEHOLD = {"tsp", "tbsp", "dsp", "hdsp", "cup"}
COOKED = re.compile(r"\bcooked\b", re.IGNORECASE | re.ASCII)
COOKED_NAME = re.compile(
    r"(cooked|boiled|steamed|porridge|nsima|stew|fried|roasted|baked|soup|sauce)", re.IGNORECASE
)
NOTE = (
    "Nutrients are for the amount asked for, scaled from the per-100g values. 'cup' is the "
    "250 ml metric household cup; use 'us cup' for 240 ml. GET /measures lists every unit and "
    "its source."
)
NO_DENSITY_ASSUMED = (
    "This food has no cup or spoon serving on file, so 1 g/ml (water-like) was assumed to turn "
    "the volume into grams. Treat the grams as a rough estimate for dense or airy foods."
)
NO_DENSITY_LEFT_OUT = (
    "This food has no cup or spoon serving on file, so spoon and cup equivalents are left out "
    "rather than guessed. Its own servings are listed under household.servings."
)


def _plain(value):
    return int(value) if isinstance(value, float) and value.is_integer() else value


def _round(value, places=2):
    scale = 10**places
    if value is None or not math.isfinite(value * scale):
        return None
    return _plain(math.floor(value * scale + 0.5) / scale)


def _quantity_text(value):
    if value is None or not math.isfinite(value):
        return None
    if value < 0.1:
        return str(_round(value, 2))
    if value >= 10:
        return str(_round(value, 1))
    whole = math.floor(value)
    part = value - whole
    hit = next((f for f in FRACTIONS if abs(part - f[0]) < 0.04), None)
    if not hit:
        return str(_round(value, 2 if value < 1 else 1))
    if hit[0] == 1:
        return str(whole + 1)
    if hit[0] == 0:
        return "0" if whole == 0 else str(whole)
    return f"{whole or ''}{hit[1]}"


def _system(unit_id):
    if unit_id in METRIC:
        return "metric"
    if unit_id in METRIC_HOUSEHOLD:
        return "metric_household"
    return "portion_scoop" if unit_id.startswith("scoop_") else "us_customary"


def _volume_density(servings, unit):
    """(g per ml, serving label or None) used to turn this volume unit into grams."""
    for serving in servings:
        if serving["source"] == "reference":
            continue
        volume = measures.serving_volume(serving["label"])
        if volume and volume["unit"] == unit["id"] and serving["grams"] > 0:
            return serving["grams"] / volume["ml"], serving["label"]
    return measures._density(servings) or (1, None)


def _describe(grams, servings, density):
    ml = grams / density if density and density > 0 else None
    own = []
    for serving in servings:
        label = serving["label"]
        plain_mass = measures.PLAIN_MASS.fullmatch(label)
        if serving["source"] == "reference" or not serving["grams"] > 0 or plain_mass:
            continue
        count = grams / serving["grams"]
        own.append({"label": label, "source": serving["source"],
                    "grams_per_serving": _plain(serving["grams"]), "quantity": _round(count),
                    "display_quantity": _quantity_text(count)})
    volume = None
    if ml is not None:
        every = []
        for unit_id, (one, many) in HOUSEHOLD.items():
            count = ml / measures.find_unit(unit_id)["amount"]
            name = one if abs(count - 1) < 1e-9 else many
            every.append({"unit": unit_id, "label": name, "quantity": _round(count),
                          "display": f"{_quantity_text(count)} {name}"})
        pick = "cup" if ml >= 125 else "tbsp" if ml >= 15 else "tsp"
        volume = {"suggested": next(e for e in every if e["unit"] == pick), "all": every}
    standard = {
        "grams": _round(grams),
        "kilograms": _round(grams / 1000, 3),
        "milliliters": _round(ml),
        "other_weight_units": [
            {"unit": "kg", "quantity": _round(grams / 1000, 3)},
            {"unit": "oz", "quantity": _round(grams / 28.35)},
            {"unit": "lb", "quantity": _round(grams / 453.6, 3)},
        ],
    }
    return standard, {"servings": own, "volume": volume}


def _find(store, food_id, name):
    """(food, matched source, other matches), or (None, None, [])."""
    if food_id is not None:
        food = store.by_id(food_id)
        return food, "food_id", []
    rows = store.named_like(name, MATCH_WIDTH)
    if rows:
        query = name.strip().lower()
        best = next(
            (r for r in rows if (r.get("food_name") or "").strip().lower() == query), None
        ) or matching.score_candidates(rows, name)[0][2]
        others = [{"id": r.get("id"), "food_name": r.get("food_name")}
                  for r in rows if r.get("id") != best.get("id")]
        return best, "local", others[:5]

    def fetch(term, width):
        return store.fuzzy(term, width, MIN_SIMILARITY, "")

    ranked = matching.search_ranked(fetch, name, FUZZY_RESULTS)
    if not ranked:
        return None, None, []
    food = dict(ranked[0])
    if food.get("energy_kcal") is None:
        food["energy_kcal"] = food.get("kcal")
    return food, "local_fuzzy", []


def _error(message, status=400):
    return status, {"status": "error", "message": message}


def run(store, params, food_id=None):
    """(HTTP status, body). `params` are the query parameters; `food_id` comes from the path."""
    if food_id is None:
        food_id = params.get("id")
    q = (params.get("q") or params.get("food") or "").strip()
    if food_id is None and not q:
        return _error("Provide 'q' (food name) or 'id'")
    if food_id is not None and not re.fullmatch("[0-9]+", str(food_id)):
        return _error(f"Invalid food ID '{food_id}' — must be a positive integer")
    raw = params.get("amount")
    amount = 1 if raw is None or raw == "" else measures.parse_quantity(raw)
    if amount is None or not amount > 0 or not math.isfinite(amount):
        return _error("'amount' must be a positive number, e.g. 2, 0.5, 1/2 or 1 1/2")
    unit_raw = (params.get("unit") or "g").strip()

    food, source, others = _find(store, food_id, q)
    if not food:
        return _error("Food not found", 404)

    servings = measures.serving_sizes(food)
    grams, how = measures.to_grams(food, amount, unit_raw)
    if grams is None:
        return _error(how, 422)
    used = measures.find_unit(unit_raw or "g")
    density = basis = None
    assumed = False
    if used and used["kind"] == "volume":
        density, basis = _volume_density(servings, used)
        assumed = basis is None
    if density is None:
        found = measures._density(servings)
        if found:
            density, basis = found
    standard, household = _describe(grams, servings, density)

    nutrients = {}
    for field in SCALE_FIELDS:
        value = food.get(field)
        if value is not None and value != "":
            number = measures._number(value)
            nutrients[field] = None if number is None else _round(number * (grams / 100))

    unit = measures.find_unit(unit_raw)
    kind = ("food_specific_serving" if not unit
            else "standard_weight" if unit["kind"] == "mass"
            else "household_volume" if unit["household"] else "standard_volume")
    assumptions = []
    if assumed:
        assumptions.append(NO_DENSITY_ASSUMED)
    if density is None:
        assumptions.append(NO_DENSITY_LEFT_OUT)
    name = food.get("food_name") or food.get("product_name") or q
    warnings = []
    if basis and COOKED.search(basis) and not COOKED_NAME.search(str(name or "")):
        warnings.append(
            f"The cup/spoon serving used here is for a cooked food ('{basis}') but this food is "
            f"listed as '{name}'. If it is raw, soaked or dry, a cup weighs differently: check "
            "the grams, or ask with weight (g) instead."
        )
    if others:
        warnings.append(
            f"'{q}' matched more than one food; this used '{food.get('food_name')}'. Repeat with "
            "id=<id> (see food.other_matches) for a different one."
        )
    data = {
        "food": {"id": food.get("id"), "food_name": name or None, "matched_source": source,
                 "other_matches": others},
        "input": {"amount": _plain(amount), "unit": unit_raw,
                  "unit_id": unit["id"] if unit else None, "kind": kind,
                  "system": _system(unit["id"]) if unit else None, "how_converted": how},
        "standard": standard,
        "household": household,
        "density_g_per_ml": None if density is None else _round(density),
        "density_basis": basis,
        "nutrients": nutrients,
        "assumptions": assumptions,
        "warnings": warnings,
    }
    return 200, {"status": "success", "message": "Standard and household measures for this amount",
                 "note": NOTE, "data": data}
