"""Sports nutrition calculators, ported from chakudya-api (src/sportsNutrition.js).

Pure: no I/O. The textbook's tables and boxes (activity factors, body fat standards, pre-event
meals, sweat electrolytes, fluid figures, supplement doses, known issues) come from
clinical_reference_values, condition 'sports_nutrition'. None of those rows is in this repo.

Named-exercise energy (activity_log) is passed in by the caller; this module does not look it up.
"""

import math
import re

from cnr_api.clinical import dietary, energy, food_energy, pregnancy
from cnr_api.clinical.energy import js, round_to
from cnr_api.clinical.muac import InputError
from cnr_api.clinical.pregnancy import _num, _plain, _present, _range, _read

SOURCE = ("Krause and Mahan's Food and the Nutrition Care Process, 16th ed., ch. 23 (Nutrition in "
          "Exercise and Sports Performance)")
NOT_ADVICE = ("Reference calculation from a textbook chapter. Individual needs vary with sport, "
              "training phase, body size, climate and health. A sports dietitian's judgement "
              "applies.")
NOT_LOADED = "Load the private sports nutrition seed into clinical_reference_values."
KG_PER_LB = 0.45359237
ML_PER_OZ = 29.5735
MACROS = ("carbohydrate", "protein", "fat")


class Reference(pregnancy.Reference):
    condition = "sports_nutrition"
    missing = NOT_LOADED


KCAL_PER_KG_TIERS = [
    {"id": "general_fitness", "label": "Overall fitness program (30-40 min/day, 3 times/week)",
     "min": 25, "max": 35, "note": "roughly 1800-2400 kcal/day"},
    {"id": "training_90_min", "label": "Training about 90 min/day", "min": 45, "max": 50,
     "note": "and in certain sports even more"},
    {"id": "intense_training",
     "label": "2-3 h/day 5-6 times/week, or 3-6 h in 1-2 workouts/day 5-6 days/week",
     "min": 50, "max": 80,
     "note": "example in the chapter: 50 kg athlete, 2500-4000 kcal/day"},
    {"id": "elite_large", "label": "Elite athletes or athletes with larger bodies",
     "min": 150, "max": 200,
     "note": "printed as 7500-10,000 kcal/day, which only matches a body of about 50 kg (see "
             "known issues)",
     "as_printed": True},
]


def _profile(label, carbohydrate, protein, source, printed=None):
    out = {"label": label, "carbohydrate": carbohydrate, "protein": protein, "fat": (0.5, 1.5),
           "source": source}
    if printed:
        out["printed_percent"] = printed
    return out


MACRO_PROFILES = {
    "general_fitness": _profile(
        "General fitness, moderate activity", (3, 5), (0.8, 1.0),
        "Macronutrients section (45-55% / 10-15% / 25-35% of energy)",
        {"carbohydrate": (45, 55), "protein": (10, 15), "fat": (25, 35)}),
    "general_training": _profile(
        "Competitive athlete, general training needs", (5, 7), (1.2, 2.0),
        "Carbohydrate Recommendations (5-7 g/kg/day); Protein (1.2-2 g/kg/day)"),
    "endurance": _profile(
        "Endurance athlete", (7, 10), (1.2, 2.0),
        "Carbohydrate Recommendations (7-10 g/kg/day for endurance athletes)"),
    "elite_endurance": _profile(
        "Elite athlete training 5-6 h/day", (7, 12), (1.2, 2.0),
        "Carbohydrate Recommendations (as much as 12 g/kg/day; 420-720 g for a 60 kg athlete)"),
    "resistance_hypertrophy": _profile(
        "Resistance training for muscle hypertrophy", (5, 7), (1.2, 2.0),
        "Protein for Muscle Hypertrophy (1.2-2 g/kg/day); carbohydrate as for general training"),
}
SUPPLEMENT_IDS = ("caffeine", "creatine", "beta_alanine", "hmb", "beetroot_juice")


def _body(body):
    if not isinstance(body, dict):
        raise InputError("body must be a JSON object")
    return body


def _slug(value):
    return re.sub(r"[\s-]+", "_", str(value).strip().lower())


def _optional_sex(inp):
    if not _present(inp.get("sex")):
        return None
    sex = energy.normalize_sex(inp["sex"])
    if not sex:
        raise InputError("'sex' must be male or female")
    return sex


def _activity_levels(tables):
    return list(tables.table("activity_level").values())


# ── energy ───────────────────────────────────────────────────────────────────

ENERGY_FIELDS = {
    "weight_kg": (30, 250, True, "kilograms"), "lean_body_mass_kg": (20, 200),
    "body_fat_percent": (2, 60), "activity_multiplier": (1, 2.5), "age_years": (0, 120),
    "height_cm": (100, 260),
}


def _exercise(raw, weight):
    if not _present(raw):
        return []
    if not isinstance(raw, list) or not raw:
        raise InputError("exercise must be a non-empty array of { mets, minutes, label? }")
    if len(raw) > 20:
        raise InputError("at most 20 exercise entries")
    out = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            raise InputError(f"exercise[{i}] must be an object")
        mets, minutes = _num(item.get("mets")), _num(item.get("minutes"))
        if not 1 <= mets <= 25:
            raise InputError(f"exercise[{i}].mets must be between 1 and 25")
        if not 0 < minutes <= 1440:
            raise InputError(f"exercise[{i}].minutes must be above 0 and at most 1440")
        per_minute = 0.0175 * weight * mets
        label = item.get("label")
        out.append(({"label": str(label)[:60] if label else f"{js(mets)} METs", "mets": mets,
                     "minutes": minutes, "kcal_per_minute": round_to(per_minute, 2),
                     "kcal": round_to(per_minute * minutes, 1)}, per_minute * minutes))
    return out


def energy_requirement(body, tables, activity_log=None):
    """Cunningham REE, activity factor, listed exercise and thermic effect of food."""
    inp = _body(body)
    v = _read(inp, ENERGY_FIELDS)
    weight, lean, body_fat = v["weight_kg"], v["lean_body_mass_kg"], v["body_fat_percent"]
    warnings, notes = [], []
    if lean is not None and body_fat is not None:
        raise InputError("give lean_body_mass_kg or body_fat_percent, not both")
    if lean is None and body_fat is None:
        raise InputError("the Cunningham equation needs lean body mass: give lean_body_mass_kg, "
                         "or body_fat_percent with weight_kg")
    if lean is not None:
        if lean > weight:
            raise InputError("lean_body_mass_kg cannot be more than weight_kg")
        fat_kg = weight - lean
    else:
        fat_kg = weight * body_fat / 100
        lean = weight - fat_kg
    sex = _optional_sex(inp)
    fat_percent = fat_kg / weight * 100
    if sex:
        floor = tables.need("body_fat", "lowest_adult")[sex]
        if fat_percent < floor:
            warnings.append(
                f"Body fat {js(round_to(fat_percent, 1))}% is below the lowest reference value "
                f"for adult {'males' if sex == 'male' else 'females'} ({js(floor)}%, Table 23.1). "
                "Check the figures.")
    age = v["age_years"]
    if age is not None and age < 18:
        warnings.append("The Cunningham equation is recommended in the chapter for active adults. "
                        "For adolescents use POST /energy/requirements (IOM equations).")

    ree = 500 + 22 * lean
    lean_text = js(round_to(lean, 2))
    from_fat = "" if body_fat is None else (
        f" ({js(weight)} kg - {js(round_to(fat_kg, 2))} kg fat at {js(body_fat)}%)")
    steps = [f"Lean body mass {lean_text} kg{from_fat}",
             f"REE = 500 + 22 x {lean_text} = {js(round_to(ree, 1))} kcal"]

    level, multiplier, multiplier_label = None, None, None
    given_level = inp.get("activity_level")
    given = v["activity_multiplier"]
    if _present(given_level) and given is not None:
        raise InputError("give activity_level or activity_multiplier, not both")
    if _present(given_level):
        levels = _activity_levels(tables)
        ident = _slug(given_level)
        level = next((item for item in levels if item["id"] == ident), None)
        if not level:
            raise InputError(f"unknown activity_level '{str(given_level)[:40]}'. Use "
                             f"{', '.join(item['id'] for item in levels)}")
        multiplier, multiplier_label = level["factor"], f"{level['label']}, Box 23.2"
    elif given is not None:
        multiplier, multiplier_label = given, "supplied by the caller"
        factors = [item["factor"] for item in _activity_levels(tables)]
        if multiplier not in factors:
            notes.append("The activity multiplier is not one of the five in Box 23.2 "
                         f"({', '.join(js(f) for f in factors)}). The chapter's own case study "
                         "uses 1.4, 1.6 and 1.73.")

    exercise = _exercise(inp.get("exercise"), weight)
    log = activity_log if isinstance(activity_log, dict) else None
    if multiplier is None and not exercise and log is None:
        raise InputError("give activity_level, activity_multiplier, exercise [{mets, minutes}] "
                         "or activity_log")
    base = ree if multiplier is None else ree * multiplier
    if multiplier is None:
        steps.append("No activity factor: daily non-exercise movement is not counted. Add "
                     "activity_level sedentary for it.")
    else:
        steps.append(f"REE x activity factor {js(multiplier)} ({multiplier_label}) = "
                     f"{js(round_to(base))} kcal")
    by_mets = sum(kcal for _, kcal in exercise)
    from_log = 0
    if log is not None:
        total_log = _num((log.get("total") or {}).get("kcal"))
        from_log = total_log if math.isfinite(total_log) else 0
    exercise_kcal = by_mets + from_log
    if exercise:
        steps.append(f"Exercise by METs: 0.0175 x {js(weight)} kg x METs x minutes = "
                     f"{js(round_to(by_mets))} kcal")
    if log is not None:
        steps.append(f"Exercise from the activity table (Appendix 10): {js(from_log)} kcal")
    if level and level["id"] in ("very_active", "extra_active") and exercise_kcal > 0:
        warnings.append("The chosen activity level already includes training. Listing exercise "
                        "as well counts it twice. Use sedentary or lightly_active for daily life "
                        "when you list exercise separately.")
    if not level and multiplier is not None and multiplier >= 1.55 and exercise_kcal > 0:
        warnings.append("A high activity multiplier already includes training. Listing exercise "
                        "as well may count it twice.")
    if log is not None:
        warnings.append("Appendix 10 does not say whether resting energy is included in its kcal "
                        "per hour. If it is, adding it to REE counts the resting part of that hour "
                        "twice.")

    subtotal = base + exercise_kcal
    tef_on = inp.get("tef") is not False and inp.get("tef") != "false"
    tef = subtotal * 0.1 if tef_on else 0
    total = subtotal + tef
    if tef_on:
        steps.append(f"Thermic effect of food = 10% x {js(round_to(subtotal))} = "
                     f"{js(round_to(tef))} kcal (separate step in Box 23.2)")
    steps.append(f"Total daily energy requirement = {js(round_to(total))} kcal")
    notes.append("Box 23.2 adds TEF as its own step. POST /energy/requirements does not, because "
                 "its multipliers already include it. Do not mix the two methods.")
    notes.append("The chapter rounds intermediate values (for example REE 2075 x 1.9 = 3942), so "
                 "a hand calculation can differ from this result by 1 kcal.")

    per_kg = total / weight
    tiers = [{"id": t["id"], "label": t["label"], "min": t["min"], "max": t["max"],
              "within": t["min"] <= per_kg <= t["max"],
              **({"as_printed": True} if t.get("as_printed") else {})}
             for t in KCAL_PER_KG_TIERS]
    if per_kg > 80 and not any(t["within"] for t in tiers):
        warnings.append(f"{js(round_to(per_kg, 1))} kcal/kg/day is above the 50-80 kcal/kg range "
                        "the chapter gives for intense training. Check the activity inputs.")
    if tiers[-1]["within"]:
        warnings.append("This falls in the elite tier printed as 150-200 kcal/kg, which only "
                        "matches a body of about 50 kg. See known issues.")

    mifflin = None
    height = v["height_cm"]
    if sex and age is not None and age >= 18 and height is not None:
        other = 10 * weight + 6.25 * height - 5 * age + (5 if sex == "male" else -161)
        mifflin = {
            "ree_kcal": round_to(other, 1), "difference_kcal": round_to(ree - other, 1),
            "difference_percent": round_to((ree - other) / other * 100, 1),
            "note": "Cross-check only. Cunningham uses lean body mass and is the chapter's best "
                    "predictor for active adults; Mifflin-St Jeor is what POST "
                    "/energy/requirements uses."}
        if abs(ree - other) / other > 0.15:
            warnings.append("Cunningham and Mifflin-St Jeor differ by more than 15%. Check the "
                            "body fat or lean mass figure.")

    return _plain({
        "method": "Cunningham REE with Box 23.2 activity factor and thermic effect of food "
                  "(chapter 23)",
        "inputs_used": {"weight_kg": weight, "lean_body_mass_kg": round_to(lean, 2),
                        "fat_mass_kg": round_to(fat_kg, 2),
                        "body_fat_percent": round_to(fat_percent, 1),
                        "activity_level": level["id"] if level else None,
                        "activity_multiplier": multiplier, "tef_included": tef_on},
        "ree_kcal": round_to(ree, 1),
        "activity": {"multiplier": multiplier, "label": multiplier_label,
                     "base_kcal": round_to(base), "exercise": [shown for shown, _ in exercise],
                     "exercise_from_activity_log_kcal": None if log is None else from_log,
                     "exercise_total_kcal": round_to(exercise_kcal)},
        "tef_kcal": round_to(tef), "total_kcal": round_to(total),
        "total_kj": round_to(total * 4.184), "kcal_per_kg": round_to(per_kg, 1),
        "kcal_per_kg_tiers": tiers, "mifflin_cross_check": mifflin, "steps": steps,
        "warnings": warnings, "notes": notes,
        "sources": [SOURCE + " - Energy, Estimation of Energy Requirements, Boxes 23.1 and 23.2"],
        "disclaimer": NOT_ADVICE,
    })


# ── macronutrients ───────────────────────────────────────────────────────────

def _status(value, limits):
    if value < limits[0]:
        return "below"
    return "above" if value > limits[1] else "within"


def _energy_check(energy_kcal, age, kg, profile, macros, warnings):
    per_gram = food_energy.KCAL_PER_GRAM
    carb, protein = (macros[m]["midpoint_grams"] for m in ("carbohydrate", "protein"))
    used = carb * per_gram["carbohydrate"] + protein * per_gram["protein"]
    if used > energy_kcal:
        warnings.append(f"The carbohydrate and protein midpoints alone ({js(round_to(used))} "
                        f"kcal) exceed the energy given ({js(energy_kcal)} kcal). Lower the "
                        "targets or recheck the energy.")
    fat = max(0, (energy_kcal - used) / per_gram["fat"])
    fat_per_kg = fat / kg

    def percent(grams, name):
        return round_to(grams * per_gram[name] / energy_kcal * 100, 1)

    split = {
        "carbohydrate": {"grams": carb, "percent_of_energy": percent(carb, "carbohydrate")},
        "protein": {"grams": protein, "percent_of_energy": percent(protein, "protein")},
        "fat": {"grams": round_to(fat), "g_per_kg": round_to(fat_per_kg, 2),
                "percent_of_energy": percent(fat, "fat"),
                "status_vs_range": _status(fat_per_kg, profile["fat"])}}
    check = {"energy_kcal": energy_kcal, "at_midpoints": split,
             "note": "Fat is what is left of the energy after the carbohydrate and protein "
                     "midpoints."}
    if split["fat"]["status_vs_range"] == "above":
        warnings.append(f"Left-over energy would put fat at {js(round_to(fat_per_kg, 2))} g/kg, "
                        "above the 0.5-1.5 g/kg guide. Raise carbohydrate or protein, or recheck "
                        "the energy.")
    if split["fat"]["status_vs_range"] == "below":
        warnings.append(f"Left-over energy would put fat at {js(round_to(fat_per_kg, 2))} g/kg, "
                        "below the 0.5-1.5 g/kg guide. The carbohydrate and protein midpoints "
                        "take most of the energy.")
    bucket = "adults" if age is None else dietary._amdr_bucket(age)
    ranges = dietary.AMDR[bucket]
    midpoints = {}
    for name in MACROS:
        value = split[name]["percent_of_energy"]
        limits = (ranges[name]["min_percent"], ranges[name]["max_percent"])
        midpoints[name] = {"percent": value, "status": _status(value, limits)}
    amdr = {"age_bucket": bucket, "ranges_percent_of_energy": ranges, "at_midpoints": midpoints,
            "note": "The DRI AMDR (also behind GET /dri) is the healthy-population range. "
                    "Athlete targets in g/kg can sit outside it, particularly carbohydrate above "
                    "65% on heavy training days."}
    return check, amdr


def _intake_check(intake, kg, profile, warnings):
    if not isinstance(intake, dict):
        raise InputError("intake must be an object { carbohydrate_g, protein_g, fat_g }")
    try:
        food = food_energy.compute({f"{m}_g": intake.get(f"{m}_g") for m in MACROS})
    except InputError as error:
        raise InputError(f"intake: {error}") from None
    found = {line["nutrient"]: line for line in food["breakdown"]}
    per = {}
    for name in MACROS:
        grams = _num(intake.get(f"{name}_g"))
        if math.isnan(grams):
            continue
        ratio = grams / kg
        low, high = profile[name]
        per[name] = {"grams": grams, "g_per_kg": round_to(ratio, 2),
                     "target_g_per_kg": {"min": low, "max": high},
                     "status": _status(ratio, profile[name]),
                     "percent_of_energy": found.get(name, {}).get("percent_of_energy")}
    carb = per.get("carbohydrate")
    if carb and carb["status"] == "below":
        warnings.append(f"Carbohydrate intake of {js(carb['g_per_kg'])} g/kg is below the "
                        f"{js(profile['carbohydrate'][0])} g/kg minimum for this profile.")
    return {"energy_kcal": food["total"]["kcal"], "nutrients": per}


def macronutrients(body):
    inp = _body(body)
    v = _read(inp, {"weight_kg": (30, 250, True, "kilograms"), "energy_kcal": (800, 15000),
                    "age_years": (1, 120)})
    kg = v["weight_kg"]
    ident = _slug("" if inp.get("profile") is None else inp["profile"])
    profile = MACRO_PROFILES.get(ident)
    if not profile:
        raise InputError(f"'profile' is required. Use {', '.join(MACRO_PROFILES)}")
    warnings, notes = [], []
    macros = {}
    for name in MACROS:
        low, high = profile[name]
        per_gram = food_energy.KCAL_PER_GRAM[name]
        macros[name] = {"g_per_kg": {"min": low, "max": high},
                        "grams": _range(low * kg, high * kg),
                        "midpoint_grams": round_to((low + high) / 2 * kg),
                        "kcal": _range(low * kg * per_gram, high * kg * per_gram)}
        if "printed_percent" in profile:
            low_percent, high_percent = profile["printed_percent"][name]
            macros[name]["printed_percent_of_energy"] = {"min": low_percent, "max": high_percent}
    notes.append("Midpoints are the middle of a printed range, a starting point and not a "
                 "recommendation. Carbohydrate is meant to be adjusted to training load, with "
                 "more on heavy days (nutrition periodization).")
    if ident != "general_fitness":
        notes.append("The chapter prints fat as 0.5-1.5 g/kg (25-35% of energy) for general "
                     "fitness only. It is applied here as the guide for athletes too.")
    if ident == "elite_endurance":
        notes.append("The chapter prints this as 420-720 g of carbohydrate a day for a 60 kg "
                     "athlete (7-12 g/kg).")
    protein = {
        "per_meal_g": round_to(0.3 * kg),
        "per_meal_rule": "0.3 g/kg every 3-5 hours spreads protein through the day",
        "minimum_per_meal_g": 30,
        "minimum_per_meal_note": "at least 30 g of high-quality protein per meal, with about "
                                 "2.5 g leucine, optimally stimulates synthesis for hypertrophy",
        "after_resistance_exercise_g": _range(20, 25),
        "note": "20-25 g of high-quality protein after resistance exercise maximizes muscle "
                "protein synthesis. 40 g gave no extra response in young resistance-trained "
                "males."}
    if ident == "resistance_hypertrophy":
        protein["before_sleep_g"] = _range(27.5, 40, 1)
        protein["before_sleep_note"] = "studies used 27.5-40 g of casein before sleep"
    check = amdr = intake = None
    if v["energy_kcal"] is not None:
        check, amdr = _energy_check(v["energy_kcal"], v["age_years"], kg, profile, macros,
                                    warnings)
    if _present(inp.get("intake")):
        intake = _intake_check(inp["intake"], kg, profile, warnings)
    return _plain({
        "profile": {"id": ident, "label": profile["label"], "source": profile["source"]},
        "weight_kg": kg, "macronutrients": macros, "protein_distribution": protein,
        "energy_check": check, "amdr_check": amdr, "intake_check": intake,
        "warnings": warnings, "notes": notes,
        "sources": [SOURCE + " - Macronutrients, Carbohydrate Recommendations, Protein"],
        "disclaimer": NOT_ADVICE,
    })


# ── fuel timing ──────────────────────────────────────────────────────────────

def _drink_band(percent):
    if percent < 4:
        return {"band": "below_4", "message": "Below the 4-8% range. Unlikely to help "
                "performance (under 5% is unlikely to be enough)."}
    if percent < 5:
        return {"band": "4_to_5", "message": "Inside the 4-8% range but the chapter says under "
                "5% is unlikely to be enough to help performance."}
    if percent <= 8:
        return {"band": "5_to_8", "message": "Inside the 4-8% range the chapter recommends."}
    if percent <= 10:
        return {"band": "8_to_10", "message": "Above 8%. Tolerated by many, but more likely to "
                "slow stomach emptying."}
    return {"band": "above_10", "message": "Above 10%. Often associated with abdominal cramps, "
            "nausea and diarrhea."}


def _pre_event(hours, duration, kg, tables, warnings, notes):
    per_kg = min(4, hours)
    tiers = list(tables.table("meal_tier").values())
    tier = next((t for t in tiers if t["hours_min"] <= hours <= t["hours_max"]), None)
    if hours == 3:
        tier = tiers[2]
        notes.append("Exactly 3 hours sits on the boundary of the 2-3 hour tier (300-400 kcal) "
                     "and the 3-4 hour tier (600-700 kcal). The larger one is shown.")
    meal = None if not tier else {"kcal": _range(*tier["kcal"]), "examples": tier["examples"],
                                  "source": "Box 23.4"}
    out = {
        "hours_before_event": hours, "carbohydrate_g_per_kg": round_to(per_kg, 2),
        "carbohydrate_g": round_to(per_kg * kg),
        "rule": "4 g/kg of carbohydrate 4 hours before and 1 g/kg 1 hour before. Between those "
                "the chapter prints nothing, so 1 g/kg per hour is a straight-line reading of the "
                "two points. Never more than 4 g/kg.",
        "fat": "Keep fat under 25% of the meal's kcal and the meal low in fiber and lactose: fat "
               "delays gastric emptying.",
        "meal_energy_tier": meal,
        "eat_window": "The chapter puts the pre-event meal 3-4 hours before an event."}
    if duration is not None and duration > 90:
        out["long_event_note"] = ("For athletes exercising more than 90 minutes the pregame meal "
                                  "can supply up to 200-350 g of carbohydrate, within about "
                                  "4 g/kg and personal tolerance.")
    if hours > 4:
        warnings.append("Beyond 4 hours the chapter gives no further increase: 4 g/kg is the "
                        "ceiling for the pre-event meal.")
    if hours < 1:
        warnings.append("Under an hour before the event the chapter prints only 1 g/kg (at 1 "
                        "hour). Go lower and stay with easily digested carbohydrate, or use a "
                        "sports drink.")
    if not tier and 1 <= hours < 2:
        notes.append("Box 23.4 prints no meal-size tier between 1 and 2 hours before.")
    if hours > 4:
        notes.append("Box 23.4 prints meal sizes only up to 4 hours before.")
    return out


def _during(duration):
    if duration <= 60:
        return {"applies": False, "message": "Carbohydrate during exercise lasting under 60 "
                "minutes does not appear to be warranted. Mouth rinsing with a carbohydrate "
                "drink may reduce perceived effort in short, high-intensity work."}
    out = {
        "applies": True, "carbohydrate_g_per_30_min": _range(25, 30),
        "carbohydrate_g_per_hour": _range(50, 60),
        "carbohydrate_g_total": _range(25 * duration / 30, 30 * duration / 30),
        "drink_equivalent": "About 1 cup (240 mL) of a 4-8% carbohydrate solution every 15-20 "
                            "minutes, which delivers about 1 g of carbohydrate a minute when "
                            "fatigue sets in.",
        "absorption_note": "Glucose and fructose use different transporters (SGLT1 and GLUT5), "
                           "so a blend of both can be absorbed and oxidized at higher rates than "
                           "one sugar alone.",
        "source": "Training Fuel During Exercise"}
    if 90 < duration <= 240:
        out["note_long"] = "More than 90 minutes: carbohydrate during the event matters most."
    return out


def _drink(drink):
    if not isinstance(drink, dict):
        raise InputError("drink must be an object { carbohydrate_g, serving_g | serving_ml }")
    carbohydrate = _num(drink.get("carbohydrate_g"))
    has_g, has_ml = _present(drink.get("serving_g")), _present(drink.get("serving_ml"))
    if has_g and has_ml:
        raise InputError("drink: give serving_g or serving_ml, not both")
    if has_g:
        serving = _num(drink["serving_g"])
    else:
        serving = _num(drink["serving_ml"]) if has_ml else 240
    if not 0 <= carbohydrate <= 200:
        raise InputError("drink.carbohydrate_g must be between 0 and 200")
    if not 0 < serving <= 2000:
        raise InputError("drink serving must be above 0 and at most 2000")
    percent = carbohydrate / serving * 100
    out = {"carbohydrate_g": carbohydrate, "serving_g": serving,
           "serving_assumed_240g": not has_g and not has_ml,
           "concentration_percent": round_to(percent, 1), **_drink_band(percent),
           "method": "grams of carbohydrate in a serving / weight of the serving (about 240 g for "
                     "a cup of water) x 100. 6% = 14-16 g per 8 oz."}
    if has_ml:
        out["note"] = ("Serving in mL is treated as grams, the way the chapter treats a cup of "
                       "drink (about 240 g).")
    return out


def fuel_timing(body, tables):
    inp = _body(body)
    v = _read(inp, {"weight_kg": (30, 250, True, "kilograms"), "duration_min": (1, 1440),
                    "hours_before_event": (0.25, 24), "recovery_hours": (0.25, 24)})
    kg, duration = v["weight_kg"], v["duration_min"]
    hours, recovery = v["hours_before_event"], v["recovery_hours"]
    warnings, notes = [], []
    before = None
    if hours is not None:
        before = _pre_event(hours, duration, kg, tables, warnings, notes)
    during = None if duration is None else _during(duration)
    drink = _drink(inp["drink"]) if _present(inp.get("drink")) else None
    after = {
        "carbohydrate_g_per_kg_per_hour": 1.2, "carbohydrate_g_per_hour": round_to(1.2 * kg),
        "upper_g_per_kg_per_hour": 1.6, "upper_g_per_hour": round_to(1.6 * kg),
        "protein_with_carbohydrate_g_per_100g_carbohydrate": _range(5, 9),
        "protein_after_resistance_exercise_g": _range(20, 25),
        "notes": [
            ("Start as soon as the athlete can eat. Appetite is often low when body temperature is "
            "high, so liquids and easy carbohydrate-rich foods (fruit pops, bananas, oranges, "
            "melon, sports recovery shake) are practical."),
            ("A high-glycemic-index carbohydrate gave higher muscle glycogen 24 hours after "
            "exercise than the same amount of a low-glycemic-index one."),
            ("Adding 5-9 g of protein for every 100 g of carbohydrate may further raise glycogen "
            "resynthesis and supports muscle repair.")],
        "source": "Postworkout and Recovery Fuel"}
    if recovery is not None:
        total = round_to(1.2 * kg * recovery)
        after |= {"recovery_hours": recovery, "carbohydrate_g_total": total,
                  "carbohydrate_g_total_upper": round_to(1.6 * kg * recovery),
                  "protein_g_for_total": _range(total / 100 * 5, total / 100 * 9)}
    notes.append("Athletes should rehearse their fueling in training. Foods high in fiber, fat "
                 "and lactose cause GI distress for some and are best avoided before competition.")
    if duration is None and hours is None:
        notes.append("Give duration_min for during-exercise carbohydrate and hours_before_event "
                     "for the pre-event meal.")
    return _plain({
        "weight_kg": kg, "before": before, "during": during, "drink_check": drink,
        "after": after, "warnings": warnings, "notes": notes,
        "sources": [SOURCE + " - Food Timing, Training Fuel During Exercise, Postworkout and "
                    "Recovery Fuel, Box 23.4"],
        "disclaimer": NOT_ADVICE,
    })


# ── hydration ────────────────────────────────────────────────────────────────

def _urine_band(gravity):
    if gravity < 1.002:
        return {"band": "below_range", "message": "Below 1.002, under the range the chapter gives "
                "for normally functioning kidneys."}
    if gravity <= 1.010:
        return {"band": "hydrated", "message": "Hydrated."}
    if gravity <= 1.030:
        return {"band": "possible_mild_dehydration", "message": "Inside 1.002-1.030, but above "
                "1.010 can indicate mild dehydration. Read with body-mass change and urine color."}
    return {"band": "above_range", "message": "Above 1.030, beyond the range the chapter gives "
            "for a hydrated athlete. The higher the number, the more dehydrated."}


HYDRATION_FIELDS = {
    "weight_before_kg": (20, 300), "weight_after_kg": (20, 300), "fluid_intake_ml": (0, 20000),
    "urine_ml": (0, 5000), "duration_min": (1, 1440), "urine_specific_gravity": (1.0, 1.05),
    "age_years": (3, 120), "ambient_c": (-40, 60), "hours_to_next_session": (0.25, 48),
}


def _body_mass(v, data, tables, warnings):
    before, after = v["weight_before_kg"], v["weight_after_kg"]
    loss = before - after
    percent = loss / before * 100
    if percent >= 4:
        level = "3_to_4_percent_or_more"
    elif percent >= 3:
        level = "3_to_4_percent"
    elif percent >= 2:
        level = "2_percent_or_more"
    else:
        level = "under_2_percent" if percent > 0 else "no_loss"
    data["body_mass"] = {"before_kg": before, "after_kg": after, "change_kg": round_to(-loss, 2),
                         "loss_kg": round_to(max(0, loss), 2),
                         "loss_percent": round_to(percent, 2), "level": level}
    if percent >= 2:
        warnings.append(f"Body mass loss of {js(round_to(percent, 1))}%: a 2% loss can impair "
                        "endurance performance, especially in hot, humid conditions. In team "
                        "sports the effect is clearer from 3-4%, mostly when the dehydration came "
                        "from heat stress.")
    if percent < 0:
        warnings.append("Body mass went up. Drinking more than was sweated out can lead to "
                        "exercise-associated hyponatremia (symptoms from sodium below 130 mEq/L "
                        "include lethargy, confusion and seizures). Do not push fluids beyond "
                        "sweat losses.")
    loss_ml = loss * 1000
    if loss > 0:
        box = tables.need("hydration", "box")
        low, high = box["after_ml_per_lb"]
        data["rehydration"] = {
            "volume_ml": _range(loss_ml * 1.25, loss_ml * 1.5),
            "rule": "Drink 25-50% more than the weight lost over the next 4-6 hours, so that "
                    "fluid lost through sweat and urine is replaced.",
            "per_pound_rule": {
                "ml_per_lb": _range(low, high),
                "ml_per_kg": _range(low / KG_PER_LB, high / KG_PER_LB),
                "volume_ml": _range(low / KG_PER_LB * loss, high / KG_PER_LB * loss),
                "note": box["per_pound_note"]},
            "sodium": "Include sodium in the fluid. Water alone dilutes the blood, stimulates "
                      "urine output and removes much of the drive to drink."}
        if v["hours_to_next_session"] is not None:
            data["rehydration"]["before_next_session"] = {
                "hours": v["hours_to_next_session"], "replace_at_least_percent": 80,
                "volume_ml": round_to(loss_ml * 0.8),
                "note": "If there is another workout the same day, replace 80% of the fluid loss "
                        "before it."}
    drunk, urine = v["fluid_intake_ml"], v["urine_ml"]
    if drunk is not None or urine is not None:
        sweat = loss_ml + (drunk or 0) - (urine or 0)
        duration = v["duration_min"]
        data["sweat_estimate"] = {
            "sweat_loss_ml": round_to(max(0, sweat)),
            "per_hour_ml": None if duration is None else round_to(max(0, sweat) / (duration / 60)),
            "method": "mass balance: body-mass loss (1 kg taken as 1 L) + fluid drunk - urine "
                      "passed",
            "note": "This is a standard mass-balance estimate, not a formula printed in the "
                    "chapter. It ignores respiratory water loss and metabolic water, so it is "
                    "approximate."}
        if sweat < 0:
            warnings.append("The mass-balance estimate is negative: check the weights, fluid and "
                            "urine entered.")


def _during_fluid(duration, data, tables):
    box = tables.need("hydration", "box")
    low, high = box["during_ml"]
    cup = box["cap_ml"]
    data["during_exercise"] = {
        "per_15_to_20_min_ml": _range(low, high),
        "cap_per_15_to_20_min_ml": _range(*(oz * ML_PER_OZ for oz in box["cap_oz"])),
        "planned_total_ml": _range(low * duration / 20, cup * duration / 15)
        if duration >= 15 else None,
        "note": box["during_note"]}
    if duration > 60:
        low_litres, high_litres = low * duration / 20 / 1000, cup * duration / 15 / 1000
        sweat = next(e["sweat_loss"] for e in tables.table("sweat_electrolyte").values()
                     if e["electrolyte"] == "Sodium")
        data["sodium"] = {
            "grams_per_litre": _range(0.5, 0.7, 1),
            "planned_mg": _range(500 * low_litres, 700 * high_litres),
            "note": "0.5-0.7 g of sodium per litre in activity longer than 1 hour to improve "
                    "palatability, reduce the risk of hyponatremia and minimize muscle cramps. "
                    f"Sweat sodium is {sweat} mg/L (Table 23.3)."}
    data["before_exercise"] = {"ml": _range(*box["before_ml"]), "oz": _range(*box["before_oz"]),
                               "timing": box["before_timing"]}


def _population(age):
    if age <= 10:
        return {"group": "child_10_or_under",
                "advice": "Drink until thirst is satisfied and then drink an additional 3-4 oz "
                          "(about 90-120 mL, 1/3 to 1/2 cup) of fluid, at frequent intervals such "
                          "as every 20 minutes. Children sweat less but reach higher core "
                          "temperatures, and acclimate to heat more slowly.",
                "additional_ml": _range(3 * ML_PER_OZ, 4 * ML_PER_OZ)}
    if age < 18:
        return {"group": "older_child_adolescent",
                "advice": "Same guidelines, with an additional cup (8 oz, about 240 mL) of fluid "
                          "beyond satisfying thirst. A drink they like helps keep the drive to "
                          "drink.",
                "additional_ml": round_to(8 * ML_PER_OZ)}
    if age > 40:
        return {"group": "master_athlete",
                "advice": "The thirst drive is reduced, so drink adequately before exercise, well "
                          "before becoming thirsty. Fluid losses are restored more slowly than in "
                          "younger adults, and the first 5 days of heat acclimatization need "
                          "particular care."}
    return None


def hydration(body, tables):
    inp = _body(body)
    v = _read(inp, HYDRATION_FIELDS)
    before, after = v["weight_before_kg"], v["weight_after_kg"]
    paired = before is not None or after is not None
    if paired and (before is None or after is None):
        raise InputError("give both weight_before_kg and weight_after_kg")
    duration, gravity = v["duration_min"], v["urine_specific_gravity"]
    if not paired and gravity is None and duration is None:
        raise InputError("give weight_before_kg and weight_after_kg, urine_specific_gravity, or "
                         "duration_min")
    warnings, notes = [], []
    data = {"warnings": warnings, "notes": notes}
    if paired:
        _body_mass(v, data, tables, warnings)
    if duration is not None:
        _during_fluid(duration, data, tables)
    if gravity is not None:
        data["urine_specific_gravity"] = {
            "value": gravity, **_urine_band(gravity),
            "note": "The best sample is the first urine of the morning, when it is most "
                    "concentrated."}
    if v["age_years"] is not None:
        group = _population(v["age_years"])
        if group:
            data["population"] = group
    heat = v["ambient_c"]
    if heat is not None and heat >= 36:
        warnings.append(f"At {js(heat)} C (36 C / 96.8 F and above) the body relies on sweat "
                        "evaporation alone to lose heat, so hydration becomes crucial. A body "
                        "temperature rise of 3.5 C (6 F) is the threshold the chapter links to "
                        "heat stroke.")
    notes.append("Weigh in before and after practice and replace the difference. Do not restrict "
                 "fluids before, during or after an event, and avoid alcohol, which acts as a "
                 "diuretic.")
    notes.append("Daily fluid need (adequate intake 3.7 L men, 2.7 L women) is in the DRI table: "
                 "GET /dri?nutrient=water_l.")
    data["sources"] = [SOURCE + " - Fluid, Fluid Balance, Box 23.5, Tables 23.3"]
    data["disclaimer"] = NOT_ADVICE
    return _plain(data)


# ── body composition ─────────────────────────────────────────────────────────

def body_composition(body, tables):
    inp = _body(body)
    sex = energy.normalize_sex(inp.get("sex"))
    if not sex:
        raise InputError("'sex' is required: male or female")
    v = _read(inp, {"weight_kg": (30, 250, True, "kilograms"), "body_fat_percent": (2, 60, True),
                    "age_years": (5, 120), "target_weight_kg": (25, 250)})
    kg, fat = v["weight_kg"], v["body_fat_percent"]
    age, target = v["age_years"], v["target_weight_kg"]
    warnings, notes = [], []
    adolescent = age is not None and age < 18
    teen = tables.need("body_fat", "lowest_adolescent")
    floor = teen[sex] if adolescent else tables.need("body_fat", "lowest_adult")[sex]
    healthy_low, healthy_high = tables.need("body_fat", "healthy_range")[sex]
    fat_kg = kg * fat / 100
    lean = kg - fat_kg

    def weight_at(percent):
        return lean / (1 - percent / 100)

    lowest = weight_at(floor)
    if fat < floor:
        status = "below_lowest_reference"
        warnings.append(f"Body fat {js(fat)}% is below the lowest reference value of "
                        f"{js(floor)}% (Table 23.1). Further weight loss is not advisable; "
                        "consider screening for low energy availability or disordered eating.")
    elif fat < healthy_low:
        status = "below_healthy_range"
    else:
        status = "within_healthy_range" if fat <= healthy_high else "above_healthy_range"
    if adolescent:
        notes.append(f"Adolescent floor used ({js(teen['male'])}% males, {js(teen['female'])}% "
                     "females). The chapter has no recommendation for body composition in "
                     "children and adolescents, so sport performance and growth guide the goal.")
    if age is None:
        notes.append(f"No age given, so the adult floor was used. Under 18 the floor is "
                     f"{js(teen['male'])}% (males) or {js(teen['female'])}% (females).")

    loss_rate = _range(1 * KG_PER_LB, 2 * KG_PER_LB, 2)
    low, high = (0.5, 1.0) if sex == "male" else (0.25, 0.75)
    gain_rate = {"lean_kg_per_week": _range(low * KG_PER_LB, high * KG_PER_LB, 2),
                 "lean_lb_per_week": _range(low, high, 2)}
    data = {
        "inputs_used": {"sex": sex, "weight_kg": kg, "body_fat_percent": fat, "age_years": age},
        "fat_mass_kg": round_to(fat_kg, 2), "lean_body_mass_kg": round_to(lean, 2),
        "reference": {"lowest_body_fat_percent": floor,
                      "healthy_range_percent": {"min": healthy_low, "max": healthy_high},
                      "source": "Table 23.1"},
        "status": status,
        "weights_kg": {
            "lowest_safe": round_to(lowest, 1),
            "at_healthy_range_lower_end": round_to(weight_at(healthy_low), 1),
            "highest_optimal": round_to(weight_at(healthy_high), 1),
            "method": "lean body mass / (1 - body fat fraction), keeping lean mass constant. The "
                      "lowest safe weight uses the low reference body fat (NATA, Turocy 2011); "
                      "the highest optimal weight uses the top of the healthy range."},
        "warnings": warnings, "notes": notes,
        "weekly_rates": {
            "loss": {"kg_per_week": loss_rate, "lb_per_week": _range(1, 2),
                     "note": "A slow, steady loss of about 1-2 lb a week over several weeks, in "
                             "the off-season or preseason when competition is not a priority."},
            "gain": {**gain_rate, "fat_gain_threshold_kg_per_week": round_to(2 * KG_PER_LB, 2),
                     "extra_energy_kcal_per_day": _range(250, 500),
                     "note": "A gain above 2 lb (0.9 kg) a week may add body fat. Pair the extra "
                             "energy with strength training."}},
    }
    if target is not None:
        change = target - kg
        direction = "loss" if change < 0 else "gain" if change > 0 else "none"
        check = {"target_weight_kg": target, "change_kg": round_to(change, 1),
                 "direction": direction}
        if change < 0:
            check["implied_body_fat_percent"] = (
                round_to((target - lean) / target * 100, 1) if target > lean else None)
            if target < lowest:
                check |= {"status": "below_lowest_safe_weight", "weeks": None}
                warnings.append(f"A target of {js(target)} kg is below the lowest safe weight of "
                                f"{js(round_to(lowest, 1))} kg for this lean body mass. No "
                                "timeline is given.")
            else:
                check |= {"status": "reachable",
                          "weeks": _range(-change / loss_rate["max"], -change / loss_rate["min"]),
                          "assumption": "All of the loss is fat and lean body mass stays the "
                                        "same."}
        elif change > 0:
            rate = gain_rate["lean_kg_per_week"]
            check |= {"status": "gain",
                      "weeks": _range(change / rate["max"], change / rate["min"]),
                      "assumption": "All of the gain is lean mass at the printed weekly rate, "
                                    "which is the best case."}
        data["target_check"] = check
    data["sources"] = [SOURCE + " - Weight Management, Weight Loss, Weight Gain, Table 23.1"]
    data["disclaimer"] = NOT_ADVICE
    return _plain(data)


# ── supplement doses ─────────────────────────────────────────────────────────

GENERAL_SUPPLEMENT_WARNINGS = [
    "Supplements are not a substitute for a well-balanced diet.",
    ("Check every product against the World Anti-Doping Agency prohibited list. Sports supplements "
    "are among the highest-risk products for adulteration with banned substances. Prefer products "
    "certified by NSF Certified for Sport or Informed Choice."),
    ("The chapter gives doses studied in adults. Individual response varies, and a clinician or "
    "sports dietitian should review use alongside medicines and health conditions."),
]


def _dose(ident, kg, tables):
    row = tables.need("supplement", ident)
    entry = dict(row["entry"])
    if ident == "caffeine":
        entry["dose_mg"] = round_to(row["mg_per_kg"] * kg)
    elif ident == "creatine":
        entry["without_loading"] = entry["without_loading"] | {
            "g_per_day_first_phase": round_to(row["first_phase_g_per_kg"] * kg, 1),
            "maintenance_g_per_day": round_to(row["maintenance_g_per_kg"] * kg, 1)}
    elif ident == "beta_alanine":
        entry["dose_from_weight_g_per_day"] = round_to(entry["mg_per_kg_per_day"] * kg / 1000, 1)
    return entry


def supplement_doses(body, tables):
    inp = _body(body)
    v = _read(inp, {"weight_kg": (30, 250, True, "kilograms"),
                    "age_years": (0, 120, True, "doses are not given under 18")})
    kg, age = v["weight_kg"], v["age_years"]
    wanted = list(SUPPLEMENT_IDS)
    if _present(inp.get("supplements")):
        raw = inp["supplements"]
        if not isinstance(raw, list) or not raw:
            raise InputError("supplements must be a non-empty array")
        wanted = [_slug(s) for s in raw]
        unknown = next((s for s in wanted if s not in SUPPLEMENT_IDS), None)
        if unknown is not None:
            raise InputError(f"unknown supplement '{unknown[:40]}'. Use "
                             f"{', '.join(SUPPLEMENT_IDS)}")
    pregnant = inp.get("pregnant") is True or inp.get("pregnant") == "true"
    lactating = inp.get("lactating") is True or inp.get("lactating") == "true"
    head = {"weight_kg": kg, "age_years": age}
    if age < 18 or pregnant or lactating:
        why = "under 18 years" if age < 18 else "pregnancy" if pregnant else "breastfeeding"
        extra = (" Creatine in particular: the American Orthopedic Society for Sports Medicine, "
                 "ACSM and the American Academy of Pediatrics advise against it for people under "
                 "18 and for pregnant or nursing women.") if "creatine" in wanted else ""
        return _plain(head | {
            "doses_given": False,
            "reason": f"No doses are given for {why}. The chapter gives none for this "
                      f"group.{extra}",
            "advice": "Speak to a doctor or sports dietitian. Food-first strategies are the "
                      "approach for these athletes.",
            "warnings": GENERAL_SUPPLEMENT_WARNINGS, "notes": [],
            "sources": [SOURCE + " - Ergogenic Aids"], "disclaimer": NOT_ADVICE})
    return _plain(head | {
        "doses_given": True,
        "supplements": [_dose(ident, kg, tables) for ident in wanted],
        "not_covered": [("Sodium bicarbonate, citrulline, betaine, arginine, curcumin, CoQ10 and "
                        "others in Table 23.4 have no per-kilogram dose in the chapter.")],
        "warnings": GENERAL_SUPPLEMENT_WARNINGS, "notes": [],
        "sources": [SOURCE + " - Ergogenic Aids, Popular Ergogenic Aids, Table 23.4"],
        "disclaimer": NOT_ADVICE})


# ── one-athlete plan ─────────────────────────────────────────────────────────

def _pick(source, *names):
    return {name: source[name] for name in names if name in source}


def plan(body, tables, activity_log=None):
    """Every calculator the body has inputs for. A bad value only errors its own section."""
    inp = _body(body)
    sections, errors, skipped = {}, {}, []

    def run(name, build):
        try:
            sections[name] = build()
        except InputError as error:
            errors[name] = str(error)
            return None
        return sections[name]

    def skip(section, reason):
        skipped.append({"section": section, "reason": reason})

    has_fat = _present(inp.get("body_fat_percent")) or _present(inp.get("lean_body_mass_kg"))
    has_activity = any(_present(inp.get(k)) for k in
                       ("activity_level", "activity_multiplier", "exercise")) or activity_log
    given = _present(inp.get("energy_kcal"))
    energy_kcal = _num(inp["energy_kcal"]) if given else None
    if has_fat and has_activity:
        found = run("energy", lambda: energy_requirement(inp, tables, activity_log))
        if found and energy_kcal is None:
            energy_kcal = found["total_kcal"]
    else:
        skip("energy", "needs body_fat_percent or lean_body_mass_kg, plus activity_level, "
                       "activity_multiplier or exercise")

    if _present(inp.get("profile")):
        request = _pick(inp, "weight_kg", "profile", "age_years", "intake")
        if energy_kcal is not None and math.isfinite(energy_kcal):
            request["energy_kcal"] = energy_kcal
        run("macros", lambda: macronutrients(request))
    else:
        skip("macros", "needs profile")

    event = inp.get("event")
    if isinstance(event, dict):
        run("fuel_timing", lambda: fuel_timing(_pick(inp, "weight_kg") | event, tables))
    else:
        skip("fuel_timing",
             "needs an event object { duration_min, hours_before_event, recovery_hours }")

    water = inp.get("hydration")
    if isinstance(water, dict):
        request = _pick(inp, "age_years") | water
        if (isinstance(event, dict) and _present(event.get("duration_min"))
                and not _present(water.get("duration_min"))):
            request["duration_min"] = event["duration_min"]
        run("hydration", lambda: hydration(request, tables))
    else:
        skip("hydration", "needs a hydration object { weight_before_kg, weight_after_kg, ... }")

    if _present(inp.get("body_fat_percent")) and _present(inp.get("sex")):
        goal = inp.get("weight_goal")
        request = _pick(inp, "sex", "weight_kg", "body_fat_percent", "age_years")
        request |= goal if isinstance(goal, dict) else {}
        run("body_composition", lambda: body_composition(request, tables))
    else:
        skip("body_composition", "needs sex and body_fat_percent")

    chosen = inp.get("supplements")
    if isinstance(chosen, dict):
        request = _pick(inp, "weight_kg", "age_years") | chosen
        run("supplements", lambda: supplement_doses(request, tables))
    else:
        skip("supplements", "optional: pass a supplements object to include doses")

    if not sections and not errors:
        raise InputError("nothing to calculate. Send body_fat_percent with an activity_level, a "
                         "profile, an event, hydration, or a supplements object.")
    return {
        "sections": sections, "errors": errors, "not_assessed": skipped,
        "note": "Each section is the same calculation as its own endpoint (POST /sports/energy, "
                "/macros, /fuel-timing, /hydration, /body-composition, /supplement-dose). A bad "
                "value in one section only errors that section. The macro section uses the energy "
                "section's total unless energy_kcal is given.",
        "sources": [SOURCE], "disclaimer": NOT_ADVICE,
    }


# ── catalog ──────────────────────────────────────────────────────────────────

def reference_catalog(tables):
    profiles = {}
    for ident, profile in MACRO_PROFILES.items():
        profiles[ident] = {"label": profile["label"]} | {
            f"{m}_g_per_kg": {"min": profile[m][0], "max": profile[m][1]} for m in MACROS
        } | {"source": profile["source"]}
    return _plain({
        "source": SOURCE,
        "energy": {
            "cunningham": "REE = 500 + 22 x lean body mass (kg). Lean body mass = weight - weight "
                          "x body fat %. (Boxes 23.1, 23.2)",
            "activity_levels": _activity_levels(tables),
            "tef": "10% of (REE x activity factor + exercise), a separate step in Box 23.2",
            "mets_formula": "kcal = 0.0175 x kg x METs x minutes (4.5 METs, 80 kg, 30 min = "
                            "189 kcal)",
            "kcal_per_kg_tiers": KCAL_PER_KG_TIERS},
        "macronutrients": profiles,
        "fuel_timing": {
            "pre_event": "4 g/kg 4 h before, 1 g/kg 1 h before, never above 4 g/kg; up to "
                         "200-350 g for events over 90 min",
            "meal_tiers": list(tables.table("meal_tier").values()),
            "during": "none under 60 min; 25-30 g per 30 min after that (about 1 cup of a 4-8% "
                      "solution every 15-20 min); under 5% unlikely to help, over 10% often "
                      "causes GI distress",
            "after": "1.2 g/kg/h carbohydrate (1.6 g/kg/h upper), plus 5-9 g protein per 100 g "
                     "carbohydrate; 20-25 g protein after resistance exercise"},
        "hydration": tables.need("hydration", "summary") | {
            "sweat_electrolytes_mg_per_litre": list(tables.table("sweat_electrolyte").values())},
        "body_composition": {key: tables.need("body_fat", key) for key in
                             ("lowest_adult", "lowest_adolescent", "healthy_range")},
        "weight_change": {
            "loss": "1-2 lb/week", "gain_lean_lb_per_week": {"male": "0.5-1.0",
                                                             "female": "0.25-0.75"},
            "fat_gain_above": "2 lb/week", "extra_energy_kcal_per_day": "250-500"},
        "supplements": list(SUPPLEMENT_IDS),
        "energy_stores": {
            "glycogen_total_kcal": 2600, "body_fat_kcal_per_lb": 3500,
            "glycogen_g_per_100g_muscle": {"normal": 1.7, "supercompensated": 5},
            "water_g_per_g_glycogen": 2.7,
            "note": "Reference values from the Fat section. A 74 kg athlete at 10% fat carries "
                    "about 16.3 lb of fat, roughly 57,000 kcal."},
        "known_issues": list(tables.table("known_issue").values()),
        "related_endpoints": [
            "POST /energy/requirements (healthy-person and clinical energy)",
            "POST /energy/food-energy (grams to kcal)",
            "POST /activity-energy/calculate (named exercise, Appendix 10)",
            "GET /dri (AMDR, water and electrolytes)",
            "POST /meals/analyze (nutrients in what was eaten)"],
        "disclaimer": NOT_ADVICE,
    })
