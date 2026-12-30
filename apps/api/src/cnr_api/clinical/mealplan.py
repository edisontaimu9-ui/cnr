"""Meal plan generator, ported from chakudya-api src/mealPlan.js. No database, no network.

Foods that are eaten as listed are sorted into roles, each day is built from Malawian meal
patterns, and portions in grams are then adjusted toward the targets. A planning aid, not a
prescription.
"""

import datetime
import functools
import math
import re
import sys

from cnr_api.clinical import energy as energy_engine
from cnr_api.clinical import muac
from cnr_api.clinical.mealplan_context import (
    ASK_THE_PERSON,
    CULTURE_NOTES,
    DIETARY_RULES,
    MEAL_LABELS,
    MONTH_NAMES,
    REGIONS,
    SEASONAL_RULES,
    STAPLE_PATTERNS,
    STAPLE_PREFERENCES,
    WEEKDAYS,
    availability,
    local_name,
    parse_month,
    season_of_month,
)

FOOD_COLUMNS = (
    "id", "food_name", "category", "kcal", "protein_g", "carbs_g", "fat_g", "fiber_g", "iron_mg",
    "zinc_mg", "calcium_mg", "vita_rae_mcg", "vitc_mg", "folate_mcg", "vitb12_mcg",
    "potassium_mg", "sodium_mg", "phosphorus_mg",
)
NUTRIENTS = list(FOOD_COLUMNS[3:])
MACROS = {"kcal", "protein_g", "carbs_g", "fat_g"}

DISCLAIMER = (
    "A planning aid built from the Malawi Food Composition Table and published reference values. "
    "It is not a prescription: a dietitian or clinician must adjust it for any medical condition, "
    "allergy or medicine. Portions are estimates in grams."
)


class Refused(Exception):
    """The request cannot be planned; the message says why."""


# Numbers, rounded and written the way the old API did.

def _round_half_up(value):
    return math.floor(value + 0.5)


def _round(value, places=0):
    factor = 10**places
    return _plain(math.floor((value + sys.float_info.epsilon) * factor + 0.5) / factor)


def _plain(value):
    return int(value) if isinstance(value, float) and value.is_integer() else value


def _tidy(value):
    """Whole numbers lose their ".0" everywhere in the answer, as in JSON from JavaScript."""
    if isinstance(value, dict):
        return {key: _tidy(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_tidy(item) for item in value]
    return _plain(value)


def _js(value):
    """A value as JavaScript's String() writes it."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return ",".join("" if item is None else _js(item) for item in value)
    if isinstance(value, dict):
        return "[object Object]"
    return str(_plain(value))


def _num(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value if math.isfinite(value) else None
    if isinstance(value, str) and value.strip():
        number = muac._number(value)
        return number if math.isfinite(number) else None
    return None


def _clamp(value, low, high):
    return min(high, max(low, value))


def _row_value(row, key):
    if key == "kcal":
        kcal = row.get("kcal")
        return _num(row.get("energy_kcal") if kcal is None else kcal)
    return _num(row.get(key))


# Roles

ROLES = [
    "nsima", "porridge", "root", "grain", "baked", "legume", "fish", "meat", "egg", "milk", "nut",
    "veg", "fruit", "oil",
]

LIMITS = {
    "nsima": (100, 700), "porridge": (150, 500), "root": (80, 450), "grain": (80, 350),
    "baked": (30, 200), "legume": (40, 250), "fish": (30, 150), "meat": (30, 150),
    "egg": (50, 150), "milk": (100, 400), "nut": (10, 80), "veg": (50, 250), "fruit": (60, 300),
    "oil": (3, 30),
}
GROUP_OF = {
    "nsima": "Staples", "porridge": "Staples", "root": "Staples", "grain": "Staples",
    "baked": "Staples", "legume": "Legumes", "fish": "Protein", "meat": "Protein",
    "egg": "Protein", "milk": "Dairy", "nut": "Nuts and seeds", "veg": "Vegetables",
    "fruit": "Fruits", "oil": "Fats and oils",
}
HOUSEHOLD = {
    "nsima": ("chipande", 175), "porridge": ("cup (chikombe)", 250), "grain": ("cup", 150),
    "legume": ("cup", 170), "egg": ("egg", 50), "milk": ("cup", 250), "nut": ("tablespoon", 15),
    "oil": ("tablespoon", 15), "root": ("medium piece", 150),
}


def _re(pattern):
    return re.compile(pattern, re.ASCII | re.IGNORECASE)


READY = _re(
    r"\b(boiled|cooked|stewed|fried|roasted|steamed|baked|grilled|smoked|scrambled|omelette|bread|"
    r"fritters?|scones?|cake|mandazi|doughnut|samosa|chapati|pancake|zitumbuwa|biscuit)\b")
NOT_READY = _re(
    r"\b(raw|uncooked|powder|flour|meal|juice|jam|syrup|canned|concentrate|formula|infant|baby|"
    r"breast)\b")
FISH = _re(
    r"\b(fish|usipa|kapenta|chambo|mlamba|kampango|utaka|ncheni|tilapia|catfish|sardine|mbaba|"
    r"bonya|matemba|mpasa)\b")
LEGUME = _re(
    r"\b(beans?|cowpeas?|pigeon peas?|chickpeas?|lentils?|soya|soy|bambara|peas|nyemba|khobwe|"
    r"nkhwanga)\b")
ROOT = _re(r"\b(cassava|sweet potato|irish potato|potatoes?|yam|cocoyam|plantain|kondowole)\b")
GRAIN = _re(r"\b(rice|maize|sorghum|millet|wheat|macaroni|spaghetti|pasta)\b")
BAKED = _re(
    r"\b(bread|scones?|cake|fritters?|mandazi|doughnut|samosa|biscuit|chapati|pancake|zitumbuwa)\b")


def classify_food(row):
    """The role a foods row plays in a meal, or None when it should not be used."""
    name = row.get("food_name")
    n = ("" if name is None else str(name)).lower()
    category = row.get("category")
    cat = ("" if category is None else str(category)).lower()

    def has(pattern, text=n):
        return re.search(pattern, text, re.ASCII) is not None

    def ready(base):
        return READY.search(n) is not None and NOT_READY.search(base) is None

    if not n or has(r"baby|infant", cat):
        return None
    base = re.sub(r"\bwith\b.*$", "", n, flags=re.ASCII)
    if has(r"\b(thick porridge|nsima)\b"):
        return "nsima"
    if has(r"\b(porridge|phala)\b"):
        return None if has(r"\b(raw|powder|dry)\b") else "porridge"
    if has(r"fats", cat) or has(r"\b(cooking oil|margarine)\b"):
        oil = has(r"\b(oil|margarine)\b") and not has(r"\b(fish|cod liver)\b")
        return "oil" if oil else None
    if has(r"^fruit", cat):
        return None if has(r"\b(dried|juice|jam|syrup|canned|powder|flour|concentrate)\b") else "fruit"
    if has(r"^\W*(groundnuts?|peanuts?|sesame|cashew|macadamia)\b"):
        return "nut" if has(r"\b(roasted|boiled|cooked|paste|butter)\b") else None
    if has(r"\b(milk|yoghurt|yogurt|chambiko)\b"):
        bad = r"\b(powder|formula|breast|infant|condensed|evaporated|flour)\b"
        return None if has(bad) else "milk"
    if has(r"\begg\b"):
        return "egg" if has(r"\b(boiled|fried|omelette|scrambled|cooked)\b") else None
    if has(r"^animal", cat):
        if not (READY.search(n) or has(r"\b(dried|sun-dried)\b")) or has(r"\b(raw|uncooked|powder)\b"):
            return None
        return "fish" if FISH.search(n) else "meat"
    if has(r"\b(leaves|leaf)\b"):
        cooked = READY.search(n) is not None or has(r"\bdried\b")
        return "veg" if cooked and not has(r"\b(raw|uncooked)\b") else None
    if has(r"^legume", cat) or LEGUME.search(n):
        return "legume" if ready(base) else None
    if BAKED.search(n):
        return None if has(r"\b(raw|uncooked|powder|mix)\b") else "baked"
    if ROOT.search(n):
        return "root" if ready(base) and has(r"^(staples|vegetables)", cat) else None
    if has(r"^vegetables", cat):
        return "veg" if ready(base) else None
    if GRAIN.search(n):
        return "grain" if ready(base) else None
    return None


def energy_consistent(row):
    """False when the stated energy does not match the food's own macronutrients."""
    kcal = _row_value(row, "kcal")
    p, c, f = (_num(row.get(key)) for key in ("protein_g", "carbs_g", "fat_g"))
    if kcal is None or p is None or f is None:
        return False
    if kcal < 30:
        return True
    fibre = _num(row.get("fiber_g"))
    atwater = 4 * p + 4 * (0 if c is None else c) + 9 * f + 2 * (0 if fibre is None else fibre)
    return abs(kcal - atwater) / kcal <= 0.35


def _norm(value):
    text = "" if value is None else str(value).lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", text)).strip()


def _id_order(food):
    number = _num(food["id"]) if not isinstance(food["id"], str) else _num(food["id"].strip())
    return (number if number is not None else 0, str(food["id"]))


def build_pool(rows, diet="omnivore", avoid=(), exclude_ids=(), rules=(), month=None,
               seasonal=False, staple=None):
    """The usable foods by role, with a count of what was dropped and why."""
    words = [w for w in (_norm(a) for a in avoid) if w]
    skip = {_js(i) for i in exclude_ids}
    active = [DIETARY_RULES[r] for r in rules if r in DIETARY_RULES]
    month = (month or None) if seasonal else None
    pool = {role: [] for role in ROLES}
    excluded = {"not_ready_or_unknown": 0, "energy_mismatch": 0, "diet_or_avoid": 0,
                "out_of_season": 0}
    seen = set()
    for row in rows if isinstance(rows, list) else []:
        role = classify_food(row)
        if not role:
            excluded["not_ready_or_unknown"] += 1
            continue
        if not energy_consistent(row):
            excluded["energy_mismatch"] += 1
            continue
        food_name = str(row.get("food_name"))
        name, lower = _norm(food_name), food_name.lower()
        diet_out = (diet != "omnivore" and role in ("fish", "meat")) or (
            diet == "vegan" and role in ("egg", "milk"))
        if (diet_out or any(r["re"].search(lower) for r in active) or _js(row.get("id")) in skip
                or any(w in name for w in words)):
            excluded["diet_or_avoid"] += 1
            continue
        av = availability(food_name, month) if month else None
        if av and av["status"] == "out_of_season":
            excluded["out_of_season"] += 1
            continue
        if row.get("id") in seen:
            continue
        seen.add(row.get("id"))
        pool[role].append({
            "id": row.get("id"),
            "name": re.sub(r"^\{+|\}+\*?\Z", "", food_name).strip(),
            "role": role,
            "leafy": re.search(r"\b(leaves|leaf)\b", food_name, re.ASCII | re.IGNORECASE) is not None,
            "avail": av["status"] if av else None,
            "peak": bool(av) and av["status"] == "peak",
            "per100": {key: _row_value(row, key) for key in NUTRIENTS},
        })
    # Cooking oil before margarine.
    pool["oil"].sort(key=lambda f: not re.search(r"\boil\b", f["name"], re.ASCII | re.IGNORECASE))
    for role in ROLES:
        if role != "oil":
            pool[role].sort(key=lambda f, veg=role == "veg": (
                not f["peak"], veg and not f["leafy"], *_id_order(f)))
    staple_found = None
    if staple in STAPLE_PATTERNS:
        matching = [f for f in pool["nsima"] if STAPLE_PATTERNS[staple].search(f["name"])]
        staple_found = bool(matching)
        if matching:
            pool["nsima"] = matching
    return {"pool": pool, "excluded": excluded, "staple_found": staple_found}


# Targets

DIETS = ["omnivore", "vegetarian", "vegan"]
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def _date_at(start, offset):
    """The date `offset` days after `start`. A day past the month's end rolls into the next."""
    year, month, day = (int(part) for part in start.split("-"))
    return datetime.date(year, month, 1) + datetime.timedelta(days=day - 1 + offset)


def _valid_date(text):
    if not isinstance(text, str) or not DATE.fullmatch(text):
        return False
    year, month, day = (int(part) for part in text.split("-"))
    return 1 <= year <= 9998 and 1 <= month <= 12 and 1 <= day <= 31


def _energy_target(body, warnings):
    if "energy_kcal" in body:
        energy = _num(body["energy_kcal"])
        if energy is None or not 800 <= energy <= 6000:
            raise Refused("'energy_kcal' must be a number from 800 to 6000")
        return energy, "supplied by the caller"
    if not any(key in body for key in ("sex", "weight_kg", "age_years")):
        raise Refused("Send energy_kcal, or the person's sex, age_years, weight_kg, height_cm and "
                      "pal_category so the energy target can be calculated")
    try:
        if energy_engine.present(body.get("activity_log")):
            raise muac.InputError("meal plans do not read 'activity_log'; send 'activities' "
                                  "instead")
        data = energy_engine.requirements(body)
    except muac.InputError as error:
        raise Refused(f"Could not work out an energy target ({error}). Send energy_kcal, or sex, "
                      "age_years, weight_kg, height_cm and pal_category.") from error
    chosen = data.get("recommended")
    if not chosen:
        raise Refused("Could not work out an energy target from these details. Send energy_kcal, "
                      "or add height_cm and pal_category.")
    warnings.extend(data.get("warnings") or [])
    return chosen["kcal"], f"energy engine ({chosen['id']}): {chosen['reason']}"


def parse_request(body, now=None):
    """Validates the request and works out the energy, protein, fat and carbohydrate targets."""
    if not isinstance(body, dict):
        raise Refused("body must be a JSON object")
    warnings, notes = [], []

    days = 7 if "days" not in body else _num(body["days"])
    if days is None or days != int(days) or not 1 <= days <= 7:
        raise Refused("'days' must be a whole number from 1 to 7")
    meals = 4 if "meals_per_day" not in body else _num(body["meals_per_day"])
    if meals not in (3, 4, 5):
        raise Refused("'meals_per_day' must be 3 (breakfast, lunch, dinner), 4 (adds an afternoon "
                      "snack) or 5 (adds a morning snack too)")
    days, meals = int(days), int(meals)
    diet = _js(body.get("diet", "omnivore")).lower()
    if diet not in DIETS:
        raise Refused(f"'diet' must be one of: {', '.join(DIETS)}")

    avoid = []
    if "avoid" in body:
        words = body["avoid"]
        if (not isinstance(words, list) or len(words) > 20
                or any(not isinstance(a, str) or not a.strip() or len(a) > 40 for a in words)):
            raise Refused("'avoid' must be a list of up to 20 food words, each up to 40 "
                          'characters, for example ["fish", "groundnut"]')
        avoid = [a.strip() for a in words]
    exclude_ids = []
    if "exclude_ids" in body:
        if not isinstance(body["exclude_ids"], list) or len(body["exclude_ids"]) > 100:
            raise Refused("'exclude_ids' must be a list of up to 100 food ids")
        exclude_ids = body["exclude_ids"]

    age_years = None
    if "age_years" in body:
        age_years = _num(body["age_years"])
    elif _num(body.get("age_months")) is not None:
        age_years = _num(body["age_months"]) / 12
    if age_years is not None and age_years < 2:
        raise Refused("This planner is for people aged 2 years and over. For infants and young "
                      "children use the paediatric endpoints (/paediatric/plan) and "
                      "breastfeeding and complementary feeding guidance.")

    energy, energy_source = _energy_target(body, warnings)
    if "energy_adjust_kcal" in body:
        adjust = _num(body["energy_adjust_kcal"])
        if adjust is None or not -1500 <= adjust <= 1500:
            raise Refused("'energy_adjust_kcal' must be a number from -1500 to 1500 (for example "
                          "-500 for gradual weight loss)")
        energy += adjust
        energy_source += f"; adjusted by {'+' if adjust > 0 else ''}{_js(adjust)} kcal"
        if energy < 800:
            raise Refused("After the adjustment the energy target is below 800 kcal/day, which "
                          "this planner will not build. Check the numbers with a dietitian.")
    energy = _round(energy)

    weight = _num(body["weight_kg"]) if "weight_kg" in body else None
    if "protein_g" in body:
        protein = _num(body["protein_g"])
        if protein is None or not 10 <= protein <= 400:
            raise Refused("'protein_g' must be a number from 10 to 400")
        protein_source = "supplied (g/day)"
    elif "protein_g_per_kg" in body:
        per_kg = _num(body["protein_g_per_kg"])
        if per_kg is None or not 0.3 <= per_kg <= 3:
            raise Refused("'protein_g_per_kg' must be a number from 0.3 to 3")
        if weight is None:
            raise Refused("'protein_g_per_kg' needs weight_kg")
        protein = per_kg * weight
        protein_source = f"{_js(per_kg)} g/kg x {_js(weight)} kg"
    else:
        pct = 15 if "protein_pct" not in body else _num(body["protein_pct"])
        if pct is None or not 8 <= pct <= 35:
            raise Refused("'protein_pct' must be a number from 8 to 35 (% of energy)")
        protein = (energy * pct) / 400
        protein_source = f"{_js(pct)}% of energy"
    protein_exact = protein
    protein = _round(protein, 1)
    if weight and age_years is not None and age_years >= 18 and protein / weight < 0.8:
        warnings.append(f"The protein target is {_js(_round(protein / weight, 2))} g/kg, below the "
                        "adult RDA of 0.8 g/kg.")

    fat_pct = 25 if "fat_pct" not in body else _num(body["fat_pct"])
    if fat_pct is None or not 15 <= fat_pct <= 40:
        raise Refused("'fat_pct' must be a number from 15 to 40 (% of energy)")
    fat_exact = (energy * fat_pct) / 900
    fat = _round(fat_exact, 1)
    carb_exact = (energy - protein_exact * 4 - fat_exact * 9) / 4
    carbs = _round(carb_exact, 1)
    share = _round((carb_exact * 400) / energy, 1) if energy > 0 else 0
    carbs_source = f"the rest of the energy ({_js(share)}%)"
    carb_mode = False
    if "carb_g_per_day" in body:
        value = _num(body["carb_g_per_day"])
        if value is None or not 30 <= value <= 800:
            raise Refused("'carb_g_per_day' must be a number from 30 to 800")
        carb_mode, carbs, carbs_source = True, _round(value, 1), "supplied (g/day)"
        implied = protein * 4 + fat * 9 + carbs * 4
        if abs(implied - energy) / energy > 0.1:
            notes.append(
                f"With {_js(carbs)} g of carbohydrate the day supplies about "
                f"{_js(_round(implied))} kcal against the {_js(energy)} kcal target. Carbohydrate "
                "is the target that is followed; the energy shown is what results.")
    if carbs < 0:
        raise Refused("The protein and fat targets leave no energy for carbohydrate. Lower "
                      "protein_pct or fat_pct.")

    limits = {}
    for key, column in (("max_sodium_mg", "sodium_mg"), ("max_potassium_mg", "potassium_mg"),
                        ("max_phosphorus_mg", "phosphorus_mg")):
        if key in body:
            value = _num(body[key])
            if value is None or not 0 < value <= 20000:
                raise Refused(f"'{key}' must be a positive number")
            limits[column] = value

    start_date = None
    if "start_date" in body:
        if not _valid_date(body["start_date"]):
            raise Refused("'start_date' must be a date like 2026-11-09")
        start_date = body["start_date"]
    month = None
    if start_date:
        month = int(start_date[5:7])
    elif "month" in body:
        month = parse_month(body["month"])
        if not month:
            raise Refused("'month' must be 1 to 12 or a month name such as November")
    elif now is not None:
        month = (now.astimezone(datetime.UTC) + datetime.timedelta(hours=2)).month  # Malawi time
    if "seasonal" in body and not isinstance(body["seasonal"], bool):
        raise Refused("'seasonal' must be true or false")
    seasonal_requested = body.get("seasonal") is not False
    region = None
    if "region" in body:
        region = _js(body["region"]).lower()
        if region not in REGIONS:
            raise Refused(f"'region' must be one of: {', '.join(REGIONS)}")
    staple, staple_source = None, None
    if "staple_preference" in body:
        preference = _js(body["staple_preference"]).lower()
        if preference not in STAPLE_PREFERENCES:
            raise Refused(f"'staple_preference' must be one of: {', '.join(STAPLE_PREFERENCES)}")
        staple = None if preference == "mixed" else preference
        staple_source = "supplied"
    elif region:
        staple = REGIONS[region]["staples"][0]
        staple_source = f"regional tendency ({region}); confirm with the person"
    rules = []
    if "dietary_rules" in body:
        sent = body["dietary_rules"]
        if not isinstance(sent, list) or any(_js(r).lower() not in DIETARY_RULES for r in sent):
            raise Refused(f"'dietary_rules' must be a list from: {', '.join(DIETARY_RULES)}")
        rules = list(dict.fromkeys(_js(r).lower() for r in sent))
    meatless_days = []
    if "meatless_days" in body:
        sent = body["meatless_days"]
        if not isinstance(sent, list) or any(_js(d).lower() not in WEEKDAYS for d in sent):
            raise Refused('\'meatless_days\' must be a list of weekday names such as '
                          '["wednesday","friday"]')
        if not start_date:
            raise Refused("'meatless_days' needs start_date so the days of the week are known")
        meatless_days = list(dict.fromkeys(_js(d).lower() for d in sent))
    if "ramadan" in body and not isinstance(body["ramadan"], bool):
        raise Refused("'ramadan' must be true or false")
    ramadan = body.get("ramadan") is True
    if ramadan and "meals_per_day" in body:
        notes.append("meals_per_day is ignored in Ramadan mode: the day has suhoor, iftar, dinner "
                     "and a late snack.")
    language = _js(body.get("language", "en")).lower()
    if language not in MEAL_LABELS:
        raise Refused("'language' must be en or ny (Chichewa meal names)")
    budget = _js(body.get("budget", "standard")).lower()
    if budget not in ("standard", "low"):
        raise Refused("'budget' must be standard or low")
    staple_pattern = _js(body.get("staple_pattern", "nsima_twice")).lower()
    if staple_pattern not in ("nsima_twice", "varied"):
        raise Refused("'staple_pattern' must be nsima_twice (default) or varied")

    context = {
        "start_date": start_date, "month": month,
        "seasonal": seasonal_requested and month is not None, "region": region, "staple": staple,
        "staple_source": staple_source, "rules": rules, "meatless_days": meatless_days,
        "ramadan": ramadan, "language": language, "budget": budget,
        "staple_pattern": staple_pattern,
    }
    targets = {
        "energy_kcal": energy, "protein_g": protein, "fat_g": fat, "carbs_g": carbs,
        "energy_source": energy_source, "protein_source": protein_source,
        "fat_source": f"{_js(fat_pct)}% of energy", "carbs_source": carbs_source,
    }
    return {"days": days, "meals": meals, "diet": diet, "avoid": avoid,
            "exclude_ids": exclude_ids, "context": context, "targets": targets,
            "carb_mode": carb_mode, "limits": limits, "warnings": warnings, "notes": notes}


# Day construction

SLOTS = {
    3: [("breakfast", 0.25), ("lunch", 0.4), ("dinner", 0.35)],
    4: [("breakfast", 0.25), ("lunch", 0.35), ("afternoon_snack", 0.1), ("dinner", 0.3)],
    5: [("breakfast", 0.2), ("morning_snack", 0.1), ("lunch", 0.3), ("afternoon_snack", 0.1),
        ("dinner", 0.3)],
}
RAMADAN_SLOTS = [("suhoor", 0.3), ("iftar", 0.25), ("dinner", 0.35), ("late_snack", 0.1)]
PROTEIN_CYCLE = ["legume", "fish", "legume", "meat", "egg", "fish", "legume", "meat"]
DINNER_STAPLE = ["nsima", "nsima", "grain", "root", "nsima", "grain", "nsima"]
STAPLE_FALLBACK = ["nsima", "porridge", "root", "grain", "baked"]

# (role or roles, F filler / P protein / X fixed, share of the meal's energy)
BREAKFAST = [
    [("porridge", "F", 0.6), (["egg", "milk", "nut", "legume"], "P", 0.25), ("fruit", "X", 0.15)],
    [("root", "F", 0.55), (["egg", "milk", "nut", "legume"], "P", 0.25), ("fruit", "X", 0.2)],
    [("porridge", "F", 0.6), (["nut", "milk", "egg", "legume"], "P", 0.25), ("fruit", "X", 0.15)],
    [("baked", "F", 0.5), (["milk", "egg", "nut", "legume"], "P", 0.3), ("fruit", "X", 0.2)],
]
SNACK = [
    [("fruit", "X", 0.7), (["nut", "milk", "legume"], "P", 0.3)],
    [("baked", "F", 0.6), (["milk", "nut", "egg"], "P", 0.4)],
    [("root", "F", 0.6), ("fruit", "X", 0.4)],
    [(["milk", "nut", "egg"], "P", 0.5), ("fruit", "X", 0.5)],
    [("fruit", "X", 1)],
]
KINDS = {"F": "filler", "P": "protein", "X": "fixed"}


def _protein_cycle(context):
    fish_first = bool(context["region"]) and REGIONS[context["region"]]["fish_first"]
    if context["budget"] == "low":
        if fish_first:
            return ["fish", "legume", "fish", "legume", "egg", "fish", "legume"]
        return ["legume", "fish", "legume", "egg", "legume", "fish", "legume"]
    return ["fish", "legume", "fish", "egg", "legume", "fish", "meat"] if fish_first else PROTEIN_CYCLE


def _chain(role, kind):
    if isinstance(role, list):
        return role
    return [role, *STAPLE_FALLBACK] if kind == "F" else [role]


def _first_role(pool, chain, start=0, skip=()):
    ordered = [chain[(start + i) % len(chain)] for i in range(len(chain))]
    for role in ordered:
        if pool.get(role) and role not in skip:
            return role
    return next((role for role in ordered if pool.get(role)), None)


def _pick_food(pool, role, turn, used):
    foods = pool[role]
    for k in range(len(foods)):
        food = foods[(turn + k) % len(foods)]
        if food["id"] not in used:
            return food
    return foods[turn % len(foods)]


def _new_item(slot, slot_kcal, food, share, kind, role):
    low, high = LIMITS[role]
    kcal = food["per100"]["kcal"]
    per = max(0 if kcal is None else kcal, 5)
    grams = 0 if kind == "boost" else _clamp(((slot_kcal * share) / per) * 100, low, high)
    return {"slot": slot, "role": role, "kind": kind, "food": food, "g": grams,
            "min": 0 if kind == "boost" else low, "max": high}


def _compose_day(pool, d, slots, energy, cycle, dinner_staple):
    """The foods for one day, before portion sizing."""
    used, used_roles, items = set(), set(), []

    def add(slot, slot_kcal, chain, kind, share, turn, start=0):
        # One egg dish a day: a second egg alone can overshoot a small protein target.
        skip = {"egg"} if kind == "protein" and "egg" in used_roles else ()
        role = _first_role(pool, chain, start, skip)
        if not role:
            return None
        food = _pick_food(pool, role, turn, used)
        used.add(food["id"])
        used_roles.add(role)
        item = _new_item(slot, slot_kcal, food, share, kind, role)
        items.append(item)
        return item

    first_main_protein = None
    for slot, share in slots:
        kcal = energy * share
        if slot in ("breakfast", "iftar"):
            for role, k, s in BREAKFAST[(d + (2 if slot == "iftar" else 0)) % len(BREAKFAST)]:
                add(slot, kcal, _chain(role, k), KINDS[k], s, d, d if isinstance(role, list) else 0)
            add(slot, kcal, ["nut"], "boost", 0, d)
        elif slot in ("lunch", "dinner", "suhoor"):
            later = slot == "dinner"
            staple = dinner_staple[d % len(dinner_staple)] if later else "nsima"
            add(slot, kcal, [staple, *STAPLE_FALLBACK], "filler", 0.52, d + (1 if later else 0))
            offset = 3 if later else 5 if slot == "suhoor" else 0
            protein_role = _first_role(pool, cycle, (d + offset) % len(cycle))
            if later and protein_role == first_main_protein:
                other = [r for r in cycle if r != first_main_protein and pool.get(r)]
                if other:
                    protein_role = other[(d + 1) % len(other)]
            chain = [protein_role or "legume", "fish", "legume", "meat", "egg", "milk", "nut"]
            item = add(slot, kcal, chain, "protein", 0.26, d + (2 if later else 0))
            if not later and item and not first_main_protein:
                first_main_protein = item["role"]
            add(slot, kcal, ["veg"], "fixed", 0.15, d + (3 if later else 0))
            add(slot, kcal, ["oil"], "fat", 0.07, 0)
        else:
            for role, k, s in SNACK[(d + (1 if slot == "afternoon_snack" else 3)) % len(SNACK)]:
                add(slot, kcal, _chain(role, k), KINDS[k], s, d + 2,
                    d if isinstance(role, list) else 0)
            add(slot, kcal, ["nut"], "boost", 0, d + 1)
    return items


# Portion sizing

def _amount(item, key):
    value = item["food"]["per100"][key]
    return ((0 if value is None else value) * item["g"]) / 100


def _sum(items, key):
    total = 0  # a plain loop: sum() compensates and would differ from the old API
    for item in items:
        total += _amount(item, key)
    return total


def _scale(items, factor):
    for item in items:
        item["g"] = _clamp(item["g"] * factor, item["min"], item["max"])


def _solve_day(items, targets, carb_mode):
    """Adjusts the grams until the day meets its targets or runs into portion limits."""
    def of(kind):
        return [i for i in items if i["kind"] == kind]

    fillers, proteins, fats = of("filler"), of("protein"), of("fat")
    fixed, boosts = of("fixed"), of("boost")
    driver = "carbs_g" if carb_mode else "kcal"
    goal = targets["carbs_g"] if carb_mode else targets["energy_kcal"]
    for _ in range(80):
        before = [i["g"] for i in items]
        protein = _sum(items, "protein_g")
        if proteins and protein > 0:
            _scale(proteins, _clamp((targets["protein_g"] / protein) ** 0.8, 0.85, 1.2))
        fat = _sum(items, "fat_g")
        if fats and fat > 0:
            _scale(fats, _clamp((targets["fat_g"] / fat) ** 0.8, 0.8, 1.25))
        current = _sum(items, driver)
        if current > 0 and goal > current:
            _scale(fillers, _clamp(goal / current, 1, 1.18))
            _scale(fixed, _clamp((goal / current) ** 0.4, 1, 1.08))
            current = _sum(items, driver)
            deficit = goal - current
            if not carb_mode and deficit > goal * 0.01 and boosts:
                per_boost = deficit / len(boosts)
                for boost in boosts:
                    kcal = boost["food"]["per100"]["kcal"]
                    per100 = max(0 if kcal is None else kcal, 1)
                    boost["g"] = _clamp(boost["g"] + (per_boost / per100) * 100 * 0.6, 0,
                                        boost["max"])
        elif current > goal:
            surplus = current - goal
            boost_energy = 0 if carb_mode else _sum(boosts, "kcal")
            if boost_energy > 0:
                cut = min(1, surplus / boost_energy)
                for boost in boosts:
                    boost["g"] = _clamp(boost["g"] * (1 - cut), 0, boost["max"])
            current = _sum(items, driver)
            if current > goal:
                _scale(fillers, _clamp(goal / current, 0.82, 1))
                _scale(fixed, _clamp((goal / current) ** 0.4, 0.92, 1))
        moved = 0
        for item, grams in zip(items, before, strict=True):
            moved += abs(item["g"] - grams)
        if moved < 0.05 * len(items):
            break


def _finalise_grams(items):
    for item in items:
        if item["role"] == "oil":
            item["g"] = _round_half_up(item["g"])
        elif item["role"] == "egg":
            item["g"] = max(50, _round_half_up(item["g"] / 50) * 50)
        else:
            item["g"] = _round_half_up(item["g"] / 5) * 5
    return [i for i in items if i["g"] >= (10 if i["kind"] == "boost" else 1)]


# Household measures

HOUSEHOLD_TOLERANCE_PERCENT = 10
HOUSEHOLD_STEPS = [0.5, 0.25, 1 / 3, 0.1]


def household_measure(role, grams):
    """A rounded multiple of one household measure, the first within tolerance of the grams."""
    if role not in HOUSEHOLD or not grams > 0:
        return None
    unit, unit_g = HOUSEHOLD[role]
    if unit == "tablespoon":
        spoon = unit_g / 3
        options = [(unit, unit_g, 0.5), (unit, unit_g, 0.25), ("teaspoon", spoon, 1),
                   ("teaspoon", spoon, 0.5), (unit, unit_g, 1 / 3), ("teaspoon", spoon, 0.25),
                   ("teaspoon", spoon, 0.1)]
    else:
        options = [(unit, unit_g, step) for step in HOUSEHOLD_STEPS]
    best = None
    for name, size, step in options:
        quantity = max(_round_half_up(grams / size / step) * step, step)
        error = ((quantity * size - grams) / grams) * 100
        candidate = {"quantity": _plain(quantity), "unit": name, "unit_g": _plain(size),
                     "approx_g": _round(quantity * size, 1), "error_percent": _round(error, 1)}
        if abs(error) <= HOUSEHOLD_TOLERANCE_PERCENT:
            return candidate
        if not best or abs(error) < abs(best["error_percent"]):
            best = candidate
    return best


def _quantity_text(quantity):
    whole = math.floor(quantity + 1e-9)
    thirds = _round_half_up((quantity - whole) * 3)
    if abs((quantity - whole) * 3 - thirds) < 1e-6 and thirds in (1, 2):
        return f"{str(whole) + ' ' if whole else ''}{thirds}/3"
    return _js(_round(quantity, 2))


def _household(role, grams):
    measure = household_measure(role, grams)
    if not measure:
        return None
    return (f"about {_quantity_text(measure['quantity'])} x {measure['unit']} "
            f"({_js(_round(measure['unit_g'], 1))} g)")


# Suggested adjustments

TARGET_TOLERANCE = {"energy_kcal": 7, "protein_g": 10, "carbs_g": 10, "fat_g": 20}
PROTEIN_ROLES = ["legume", "fish", "meat", "egg", "milk", "nut"]
KEY_ROLES = {
    "protein_g": PROTEIN_ROLES,
    "carbs_g": ["root", "fruit", "baked", "nsima", "grain", "porridge"],
    "fat_g": ["oil", "nut", "egg", "milk", "fish", "meat", "legume"],
}
KEY_NAME = {"protein_g": "protein", "carbs_g": "carbohydrate", "fat_g": "fat"}
MACRO_KEYS = ["protein_g", "carbs_g", "fat_g"]
EXTRA_PORTION_MAX = {
    "nsima": 350, "porridge": 300, "root": 225, "grain": 175, "baked": 100, "legume": 125,
    "fish": 90, "meat": 90, "egg": 100, "milk": 250, "nut": 40, "fruit": 150, "oil": 20,
}
COST_TIER = {
    "nsima": 1, "porridge": 1, "root": 1, "legume": 1, "veg": 1, "fruit": 1, "grain": 2,
    "fish": 2, "nut": 2, "egg": 2, "oil": 2, "milk": 3, "baked": 3, "meat": 4,
}
LIGHT_SLOT = ["fruit", "baked", "root", "milk", "nut", "egg", "legume"]
MAIN_SLOT = ["nsima", "grain", "root", "legume", "fish", "meat", "egg", "nut", "milk", "oil"]
SLOT_ROLES = {
    "breakfast": ["porridge", "root", "baked", "egg", "milk", "nut", "legume", "fruit"],
    "morning_snack": LIGHT_SLOT, "afternoon_snack": LIGHT_SLOT, "late_snack": LIGHT_SLOT,
    "lunch": MAIN_SLOT, "dinner": MAIN_SLOT, "suhoor": MAIN_SLOT,
    "iftar": [*MAIN_SLOT, "porridge", "fruit", "baked"],
}


def _dev_pct(value, target):
    return ((value - target) / target) * 100 if target else 0


def _signed(number):
    return f"{'+' if number > 0 else ''}{_js(number)}"


def macro_percent_of_energy(totals):
    protein = totals.get("protein_g", 0) * 4
    carbohydrate = totals.get("carbs_g", 0) * 4
    fat = totals.get("fat_g", 0) * 9
    total = protein + carbohydrate + fat
    if not total > 0:
        return {"protein": 0, "carbohydrate": 0, "fat": 0}
    return {"protein": _round((protein / total) * 100, 1),
            "carbohydrate": _round((carbohydrate / total) * 100, 1),
            "fat": _round((fat / total) * 100, 1)}


def _pct_of(current, target):
    return _round(((current - target) / target) * 100, 1) if target else None


def _suggest_adjustments(pool, items, slots, key, targets, energy_ref, budget, region, filters):
    """Swaps and additions that would close a protein, carbohydrate or fat shortfall.

    Foods come only from the day's pool. Each option is projected onto the whole day and kept only
    if it closes enough of the gap without pushing energy or another macronutrient out of range.
    """
    name = KEY_NAME[key]
    roles = [r for r in KEY_ROLES[key] if not (budget == "low" and COST_TIER[r] >= 4)]
    pool_count = sum(len(pool.get(r) or []) for r in roles)
    base = {k: _sum(items, k) for k in ("kcal", *MACRO_KEYS)}
    goal = targets[key]
    gap = goal - base[key]
    tolerance = TARGET_TOLERANCE["energy_kcal"]
    low = energy_ref * (1 - tolerance / 100)
    high = energy_ref * (1 + tolerance / 100)
    in_day = {i["food"]["id"] for i in items}
    fish_first = bool(region) and REGIONS[region]["fish_first"]
    tally = {"pairs": 0, "closes_gap": 0, "overshoot": 0, "energy_high": 0, "energy_low": 0}
    macro_tally = dict.fromkeys(MACRO_KEYS, 0)

    def per(food, k, grams):
        value = food["per100"][k]
        return ((0 if value is None else value) * grams) / 100

    def project(food, grams, original, removed):
        return {k: base[k] + per(food, k, grams)
                - (per(original["food"], k, removed) if original else 0)
                for k in ("kcal", *MACRO_KEYS)}

    def fails(projected, min_share):
        if projected[key] - base[key] < gap * min_share - 1e-9:
            return True
        tally["closes_gap"] += 1
        if _dev_pct(projected[key], goal) > TARGET_TOLERANCE[key]:
            tally["overshoot"] += 1
            return True
        in_band = low <= projected["kcal"] <= high
        closer = abs(projected["kcal"] - energy_ref) < abs(base["kcal"] - energy_ref)
        if not in_band and not closer:
            tally["energy_high" if projected["kcal"] > high else "energy_low"] += 1
            return True
        for macro in MACRO_KEYS:
            if macro == key:
                continue
            before = abs(_dev_pct(base[macro], targets[macro]))
            after = abs(_dev_pct(projected[macro], targets[macro]))
            if after > TARGET_TOLERANCE[macro] and after > before + 1e-9:
                macro_tally[macro] += 1
                return True
        return False

    def grid(role, low_g):
        step = 50 if role == "egg" else 1 if role == "oil" else 5
        grams = math.ceil(low_g / step) * step
        while grams <= EXTRA_PORTION_MAX.get(role, LIMITS[role][1]):
            yield grams
            grams += step

    def best_portion(food, role, original, removed):
        best = None
        for grams in grid(role, LIMITS[role][0]):
            projected = project(food, grams, original, removed)
            if fails(projected, 0.3 if original else 0.5):
                continue
            distance = abs(_dev_pct(projected[key], goal))
            if not best or distance < best["d"] - 1e-9:
                best = {"g": grams, "d": distance, "proj": projected}
        return best

    def useful(food):
        return (food["per100"][key] or 0) > 0 and (food["per100"]["kcal"] or 0) > 0

    found = []
    if gap > 0:
        for role in roles:
            for food in pool.get(role) or []:
                if not useful(food):
                    continue
                best = best_portion(food, role, None, 0)
                if best:
                    found.append({"type": "addition", "f": food, "role": role, "o": None, "r": 0,
                                  **best})
        for o in items:
            if o["role"] in ("veg", "oil"):
                continue
            fits = SLOT_ROLES.get(o["slot"], MAIN_SLOT)
            can_remove_all = o["kind"] != "filler" or any(
                x is not o and x["slot"] == o["slot"] and x["kind"] == "filler" for x in items)

            def rounded(x, original=o):
                if original["role"] == "egg":
                    return original["g"]
                return _round_half_up(x / 5) * 5

            options = dict.fromkeys([o["g"], rounded(o["g"] * 0.5), rounded(o["g"] / 3)])
            removals = [
                r for r in options
                if r >= (50 if o["role"] == "egg" else 5) and r <= o["g"]
                and (can_remove_all if r == o["g"] else o["g"] - r >= LIMITS[o["role"]][0])
            ]
            if not removals:
                continue
            for role in roles:
                if role not in fits or (o["kind"] == "protein" and role not in PROTEIN_ROLES):
                    continue
                for food in pool.get(role) or []:
                    if food["id"] == o["food"]["id"] or food["id"] in in_day or not useful(food):
                        continue
                    tally["pairs"] += 1
                    for removed in removals:
                        best = best_portion(food, role, o, removed)
                        if best:
                            found.append({"type": "replacement", "f": food, "role": role, "o": o,
                                          "r": removed, **best})

    def rank(c):
        projected = c["proj"]
        corrected = _dev_pct(projected[key], goal) >= -TARGET_TOLERANCE[key]
        return (
            0 if corrected else 1,
            COST_TIER[c["role"]] if budget == "low" else 0,
            _round_half_up(abs(projected["kcal"] - energy_ref) / energy_ref * 100),
            0 if c["f"]["peak"] else 1,
            0 if fish_first and key == "protein_g" and c["role"] == "fish" else 1,
            COST_TIER[c["role"]],
            _round_half_up(c["d"]),
            0 if c["type"] == "replacement" else 1,
            _id_order(c["f"]),
        )

    def pick(candidates, count):
        out, foods, originals, roles_seen = [], set(), set(), set()
        ordered = sorted(candidates, key=rank)
        for turn in (0, 1):
            for c in ordered:
                if (len(out) >= count or any(c is x for x in out) or c["f"]["id"] in foods
                        or (c["o"] and id(c["o"]) in originals)
                        or (turn == 0 and c["role"] in roles_seen)):
                    continue
                out.append(c)
                foods.add(c["f"]["id"])
                roles_seen.add(c["role"])
                if c["o"]:
                    originals.add(id(c["o"]))
        return out

    chosen = (pick([c for c in found if c["type"] == "replacement"], 2)
              + pick([c for c in found if c["type"] == "addition"], 2))

    def slot_for(role):
        loads = []
        for slot, share in slots:
            if role in SLOT_ROLES.get(slot, MAIN_SLOT):
                kcal = _sum([i for i in items if i["slot"] == slot], "kcal")
                loads.append((kcal / max(targets["energy_kcal"] * share, 1), slot))
        return min(loads, key=lambda pair: pair[0])[1] if loads else None

    suggestions = [
        _describe(c, key, name, items, targets, goal, gap, energy_ref, low, high, slot_for)
        for c in chosen
    ]

    reason, blocked = None, []
    if not suggestions:
        energy_word = (f"{_js(_round(low))} to {_js(_round(high))} kcal ({tolerance}% of "
                       f"{_js(_round(energy_ref))} kcal)")
        gap_text = _js(_round(gap, 1))
        if pool_count == 0:
            blocked.append("no_foods_available")
            why = f" ({'; '.join(filters)})" if filters else ""
            reason = f"No {name} foods are left for this day after the plan's filters{why}."
        elif tally["closes_gap"] == 0:
            blocked.append("portion_limits")
            largest = ", ".join(f"{EXTRA_PORTION_MAX.get(r, LIMITS[r][1])} g of {r}"
                                for r in roles if pool.get(r))
            reason = (f"Even the largest practical portions do not close enough of the {gap_text} "
                      f"g {name} gap, as an addition (at least half) or a swap (at least 30%): the "
                      f"largest extra portions suggested are {largest}.")
        else:
            why = []
            if tally["energy_high"]:
                blocked.append("energy_above_tolerance")
                why.append(f"take the day's energy above {_js(_round(high))} kcal, outside the "
                           f"{energy_word} range")
            if tally["energy_low"]:
                blocked.append("energy_below_tolerance")
                why.append(f"leave energy below {_js(_round(low))} kcal, outside the "
                           f"{energy_word} range")
            for macro in MACRO_KEYS:
                if macro_tally[macro]:
                    blocked.append(f"{KEY_NAME[macro]}_out_of_tolerance")
                    why.append(f"push {KEY_NAME[macro]} outside its {TARGET_TOLERANCE[macro]}% "
                               "tolerance")
            if tally["overshoot"]:
                blocked.append("overshoots_target")
                why.append(f"overshoot the {name} target")
            swaps = ("Swaps were checked as well as additions." if tally["pairs"] else
                     "No food in this day could be swapped out without leaving a meal without its "
                     "staple or relish.")
            reason = (f"Portions large enough to close the {gap_text} g {name} gap exist, but "
                      f"they {', and '.join(why)}. {swaps}")
        if budget == "low" and any(COST_TIER[r] >= 4 for r in KEY_ROLES[key]):
            reason += " Meat was not offered because budget is low."
    return suggestions, reason, blocked


def _describe(c, key, name, items, targets, goal, gap, energy_ref, low, high, slot_for):
    """One suggestion, written out."""
    food, grams, original, removed_g = c["f"], c["g"], c["o"], c["r"]

    def per(source, k, amount):
        value = source["per100"][k]
        return ((0 if value is None else value) * amount) / 100

    projected = {}
    for k in NUTRIENTS:
        value = _sum(items, k) + per(food, k, grams)
        value -= per(original["food"], k, removed_g) if original else 0
        projected[k] = _round(value, 0 if k == "kcal" else 1)
    gross = {key: _round(per(food, key, grams), 1), "kcal": _round(per(food, "kcal", grams))}
    removed = None
    if original:
        removed = {key: _round(per(original["food"], key, removed_g), 1),
                   "kcal": _round(per(original["food"], "kcal", removed_g))}
    net = {key: _round(gross[key] - (removed[key] if removed else 0), 1),
           "kcal": _round(gross["kcal"] - (removed["kcal"] if removed else 0))}
    measure = _household(c["role"], grams)
    meal = original["slot"] if original else slot_for(c["role"])
    original_measure = _household(original["role"], removed_g) if original else None
    energy_dev = _round(_dev_pct(projected["kcal"], targets["energy_kcal"]), 1)
    missing = [k for k in NUTRIENTS if food["per100"][k] is None]
    corrected = _dev_pct(projected[key], goal) >= -TARGET_TOLERANCE[key]
    closes = _round(min(100, (net[key] / gap) * 100)) if gap > 0 else None

    base = {"food_id": food["id"], "food": food["name"], "role": c["role"], "grams": grams}
    if measure:
        base["household"] = measure
    suggested = dict(base)
    if meal:
        suggested["meal"] = meal
    if food["avail"] == "peak":
        suggested["availability"] = "peak season"
    elif food["avail"] == "in_season":
        suggested["availability"] = "in season"

    swapped = None
    if original:
        swapped = {"food_id": original["food"]["id"], "food": original["food"]["name"],
                   "role": original["role"], "meal": original["slot"],
                   "grams_in_plan": original["g"], "replace_grams": removed_g,
                   "remaining_grams": original["g"] - removed_g}
        if original_measure:
            swapped["household"] = original_measure
        swapped["removes"] = removed

    ending = (", back within tolerance" if corrected else
              f", closing {_js(closes if gap > 0 else 0)}% of the gap")
    effect = (f"{_signed(net[key])} g {name} and {_signed(net['kcal'])} kcal, so the day is "
              f"{_js(projected['kcal'])} kcal ({_signed(energy_dev)}% of the energy target) with "
              f"{_js(projected[key])} g {name}{ending}.")
    if original:
        why = (f"Swap {_js(removed_g)} g of {original['food']['name']} "
               f"({original['slot'].replace('_', ' ')}) for {grams} g of {food['name']}: {effect}")
    else:
        where = f" ({meal.replace('_', ' ')})" if meal else ""
        why = f"Add {grams} g of {food['name']}{where}: {effect}"

    out = {
        "for": key, "type": c["type"], **base, "suggested": suggested, "original": swapped,
        "adds": gross, "net_change": net, "projected_day_totals": projected,
        "projected_macro_percent_of_energy": macro_percent_of_energy(projected),
        "projected_versus_target": {
            "energy_kcal": energy_dev,
            "protein_g": _pct_of(projected["protein_g"], targets["protein_g"]),
            "carbs_g": _pct_of(projected["carbs_g"], targets["carbs_g"]),
            "fat_g": _pct_of(projected["fat_g"], targets["fat_g"]),
        },
        "energy_check": {
            "reference_kcal": _round(energy_ref),
            "tolerance_percent": TARGET_TOLERANCE["energy_kcal"],
            "projected_kcal": projected["kcal"],
            "within_tolerance": low <= projected["kcal"] <= high,
        },
        "corrects_shortfall": corrected,
        "closes_percent_of_gap": closes,
        "reason": why,
    }
    if missing:
        out["incomplete_nutrients"] = missing
        out["note"] = ("The food table has no value for these nutrients in the suggested food, so "
                       "the projected totals for them are minimums.")
    return out


def _shortfall_text(key, gap, suggestions, reason, at_energy_target):
    """What follows a below-target warning: swaps, then additions, or why there is neither."""
    name, gap = KEY_NAME[key], _js(gap)
    swaps = [s for s in suggestions if s["type"] == "replacement"]
    additions = [s for s in suggestions if s["type"] == "addition"]

    def day(s):
        totals = s["projected_day_totals"]
        return f"day would be {_js(totals['kcal'])} kcal and {_js(totals[key])} g {name}"

    parts = []
    if swaps:
        listed = "; or ".join(
            f"swap {_js(s['original']['replace_grams'])} g of {s['original']['food']} for about "
            f"{_js(s['grams'])} g of {s['food']} (net {_signed(s['net_change'][key])} g {name}, "
            f"{_signed(s['net_change']['kcal'])} kcal; {day(s)})" for s in swaps)
        parts.append(f" Energy-aware replacements (gap {gap} g): {listed}.")
    lead = f" Practical additions from the foods available for this plan (gap {gap} g): "
    if additions:
        listed = "; or ".join(
            f"about {_js(s['grams'])} g of {s['food']} (+{_js(s['adds'][key])} g {name}, "
            f"+{_js(s['adds']['kcal'])} kcal; {day(s)})" for s in additions)
        parts.append(f"{lead}{listed}.")
    elif swaps:
        parts.append(f"{lead}none that keep energy within {TARGET_TOLERANCE['energy_kcal']}% of "
                     "the target.")
    if at_energy_target and additions:
        parts.append(" The day already meets its energy target, so these additions would take "
                     "energy above it (within the tolerance); the replacements keep energy level.")
    elif at_energy_target and swaps:
        parts.append(" The day already meets its energy target, so any addition would take energy "
                     "above it beyond the tolerance: only replacements are offered.")
    if not suggestions:
        parts.append(" No single available food could cover at least half of this gap within "
                     f"normal portion sizes and the energy tolerance. {reason}")
    return "".join(parts)


def _adjust(day, key, percent):
    """Looks for ways to close one shortfall; returns the text that goes after its warning."""
    gap = _round(day["targets"][key] - day["totals"][key], 1)
    found, reason, blocked = _suggest_adjustments(
        day["pool"], day["items"], day["slots"], key, day["targets"], day["energy_ref"],
        day["budget"], day["region"], day["filters"])
    day["suggested"].extend(found)
    if not found:
        day["unresolved"].append({"for": key, "shortfall_g": gap,
                                  "shortfall_percent": abs(percent), "reason": reason,
                                  "blocked_by": blocked})
    return _shortfall_text(key, gap, found, reason, day["at_target"])


def _totals(items):
    return {k: _round(_sum(items, k), 0 if k == "kcal" else 1) for k in NUTRIENTS}


# The plan

SEASON_SOURCES = [
    "FEWS NET Malawi seasonal calendar and outlooks",
    "Starfish Malawi, Everyday food in Malawi",
    "IITA Bulletin 2012 (rainy-season vegetables)",
    "The Nation Malawi (mango season)",
    "CorpsAfrica Malawi (insects)",
]


def _season_block(context, pool_for, month_of_day, days):
    if not context["month"]:
        return {"applied": False,
                "reason": "No month was given and none could be worked out. Send month (1 to 12 "
                          "or a name) or start_date to use the seasonal calendar."}
    months = list(dict.fromkeys(month_of_day(d) for d in range(days)))
    lean = any(m in (11, 12, 1, 2, 3) for m in months)
    listed = []
    for month in months:
        entry = season_of_month(month)
        if context["seasonal"]:
            built = pool_for(month)
            entry["foods_left_out_as_out_of_season"] = built["excluded"]["out_of_season"]
            entry["foods_in_peak_season"] = sum(
                1 for foods in built["pool"].values() for food in foods if food["peak"])
        listed.append(entry)
    out = {"applied": context["seasonal"], "months": listed}
    if not context["seasonal"]:
        out["note"] = "seasonal is false, so the calendar was not used to choose foods."
    out["advice"] = (
        "This is within the usual lean season: household stores of maize and protein foods are "
        "often low and prices high. If meat and eggs are out of reach, set budget to low (beans, "
        "groundnuts, small dried fish, leafy vegetables) and favour what the household grows or "
        "finds." if lean else
        "Stocks are usually better at this time of year, so a wider range of staples and relishes "
        "should be available.")
    out["how_it_works"] = (
        "A few foods with a clearly short season (such as mango, masuku, rainy-season amaranth and "
        "green maize) are left out of season unless dried. Others are listed first in the months "
        "they are at their peak. Foods with no seasonal rule are treated as available all year.")
    out["limits"] = (
        "This calendar is compiled from published sources, not measured data. Availability varies "
        "by district, altitude, irrigation and year. Confirm with the household and local markets.")
    out["sources"] = SEASON_SOURCES
    return out


def _culture_block(context, staple_found):
    notes = list(CULTURE_NOTES)
    if context["region"]:
        notes.append(REGIONS[context["region"]]["note"])
    notes += [DIETARY_RULES[r]["note"] for r in context["rules"]]
    if context["meatless_days"]:
        notes.append(f"Meat is left out on {' and '.join(context['meatless_days'])}. Fish, eggs "
                     "and milk are still used; add them to 'avoid' if they are also set aside.")
    if context["ramadan"]:
        notes.append(
            "Ramadan pattern: suhoor before dawn, iftar at sunset, dinner, and a late snack. "
            "Fluids are not planned here. People with diabetes, pregnant or breastfeeding women, "
            "children, and anyone taking regular medicines should ask their clinician about "
            "fasting.")
    if context["budget"] == "low":
        notes.append("Low budget: meat is left out of the relish rotation in favour of beans, "
                     "small fish, eggs, groundnuts and leafy vegetables.")
    if context["language"] == "ny":
        notes.append("Meal names are in Chichewa and local food names come from the foods table. "
                     "Have a Chichewa speaker check the labels before they reach patients.")
    return {
        "region": context["region"],
        "staple_preference": context["staple"] or "mixed",
        "staple_preference_source": context["staple_source"],
        "staple_found_in_foods_table": staple_found,
        "staple_pattern": context["staple_pattern"],
        "dietary_rules": context["rules"],
        "meatless_days": context["meatless_days"],
        "ramadan": context["ramadan"],
        "language": context["language"],
        "budget": context["budget"],
        "notes": notes,
        "ask_the_person": ASK_THE_PERSON,
    }


def _meal(slot, share, items, targets, language):
    inside = [i for i in items if i["slot"] == slot]
    listed = []
    for item in inside:
        food = item["food"]
        entry = {"food_id": food["id"], "food": food["name"]}
        if local_name(food["name"]):
            entry["local_name"] = local_name(food["name"])
        entry |= {"role": item["role"], "grams": item["g"]}
        if _household(item["role"], item["g"]):
            entry["household"] = _household(item["role"], item["g"])
        if food["avail"] == "peak":
            entry["availability"] = "peak season"
        elif food["avail"] == "in_season":
            entry["availability"] = "in season"
        entry["kcal"] = _round(_amount(item, "kcal"))
        for key in MACRO_KEYS:
            entry[key] = _round(_amount(item, key), 1)
        listed.append(entry)
    totals = {"kcal": _round(_sum(inside, "kcal"))}
    for key in (*MACRO_KEYS, "fiber_g"):
        totals[key] = _round(_sum(inside, key), 1)
    return {"meal": slot, "label": MEAL_LABELS[language].get(slot, slot),
            "target_kcal": _round(targets["energy_kcal"] * share), "items": listed,
            "totals": totals}


def _mean(values):
    total = 0
    for value in values:
        total += value
    return total / len(values) if values else None


def generate(body, rows, now=None):
    """Builds the plan from the foods table rows. Raises Refused with the reason."""
    req = parse_request(body, now)
    days, meals, diet, avoid = req["days"], req["meals"], req["diet"], req["avoid"]
    exclude_ids, targets, carb_mode = req["exclude_ids"], req["targets"], req["carb_mode"]
    limits, warnings, notes = req["limits"], req["warnings"], req["notes"]
    context = req["context"]
    start = context["start_date"]

    # One pool per month: a plan that starts late in a month can cross into the next season.
    def month_of_day(d):
        if not context["month"]:
            return None
        return _date_at(start, d).month if start else context["month"]

    pools = {}

    def pool_for(month):
        key = month if context["seasonal"] else 0
        if key not in pools:
            pools[key] = build_pool(
                rows, diet=diet, avoid=avoid, exclude_ids=exclude_ids, rules=context["rules"],
                month=month, seasonal=context["seasonal"], staple=context["staple"])
        return pools[key]

    first = pool_for(month_of_day(0))
    pool, excluded, staple_found = first["pool"], first["excluded"], first["staple_found"]
    restricted = bool(avoid) or diet != "omnivore"
    staples = [r for r in STAPLE_FALLBACK if pool[r]]
    proteins = [r for r in PROTEIN_ROLES if pool[r]]
    if not staples or not proteins or not (pool["veg"] or pool["fruit"]):
        advice = ("Try fewer 'avoid' words or a less restrictive diet." if restricted else
                  "Check that the foods table is loaded.")
        raise Refused(
            f"Not enough usable foods in the foods table to build a plan (staples: {len(staples)}, "
            f"protein foods: {len(proteins)}, vegetables or fruit: "
            f"{len(pool['veg']) + len(pool['fruit'])}). {advice}")
    missing_roles = [r for r in ("nsima", "legume", "veg", "fruit", "oil") if not pool[r]]
    if missing_roles:
        with_what = " with these restrictions" if restricted else ""
        warnings.append(f"No usable {', '.join(missing_roles)} foods were found{with_what}, so "
                        "other foods stand in for them.")
    if context["staple"] and staple_found is False:
        which = context["staple"].replace("_", " or ", 1)
        warnings.append(f"No {which} nsima was found in the foods table, so other nsima foods are "
                        "used. Check the foods table or ask the person what they eat.")

    slots = RAMADAN_SLOTS if context["ramadan"] else SLOTS[meals]
    cycle = _protein_cycle(context)
    dinner_staple = DINNER_STAPLE if context["staple_pattern"] == "varied" else ["nsima"]
    plan_days, grocery, data_gaps, day_totals = [], {}, {}, []
    energy_ref = targets["energy_kcal"]
    if carb_mode:
        energy_ref = _round(targets["protein_g"] * 4 + targets["fat_g"] * 9
                            + targets["carbs_g"] * 4)
    active_filters = [text for text in (
        f"{diet} diet" if diet != "omnivore" else None,
        f"avoid list: {', '.join(avoid)}" if avoid else None,
        "excluded food ids" if exclude_ids else None,
        f"dietary rules: {', '.join(context['rules'])}" if context["rules"] else None,
        "seasonal availability" if context["seasonal"] else None,
        "low budget (no meat)" if context["budget"] == "low" else None,
    ) if text]

    for d in range(days):
        month = month_of_day(d)
        date = _date_at(start, d) if start else None
        weekday = WEEKDAYS[(date.weekday() + 1) % 7] if date else None
        meat_free = bool(weekday) and weekday in context["meatless_days"]
        built = pool_for(month)
        day_pool = built["pool"] | {"meat": []} if meat_free else built["pool"]
        raw = _compose_day(day_pool, d, slots, targets["energy_kcal"], cycle, dinner_staple)
        _solve_day(raw, targets, carb_mode)
        items = _finalise_grams(raw)
        totals = _totals(items)
        day_totals.append(totals)

        day_warnings, suggested, unresolved = [], [], []
        diff = {
            "energy_kcal": _pct_of(totals["kcal"], targets["energy_kcal"]),
            "protein_g": _pct_of(totals["protein_g"], targets["protein_g"]),
            "carbs_g": _pct_of(totals["carbs_g"], targets["carbs_g"]),
            "fat_g": _pct_of(totals["fat_g"], targets["fat_g"]),
        }
        e_diff, p_diff = diff["energy_kcal"], diff["protein_g"]
        c_diff, f_diff = diff["carbs_g"], diff["fat_g"]
        if not carb_mode and abs(e_diff) > 7:
            advice = (
                "portions of these foods are at their limits. Add oil, groundnuts, bread or milk, "
                "or raise the number of meals." if e_diff < 0 else
                "the smallest sensible portions already supply more than the target.")
            day_warnings.append(f"Energy is {'above' if e_diff > 0 else 'below'} the target by "
                                f"{_js(abs(e_diff))}%: {advice}")
        at_target = not carb_mode and e_diff is not None and e_diff >= -3
        filters = [*active_filters, "meat-free day"] if meat_free else active_filters

        adjust = functools.partial(_adjust, {
            "pool": day_pool, "items": items, "slots": slots, "totals": totals,
            "targets": targets, "energy_ref": energy_ref, "budget": context["budget"],
            "region": context["region"], "filters": filters, "at_target": at_target,
            "suggested": suggested, "unresolved": unresolved,
        })

        if c_diff is not None and c_diff > TARGET_TOLERANCE["carbs_g"] and carb_mode:
            day_warnings.append(f"Carbohydrate is above the target by {_js(c_diff)}%.")
        if c_diff is not None and c_diff < -TARGET_TOLERANCE["carbs_g"]:
            text = adjust("carbs_g", c_diff)
            day_warnings.append(
                f"Carbohydrate is below the target by {_js(abs(c_diff))}% "
                f"({_js(totals['carbs_g'])} g of {_js(targets['carbs_g'])} g).{text}")
        if p_diff is not None and p_diff > TARGET_TOLERANCE["protein_g"]:
            day_warnings.append(f"Protein is above the target by {_js(p_diff)}%.")
        if p_diff is not None and p_diff < -TARGET_TOLERANCE["protein_g"]:
            protein_items = [i for i in items if i["kind"] == "protein"]
            at_limits = bool(protein_items) and all(
                i["g"] >= i["max"] - 2.5 for i in protein_items)
            text = adjust("protein_g", p_diff)
            limit_text = " The protein foods are already at their portion limits." if at_limits else ""
            day_warnings.append(
                f"Protein is below the target by {_js(abs(p_diff))}% "
                f"({_js(totals['protein_g'])} g of {_js(targets['protein_g'])} g)."
                f"{limit_text}{text}")
        if f_diff is not None and abs(f_diff) > 20:
            text = adjust("fat_g", f_diff) if f_diff < -TARGET_TOLERANCE["fat_g"] else ""
            day_warnings.append(
                f"Fat is {'above' if f_diff > 0 else 'below'} the target by {_js(abs(f_diff))}%: "
                f"the foods chosen carry {'more' if f_diff > 0 else 'less'} fat than the oil "
                f"portion can offset.{text}")
        checks = {}
        for column, limit in limits.items():
            checks[column] = {"limit": limit, "day": totals[column],
                              "within_limit": totals[column] <= limit}
            if totals[column] > limit:
                day_warnings.append(f"{column} is {_js(totals[column])}, above the limit of "
                                    f"{_js(limit)}.")

        meal_list = [_meal(slot, share, items, targets, context["language"])
                     for slot, share in slots]
        for item in items:
            food = item["food"]
            entry = grocery.setdefault(food["id"], {
                "food_id": food["id"], "food": food["name"], "role": item["role"], "grams": 0})
            entry["grams"] += item["g"]
            for k in NUTRIENTS:
                if k not in MACROS and food["per100"][k] is None:
                    data_gaps.setdefault(k, {})[food["name"]] = None

        day = {"day": d + 1}
        if date:
            day |= {"date": date.isoformat(), "weekday": weekday}
        if month:
            day |= {"month": MONTH_NAMES[month - 1], "season": season_of_month(month)["season"]}
        if meat_free:
            day["meat_free_day"] = True
        day |= {
            "meals": meal_list, "totals": totals,
            "macro_percent_of_energy": macro_percent_of_energy(totals),
            "macro_energy_kcal": _round(totals["protein_g"] * 4 + totals["carbs_g"] * 4
                                        + totals["fat_g"] * 9),
        }
        if suggested:
            day["suggested_adjustments"] = suggested
        if unresolved:
            day["unresolved_shortfalls"] = unresolved
        day["versus_target"] = {
            key: {"target": targets[key], "day": totals["kcal" if key == "energy_kcal" else key],
                  "difference_percent": diff[key]}
            for key in ("energy_kcal", "protein_g", "carbs_g", "fat_g")
        }
        day["food_groups"] = list(dict.fromkeys(GROUP_OF[i["role"]] for i in items))
        if checks:
            day["limit_checks"] = checks
        day["warnings"] = day_warnings
        plan_days.append(day)

    return _tidy(_report(req, plan_days, grocery, data_gaps, day_totals, {
        "pool": pool, "excluded": excluded, "staple_found": staple_found, "slots": slots,
        "season": _season_block(context, pool_for, month_of_day, days),
        "warnings": warnings, "notes": notes,
    }))


def _report(req, plan_days, grocery, data_gaps, day_totals, extra):
    """The whole-plan summary around the days."""
    days, meals, diet, avoid = req["days"], req["meals"], req["diet"], req["avoid"]
    targets, carb_mode, context = req["targets"], req["carb_mode"], req["context"]
    count = len(plan_days)

    def average(k):
        return _round(_mean([t[k] for t in day_totals]), 0 if k == "kcal" else 1)

    distinct = len(grocery)
    all_warnings = list(extra["warnings"]) + list(dict.fromkeys(
        f"Day {d['day']}: {w}" for d in plan_days for w in d["warnings"]))
    if distinct < 12:
        all_warnings.append(f"Only {distinct} different foods were available for the {count}-day "
                            "plan, so variety is limited.")

    names = {"energy_kcal": "energy", "protein_g": "protein", "carbs_g": "carbohydrate",
             "fat_g": "fat"}
    checked = [k for k in TARGET_TOLERANCE if not (carb_mode and k == "energy_kcal")]
    by_nutrient = {}
    for k in checked:
        diffs = [d["versus_target"][k]["difference_percent"] for d in plan_days]
        diffs = [x for x in diffs if x is not None]
        average_diff = _mean(diffs)
        by_nutrient[k] = {
            "tolerance_percent": TARGET_TOLERANCE[k],
            "average_difference_percent": None if average_diff is None else _round(average_diff, 1),
            "days_outside_tolerance": sum(1 for x in diffs if abs(x) > TARGET_TOLERANCE[k]),
        }
    all_within = all(by_nutrient[k]["days_outside_tolerance"] == 0 for k in checked)
    misses = []
    for k in checked:
        row = by_nutrient[k]
        if row["days_outside_tolerance"] > 0:
            misses.append(
                f"{names[k]} was more than {TARGET_TOLERANCE[k]}% from its target on "
                f"{row['days_outside_tolerance']} of {count} days (average "
                f"{_signed(row['average_difference_percent'])}%)")
    outcome = (f"In this plan, {'; '.join(misses)}." if misses else
               "In this plan, every target was within its tolerance on every day.")

    off = [d["day"] for d in plan_days
           if d["versus_target"]["carbs_g"]["difference_percent"] is not None
           and abs(d["versus_target"]["carbs_g"]["difference_percent"])
           > TARGET_TOLERANCE["carbs_g"]]
    followed = carb_mode and not off
    average_carbs = _round(_mean([t["carbs_g"] for t in day_totals]), 1)
    target_carbs = targets["carbs_g"]
    carb_diff = (_round(((average_carbs - target_carbs) / target_carbs) * 100, 1)
                 if target_carbs else None)
    tolerance = TARGET_TOLERANCE["carbs_g"]
    if carb_mode and followed:
        carb_reason = (f"carb_g_per_day was sent and every day is within {tolerance}% of "
                       f"{_js(target_carbs)} g.")
    elif carb_mode:
        many = len(off) > 1
        carb_reason = (
            f"carb_g_per_day was sent, but day{'s' if many else ''} "
            f"{', '.join(str(x) for x in off)} {'are' if many else 'is'} more than {tolerance}% "
            f"from {_js(target_carbs)} g, because portion limits stopped the foods reaching it. "
            "See the day warnings.")
    else:
        compared = ""
        if carb_diff is not None:
            compared = f", {_js(abs(carb_diff))}% {'below' if carb_diff < 0 else 'above'} that"
        carb_reason = (
            f"false because no carb_g_per_day was sent: portions are sized to the "
            f"{_js(targets['energy_kcal'])} kcal energy target and carbohydrate "
            f"({_js(target_carbs)} g) is what is left after protein and fat. This is true only "
            f"when carb_g_per_day is sent and every day lands within {tolerance}% of it. "
            f"Carbohydrate averaged {_js(average_carbs)} g a day{compared}; versus_target shows "
            "each day.")

    average_kcal = _mean([t["kcal"] for t in day_totals])
    average_macro = _mean([t["protein_g"] * 4 + t["carbs_g"] * 4 + t["fat_g"] * 9
                           for t in day_totals])
    energy_gap = ((average_kcal - average_macro) / average_kcal) * 100 if average_kcal else 0
    notes = list(extra["notes"])
    if energy_gap >= 3:
        notes.append(
            f"Energy is the food table's kcal, which averaged {_js(_round(average_kcal))} kcal a "
            "day here. Protein, carbohydrate and fat at 4, 4 and 9 kcal per gram supply about "
            f"{_js(_round(average_macro))} kcal ({_js(_round(energy_gap, 1))}% less), because the "
            "table's energy values can include components that 4/4/9 does not, such as fibre. So "
            "a day can meet its energy target while its protein, carbohydrate or fat grams, which "
            "are built from 4/4/9, fall a little short.")
    notes.append("Foods are used as the Malawi Food Composition Table lists them (cooked or ready "
                 "to eat). Nsima, porridge and relishes are sized by weight, so the gram amounts "
                 "matter more than the household measures, which are approximate.")
    notes.append("Limits for sodium, potassium and phosphorus are checked, not enforced. For "
                 "kidney disease use /renal-nutrition/food-plan; for diabetes use "
                 "/diabetes/exchange-plan with a dietitian.")

    shopping = sorted(grocery.values(), key=lambda g: -g["grams"])
    summary = {
        "days": count,
        "label": f"{count}-day plan: average per day",
        "average_per_day": {k: average(k) for k in NUTRIENTS},
        "different_foods": distinct,
        "shopping_list": [g | {"grams": _round(g["grams"])} for g in shopping],
    }
    start = context["start_date"]
    return {
        "targets": targets,
        "options": {
            "days": days,
            "meals_per_day": len(extra["slots"]) if context["ramadan"] else meals,
            "diet": diet, "avoid": avoid, "carbohydrate_target_followed": followed,
            "carbohydrate_target": {
                "mode": "supplied_g_per_day" if carb_mode else "remainder_of_energy",
                "target_g": target_carbs, "followed": followed, "tolerance_percent": tolerance,
                "average_g": average_carbs, "reason": carb_reason,
            },
            "start_date": start, "language": context["language"], "budget": context["budget"],
            "staple_pattern": context["staple_pattern"],
        },
        "plan": plan_days,
        "summary": summary,
        "week": {
            "note": "Kept for older clients and now identical to summary: it covers the "
                    f"{count} days requested, not necessarily a week. Use summary.",
            "average_per_day": summary["average_per_day"],
            "different_foods": summary["different_foods"],
            "shopping_list": summary["shopping_list"],
        },
        "target_check": {"all_days_within_tolerance": all_within, "by_nutrient": by_nutrient},
        "data_gaps": {
            k: {"foods_without_value": list(foods)[:8],
                "note": "The food table has no value for these foods, so the day's total for this "
                        "nutrient is a minimum."}
            for k, foods in data_gaps.items()
        },
        "dietary_assessment_payload": {
            "days": [{"date": _date_at(start, i).isoformat() if start else None,
                      "label": f"Day {i + 1}", "intake": dict(t)}
                     for i, t in enumerate(day_totals)],
            "note": "POST this to /dietary-assessment with the person's age, sex and life stage "
                    "for a DRI check (remove 'date' and 'label' if your client is strict).",
        },
        "season": extra["season"],
        "culture": _culture_block(context, extra["staple_found"]),
        "foods_used": {"pool_size": {r: len(extra["pool"][r]) for r in ROLES},
                       "rows_left_out": extra["excluded"]},
        "warnings": all_warnings,
        "notes": notes,
        "method": "Foods are chosen by role from Malawian meal patterns and rotated across the "
                  "days. Grams are then adjusted, within normal portion limits, toward the "
                  "targets: protein foods toward the protein target, oil toward the fat target, "
                  "and staples toward the energy (or carbohydrate) target. These are aims, not "
                  "guarantees: where portion limits stop a target being reached, the gap is shown "
                  "in versus_target and the warnings, with foods that could help close it. "
                  f"{outcome}",
        "sources": [
            "Malawi Food Composition Table (foods table)",
            "Energy targets: Krause 16th ed. ch. 2 via the energy engine (when computed)",
            "Household measures: Malawian measures already used by /foods/{id}/serving-sizes",
        ],
        "disclaimer": DISCLAIMER,
    }


INPUT_HELP = {
    "energy_kcal": (
        "Daily energy target (800 to 6000). Or send sex, age_years, weight_kg, height_cm and "
        "pal_category (the energy engine's other fields also work, such as pregnancy and "
        "lactation) and the target is calculated."
    ),
    "energy_adjust_kcal": (
        "Optional, -1500 to 1500 added to the energy target (for example -500 for gradual weight "
        "loss, +500 for gain)."
    ),
    "protein_g": "Optional. Or protein_g_per_kg (needs weight_kg), or protein_pct (default 15% of energy).",
    "fat_pct": "Optional, 15 to 40 (default 25% of energy).",
    "carb_g_per_day": (
        "Optional. Follows this carbohydrate target instead of energy (useful with a clinician's "
        "carbohydrate prescription); energy then results from the foods."
    ),
    "days": "1 to 7 (default 7).",
    "meals_per_day": "3, 4 (default, adds an afternoon snack) or 5 (adds a morning snack).",
    "diet": (
        "omnivore | vegetarian | vegan (default omnivore). vegetarian leaves out fish and meat; "
        "vegan also leaves out eggs and milk."
    ),
    "avoid": (
        "Up to 20 words; any food whose name contains one is left out (for example [\"fish\", "
        "\"groundnut\"] for allergies)."
    ),
    "exclude_ids": "Up to 100 food ids to leave out.",
    "max_sodium_mg": (
        "Optional limits (also max_potassium_mg, max_phosphorus_mg). Checked and flagged, not "
        "enforced."
    ),
    "start_date": (
        "Optional YYYY-MM-DD. Sets the month for the seasonal calendar, labels each day with its "
        "date and weekday, and moves the season on if the plan crosses into a new month."
    ),
    "month": (
        "Optional, 1 to 12 or a name (November). Used when there is no start_date. If neither is "
        "sent, the current month in Malawi is used."
    ),
    "seasonal": "Optional boolean (default true). false ignores the seasonal calendar.",
    "region": (
        "Optional: north, lakeshore, central, south. A broad tendency that sets the usual staple "
        "(cassava or maize) and, on the lake, puts fish first in the relish rotation. "
        "staple_preference overrides it."
    ),
    "staple_preference": (
        "Optional: maize, cassava, sorghum_millet, mixed. Chooses which kind of nsima is used "
        "when the foods table has it."
    ),
    "staple_pattern": (
        "nsima_twice (default: nsima at lunch and dinner, the usual Malawian pattern) or varied "
        "(rice or a root at some dinners)."
    ),
    "dietary_rules": (
        "Optional list from halal, no_pork, no_beef. halal and no_pork leave out pork and pig "
        "products; halal also leaves out alcohol, gelatine and blood. no_beef leaves out beef."
    ),
    "meatless_days": "Optional list of weekdays with no meat (fish, eggs and milk still used). Needs start_date.",
    "ramadan": (
        "Optional boolean. Builds the day as suhoor, iftar, dinner and a late snack instead of "
        "regular meals."
    ),
    "language": (
        "en (default) or ny: meal names in Chichewa. Local food names from the foods table are "
        "always shown as local_name."
    ),
    "budget": (
        "standard (default) or low (no meat in the relish rotation; beans, small fish, eggs, "
        "groundnuts and leafy vegetables)."
    ),
}

ADJUSTMENT_HELP = {
    "where": (
        "plan[].suggested_adjustments (a list, present only on a day that is below its protein, "
        "carbohydrate or fat target by more than the tolerance) and plan[].unresolved_shortfalls "
        "(present when a below-target nutrient has no suitable adjustment)."
    ),
    "types": {
        "replacement": (
            "Take some or all of one food in the day out and put a different, fresh food in its "
            "place in the same meal. Energy-aware: it is preferred when the day already meets its "
            "energy target."
        ),
        "addition": "Add a portion of a food to the day.",
    },
    "fields": {
        "for": "protein_g | carbs_g | fat_g: the shortfall this option addresses.",
        "type": "replacement | addition.",
        "food_id, food, role, grams, household": (
            "The suggested food and portion (kept for older clients). The same data is in "
            "suggested, which also gives the meal and, when it applies, availability (in season "
            "or peak season)."
        ),
        "original": (
            "Replacements only (null for additions): the food being replaced, its meal, "
            "grams_in_plan, replace_grams (how much comes out), remaining_grams, household, and "
            "removes (the nutrient and kcal that come out)."
        ),
        "adds": "What the suggested food contributes on its own: the nutrient in grams and kcal.",
        "net_change": "What the day gains or loses overall: for a replacement, adds minus removes.",
        "projected_day_totals": (
            "All the day's nutrients after the change, worked from the foods table. A nutrient "
            "the table has no value for counts as 0, so those totals are minimums "
            "(incomplete_nutrients lists them)."
        ),
        "projected_macro_percent_of_energy": (
            "Protein, carbohydrate and fat as a share of energy after the change, by the same "
            "calculation as the day's own macro_percent_of_energy."
        ),
        "projected_versus_target": (
            "Percent difference from target after the change for energy_kcal, protein_g, carbs_g "
            "and fat_g."
        ),
        "energy_check": (
            "reference_kcal, tolerance_percent, projected_kcal and within_tolerance. The "
            "reference is the energy target, or in a carb_g_per_day plan the energy the three "
            "macro targets imply."
        ),
        "corrects_shortfall": (
            "true when the nutrient is back within its tolerance after the change; false for a "
            "partial correction."
        ),
        "closes_percent_of_gap": "How much of the shortfall the change closes (net_change as a percent of the gap).",
        "reason": "One sentence stating the swap or addition and its effect on the day.",
    },
    "rules": [
        (
            "Foods come only from the day's usable pool, so diet, avoid, exclude_ids, "
            "dietary_rules, season, meatless_days and (for budget low) meat are respected. "
            "Nothing excluded is suggested."
        ),
        (
            "Each option is projected onto the whole day. It is kept only if energy stays within "
            "7% of the reference (or, when the day is already outside, moves closer to it), the "
            "nutrient does not overshoot its tolerance, and no other macronutrient that was "
            "within tolerance is pushed outside it."
        ),
        (
            "An addition must close at least half of the gap. A replacement can only bring in as "
            "much as the food it removes, so it must close at least 30%; below 100% it is marked "
            "corrects_shortfall false."
        ),
        (
            "Ranking: fully corrects the gap, then closest to the energy reference, then in "
            "season, then fish first on the lake, then cheaper roles, then closeness to target. "
            "Up to 2 replacements and 2 additions per nutrient."
        ),
        (
            "A replacement always keeps a staple or relish in the meal: a main staple is only "
            "removed entirely when another staple is in the same meal."
        ),
    ],
    "unresolved_shortfalls": (
        "When no option qualifies: for, shortfall_g, shortfall_percent, reason (why, from the "
        "checks that failed) and blocked_by (no_foods_available, portion_limits, "
        "energy_above_tolerance, energy_below_tolerance, protein_out_of_tolerance, "
        "carbohydrate_out_of_tolerance, fat_out_of_tolerance, overshoots_target). The day's "
        "warning carries the same reason."
    ),
    "limits": (
        "A planning aid built from the foods table's values. Portions are suggestions, not "
        "prescriptions, and the projections assume the rest of the day is eaten as planned."
    ),
}


def reference():
    """What GET /meal-plan/reference describes."""
    def months(numbers):
        return [MONTH_NAMES[m - 1] for m in numbers] if numbers else None

    return {
        "purpose": "Builds a 1 to 7 day Malawian meal plan sized to energy, protein, fat and "
                   "carbohydrate targets, from the foods table.",
        "input": INPUT_HELP,
        "seasonal_calendar": [
            {"id": r["id"], "left_out_outside_months": months(r["hard"]),
             "peak_months": months(r["peak"]), "all_year": r["year_round"],
             "confidence": r["confidence"]}
            for r in SEASONAL_RULES
        ],
        "seasonal_sources": SEASON_SOURCES,
        "seasonal_limits": "Compiled from published sources, not measured data; availability "
                           "varies by district, altitude, irrigation and year.",
        "age": "People aged 2 years and over. Infants and toddlers are refused: use "
               "/paediatric/plan and complementary feeding guidance.",
        "roles": [
            {"role": r, "group": GROUP_OF[r],
             "portion_limits_g": {"min": LIMITS[r][0], "max": LIMITS[r][1]},
             "household": ({"unit": HOUSEHOLD[r][0], "g": HOUSEHOLD[r][1]}
                           if r in HOUSEHOLD else None)}
            for r in ROLES
        ],
        "meal_patterns": {
            "breakfast": "porridge, root or bread/fritter, with egg, milk or groundnuts, and fruit",
            "lunch_and_dinner": "nsima (or rice or root at dinner) with a vegetable relish, a "
                                "protein relish (beans, fish, meat or insects, egg) and a little oil",
            "snacks": "fruit, milk, groundnuts, bread or a root",
            "energy_shares": {str(k): [list(pair) for pair in v] for k, v in SLOTS.items()},
        },
        "food_selection": "Only foods that are cooked, ready to eat or fresh fruit are used. Raw "
                          "items, flours, dried powders, baby foods and rows whose energy does not "
                          "match their own macronutrients (more than 35% apart) are left out and "
                          "counted in foods_used.rows_left_out.",
        "suggested_adjustments": ADJUSTMENT_HELP,
        "tolerances": "A day is flagged when energy is more than 7% from target (carbohydrate 10% "
                      "in carbohydrate mode), protein more than 10%, or fat more than 20%.",
        "sources": ["Malawi Food Composition Table (foods table)", "Krause 16th ed. ch. 2 (energy)",
                    "IOM AMDR for the macronutrient defaults"],
        "disclaimer": DISCLAIMER,
    }
