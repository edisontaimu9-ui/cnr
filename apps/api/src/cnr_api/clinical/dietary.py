"""Nutrient intake against the Dietary Reference Intakes, ported from chakudya-api.

src/dietaryAssessment.js, with the tables of src/dri_data.js in dri.json. Pure: no I/O.
tests/fixtures/dietary.json holds the JavaScript's answers.

One deliberate difference: from age 1 the life stage, AMDR and sodium limit use completed
years. The JavaScript matched 30.5 years to no band and fell back to the over-70 values.

Days given as meals or ingredients are looked up through `resolve` (see clinical/resolve.py).
"""

import json
import math
import re
from pathlib import Path

from cnr_api.clinical import energy, muac
from cnr_api.clinical.biochemistry import _number, _plain, _present

_DRI = json.loads((Path(__file__).parent / "dri.json").read_text(encoding="utf-8"))
LIFE_STAGES, NUTRIENTS, VALUES = _DRI["life_stages"], _DRI["nutrients"], _DRI["values"]
AMDR, SODIUM_CDRR = _DRI["amdr"], _DRI["sodium_cdrr"]

SOURCE = ("NASEM Dietary Reference Intakes (EAR, RDA, AI, UL, AMDR, sodium CDRR) from "
          "src/dri_data.js; energy target from the IOM EER in src/energyEngine.js")
MAX_DAYS = 7
MAX_INGREDIENTS = 40
CORE_FOOD_GROUPS = ("Grains", "Legumes", "Protein", "Vegetables", "Fruits", "Dairy")
FIELD_TO_DRI = {"copper_mg": ("copper_mcg", 1000), "manganese_mcg": ("manganese_mg", 0.001)}
DRI_TO_FIELD = {key: field for field, (key, _) in FIELD_TO_DRI.items()}
EXTRA_DRI_KEYS = (
    "thiamin_mg", "riboflavin_mg", "niacin_mg", "vitb6_mg", "vite_mg", "pantothenic_acid_mg",
    "biotin_mcg", "phosphorus_mg", "selenium_mcg", "copper_mcg", "manganese_mg",
)
UL_NOTES = {
    "vita_rae_mcg": "The UL applies to preformed vitamin A (supplements, liver, fortified "
                    "foods).",
    "folate_mcg": "The UL applies to synthetic folic acid from supplements and fortified foods, "
                  "not to food folate.",
    "niacin_mg": "The UL applies to niacin from supplements and fortified foods.",
    "magnesium_mg": "The UL applies to magnesium from supplements, not from food.",
    "vite_mg": "The UL applies to vitamin E from supplements.",
}
NUTRIENT_CAVEATS = {
    "niacin_mg": "Food tables give preformed niacin only, while the DRI is in niacin equivalents "
                 "(tryptophan adds to it), so intake is understated.",
    "vite_mg": "The DRI counts alpha-tocopherol only. Check what the food table reports.",
    "iron_mg": "Absorption depends on the whole diet (phytate lowers it, vitamin C raises it). "
               "This is a screen against the DRI, not an absorption estimate.",
    "zinc_mg": "Absorption depends on the whole diet (phytate lowers it). This is a screen "
               "against the DRI.",
}
GAP_RANK = {"likely_inadequate": 0, "borderline": 1, "possibly_low": 2}
METHODS = {
    "24h_recall": ("24 h recall", "recent intake", ("A single recall describes one day, not usual "
                   "intake. Repeat on non-consecutive days (ideally unannounced) and adjust for "
                   "day-to-day variation to estimate usual intake.")),
    "food_record_weighed": ("Weighed food record", "recent intake", ("Most precise portion data, "
                            "but the burden is high and recording can change what people eat. 3 "
                            "to 7 days is the usual period.")),
    "food_record_estimated": ("Estimated (non-weighed) food record", "recent intake", ("Portions "
                              "are estimated with household measures, models or photos, so they "
                              "are less precise than weighing. Recording can change what people "
                              "eat.")),
    "ffq": ("Food frequency questionnaire", "habitual intake", ("Describes habitual intake from a "
            "fixed food list with estimated portions. It ranks people better than it measures "
            "absolute intake, and it needs a population-specific food list and validation.")),
    "diet_history": ("Diet history", "habitual intake", ("An interviewer-led review of the usual "
                     "pattern. Quality depends on the interviewer and on the person's memory.")),
    "other": ("Other or mixed method", "unspecified", ("State how the intake was collected so the "
              "result can be interpreted.")),
}
# Schofield (1985) weight-only, BMR in MJ/day: (age below, slope, intercept).
SCHOFIELD = {
    "male": ((3, 0.255, -0.226), (10, 0.0937, 2.15), (18, 0.0769, 2.43), (30, 0.0669, 2.28),
             (60, 0.0592, 2.48), (math.inf, 0.0563, 2.15)),
    "female": ((3, 0.244, -0.13), (10, 0.0842, 2.12), (18, 0.0465, 3.18), (30, 0.0546, 2.33),
               (60, 0.0407, 2.9), (math.inf, 0.0424, 2.38)),
}
KCAL_PER_MJ = 239.006
PAL_BY_CATEGORY = {"sedentary": 1.4, "low_active": 1.5, "active": 1.75, "very_active": 2.0}
DEFAULT_PAL = 1.55


class Refused(ValueError):
    pass


def _round(value, places=0):
    """JavaScript's Math.round on value * 10**places."""
    factor = 10**places
    scaled = value * factor
    whole = math.floor(scaled)
    return (whole + (scaled - whole >= 0.5)) / factor


def _mean(days, key):
    total = 0
    for day in days:  # not sum(): it compensates, and JavaScript adds left to right
        total += day["totals"].get(key) or 0
    return total / len(days)


def _completed(age):
    return math.floor(age) if age >= 1 else age


def _slug(value):
    return re.sub(r"[\s-]+", "_", str(value).strip().lower())


def assessable_nutrients():
    return [k for k, meta in NUTRIENTS.items() if meta["trackable"]] + list(EXTRA_DRI_KEYS)


def foods_column_for(key):
    return DRI_TO_FIELD.get(key) or NUTRIENTS.get(key, {}).get("foods_column") or key


def life_stage(age, sex, kind):
    """The DRI life stage, or None."""
    age = _completed(age)

    def first(match):
        return next((s for s in LIFE_STAGES if match(s)), None)

    def covers(stage):
        return stage["age_min"] <= age <= stage["age_max"]

    if kind in ("pregnancy", "lactation"):
        if age < 14:
            return None
        return (first(lambda s: s["life_stage_type"] == kind and covers(s))
                or first(lambda s: s["life_stage_type"] == kind
                         and s["code"].endswith("31_50")))
    if age < 9:
        return first(lambda s: s["life_stage_type"] in ("infant", "child") and covers(s))
    sex = str(sex or "").strip().lower()
    if sex not in ("male", "female"):
        return None

    def adult(stage):
        return stage["life_stage_type"] == "normal" and stage["sex"] == sex

    return (first(lambda s: adult(s) and covers(s))
            or first(lambda s: adult(s) and s["code"].endswith("71_plus")))


def _amdr_bucket(age):
    age = _completed(age)
    if age < 1:
        return None  # no AMDR is set for infants
    if 1 <= age <= 3:
        return "children_1_3"
    return "children_4_18" if 4 <= age <= 18 else "adults"


def _sodium_cdrr(age):
    age = _completed(age)
    return next((b["mg_per_day"] for b in SODIUM_CDRR
                 if b["age_min"] <= age <= b["age_max"]), None)


def normalize_intake(values):
    """Totals keyed by food column or DRI key, without blank or negative values."""
    out = {}
    for key, raw in (values if isinstance(values, dict) else {}).items():
        number = _number(raw)
        if raw is None or raw == "" or number is None or number < 0:
            continue
        if key in FIELD_TO_DRI:
            target, factor = FIELD_TO_DRI[key]
            out[target] = _round(number * factor, 3)
        else:
            out[key] = float(number)
    if out.get("kcal") is None and out.get("energy_kcal") is not None:
        out["kcal"] = out["energy_kcal"]
    out.pop("energy_kcal", None)
    return out


def _resolve_stage(body):
    if body.get("life_stage"):
        stage = next((s for s in LIFE_STAGES if s["code"] == body["life_stage"]), None)
        if not stage:
            raise Refused(f"Unknown life_stage '{body['life_stage']}'. See GET /dri/life-stages "
                          "for the valid codes")
        return stage
    if not _present(body.get("age")):
        raise Refused("Provide either 'life_stage' or 'age' (plus 'sex' if age is 9 or more)")
    kind = body.get("life_stage_type") or "normal"
    if kind not in ("normal", "pregnancy", "lactation"):
        raise Refused("'life_stage_type' must be one of: normal, pregnancy, lactation")
    age = _number(body["age"])
    if age is None or not 0 <= age <= 120:
        raise Refused("'age' must be a number between 0 and 120 (years)")
    stage = life_stage(age, body.get("sex"), kind)
    if not stage:
        raise Refused("Could not resolve a life stage from that age, sex and life_stage_type. "
                      "Check 'sex' is 'male' or 'female' for age 9 or more, and that pregnancy "
                      "and lactation are only used from age 14")
    return stage


def _parse_day(raw, index):
    label = f"days[{index}]"
    if not isinstance(raw, dict):
        raise Refused(f"{label} must be an object")
    date = None
    if _present(raw.get("date")):
        date = raw["date"]
        if not isinstance(date, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", date):
            raise Refused(f"{label}.date must be YYYY-MM-DD")
    meals, flat, intake = (raw.get(k) for k in ("meals", "ingredients", "intake"))
    if sum(v is not None for v in (meals, flat, intake)) != 1:
        raise Refused(f"{label} needs exactly one of 'meals' (each with an ingredients array), "
                      "'ingredients', or 'intake' (a nutrient totals object)")
    if intake is not None:
        if not isinstance(intake, dict):
            raise Refused(f'{label}.intake must be an object like {{"kcal": 1800, '
                          '"iron_mg": 9}')
        totals = normalize_intake(intake)
        if not totals:
            raise Refused(f"{label}.intake has no numeric nutrient values")
        return {"date": date, "items": None, "intake": totals}
    if flat is not None:
        if not isinstance(flat, list):
            raise Refused(f"{label}.ingredients must be an array")
        items = flat
    else:
        if not isinstance(meals, list):
            raise Refused(f"{label}.meals must be an array")
        items = []
        for m, meal in enumerate(meals):
            if not isinstance(meal, dict) or not isinstance(meal.get("ingredients"), list):
                raise Refused(f"{label}.meals[{m}].ingredients must be an array")
            items += meal["ingredients"]
    if not items:
        raise Refused(f"{label} has no ingredients")
    return {"date": date, "items": items, "intake": None}


def _ranged(body, key, low, high, message):
    if not _present(body.get(key)):
        return None
    value = _number(body[key])
    if value is None or not low <= value <= high:
        raise Refused(message)
    return value


def parse_request(body):
    """The validated request. Raises Refused."""
    if not isinstance(body, dict):
        raise Refused("Body must be a JSON object")
    stage = _resolve_stage(body)
    age = _number(body["age"]) if _present(body.get("age")) else None
    if age is None:
        age = stage["age_min"]
    weight = _ranged(body, "weight_kg", 0.5, 500, "'weight_kg' must be 0.5-500")
    height = _ranged(body, "height_cm", 30, 260, "'height_cm' must be 30-260")
    target = _ranged(body, "energy_target_kcal", 200, 8000,
                     "'energy_target_kcal' must be 200-8000")
    method = None
    if _present(body.get("assessment_method")):
        method = _slug(body["assessment_method"])
        if method not in METHODS:
            raise Refused(f"'assessment_method' must be one of: {', '.join(METHODS)}")
    if isinstance(body.get("days"), list):
        raw_days = body["days"]
    elif any(body.get(k) is not None for k in ("meals", "ingredients", "intake")):
        raw_days = [{k: body.get(k) for k in ("date", "meals", "ingredients", "intake")}]
    else:
        raise Refused("'days' is required: an array of {date?, meals|ingredients|intake}. For a "
                      "single day you may send meals, ingredients or intake at the top level")
    if not raw_days:
        raise Refused("'days' must not be empty")
    if len(raw_days) > MAX_DAYS:
        raise Refused(f"At most {MAX_DAYS} days per request")
    days = [_parse_day(raw, i) for i, raw in enumerate(raw_days)]
    if sum(len(d["items"] or []) for d in days) > MAX_INGREDIENTS:
        raise Refused(f"At most {MAX_INGREDIENTS} ingredients per request across all days (each "
                      "one is a food lookup). For more, send a day's totals as 'intake', for "
                      "example the total_nutrients from /meals/analyze")
    return {
        "stage": stage, "age": age, "sex": energy.normalize_sex(body.get("sex")) or stage["sex"],
        "weight": weight, "height": height, "target": target, "pal": body.get("pal"),
        "pal_category": body.get("pal_category"), "trimester": body.get("trimester"),
        "months_postpartum": body.get("months_postpartum"),
        "suggest_foods": body.get("suggest_foods") is not False, "method": method, "days": days,
    }


def energy_target(request):
    """The caller's own target, or the IOM EER."""
    if request["target"] is not None:
        return {"kcal": _round(request["target"]), "source": "supplied by the caller"}
    if request["weight"] is None:
        return {"kcal": None, "note": "No energy target. Send weight_kg (with height_cm and "
                "pal_category) or energy_target_kcal to compare energy intake."}
    if not request["sex"]:
        return {"kcal": None,
                "note": "No energy target. Send 'sex' (male or female) to calculate one."}
    body = {"sex": request["sex"], "age_years": request["age"], "weight_kg": request["weight"]}
    if request["height"] is not None:
        body["height_cm"] = request["height"]
    for key in ("pal_category", "pal"):
        if request[key] is not None:
            body[key] = request[key]
    note = None
    kind = request["stage"]["life_stage_type"]
    if kind == "pregnancy":
        if request["trimester"] is not None:
            body["pregnancy"] = {"trimester": _number(request["trimester"])}
        else:
            note = ("Pregnancy: add 'trimester' (1-3) so the extra energy of pregnancy is "
                    "included in the target.")
    elif kind == "lactation":
        if request["months_postpartum"] is not None:
            body["lactation"] = {"months_postpartum": _number(request["months_postpartum"])}
        else:
            note = ("Lactation: add 'months_postpartum' so the extra energy of lactation is "
                    "included in the target.")
    try:
        estimate = energy.requirements(body)
    except muac.InputError as error:
        return {"kcal": None, "note": f"No energy target: {error}"}
    kcal = (estimate.get("recommended") or {}).get("kcal")
    if not kcal:
        return {"kcal": None, "note": "No energy target. Add height_cm and pal_category "
                "(sedentary, low_active, active, very_active) for the IOM estimate, or send "
                "energy_target_kcal."}
    out = {"kcal": _round(kcal),
           "source": "IOM EER from the energy engine (POST /energy/requirements)"}
    if note:
        out["note"] = note
    return out


def schofield_bmr(sex, age, weight):
    rows = SCHOFIELD.get(sex)
    if not rows or age is None or age < 0 or weight is None or weight <= 0:
        return None
    _, slope, intercept = next(row for row in rows if age < row[0])
    return _round((slope * weight + intercept) * KCAL_PER_MJ)


def misreporting(intake, sex, age, weight, days, pal, pal_category, kind):
    """Reported energy against BMR (Goldberg limits). Flags, never excludes."""
    def skip(reason):
        return {"assessed": False, "reason": reason}

    if intake is None:
        return skip("No energy intake (kcal) in the data.")
    if kind in ("pregnancy", "lactation"):
        return skip("Not applied in pregnancy or lactation: the PAL-based limits do not hold for "
                    "these life stages.")
    if not sex:
        return skip("Send 'sex' (male or female) to calculate BMR.")
    if weight is None:
        return skip("Send 'weight_kg' to calculate BMR.")
    bmr = schofield_bmr(sex, age, weight)
    if bmr is None:
        return skip("BMR could not be calculated from the age, sex and weight given.")
    used = DEFAULT_PAL
    origin = f"default of {DEFAULT_PAL} (Goldberg), because no pal or pal_category was sent"
    number = _number(pal) if _present(pal) else None
    if number is not None and 1 <= number <= 2.5:
        used, origin = number, "supplied by the caller"
    elif pal_category in PAL_BY_CATEGORY:
        used = PAL_BY_CATEGORY[pal_category]
        origin = f"mid-point of the '{pal_category}' category"
    d = max(1, days)
    spread = math.sqrt(23**2 / d + 8.5**2 + 15**2)
    lower = _round(used * math.exp(-2 * spread / 100), 2)
    upper = _round(used * math.exp(2 * spread / 100), 2)
    ratio = _round(intake / bmr, 2)
    status = ("possible_under_reporting" if ratio < lower
              else "possible_over_reporting" if ratio > upper else "plausible")
    notes = [("This identifies possible misreporting. It is not a reason to exclude the person "
             "from analysis, and on any single day intake above or below the range is expected.")]
    if d < 3:
        notes.append(f"Only {d} day{'' if d == 1 else 's'} of intake, so the limits are wide. "
                     "More days narrow them.")
    if age < 18:
        notes.append("These limits come from adult data. For children and adolescents read the "
                     "result with caution.")
    if status == "possible_under_reporting":
        notes.append("Under-reporting is common in dietary assessment (forgotten foods, smaller "
                     "portions, social desirability). Nutrient gaps in this record may be "
                     "overstated.")
    if status == "possible_over_reporting":
        notes.append("Check portion sizes and double-counted foods before trusting this record.")
    return {
        "assessed": True, "reported_energy_kcal": _round(intake), "bmr_kcal": bmr,
        "bmr_equation": "Schofield (1985), weight-only", "ei_bmr_ratio": ratio, "pal_used": used,
        "pal_source": origin, "acceptable_range": {"lower": lower, "upper": upper},
        "status": status, "days_used": d, "notes": notes,
    }


def _judge_nutrient(key, value, days, coverage, age):
    """One nutrient's entry, and intake as a percentage of its reference for ranking."""
    meta = NUTRIENTS[key]
    intake = _mean(days, key)
    covered = (coverage or {}).get(key)
    low_coverage = covered is not None and covered < 70
    notes = [NUTRIENT_CAVEATS[key]] if key in NUTRIENT_CAVEATS else []
    if low_coverage:
        notes.append(f"Only {_plain(covered)}% of the foods have a value for this nutrient, so a "
                     "low result may be missing data rather than a dietary gap.")
    entry = {"nutrient": key, "label": meta["label"], "unit": meta["unit"],
             "average_intake": _round(intake, 2)}
    confidence = None if covered is None else "low" if low_coverage else "ok"
    shown = {} if covered is None else {"data_coverage_percent": covered}

    if key == "sodium_mg":
        limit = _sodium_cdrr(age)
        over = limit is not None and intake > limit
        notes.append("Sodium is judged against the chronic disease risk reduction intake (a "
                     "limit). Intake below the AI is not treated as a gap, and table salt added "
                     "at the table or in cooking is not in food data.")
        entry.update(
            type="limit", limit=limit, limit_type="cdrr",
            percent_of_limit=_round(intake / limit * 100, 1) if limit else None,
            status="no_limit_for_age" if limit is None
            else "above_cdrr" if over else "within_cdrr",
            gap_level=None, exceeds_limit=over, confidence=confidence, notes=notes, **shown)
        return entry, None

    rda, ear, ul = value.get("rda"), value.get("ear"), value.get("ul")
    target = rda if rda is not None else value.get("ai")
    if target is None:
        # An EAR without an RDA or AI does not happen in the tables.
        target = ear
    gap = None
    if rda is not None and ear is not None:
        if intake < ear:
            status, gap = "below_ear", "likely_inadequate"
        elif intake < target:
            status, gap = "between_ear_and_rda", "borderline"
        else:
            status = "meets_rda"
    elif rda is not None:
        status, gap = ("below_rda", "borderline") if intake < target else ("meets_rda", None)
    else:
        status, gap = ("below_ai", "possibly_low") if intake < target else ("meets_ai", None)
    over = ul is not None and intake > ul
    if over and key in UL_NOTES:
        notes.append(UL_NOTES[key])
    entry.update(
        type="target", ear=ear, target=target, target_type="rda" if rda is not None else "ai",
        percent_of_target=_round(intake / target * 100, 1) if target > 0 else None,
        percent_of_ear=_round(intake / ear * 100, 1) if ear else None,
        status=status, gap_level=gap,
        days_below_target=sum((d["totals"].get(key) or 0) < target for d in days),
        ul=ul, exceeds_ul=over, confidence=confidence, **shown, notes=notes)
    reference = ear if ear is not None else target
    return entry, intake / reference * 100 if reference > 0 else 100


def assess(stage, age, sex, weight, days, target, coverage=None, pal=None, pal_category=None,
           method=None, skipped=0):
    """Compare the average of the days with the life stage's references."""
    values = VALUES.get(stage["code"], {})
    count = len(days)

    def present(key):
        return any(d["totals"].get(key) is not None for d in days)

    nutrients, not_assessed, ranking = [], [], {}
    for key in assessable_nutrients():
        value = values.get(key)
        label = NUTRIENTS[key]["label"]
        if not value or (key != "sodium_mg"
                         and all(value.get(k) is None for k in ("ear", "rda", "ai"))):
            not_assessed.append({"nutrient": key, "label": label,
                                 "reason": "no EAR, RDA or AI for this life stage"})
        elif not present(key):
            not_assessed.append({"nutrient": key, "label": label, "reason":
                                 "no food in the intake has a value for this nutrient"})
        else:
            entry, ratio = _judge_nutrient(key, value, days, coverage, age)
            nutrients.append(entry)
            ranking[key] = ratio
    nutrients.sort(key=lambda e: e["label"].lower())

    gaps = sorted((e for e in nutrients if e["gap_level"]),
                  key=lambda e: (GAP_RANK[e["gap_level"]], ranking[e["nutrient"]]))
    excesses = [e for e in nutrients if e.get("exceeds_ul") or e.get("exceeds_limit")]

    def gap_view(e):
        keys = ("nutrient", "label", "gap_level", "average_intake", "target", "unit",
                "percent_of_target", "days_below_target", "confidence")
        return {k: e[k] for k in keys}

    protein, carbs, fat = _mean(days, "protein_g"), _mean(days, "carbs_g"), _mean(days, "fat_g")
    intake = _mean(days, "kcal") if present("kcal") else None
    total = protein * 4 + carbs * 4 + fat * 9
    macros = None
    if total > 0 and all(present(k) for k in ("protein_g", "carbs_g", "fat_g")):
        bucket = _amdr_bucket(age)
        ranges = None if bucket is None else AMDR.get(bucket) or AMDR["adults"]
        share = {"protein": _round(protein * 4 / total * 100, 1),
                 "carbs": _round(carbs * 4 / total * 100, 1),
                 "fat": _round(fat * 9 / total * 100, 1)}

        def judged(name, column):
            span = ranges.get(column)
            if not span:
                return {"status": None}
            percent = share[name]
            word = ("below" if percent < span["min_percent"]
                    else "above" if percent > span["max_percent"] else "within")
            return {**span, "status": word}

        macros = {
            "average_grams": {"protein": _round(protein, 1), "carbs": _round(carbs, 1),
                              "fat": _round(fat, 1)},
            "percent_of_energy": share,
            "amdr": None if ranges is None else {
                "protein": judged("protein", "protein"),
                "carbs": judged("carbs", "carbohydrate"), "fat": judged("fat", "fat")},
        }
        if weight:
            macros["protein_g_per_kg"] = _round(protein / weight, 2)

    block = None
    if intake is not None:
        block = {"average_intake_kcal": _round(intake)}
        if target and target.get("kcal"):
            percent = _round(intake / target["kcal"] * 100, 1)
            block.update(
                target_kcal=target["kcal"], target_source=target.get("source"),
                percent_of_target=percent,
                status="below_target" if percent < 90
                else "within_10_percent" if percent <= 110 else "above_target")
    if target and target.get("note"):
        block = {**(block or {}), "note": target["note"]}

    groups = None
    grouped = [d for d in days if isinstance(d.get("groups"), list)]
    if grouped:
        seen = {g: sum(g in d["groups"] for d in grouped) for g in CORE_FOOD_GROUPS}
        groups = {
            "days_with_food_data": len(grouped), "frequency_days": seen,
            "missing_every_day": [g for g in CORE_FOOD_GROUPS if seen[g] == 0],
            "missing_some_days": [g for g in CORE_FOOD_GROUPS if 0 < seen[g] < len(grouped)],
        }

    counts = {level: sum(g["gap_level"] == level for g in gaps) for level in GAP_RANK}
    words = (("likely_inadequate", "likely inadequate"), ("borderline", "borderline"),
             ("possibly_low", "possibly low (below AI)"))
    found = [f"{counts[level]} {text}" for level, text in words if counts[level]]
    days_text = f"{count} day{'' if count == 1 else 's'}"
    headline = f"Average of {days_text}: {', '.join(found) or 'no nutrient gaps found'}"
    if excesses:
        headline += f"; {len(excesses)} above a safe limit"

    notes = [
        ("Screening against DRI reference values, not a diagnosis. It does not replace a clinical "
        "or biochemical assessment."),
        ("EAR-based adequacy is strictly valid for groups. For one person, read 'below EAR' as a "
        "high chance of inadequate intake and 'borderline' as a lower chance."),
        ("A food with no value for a nutrient counts as zero. Check 'confidence' and "
        "'data_coverage_percent' before acting on a gap."),
        "Cooking losses, bioavailability and supplements are not modelled.",
    ]
    screen = misreporting(intake, sex, age, weight, count, pal, pal_category,
                          stage["life_stage_type"])
    if screen.get("status") == "possible_under_reporting":
        notes.append("Reported energy intake is low for this person's BMR, so possible "
                     "under-reporting. See 'misreporting'.")
    chosen = None
    if method in METHODS:
        label, represents, note = METHODS[method]
        chosen = {"id": method, "label": label, "represents": represents, "note": note}
        notes.append(f"Method: {label} ({represents}). {note}")
    if count < 3:
        notes.insert(0, f"Only {days_text} analysed. Day-to-day intake varies a lot, so 3 or "
                        "more days gives a more reliable picture of usual intake.")
    if skipped:
        notes.append(f"{skipped} day(s) were left out because none of their foods could be "
                     "resolved.")

    return {
        "life_stage": stage["code"], "life_stage_label": stage["label"], "days_assessed": count,
        "summary": {
            "headline": headline + ".", "nutrients_assessed": len(nutrients),
            "gap_counts": counts, "above_limit_count": len(excesses),
            "priority_gaps": [gap_view(e) for e in gaps[:5]],
        },
        "assessment_method": chosen, "energy": block, "misreporting": screen,
        "macronutrients": macros, "nutrients": nutrients,
        "gaps": [gap_view(e) for e in gaps],
        "excesses": [{
            "nutrient": e["nutrient"], "label": e["label"],
            "average_intake": e["average_intake"], "unit": e["unit"],
            "limit": e["ul"] if e.get("ul") is not None else e.get("limit"),
            "limit_type": "ul" if e.get("exceeds_ul") else "cdrr", "notes": e["notes"],
        } for e in excesses],
        "adequate_nutrients": [e["nutrient"] for e in nutrients
                               if e["type"] == "target" and not e["gap_level"]],
        "food_groups": groups, "not_assessed": not_assessed, "notes": notes, "source": SOURCE,
    }


def sum_resolved(resolved):
    totals = {}
    for food in resolved:
        for field, value in food["nutrients"].items():
            if value is not None:
                totals[field] = totals.get(field, 0) + value
    return {field: _round(value, 3) for field, value in totals.items()}


def coverage_of(resolved):
    """Percent of the resolved foods that have a value, per DRI key."""
    if not resolved:
        return None
    fields = dict.fromkeys(f for food in resolved for f in food["nutrients"])
    keys = [*assessable_nutrients(), "kcal", *fields]
    out = {}
    for key in dict.fromkeys(FIELD_TO_DRI.get(k, (k,))[0] for k in keys):
        field = DRI_TO_FIELD.get(key, key)
        have = sum(1 for food in resolved if food["nutrients"].get(field) is not None)
        out[key] = _round(have / len(resolved) * 100, 0)
    return out


def _resolved_days(request, resolve):
    """(days, every resolved food, unresolved ingredients, days left out)."""
    days, found, unresolved, skipped = [], [], [], 0
    for index, day in enumerate(request["days"]):
        if day["items"] is None:
            days.append({"date": day["date"], "totals": day["intake"], "groups": None})
            continue
        if resolve is None:
            raise Refused("Foods by name need the foods table; send each day's totals as 'intake'")
        resolved, missed = resolve(day["items"])
        label = day["date"] or f"day {index + 1}"
        unresolved += [{"day": label} | entry for entry in missed]
        if not resolved:
            skipped += 1
            continue
        found += resolved
        days.append({
            "date": day["date"],
            "totals": normalize_intake(sum_resolved(resolved)),
            "groups": list(dict.fromkeys(f["category"] for f in resolved if f["category"])),
        })
    return days, found, unresolved, skipped


def assess_request(body, suggest=None, resolve=None):
    """POST /dietary-assessment.

    `suggest(column)` returns the five foods richest in that column, or an empty list.
    `resolve(items)` returns (resolved foods, unresolved ingredients).
    """
    try:
        request = parse_request(body)
        days, found, unresolved, skipped = _resolved_days(request, resolve)
    except Refused as error:
        return {"ok": False, "error": str(error), "status": 400}
    if not days:
        return {"ok": False, "status": 422, "unresolved": unresolved,
                "error": "No day had any food or intake to assess. Check "
                         "'unresolved_ingredients'."}
    category = request["pal_category"]
    data = assess(
        request["stage"], request["age"], request["sex"], request["weight"], days,
        energy_target(request), pal=request["pal"],
        pal_category=_slug(category) if category else None, method=request["method"],
        coverage=coverage_of(found), skipped=skipped)
    data["days"] = [{"date": d["date"], "kcal": d["totals"].get("kcal"),
                     "food_groups": d["groups"]}
                    for d in days]
    data["unresolved_ingredients"] = unresolved
    if suggest and request["suggest_foods"] and data["summary"]["priority_gaps"]:
        wanted = [g for g in data["summary"]["priority_gaps"] if g["confidence"] != "low"][:3]
        suggestions = []
        for gap in wanted:
            column = foods_column_for(gap["nutrient"])
            foods = [{
                "id": f.get("id"), "food_name": f.get("food_name"),
                "category": f.get("category"), "amount_per_100g": f.get(column),
                "unit": gap["unit"].replace("/d", "", 1), "measure": f.get("measure"),
            } for f in suggest(column)]
            if foods:
                suggestions.append({"nutrient": gap["nutrient"], "label": gap["label"],
                                    "per": "100 g of the food as listed", "foods": foods})
        if suggestions:
            data["suggested_foods"] = suggestions
            data["notes"].append(
                "suggested_foods ranks foods by nutrient density per 100 g. Check the usual "
                "portion size and what is available and affordable before recommending one.")
    return {"ok": True, "data": _plain(data)}
