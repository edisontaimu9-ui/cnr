"""Recipes, meal analysis and free-text ingredient parsing, ported from chakudya-api. Pure.

handleRecipesCalculate, handleMealsAnalyze and handleIngredientsParse in src/index.js.
tests/fixtures/meals.json holds the JavaScript's answers.

The text parser here is the old API's rule-based one. ai/ingredients.py asks the model first.

A partial carbohydrate, sodium or potassium total never reads as "appropriate".

Deliberate differences:
- Allergens are searched for in the name the caller typed as well as the matched food's name,
  so a looser food match cannot hide one.
- A blank, boolean or non-numeric `age` counts as not given (the JavaScript read "" as 0).
"""

import math
import re

from cnr_api.clinical import dietary, measures, muac
from cnr_api.clinical.biochemistry import _number, _plain
from cnr_api.clinical.dietary import _round
from cnr_api.foods import label

FIELDS = label.SCALE_FIELDS
INGREDIENTS_REQUIRED = ("'ingredients' array is required — each item: {food_name or food_id, "
                        "quantity, unit?}")

# Institute of Medicine acceptable macronutrient ranges for adults, percent of energy.
AMDR_ADULT = {"protein": (10, 35), "carbs": (45, 65), "fat": (20, 35)}

ALLERGEN_KEYWORDS = {
    "peanut": "peanut peanuts groundnut groundnuts",
    "tree_nut": "cashew almond walnut pecan pistachio hazelnut macadamia",
    "dairy": "milk cheese yogurt yoghurt butter cream whey casein ghee",
    "egg": "egg eggs mayonnaise",
    "soy": "soy soya soybean tofu",
    "wheat_gluten": "wheat flour bread pasta macaroni semolina barley rye gluten",
    "fish": "fish tuna salmon sardine chambo usipa kapenta mackerel tilapia",
    "shellfish": "shrimp prawn crab lobster crayfish mussel oyster clam squid calamari",
    "sesame": "sesame tahini",
}


def _ingredient_list(payload):
    items = payload.get("ingredients") if isinstance(payload, dict) else None
    if not isinstance(items, list) or not items:
        raise muac.InputError(INGREDIENTS_REQUIRED)
    return items


def _round2(value):
    return _plain(_round(value, 2))


def _age(value):
    if isinstance(value, bool) or (isinstance(value, str) and not value.strip()):
        return None
    return _number(value)


def _positive(value):
    number = _number(value)
    return number if number is not None and math.isfinite(number) and number > 0 else None


def _tidy(ingredient):
    return {**ingredient, "grams": _plain(ingredient["grams"]),
            "nutrients": {k: None if v is None else _plain(v)
                          for k, v in ingredient["nutrients"].items()}}


def _totals(resolved):
    out = {}
    for field in FIELDS:
        total = None
        for ingredient in resolved:  # not sum(): JavaScript adds left to right
            value = ingredient["nutrients"].get(field)
            if value is not None:
                total = (total or 0) + value
        if total is not None:
            out[field] = _round2(total)
    return out


def _grams(resolved):
    total = 0
    for ingredient in resolved:
        total += ingredient["grams"]
    return total


def recipe(payload, resolve):
    """`resolve(items)` gives (resolved, unresolved), as clinical/resolve.py does."""
    items = _ingredient_list(payload)
    servings = _positive(payload.get("servings")) or 1
    resolved, unresolved = resolve(items)
    totals, grams = _totals(resolved), _grams(resolved)
    per_serving = {k: _round2(v / servings) for k, v in totals.items()}
    serving_grams = _round2(grams / servings)
    serving = {"nutrients": per_serving, "grams": serving_grams, "source": None,
               "label": f"1 serving ({serving_grams}g)"}
    return {
        "servings": _plain(servings),
        "total_grams": _round2(grams),
        "grams_per_serving": serving_grams,
        "total_nutrients": totals,
        "nutrients_per_serving": per_serving,
        "nutrition_label": label.build(serving, None, {}),
        "ingredients": [_tidy(i) for i in resolved],
        "unresolved_ingredients": unresolved,
    }


# Meal-level screening flags. Cut-offs and wording are the old API's.

def _level(value, caution, avoid):
    if value is None:
        return None
    return "avoid" if value >= avoid else "caution" if value >= caution else "appropriate"


def _partial(meal, field):
    """True when an ingredient did not resolve or has no value for the field."""
    return bool(meal["unresolved"]) or any(
        i["nutrients"].get(field) is None for i in meal["resolved"])


def _screen(level, partial):
    """A partial total can show a meal is too high, never that it is fine."""
    return None if partial and level == "appropriate" else level


def _diabetes(meal):
    carbs, fiber = meal["totals"].get("carbs_g"), meal["totals"].get("fiber_g")
    partial = _partial(meal, "carbs_g")
    level, reasons = _screen(_level(carbs, 60, 75), partial), []
    if level is None:
        reasons.append("Carbohydrate content unknown for one or more ingredients — flag is "
                       "incomplete.")
    else:
        reasons.append(f"Meal carries {carbs}g carbohydrate (a common per-meal starting target is "
                       "~45-60g — adjust to the individual's own carb-counting plan).")
        if partial:
            reasons.append("Some ingredients have no carbohydrate value, so the true total is "
                           "higher.")
        elif fiber is not None and carbs > 0:
            reasons.append(
                f"Low fiber relative to carbs ({fiber}g) — refined-carb meals raise blood glucose "
                "faster; pairing with more fiber or protein slows the rise."
                if fiber / carbs < 0.1 else
                f"Fiber-to-carb ratio is reasonable ({fiber}g fiber), which helps blunt the "
                "glycemic response.")
    return level, reasons, (
        "Screening only — carb totals don't capture glycemic index/load or the individual's own "
        "carb-counting target. Confirm against the patient's prescribed plan.")


def _hypertension(meal):
    sodium, potassium = meal["totals"].get("sodium_mg"), meal["totals"].get("potassium_mg")
    partial = _partial(meal, "sodium_mg")
    level, reasons = _screen(_level(sodium, 400, 700), partial), []
    reasons.append(
        "Sodium content unknown for one or more ingredients — flag is incomplete." if level is None
        else f"Meal carries {sodium}mg sodium (DASH guidance targets 1500-2300mg/day total).")
    if level is not None and partial:
        reasons.append("Some ingredients have no sodium value, so the true total is higher.")
    if potassium is not None:
        reasons.append(f"{potassium}mg potassium — DASH favors potassium-rich meals (fruit, "
                       "vegetables, legumes) alongside the sodium limit.")
    return level, reasons, (
        "Sodium-focused DASH screening — doesn't account for a clinician-set sodium limit "
        "stricter than DASH, or potassium-sparing diuretics, where high-potassium meals need "
        "their own caution.")


def _kidney(meal):
    totals = meal["totals"]
    potassium, sodium = totals.get("potassium_mg"), totals.get("sodium_mg")
    protein = totals.get("protein_g")
    levels = [_level(potassium, 700, 1000), _level(sodium, 400, 700)]
    worst = next((w for w in ("avoid", "caution", "appropriate") if w in levels), None)
    partial = _partial(meal, "potassium_mg") or _partial(meal, "sodium_mg")
    worst = _screen(worst, partial)
    reasons = [
        f"{potassium}mg potassium (conservative CKD limits often run 2000-3000mg/day total, "
        "stage-dependent)." if potassium is not None
        else "Potassium content unknown for one or more ingredients — flag is incomplete."]
    if sodium is not None:
        reasons.append(f"{sodium}mg sodium.")
    if partial:
        reasons.append("Some ingredients have no potassium or sodium value, so the true totals "
                       "are higher and the flag may be incomplete.")
    if protein is not None and protein > 30:
        reasons.append(f"{protein}g protein is high for a single meal on a protein-restricted CKD "
                       "diet (typical restriction: 0.6-0.8g/kg/day) — check against the "
                       "patient's prescribed protein target.")
    reasons.append("Phosphorus isn't tracked in the local food data — cross-check against the "
                   "renal exchange list for phosphorus-specific guidance.")
    return worst, reasons, (
        "Non-dialysis conservative-management screening (potassium/sodium/protein only, no "
        "phosphorus). Dialysis patients have different, often opposite, fluid/potassium/protein "
        "targets — always confirm against the patient's stage and dialysis status.")


RANK = {"very_low": 0, "low": 1, "good": 2}


def _adequacy(totals, stage, keys):
    """(lowest level, reasons): the meal against a third of each daily RDA or AI."""
    values = dietary.VALUES.get(stage["code"], {})
    reasons, levels = [], []
    for key in keys:
        meta = dietary.NUTRIENTS.get(key, {})
        entry = values.get(key) or {}
        target = entry.get("rda") if entry.get("rda") is not None else entry.get("ai")
        name, unit = meta.get("label") or key, meta.get("unit") or ""
        if target is None:
            reasons.append(f"No RDA/AI established for {name} at this life stage — skipped.")
            continue
        amount = totals.get(key) or 0
        percent = _round2(amount / (target / 3) * 100)
        levels.append("good" if percent >= 80 else "low" if percent >= 40 else "very_low")
        reasons.append(f"{name}: {_plain(amount)}{unit.replace('/d', '', 1)} — {percent}% of a "
                       f"per-meal share of the {stage['label']} target ({_plain(target)}{unit} ÷ "
                       "3 meals/day).")
    return min(levels, key=RANK.get, default=None), reasons


def _pregnancy(meal):
    assumed = meal["age"] is None
    age = 24 if assumed else meal["age"]
    stage = dietary.life_stage(age, "female", "pregnancy") if age >= 0 else None
    if not stage:
        return None, [(f"Could not resolve a pregnancy DRI life stage for age {_plain(age)} — "
                      "pregnancy DRI values are only defined from age 14 up.")], (
            "Pass 'age' (14+) in the request body for an age-matched life stage.")
    level, reasons = _adequacy(meal["totals"], stage,
                               ("iron_mg", "folate_mcg", "calcium_mg", "protein_g"))
    if assumed:
        reasons.insert(0, f"No 'age' supplied — assumed {age} ({stage['label']}); pass 'age' for "
                          "a precise match.")
    return level, reasons, (
        "Screens this one meal's contribution toward iron/folate/calcium/protein needs in "
        "pregnancy, evenly split across 3 meals/day — a single low-scoring meal isn't itself a "
        "problem if the rest of the day makes up for it, and this doesn't account for prenatal "
        "vitamin supplementation, which covers most of the gap in practice.")


def _paediatric(meal):
    age, sex = meal["age"], meal["sex"]
    if age is None:
        return None, [("'age' is required for paediatric screening — nutrient needs vary hugely "
                      "between a toddler and a teenager.")], (
            "Pass 'age' (years) — and 'sex' ('male'/'female') for age 9 and up — in the request "
            "body.")
    if age >= 18:
        return None, [(f"Paediatric screening covers ages under 18 — for age {_plain(age)}, use "
                      "GET/POST /dri directly for adult reference values.")], (
            "Not applicable at this age.")
    stage = dietary.life_stage(age, sex, "normal") if age >= 0 else None
    if not stage:
        named = f", sex {sex}" if sex else ""
        return None, [(f"Could not resolve a life stage for age {_plain(age)}{named} — for ages 9 "
                      "and up, 'sex' ('male' or 'female') is required.")], (
            "Pass 'sex' in the request body.")
    level, reasons = _adequacy(meal["totals"], stage,
                               ("protein_g", "iron_mg", "calcium_mg", "vitd_mcg"))
    return level, reasons, (
        f"Screens this one meal against {stage['label']} targets (protein/iron/calcium/vitamin "
        "D), evenly split across 3 meals/day — younger children often eat smaller, more frequent "
        "meals plus snacks, so treat this as a rough share rather than a strict per-meal rule.")


def _anaemia(meal):
    totals = meal["totals"]
    assumed_sex = not meal["sex"]
    sex = "male" if meal["sex"] == "male" else "female"
    assumed_age = meal["age"] is None
    age = 30 if assumed_age else meal["age"]
    stage = (dietary.life_stage(age, sex, "normal") if age >= 0 else None) \
        or dietary.life_stage(30, sex, "normal")
    level, reasons = _adequacy(totals, stage, ("iron_mg", "vitb12_mcg", "folate_mcg"))
    assumed = []
    if assumed_sex:
        assumed.append("No 'sex' supplied — assumed female (higher iron requirement).")
    if assumed_age:
        assumed.append(f"No 'age' supplied — assumed {age} ({stage['label']}).")
    if assumed:
        reasons.insert(0, " ".join(assumed))
    vitc, iron = totals.get("vitc_mg"), totals.get("iron_mg")
    if iron is not None and iron > 0:
        reasons.append(
            f"{vitc}mg vitamin C alongside the iron helps non-heme iron absorption."
            if vitc is not None and vitc >= 20 else
            "No meaningful vitamin C in this meal — pairing iron-rich foods with a vitamin-C "
            "source (citrus, tomato, etc.) improves non-heme iron absorption.")
    return level, reasons, (
        "Anaemia has multiple causes (iron deficiency is the most diet-modifiable, but "
        "B12/folate deficiency, chronic disease, and other non-dietary causes also apply) — this "
        "only screens one meal's iron/B12/folate contribution against standard adult DRI "
        "values. Not a diagnosis, and doesn't replace a CBC/ferritin workup.")


def _allergy(meal):
    """By name only. Unresolved ingredients are searched too."""
    named = [(item["food_name"], item["typed"], item["food_name"]) for item in meal["resolved"]]
    for item in meal["unresolved"]:
        given = item["input"] if isinstance(item["input"], dict) else {}
        name = given.get("food_name") or given.get("food_id")
        if name:
            named.append((name, None, (f"{name} (unresolved — nutrient data unavailable, "
                                      "matched by name only)")))
    results = []
    for allergen in meal["allergens"]:
        words = ALLERGEN_KEYWORDS[allergen].split()

        def has(name, words=words):
            return bool(name) and any(w in str(name).lower() for w in words)

        matched = []
        for name, typed, shown in named:
            if has(name):
                matched.append(shown)
            elif has(typed):
                matched.append(f"{shown} (entered as '{typed}')")
        results.append({"allergen": allergen, "detected": bool(matched),
                        "matched_ingredients": matched})
    reasons = [
        f"{r['allergen']}: detected in {', '.join(str(m) for m in r['matched_ingredients'])}."
        if r["detected"] else
        f"{r['allergen']}: not detected by name in this meal's ingredients."
        for r in results]
    if meal["unresolved"]:
        reasons.append(f"{len(meal['unresolved'])} ingredient(s) didn't resolve to a nutrient "
                       "match but were still checked by name for allergens.")
    return "avoid" if any(r["detected"] for r in results) else "appropriate", reasons, (
        "Name-based keyword matching against ingredient names only — not a verified allergen "
        "database. Can't catch hidden allergens inside composite/packaged products, "
        "cross-contamination, or allergens outside the tracked list. Always check the product "
        "label directly for packaged foods.")


EVALUATORS = {
    "diabetes": _diabetes, "hypertension": _hypertension, "kidney_disease": _kidney,
    "pregnancy": _pregnancy, "paediatric": _paediatric, "anaemia": _anaemia,
    "food_allergy": _allergy,
}


def _conditions(payload):
    if "conditions" not in payload:
        return [], []
    wanted = payload["conditions"]
    if not isinstance(wanted, list):
        raise muac.InputError("'conditions' must be an array of condition names")
    unknown = [str(c) for c in wanted if not isinstance(c, str) or c not in EVALUATORS]
    if unknown:
        raise muac.InputError(f"Unknown condition(s): {', '.join(unknown)} — supported: "
                              f"{', '.join(EVALUATORS)}")
    wanted = list(dict.fromkeys(wanted))
    if "food_allergy" not in wanted:
        return wanted, []
    allergens = payload.get("allergens")
    supported = ", ".join(ALLERGEN_KEYWORDS)
    if not isinstance(allergens, list) or not allergens:
        raise muac.InputError("'allergens' array is required when 'conditions' includes "
                              f"'food_allergy' — supported: {supported}")
    unknown = [str(a) for a in allergens if not isinstance(a, str) or a not in ALLERGEN_KEYWORDS]
    if unknown:
        raise muac.InputError(f"Unknown allergen(s): {', '.join(unknown)} — supported: "
                              f"{supported}")
    return wanted, allergens


def analyze(payload, resolve):
    items = _ingredient_list(payload)
    conditions, allergens = _conditions(payload)
    # One at a time, so each match keeps the name the caller typed.
    resolved, typed, unresolved = [], [], []
    for item in items:
        found, missed = resolve([item])
        resolved += found
        unresolved += missed
        typed += [item.get("food_name") if isinstance(item, dict) else None for _ in found]
    totals = _totals(resolved)

    kcal = {"protein": (totals.get("protein_g") or 0) * 4,
            "carbs": (totals.get("carbs_g") or 0) * 4,
            "fat": (totals.get("fat_g") or 0) * 9}
    whole = kcal["protein"] + kcal["carbs"] + kcal["fat"]
    percent = {k: _round2(v / whole * 100) if whole > 0 else None for k, v in kcal.items()}
    within = {k: None if percent[k] is None else low <= percent[k] <= high
              for k, (low, high) in AMDR_ADULT.items()}
    present = list(dict.fromkeys(i["category"] for i in resolved if i["category"]))

    result = {
        "meal_type": payload.get("meal_type") or None,
        "total_grams": _round2(_grams(resolved)),
        "total_nutrients": totals,
        "macronutrient_breakdown": {
            **{f"kcal_from_{k}": _round2(v) for k, v in kcal.items()},
            **{f"percent_kcal_from_{k}": v for k, v in percent.items()},
            "within_amdr_adult_reference": within,
        },
        "food_groups_present": present,
        "food_groups_missing": [g for g in dietary.CORE_FOOD_GROUPS if g not in present],
        "ingredients": [_tidy(i) for i in resolved],
        "unresolved_ingredients": unresolved,
    }

    targets = payload.get("daily_targets")
    if isinstance(targets, dict):
        comparison = {}
        for field in ("kcal", "protein_g", "carbs_g", "fat_g"):
            target = _positive(targets.get(field))
            if target:
                consumed = totals.get(field) or 0
                comparison[field] = {"consumed": consumed, "target": _plain(target),
                                     "percent_of_target": _round2(consumed / target * 100)}
        if comparison:
            result["daily_target_comparison"] = comparison

    if conditions:
        meal = {
            "totals": totals,
            "resolved": [{"food_name": i["food_name"], "typed": t, "nutrients": i["nutrients"]}
                         for i, t in zip(resolved, typed, strict=True)],
            "unresolved": unresolved,
            "age": _age(payload.get("age")),
            "sex": payload.get("sex"),
            "allergens": allergens,
        }
        flags = []
        for condition in conditions:
            flag, reasons, note = EVALUATORS[condition](meal)
            flags.append({"condition": condition, "flag": flag, "reasons": reasons, "note": note})
        result["clinical_flags"] = flags
    return result


# Free text such as "2 eggs, 1 cup rice and ½ avocado".

UNIT_WORDS = {
    *measures.UNITS, *(s for table in (measures.MASS, measures.VOLUME)
                       for unit, (_, _, spellings) in table.items() for s in (unit, *spellings)),
    *measures.COUNT_UNIT_GRAMS, "serving", "servings", "piece", "pieces",
}
FRACTIONS = {**measures.FRACTIONS, "⅐": 1 / 7, "⅑": 1 / 9, "⅒": 0.1}
_GLYPHS = "".join(FRACTIONS)
SPLIT = re.compile(r",|\n|;|(?:\s+and\s+)|&", re.IGNORECASE)
QUANTITY = re.compile(
    rf"^([0-9]+\s+[0-9]+\s*/\s*[0-9]+|[0-9]+\s*/\s*[0-9]+|[0-9]+(?:\.[0-9]+)?\s*[{_GLYPHS}]|"
    rf"[{_GLYPHS}]|[0-9]+(?:\.[0-9]+)?)")


def _token(text):
    """One quantity token to a number, or None."""
    if text in FRACTIONS:
        return FRACTIONS[text]
    if text[-1] in FRACTIONS:
        head = text[:-1].strip()
        return int(head) + FRACTIONS[text[-1]] if head.isdigit() else None
    if "/" in text:
        left, below = (part.strip() for part in text.split("/", 1))
        *whole, above = left.split()
        if not float(below):
            return None
        return float(whole[0] if whole else 0) + float(above) / float(below)
    return float(text)


def _phrase(phrase):
    text = phrase.strip()
    match = QUANTITY.match(text)
    if not match:
        return None
    quantity = _token(match[1])
    if quantity is None or not math.isfinite(quantity) or quantity <= 0:
        return None
    rest, unit = text[match.end():].strip(), None
    ounce = re.match(r"fl\.?\s*oz(?![A-Za-z0-9_])\.?", rest, re.IGNORECASE)
    if ounce:
        unit, rest = "fl_oz", rest[ounce.end():].strip()
    else:
        word = re.match(r"([a-zA-Z]+)(?![A-Za-z0-9_])\.?", rest)
        if word and word[1].lower() in UNIT_WORDS:
            unit, rest = word[1].lower(), rest[word.end():].strip()
    rest = re.sub(r"^of\s+", "", rest, flags=re.IGNORECASE).strip()
    if not rest:
        return None
    return {"food_name": rest, "quantity": _plain(quantity), "unit": unit or "serving"}


def parse(payload, read=None):
    """(message or None, data). `read(text)` may give a better list; if it gives nothing, the
    rules are used, which drop phrases with no leading quantity."""
    text = payload.get("text") if isinstance(payload, dict) else None
    text = text.strip() if isinstance(text, str) else ""
    if not text:
        raise muac.InputError("'text' is required, e.g. \"2 eggs, 1 cup rice, 100g chicken and "
                              "½ avocado\"")
    found = (read(text) if read else None) or [
        p for p in (_phrase(s) for s in SPLIT.split(text)) if p]
    if not found:
        return ("No ingredients could be identified in that text — try a simpler format like "
                "'2 eggs, 1 cup rice'"), {"text": text, "ingredients": []}
    return None, {"text": text, "ingredients": found, "count": len(found)}
