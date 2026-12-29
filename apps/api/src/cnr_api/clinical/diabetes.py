"""Diabetes nutrition, ported from chakudya-api (src/diabetesNutrition.js). Pure: no I/O.

Book tables are not in this public repo: they are read from clinical_reference_values, condition
'diabetes_nutrition', and passed in as `tables` (see handbook_tables).
"""

import json
import math
from pathlib import Path

from cnr_api.clinical.energy import js, round_to
from cnr_api.clinical.muac import InputError, _number

SECTIONS = json.loads(Path(__file__).with_name("diabetes_text.json").read_text("utf-8"))["sections"]
SOURCE = "Krause 16th ed. ch. 30; ADA Standards of Care in Diabetes 2026; UCT Exchange Lists Manual 2014"
NOT_ADVICE = "Education and planning aid built from published tables. It is not a prescription. Insulin doses and glucose targets are set by the treating clinician, and every figure here needs individual clinical judgement."
MGDL_PER_MMOL = 18.016
EXCHANGE_G = 15
NO_TABLE = "Not available: the diabetes reference rows are not loaded."
# Sections that are wholly a book table, and the field that must be loaded.
NEEDS = {"a1c_eag": "rows", "insulin_action_times": "rows", "food_list_values": "uct_2014",
         "medication_nutrition": "rows", "sick_day": "rules"}


class TablesMissing(Exception):
    pass


def handbook_tables(rows):
    return {(r["topic"], r["item_key"]): r["value"] for r in rows}


def num(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        found = float(value)
    elif isinstance(value, str) and value.strip():
        found = _number(value.replace(",", ""))
    else:
        return None
    return found if math.isfinite(found) else None


def has(data, key):
    return data.get(key) is not None and data.get(key) != ""


def flag(data, key):
    return data.get(key) is True or data.get(key) == "true"


def _object(data):
    if not isinstance(data, dict):
        raise InputError("body must be a JSON object")
    return data


def _opt(data, key, default=None):
    return num(data[key]) if has(data, key) else default


def _ranged(data, key, low, high, message):
    value = _opt(data, key)
    if has(data, key) and (value is None or not low <= value <= high):
        raise InputError(message)
    return value


def finish(data):
    return {**data, "sources": [SOURCE], "disclaimer": NOT_ADVICE}


def read_glucose(data, base, low=20, high=1500):
    mg_key, mmol_key = f"{base}_mg_dl", f"{base}_mmol_l"
    mg, mmol = _opt(data, mg_key), _opt(data, mmol_key)
    for key, value in ((mg_key, mg), (mmol_key, mmol)):
        if has(data, key) and value is None:
            raise InputError(f"'{key}' must be a number")
    if mg is None and mmol is None:
        return None
    value = mg if mg is not None else mmol * MGDL_PER_MMOL
    if not low <= value <= high:
        raise InputError(f"'{base}' is outside {low}-{high} mg/dL, check the value and the unit")
    return {"mg": round_to(value, 1), "mmol": round_to(value / MGDL_PER_MMOL, 1)}


# -- status and targets ----------------------------------------------------------------


def status(data):
    _object(data)
    warnings, tests, a1c = [], [], None
    if has(data, "a1c_percent"):
        a1c = num(data["a1c_percent"])
    elif has(data, "a1c_mmol_mol"):
        mmol = num(data["a1c_mmol_mol"])
        a1c = None if mmol is None else mmol / 10.929 + 2.15
    if (has(data, "a1c_percent") or has(data, "a1c_mmol_mol")) and a1c is None:
        raise InputError("'a1c_percent' or 'a1c_mmol_mol' must be a number")
    if a1c is not None and not 3 <= a1c <= 20:
        raise InputError("A1C is outside 3-20 %, check the value and the unit")
    fpg, ogtt, random = (read_glucose(data, base) for base in ("fpg", "ogtt_2h", "random"))
    if a1c is None and not (fpg or ogtt or random):
        raise InputError("Send at least one of a1c_percent|a1c_mmol_mol, fpg_mg_dl|fpg_mmol_l, ogtt_2h_mg_dl|ogtt_2h_mmol_l, random_mg_dl|random_mmol_l")
    unreliable = flag(data, "a1c_unreliable")

    def add(test, value, unit, category, used=True):
        tests.append({"test": test, "value": value, "unit": unit, "category": category, "used": used})

    def band(value, diabetes, pre):
        return "diabetes" if value >= diabetes else "prediabetes" if value >= pre else "normal"

    if a1c is not None:
        add("A1C", round_to(a1c, 1), "%", band(a1c, 6.5, 5.7), not unreliable)
        if unreliable:
            warnings.append("A1C was left out of the category: with hemolysis or blood loss, pregnancy or iron deficiency the diagnosis must use glucose criteria only (KR p.632).")
    if fpg:
        add("Fasting plasma glucose", fpg["mg"], "mg/dL", band(fpg["mg"], 126, 100))
    if ogtt:
        add("2-h plasma glucose, 75 g OGTT", ogtt["mg"], "mg/dL", band(ogtt["mg"], 200, 140))
    if random:
        if flag(data, "classic_symptoms"):
            add("Random plasma glucose with classic symptoms", random["mg"], "mg/dL", "diabetes" if random["mg"] >= 200 else "normal")
        else:
            add("Random plasma glucose", random["mg"], "mg/dL", "not_diagnostic", False)
            warnings.append("A random glucose only counts when classic symptoms of hyperglycaemia or a hyperglycaemic crisis are present (send classic_symptoms: true).")
    used = [t["category"] for t in tests if t["used"]]
    if not used:
        raise InputError("No usable test: a random glucose needs classic_symptoms, and A1C is excluded when a1c_unreliable is true")
    category = max(used, key=["normal", "prediabetes", "diabetes"].index)
    notes = []
    if category != "normal":
        notes.append("Without unequivocal hyperglycaemia, confirm with repeat testing (KR Table 30.1 note a). Two different tests above threshold, or one repeated, are how this is usually confirmed.")
    if category == "diabetes":
        notes.append("T1DM versus T2DM is a clinical call. C-peptide may help when unclear (KR p.629).")
    out = {"category": category, "tests": tests, "criteria": {"diabetes": "A1C >=6.5% (48 mmol/mol) OR FPG >=126 mg/dL (7.0 mmol/L) OR 2-h OGTT >=200 mg/dL (11.1 mmol/L) OR random >=200 mg/dL with classic symptoms", "prediabetes": "A1C 5.7-6.4% (39-47 mmol/mol) OR FPG 100-125 mg/dL (5.6-6.9 mmol/L) OR 2-h OGTT 140-199 mg/dL (7.8-11.0 mmol/L)", "source": "KR Table 30.1"}, "warnings": warnings, "notes": notes}
    if a1c is not None:
        eag = 28.7 * a1c - 46.7
        out["a1c_conversions"] = {"a1c_percent": round_to(a1c, 1), "a1c_mmol_mol": round_to((a1c - 2.15) * 10.929), "estimated_average_glucose_mg_dl": round_to(eag), "estimated_average_glucose_mmol_l": round_to(eag / MGDL_PER_MMOL, 1), "basis": "eAG = 28.7 x A1C - 46.7 (ADAG regression) and mmol/mol = (A1C - 2.15) x 10.929 (IFCC). API arithmetic, not printed in the sources, but they reproduce KR Table 30.2 and the 6.5% = 48 and 7.0% = 53 mmol/mol pairs."}
    return finish(out)


def _cgm(older):
    pick = (lambda a, b: a) if older else (lambda a, b: b)
    return {"time_in_range_70_180_pct": pick(">50", ">70"), "time_below_70_pct": pick("<1", "<4"), "time_below_54_pct": "<1", "time_above_180_pct": pick("<50", "<25"), "time_above_250_pct": pick("<10", "<5"), "population_note": pick("older adults with high disease burden or limited life expectancy", "most nonpregnant adults"), "source": "ADA 2026 Rec 6.3b-6.3c and the CGM targets table"}


def glucose_targets(data):
    data = _object({} if data is None else data)
    population = str(data.get("population") or "nonpregnant_adult").lower()
    if population == "nonpregnant_adult":
        return finish({"population": population, "targets": {"a1c": "<7.0% (<53 mmol/mol) for many nonpregnant adults without severe hypoglycaemia or hypoglycaemia affecting health or quality of life (ADA 2026 Rec 6.3a)", "lower_a1c_option": "Lower goals (for example <6.5%, <48 mmol/mol) may suit people in good health with low treatment burden and low hypoglycaemia risk (ADA 2026 Rec 6.4)", "preprandial_capillary_glucose_mg_dl": "80-130 (4.4-7.2 mmol/L)", "peak_postprandial_capillary_glucose_mg_dl": "<180 (<10.0 mmol/L), measured 1-2 h after the start of the meal", "cgm": _cgm(False), "cgm_older_adults": _cgm(True), "hypoglycaemia_alert_value_mg_dl": 70}, "notes": ["Goals are individualised: duration of diabetes, age and life expectancy, comorbidities, known cardiovascular disease or advanced microvascular complications, and hypoglycaemia unawareness all move them (KR Table 30.4; ADA 2026).", "KR Table 30.4 gives the same A1C, preprandial and postprandial figures (from ADA 2018) and does not cover CGM metrics."]})
    if population in ("pregnancy", "gdm", "pregestational"):
        return finish({"population": population, "targets": {"fasting_mg_dl": "<95 (5.3 mmol/L)", "one_hour_postmeal_mg_dl": "<140 (7.8 mmol/L)", "two_hour_postmeal_mg_dl": "<120 (6.7 mmol/L)", "one_hour_or_two_hour": "Fasting AND EITHER the 1-h OR the 2-h value (KR Table 30.7).", "a1c": "<6% (<42 mmol/mol) if achievable without significant hypoglycaemia; may be relaxed to <7% (<53 mmol/mol) to prevent hypoglycaemia (ADA 2026 Rec 15.9). KR gives 6-6.5% for pre-existing diabetes (ADA 2018)."}, "notes": ["A1C runs slightly lower in pregnancy because of red cell turnover (ADA 2026 Rec 15.9), so glucose readings carry more weight.", "Add medication if glucose goals are exceeded on two or more occasions in a 1-2 week period without an obvious explanation (KR p.649)."]})
    raise InputError("'population' must be nonpregnant_adult or pregnancy (gdm and pregestational are accepted as the same pregnancy targets)")


# -- carbohydrate ----------------------------------------------------------------------


def _count(data, key, default, low):
    value = num(data[key]) if has(data, key) else default
    if value is None or value != int(value) or not low <= value <= 6:
        raise InputError(f"'{key}' must be a whole number from {low} to 6")
    return int(value)


def carb_plan(data):
    _object(data)
    population = str(data.get("population") or "general").lower()
    if population not in ("general", "gdm"):
        raise InputError("'population' must be general or gdm")
    gdm = population == "gdm"
    meals = _count(data, "meals", 3, 1)
    snacks = _count(data, "snacks", 3 if gdm else 0, 0)
    energy = _ranged(data, "energy_kcal", 500, 6000, "'energy_kcal' must be 500-6000")
    slots = [(["breakfast", "lunch", "dinner"][i] if meals == 3 else f"meal {i + 1}", "meal") for i in range(meals)]
    slots += [("bedtime snack" if gdm and i == snacks else f"snack {i}", "snack") for i in range(1, snacks + 1)]
    warnings, notes, range_g, slot_ranges = [], [], None, None
    if has(data, "carb_g_per_day"):
        daily = _ranged(data, "carb_g_per_day", 30, 700, "'carb_g_per_day' must be 30-700")
        basis = "clinician-set carbohydrate prescription (carb_g_per_day)"
    elif energy is not None and has(data, "carb_pct"):
        pct = _ranged(data, "carb_pct", 10, 80, "'carb_pct' must be 10-80")
        daily = energy * pct / 100 / 4
        basis = f"clinician-set {js(pct)}% of {js(energy)} kcal at 4 kcal/g"
        notes.append("There is no ideal carbohydrate percentage for everyone with diabetes. The split is individualised to eating pattern, preferences and metabolic goals (KR p.636; ADA 2026).")
    elif data.get("sex") in ("female", "male"):
        per = [3, 4] if data["sex"] == "female" else [4, 5]
        slot_ranges = {"meal": per, "snack": [1, 2]}
        range_g = [(meals * per[0] + snacks) * EXCHANGE_G, (meals * per[1] + snacks * 2) * EXCHANGE_G]
        daily = sum(range_g) / 2
        who = "women" if data["sex"] == "female" else "men"
        basis = f"Krause starting point: {per[0]}-{per[1]} carbohydrate servings per meal for adult {who} and 1-2 per snack (KR p.650). It is a first plan to be adjusted to the person's usual intake, not a prescription."
    else:
        raise InputError("Send carb_g_per_day, or energy_kcal with carb_pct, or sex (female|male) for the Krause starting point of servings per meal")

    weights = [1] * len(slots)
    if has(data, "meal_weights"):
        given = data["meal_weights"]
        if not isinstance(given, list) or len(given) != len(slots) or any(num(x) is None or num(x) <= 0 for x in given):
            raise InputError(f"'meal_weights' must be {len(slots)} positive numbers (one per meal then snack)")
        weights = [num(x) for x in given]
    elif range_g:
        weights = [sum(slot_ranges[kind]) / 2 for _, kind in slots]
    if gdm:
        if daily < 175:
            warnings.append(f"{js(round_to(daily))} g/day is below the 175 g/day minimum for pregnancy (Academy of Nutrition and Dietetics EAL via KR p.649).")
        if not 2 <= snacks <= 4:
            warnings.append("In GDM, carbohydrate is spread over 3 small-to-moderate meals and 2-4 snacks, with an evening snack to prevent accelerated ketosis overnight (KR p.649).")
        breakfast = min(30, daily * (weights[0] / sum(weights)))
        rest = sum(weights[1:])
        # One slot only: there is no other slot to take the remainder.
        alloc = [breakfast] + [(daily - breakfast) * w / rest for w in weights[1:]]
        notes.append("Breakfast is capped near 30 g because carbohydrate is less well tolerated in the morning (cortisol and growth hormone). Protein foods can be added to satisfy hunger (KR p.649). The 30 g cap and the even split of the rest are the plan's arithmetic.")
    else:
        alloc = [daily * w / sum(weights) for w in weights]
    plan_rows = []
    for (slot, kind), grams in zip(slots, alloc, strict=True):
        row = {"slot": slot, "kind": kind, "carb_g": round_to(grams), "carb_exchanges": round_to(grams / EXCHANGE_G, 1)}
        if slot_ranges:
            row["carb_exchanges_range"] = slot_ranges[kind]
        plan_rows.append(row)
    total = sum(alloc)
    out = {"population": population, "basis": basis, "daily": {"carb_g": round_to(total), "carb_exchanges": round_to(total / EXCHANGE_G, 1), "carb_g_range": range_g, "carb_kcal": round_to(total * 4)}, "distribution": plan_rows, "warnings": warnings, "notes": [*notes, "One carbohydrate exchange is 15 g (KR p.636). The split across meals is the API's arithmetic unless a source figure is named above.", "People on a fixed insulin dose or on insulin secretagogues should keep the carbohydrate at each meal consistent from day to day. People on flexible insulin match the dose to the carbohydrate (KR p.635-637, 647)."]}
    if energy is not None:
        out["daily"]["carb_pct_of_energy"] = round_to(total * 4 / energy * 100)
    out["other_nutrition_targets"] = {
        "sodium_mg_per_day": "<2300 for people with diabetes (KR p.635; ADA 2026 Rec 5). Lower may be set individually when there is also hypertension.",
        "fibre_g_per_day": "Krause: 25 g for women, 38 g for men; at least half of grains as whole grains (KR p.637).",
        "protein": "No ideal amount for glycaemic control. Usual intake is typically 1-1.5 g/kg/day or 15-20% of energy without kidney disease; individualise (KR p.637). With diabetic kidney disease do not go below 0.8 g/kg/day (ADA 2026; KR p.655). Use /renal-nutrition for CKD targets.",
        "alcohol": "Up to 1 drink/day for women and 2 for men, always with food (one drink = 15 g alcohol: 12 oz beer, 5 oz wine or 1.5 oz spirits) (KR p.638).",
        "sugar_sweetened_beverages": "Avoid or minimise (KR p.633, 637; ADA 2026).",
    }
    return finish(out)


def carb_count(data):
    _object(data)
    total = num(data.get("total_carb_g"))
    if total is None or not 0 <= total <= 500:
        raise InputError("'total_carb_g' (per serving) must be 0-500")
    fibre, sugar = _opt(data, "fibre_g", 0), _opt(data, "sugar_alcohol_g", 0)
    if fibre is None or fibre < 0 or sugar is None or sugar < 0:
        raise InputError("'fibre_g' and 'sugar_alcohol_g' must be 0 or more")
    servings = _opt(data, "servings", 1)
    if servings is None or not 0 < servings <= 100:
        raise InputError("'servings' must be above 0 and at most 100")
    subtract = fibre + sugar > 5
    per = total - (fibre + sugar) / 2 if subtract else total
    rule = ("Fibre plus sugar alcohol is more than 5 g per serving, so half of it is subtracted (they supply about 2 kcal/g against 4 kcal/g)." if subtract
            else "Fibre plus sugar alcohol is 5 g or less per serving, so nothing is subtracted. For most people subtracting is not necessary.")
    return finish({"per_serving": {"total_carb_g": total, "fibre_g": fibre, "sugar_alcohol_g": sugar, "counted_carb_g": round_to(per, 1), "carb_exchanges": round_to(per / EXCHANGE_G, 1)}, "servings": servings, "counted_carb_g": round_to(per * servings, 1), "carb_exchanges": round_to(per * servings / EXCHANGE_G, 1), "rule": rule, "rule_source": "KR p.637"})


# -- exchange lists and glycaemic load -------------------------------------------------

EX_FIELDS = {"name": ["food_name", "food_item", "name"], "group": ["exchange_type", "exchange_list", "exchange_group", "category"], "portion": ["portion", "serving", "measure"], "kcal": ["kcal", "calories"], "protein_g": ["protein_g", "protein"], "carbs_g": ["carbs_g", "cho", "carbohydrate_g"], "fat_g": ["fat_g", "fat"]}
MACROS = ("kcal", "protein_g", "carbs_g", "fat_g")


def _prescription(counts, label, types):
    lines, sums, choices = [], dict.fromkeys(MACROS, 0), 0
    for key, count in counts.items():
        n = num(count)
        if n is None or not 0 <= n <= 50:
            raise InputError(f"{label}: '{key}' must be 0-50 exchanges")
        found = next((t for t in types if t["group"].strip().lower() == key.strip().lower()), None)
        if not found:
            raise InputError(f"{label}: unknown exchange type '{key}'. Available: {', '.join(t['group'] for t in types)}")
        each = {m: found["per_exchange"][m] or 0 for m in MACROS}
        for m in MACROS:
            sums[m] += n * each[m]
        if found["counts_as_carb_choice"]:
            choices += n
        lines.append({"exchange_type": found["group"], "exchanges": n, **{m: round_to(n * each[m], 1) for m in ("carbs_g", "protein_g", "fat_g")}})
    c, p, f = sums["carbs_g"], sums["protein_g"], sums["fat_g"]
    atwater = c * 4 + p * 4 + f * 9
    percent = {"carbohydrate": round_to(c * 400 / atwater), "protein": round_to(p * 400 / atwater), "fat": round_to(f * 900 / atwater)} if atwater else None
    return {"lines": lines, "totals": {"carbs_g": round_to(c), "protein_g": round_to(p), "fat_g": round_to(f), "kcal_from_list_values": round_to(sums["kcal"]), "kcal_by_4_4_9": round_to(atwater), "pct_energy_by_4_4_9": percent}, "cho_choices": round_to(choices, 1)}


def exchange_plan(data, exchange_rows):
    data = _object({} if data is None else data)
    rows = [r for r in exchange_rows if isinstance(r, dict)]
    if not rows:
        raise InputError("exchange_lists returned no rows")
    keys = {k for r in rows for k in r}
    fields = {f: next(c for c in names if c in keys) for f, names in EX_FIELDS.items() if keys & set(names)}
    for need in ("name", "group", "carbs_g"):
        if need not in fields:
            raise InputError(f"exchange_lists has no {need} column that this tool recognises (looked for {', '.join(EX_FIELDS[need])})")

    def cell(row, field):
        return row.get(fields[field]) if field in fields else None

    items = []
    for r in rows:
        name, group, portion = cell(r, "name"), cell(r, "group"), cell(r, "portion")
        items.append({"id": r.get("id"), "name": "" if name is None else str(name), "group": "ungrouped" if group is None else str(group), "portion": None if portion is None else str(portion), **{m: num(cell(r, m)) for m in MACROS}})
    groups = {}
    for item in items:
        groups.setdefault(item["group"], []).append(item)

    def mean(values):
        found = [v for v in values if v is not None]
        return round_to(sum(found) / len(found), 1) if found else None

    types = []
    for group, members in sorted(groups.items(), key=lambda g: g[0].casefold()):
        each = {m: mean([i[m] for i in members]) for m in MACROS}
        types.append({"group": group, "items": len(members), "per_exchange": each, "counts_as_carb_choice": each["carbs_g"] is not None and each["carbs_g"] >= 12})
    warnings = []
    out = {"field_map": fields, "counts": {"rows": len(rows), "groups": len(types)}, "exchange_types": types, "carb_exchange_g": EXCHANGE_G, "notes": ["Per-exchange values are the mean of the rows in each exchange_type, so they follow whatever is stored. Carbohydrate choices are the exchange types averaging 12 g or more of carbohydrate; vegetables (5 g) are not counted unless starchy or eaten in large amounts (KR p.650; the 12 g cut-off is the API's)."], "warnings": warnings}
    if isinstance(data.get("exchanges"), dict):
        out["day"] = _prescription(data["exchanges"], "exchanges", types)
        out["method"] = "Grams of carbohydrate, protein and fat are totalled from the exchanges, then multiplied by 4, 4 and 9 for energy and percentages: the Krause worksheet method (KR p.650, Fig. 30.5-30.6)."
    if isinstance(data.get("meals"), dict):
        out["meals"] = []
        for meal, counts in data["meals"].items():
            if not isinstance(counts, dict):
                raise InputError(f"meals.{meal} must be an object of exchange counts")
            out["meals"].append({"meal": meal, **_prescription(counts, f"meals.{meal}", types)})
    if isinstance(data.get("carb_plan"), dict):
        try:
            planned = carb_plan(data["carb_plan"])
        except InputError as error:
            raise InputError(f"carb_plan: {error}") from error
        carb_types = [t for t in types if t["counts_as_carb_choice"]]
        wanted = num(data.get("examples_per_slot"))
        per = math.ceil(min(wanted, 6)) if wanted and wanted > 0 else 3
        slots = []
        for n, slot in enumerate(planned["distribution"]):
            examples = []
            for i in range(per if carb_types else 0):
                kind = carb_types[(n + i) % len(carb_types)]
                members = [x for x in groups[kind["group"]] if x["carbs_g"] is not None and x["carbs_g"] >= 10]
                if members:
                    item = members[(n * 3 + i) % len(members)]
                    examples.append({"food": item["name"], "exchange_type": item["group"], "portion": item["portion"], "carbs_g": item["carbs_g"]})
            slots.append({**slot, "example_choices": examples})
        out["carb_plan"] = {"daily": planned["daily"], "basis": planned["basis"], "warnings": planned["warnings"], "slots": slots}
        out["notes"].append("example_choices rotate through the carbohydrate exchange types as ideas for one carbohydrate exchange each. They are not a menu.")
    if not any(k in out for k in ("day", "meals", "carb_plan")):
        kind = str(data["exchange_type"]).strip().lower() if has(data, "exchange_type") else None
        query = str(data["q"]).lower() if has(data, "q") else None
        limit = _opt(data, "limit", 50)
        if limit is None or not 1 <= limit <= 300:
            raise InputError("'limit' must be 1-300")
        found = [i for i in items if (not kind or i["group"].strip().lower() == kind) and (not query or query in i["name"].lower())]
        out["items"] = [{**i, "carb_exchanges": None if i["carbs_g"] is None else round_to(i["carbs_g"] / EXCHANGE_G, 1)} for i in found[: int(limit)]]
        out["counts"]["matched"] = len(found)
    return finish(out)


def match_gi(rows, name):
    name = name.lower()
    return [r for r in rows if any(k and str(k).lower() in name for k in r.get("match_keywords") or [])]


def glycemic_load(data, rows):
    foods = data.get("foods") if isinstance(data, dict) else None
    if not isinstance(foods, list) or not foods:
        raise InputError("Send { foods: [{ food, carbs_g, gi? }] } with 1-30 foods")
    if len(foods) > 30:
        raise InputError("At most 30 foods per request")
    out, unmatched, total, counted, carb_total = [], [], 0, 0, 0
    for index, food in enumerate(foods):
        if not isinstance(food, dict) or not has(food, "food"):
            raise InputError(f"foods[{index}] needs a 'food' name")
        carbs = num(food.get("carbs_g"))
        if carbs is None or not 0 <= carbs <= 500:
            raise InputError(f"foods[{index}].carbs_g (available carbohydrate in the portion eaten) must be 0-500")
        name = str(food["food"])
        gi, source, matched, others = None, None, None, []
        if has(food, "gi"):
            gi = _ranged(food, "gi", 0, 200, f"foods[{index}].gi must be 0-200")
            source = "supplied by the caller"
        else:
            found = match_gi(rows, name)
            if found:
                matched, others = found[0], [x.get("food_name") for x in found[1:4]]
                gi = num(matched.get("gi_value"))
                population = f" ({matched['population']})" if matched.get("population") else ""
                source = f"{matched.get('source') or 'glycaemic_index_data'}{population}"
        carb_total += carbs
        if gi is None:
            unmatched.append(name)
            out.append({"food": name, "carbs_g": carbs, "gi": None, "gl": None, "note": "No GI on file. Send gi to include it, or see /glycaemic-index for what is covered."})
            continue
        load = gi * carbs / 100
        total += load
        counted += 1
        row = {"food": name, "carbs_g": carbs, "gi": round_to(gi, 1), "gi_source": source, "gl": round_to(load, 1)}
        if matched:
            row["matched_row"] = matched.get("food_name")
        if others:
            row["other_matching_rows"] = others
        out.append(row)
    return finish({"foods": out, "meal": {"gl_total": round_to(total, 1), "foods_counted": counted, "foods_without_gi": len(unmatched), "carb_g_total": round_to(carb_total, 1)}, "formula": "GL = GI x available carbohydrate (g) / 100, summed over the foods in the meal (KR p.637).", "notes": ["The total amount of carbohydrate eaten at a meal is the primary predictor of the glucose response. GI and GL are secondary (KR p.636).", "ADA's systematic review found no significant effect of GI or GL diets on A1C beyond 12 weeks, independent of weight loss. Lowering GI or GL may or may not help (KR p.637).", "GI values on file come from the rows listed, and several are Malawian studies on specific recipes. They do not transfer to other recipes."], "warnings": [f"No GI for: {', '.join(unmatched)}. They are left out of gl_total."] if unmatched else []})


# -- insulin, hypoglycaemia, exercise --------------------------------------------------


def insulin(data):
    _object(data)
    warnings, notes, out = [], [], {}
    tdd = _ranged(data, "tdd_units", 5, 300, "'tdd_units' (total daily insulin dose) must be 5-300")
    weight = _ranged(data, "weight_kg", 5, 400, "'weight_kg' must be 5-400")
    if weight is not None and tdd is None:
        kind = str(data.get("diabetes_type") or "").lower()
        ranges = {"t1dm": (1, "0.5-1 unit/kg/day for non-obese T1DM; about 50% is basal, the rest rapid-acting divided among meals (KR p.644)"), "t2dm": (1.2, "0.5-1.2 units/kg/day in T2DM; more than 1.5 units/kg may be needed at first to overcome insulin resistance (KR p.644)")}
        if kind not in ranges:
            raise InputError("With weight_kg and no tdd_units, send diabetes_type t1dm or t2dm for the starting TDD range")
        upper, basis = ranges[kind]
        estimate = {"diabetes_type": kind, "units_per_day": [round_to(0.5 * weight, 1), round_to(upper * weight, 1)], "basis": basis}
        notes.append("Send the person's actual total daily dose as tdd_units to get the carbohydrate ratio and correction factor.")
        return finish({"tdd_estimate": estimate, "warnings": warnings, "notes": notes})
    icr = _ranged(data, "icr_g_per_unit", 1, 100, "'icr_g_per_unit' must be 1-100")
    cf = _ranged(data, "cf_mg_dl_per_unit", 5, 400, "'cf_mg_dl_per_unit' must be 5-400")
    icr_source = "clinician-set insulin-to-carbohydrate ratio" if icr is not None else None
    cf_source = "clinician-set correction factor" if cf is not None else None
    if icr is None and tdd is not None:
        icr, icr_source = 500 / tdd, "500 rule: 500 / total daily dose (KR p.637)"
    if cf is None and tdd is not None:
        cf, cf_source = 1700 / tdd, "1700 rule: 1700 / total daily dose, mg/dL lowered per unit of rapid-acting insulin (KR p.645)"
    if icr is None and cf is None:
        raise InputError("Send tdd_units (total daily insulin dose), or icr_g_per_unit and cf_mg_dl_per_unit set by the clinician")
    out["ratios"] = {"icr_g_per_unit": None if icr is None else round_to(icr, 1), "icr_source": icr_source, "cf_mg_dl_per_unit": None if cf is None else round_to(cf), "cf_mmol_l_per_unit": None if cf is None else round_to(cf / MGDL_PER_MMOL, 1), "cf_source": cf_source, "typical_range_note": "KR also quotes about 1-1.5 units per 10-15 g of carbohydrate (p.644). The rules give a starting point only: the person's own glucose records decide."}
    current = read_glucose(data, "current_glucose", 20, 800)
    target = read_glucose(data, "target_glucose", 60, 250)
    carbs = _ranged(data, "carbs_g", 0, 300, "'carbs_g' must be 0-300")
    if current and current["mg"] < 70:
        return finish({**out, "dose": None, "stop": "Current glucose is below 70 mg/dL (3.9 mmol/L). Treat the low first and do not calculate a mealtime or correction dose now. Use POST /diabetes/hypoglycemia.", "warnings": ["No dose was calculated."], "notes": notes})
    if carbs is not None or current:
        dose = {}
        if carbs is not None:
            if icr is None:
                raise InputError("A carbohydrate dose needs tdd_units or icr_g_per_unit")
            dose["carb_dose_units"] = round_to(carbs / icr, 2)
        if current:
            if not target:
                raise InputError("A correction dose needs a target: send target_glucose_mg_dl or target_glucose_mmol_l (set by the clinician)")
            if cf is None:
                raise InputError("A correction dose needs tdd_units or cf_mg_dl_per_unit")
            dose["correction_units"] = round_to((current["mg"] - target["mg"]) / cf, 2) if current["mg"] > target["mg"] else 0
            if current["mg"] <= target["mg"]:
                notes.append("Glucose is at or below target, so the correction is 0. The API never subtracts insulin for a low-normal reading.")
        exact = round_to(dose.get("carb_dose_units", 0) + dose.get("correction_units", 0), 2)
        step = _opt(data, "dose_step", 1)
        if step not in (0.5, 1):
            raise InputError("'dose_step' must be 0.5 or 1")
        out["dose"] = {**dose, "total_units_exact": exact, "dose_step": step, "total_units_rounded": math.floor(exact / step + 0.5) * step}
        warnings.append("Insulin still active from an earlier dose is not modelled. Rapid-acting insulin keeps working for 3-6 h (KR Table 30.6), so a correction soon after a dose can stack and cause hypoglycaemia.")
        notes += ["Many people need more insulin per gram of carbohydrate at breakfast, because counter-regulatory hormones are higher in the morning (KR p.644).",
                  "Rapid-acting analogues work best taken 10-15 min before the meal (lag time). Regular insulin needs 30-60 min (KR p.643, 647).",
                  "Round to the pen or syringe increment, then check the glucose 1-2 h after a rapid-acting dose (KR Table 30.6). Treat this as a starting estimate for the clinician to confirm."]
    return finish({**out, "warnings": warnings, "notes": notes})


def hypoglycemia(data, tables):
    _object(data)
    glucose = read_glucose(data, "glucose", 10, 800)
    assist = flag(data, "assistance_needed")
    swallow = not (data.get("able_to_swallow") is False or data.get("able_to_swallow") == "false")
    if not glucose and not assist:
        raise InputError("Send glucose_mg_dl or glucose_mmol_l, or assistance_needed: true for a severe event")
    level = 3 if assist else 2 if glucose["mg"] < 54 else 1 if glucose["mg"] < 70 else None
    out = {"level": level, "level_definitions": {"1": "glucose <70 and >=54 mg/dL (<3.9 and >=3.0 mmol/L)", "2": "glucose <54 mg/dL (<3.0 mmol/L), clinically significant", "3": "severe event with altered mental and/or physical status needing assistance, whatever the glucose", "source": "ADA 2026 Table 6.4"}}
    if glucose:
        out["glucose"] = glucose
    steps, notes = [], []
    if level is None:
        out["assessment"] = ("Glucose is 70 mg/dL or higher, so this is not hypoglycaemia by the alert value. Symptoms such as shakiness or sweating can have other causes. Recheck, and look at timing, food and medication (KR p.656)." if flag(data, "symptoms")
                             else "Glucose is 70 mg/dL (3.9 mmol/L) or higher, no treatment needed for hypoglycaemia.")
    elif level == 3 or not swallow:
        out["assessment"] = "Severe hypoglycaemia, or unable to swallow safely."
        steps = ["Do not give food or drink by mouth to someone who cannot swallow.", "Give glucagon (subcutaneous or intramuscular) if available and call emergency services now. Preparations that need no mixing are preferred (ADA 2026 Rec 6.16).", "Turn the person onto their side to prevent choking. Nausea and vomiting are common after glucagon.", "Once awake and able to swallow, give a carbohydrate food or drink (KR p.653)."]
    else:
        out["assessment"] = "Level 2 hypoglycaemia: treat immediately." if level == 2 else "Level 1 hypoglycaemia: treat immediately (glucose below 70 mg/dL)."
        first = ("Take 15-20 g of glucose (dextrose tablets or gel), not table sugar: acarbose and miglitol block the digestion of sucrose to glucose (KR Table 30.5)." if flag(data, "on_alpha_glucosidase_inhibitor")
                 else "Take 15-20 g of glucose. Preferred is glucose tablets (4) or gel; 4-6 oz (120-180 mL) of fruit juice or regular soft drink also gives about 15 g (KR Box 30.6; ADA 2026 Rec 6.15).")
        steps = [first, "Avoid fat and protein foods for the first treatment (ADA 2026 Rec 6.15). Protein does not prevent a later low (KR p.638).", "Recheck in 15 minutes (ADA 2026) (KR says 10-15 min). If glucose is still below 70 mg/dL (3.9 mmol/L), repeat 15 g.", "Repeat until glucose is back in range. If the next meal is more than 1 h away, test again 60 min after treating, as more carbohydrate may be needed (KR Box 30.6)."]
        if level == 2:
            steps.append("Level 2 or repeated lows: tell the care team the same day. Review insulin or secretagogue dose, timing and meals, exercise and alcohol (KR Box 30.5).")
    causes = (tables or {}).get(("note", "hypoglycaemia_causes"))
    if level is not None and causes:
        notes.append(causes["text"])
    out |= {"steps": steps, "notes": notes, "carbs_to_treat_g": [15, 20] if level in (1, 2) and swallow else None}
    return finish(out)


def exercise(data):
    _object(data)
    duration = num(data.get("duration_min"))
    if duration is None or not 5 <= duration <= 600:
        raise InputError("'duration_min' must be 5-600")
    on_insulin = flag(data, "on_insulin_or_secretagogue")
    pre = read_glucose(data, "pre_exercise_glucose", 20, 800)
    ketones = flag(data, "ketones_present")
    intensity = str(data.get("intensity") or "moderate").lower()
    if intensity not in ("moderate", "vigorous"):
        raise InputError("'intensity' must be moderate or vigorous")
    out = {"duration_min": duration, "intensity": intensity, "on_insulin_or_secretagogue": on_insulin}
    notes, warnings = [], []
    if ketones:
        warnings.append("Ketones present: avoid vigorous activity (ADA via KR p.639). In T1DM, 12-48 h without insulin plus ketosis can worsen with exercise.")
    if pre and pre["mg"] < 70:
        warnings.append("Pre-exercise glucose is below 70 mg/dL: treat the low first (POST /diabetes/hypoglycemia), then reassess before starting.")
    if not on_insulin:
        out["extra_carbohydrate_g"] = 0
        notes.append("Extra carbohydrate is generally not needed in people with T2DM not treated with insulin or an insulin secretagogue; it only adds energy (KR p.640).")
    elif duration < 30:
        out["extra_carbohydrate_g"] = 15 if pre and pre["mg"] < 100 else 0
        notes.append("Moderate exercise under 30 min usually needs no extra carbohydrate or insulin change unless glucose is low beforehand (KR p.639).")
    else:
        out["extra_carbohydrate_g_range"] = [round_to(15 * duration / 60), round_to(15 * duration / 30)]
        out["rule"] = "15 g of carbohydrate for every 30-60 min of activity, over and above the usual meals, because moderate exercise raises glucose uptake by 8-13 g/h (KR p.639). The range is 15 g per 60 min to 15 g per 30 min; use the upper end for harder or longer sessions. API arithmetic on that rule."
        out["timing"] = "Take carbohydrate after the first 40-60 min of prolonged exercise and again soon afterwards, because the risk of late-onset hypoglycaemia runs for up to 24-30 h as glycogen is rebuilt (KR p.639-640)."
        if duration > 45:
            notes.append("Moderate to strenuous activity over 45-60 min often needs a reduction of the rapid-acting insulin, about 1-2 units as a starting point, or a larger cut in the total daily dose for prolonged vigorous exercise (KR p.640). The dose change belongs to the prescriber.")
    if pre:
        out["pre_exercise_glucose"] = pre
        if on_insulin and pre["mg"] < 100:
            notes.append("KR (ADA 2021) suggests extra carbohydrate if pre-exercise glucose is under 100 mg/dL (5.6 mmol/L) for people on insulin or secretagogues. ADA 2026 puts the threshold at 90 mg/dL (5.0 mmol/L) when insulin cannot be lowered during the workout. Both are shown because they differ.")
        if pre["mg"] > 250 and not ketones:
            notes.append("High glucose alone is no reason to postpone exercise if the person feels well and ketones are negative (KR p.639).")
    return finish({**out, "warnings": warnings, "notes": notes})


# -- plan and reference ----------------------------------------------------------------


def plan(data):
    _object(data)
    out, warnings = {}, []

    def part(key, label, build, body):
        try:
            found = build(body)
        except InputError as error:
            raise InputError(f"{label}: {error}") from error
        out[key] = {k: v for k, v in found.items() if k not in ("sources", "disclaimer")}

    population = data.get("population")
    if isinstance(data.get("labs"), dict):
        part("glycemic_status", "labs", status, data["labs"])
    part("glucose_targets", "population", glucose_targets, {"population": "pregnancy" if population in ("gdm", "pregnancy") else "nonpregnant_adult"})
    if isinstance(data.get("carb"), dict):
        part("carb_plan", "carb", carb_plan, {"population": "gdm" if population == "gdm" else "general", **data["carb"]})
    else:
        warnings.append("No carb section was sent, so no carbohydrate plan was made. Send carb: { carb_g_per_day | energy_kcal + carb_pct | sex, meals, snacks }.")
    return finish({**out, "warnings": warnings})


def reference_catalog(section, tables):
    if not section:
        return finish({"sections": [{"key": k, "title": v["title"]} for k, v in SECTIONS.items()]})
    key = section.lower()
    if key not in SECTIONS:
        raise InputError(f"Unknown section '{section}'. Use one of: {', '.join(SECTIONS)}")
    body = dict(SECTIONS[key])
    if key in ("glycemic_targets", "pregnancy_targets"):
        computed = glucose_targets({"population": "pregnancy"} if key == "pregnancy_targets" else {})
        body = {**body, **computed, **body}
    private = (tables or {}).get(("section", key), {})
    if key in NEEDS and NEEDS[key] not in private:
        raise TablesMissing(NO_TABLE)
    body |= private
    issue = (tables or {}).get(("note", "exchange_values_issue"))
    if key == "known_issues" and issue:
        body["items"] = [*body["items"][: issue["index"]], issue["item"], *body["items"][issue["index"]:]]
    return finish({"section": key, **body})
