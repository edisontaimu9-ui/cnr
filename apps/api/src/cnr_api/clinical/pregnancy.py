"""Pregnancy and lactation calculators, ported from chakudya-api (src/pregnancy.js).

Pure: no I/O. The textbook's tables and boxes (weight gain, twins, lab ranges, anaemia cut-points,
glucose tests, preeclampsia and adolescent boxes, known issues) come from
clinical_reference_values, condition 'pregnancy'. None of those rows is in this repo.

Not from the chapter: pregnancy lasts 280 days from the last menstrual period; trimester 1 is
under 14 weeks, trimester 2 is 14 to under 28 and trimester 3 is 28 weeks and over.
"""

import datetime
import math
import re

from cnr_api.clinical import dietary, energy, muac
from cnr_api.clinical.energy import js, round_to
from cnr_api.clinical.muac import InputError

SOURCE = ("Krause and Mahan's Food and the Nutrition Care Process, 16th ed., ch. 14 (Nutrition in "
          "Pregnancy and Lactation) and Appendix 3")
NOT_ADVICE = ("Screening and planning aid from a textbook chapter. It does not replace antenatal "
              "care. Results are not a diagnosis, and any concerning value needs a clinician.")
NOT_LOADED = "Load the private pregnancy seed into clinical_reference_values."
KG_PER_LB = 0.45359237


class TablesMissing(Exception):
    pass


class Reference:
    """The private rows, read only when a calculator asks for them."""

    condition = "pregnancy"
    missing = NOT_LOADED

    def __init__(self, rows):
        self.topics = {}
        for row in sorted(rows, key=lambda r: float(r.get("sort_order") or 0)):
            self.topics.setdefault(row["topic"], {})[row["item_key"]] = row["value"]

    def table(self, topic):
        found = self.topics.get(topic)
        if not found:
            raise TablesMissing(f"{self.condition}/{topic} has no rows. {self.missing}")
        return found

    def need(self, topic, key):
        found = self.table(topic)
        if key not in found:
            raise TablesMissing(
                f"Reference value {self.condition}/{topic}/{key} is missing. {self.missing}")
        return found[key]

    def text(self, topic, key):
        return self.need(topic, key)["text"]


# ── input ────────────────────────────────────────────────────────────────────

def _present(value):
    return value is not None and value != ""


def _num(value):
    """Number() of the old API, except that true and false are not numbers."""
    if not _present(value) or isinstance(value, bool):
        return math.nan
    if isinstance(value, str):
        return muac._number(value)
    if not isinstance(value, (int, float)):
        return math.nan
    try:
        return float(value)
    except OverflowError:
        return math.nan


def _flag(value):
    return value is True or value in ("true", "1") or (type(value) in (int, float) and value == 1)


def _body(body):
    if not isinstance(body, dict):
        raise InputError("body must be a JSON object")
    return body


def _plain(value):
    """Whole numbers are printed without a decimal point."""
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _read(inp, specs):
    """specs: key -> (min, max, required, label)."""
    out = {}
    for key, (low, high, *rest) in specs.items():
        required = bool(rest and rest[0])
        label = f" ({rest[1]})" if len(rest) > 1 else ""
        if not _present(inp.get(key)):
            if required:
                raise InputError(f"'{key}' is required{label}")
            out[key] = None
            continue
        value = _num(inp[key])
        if not math.isfinite(value):
            raise InputError(f"'{key}' must be a number")
        if not low <= value <= high:
            raise InputError(f"'{key}' must be between {js(low)} and {js(high)}{label}")
        out[key] = value
    return out


def _range(low, high, places=0):
    return {"min": round_to(low, places), "max": round_to(high, places)}


def _pounds(kg):
    return kg / KG_PER_LB


# ── dates and gestational age ────────────────────────────────────────────────

DATE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})")
EPOCH = datetime.date(1970, 1, 1).toordinal()


def _day_number(text):
    found = DATE.fullmatch(text) if isinstance(text, str) else None
    if not found or int(found[1]) < 100:
        return None
    try:
        return datetime.date(*map(int, found.groups())).toordinal() - EPOCH
    except ValueError:
        return None


def _iso(day):
    return datetime.date.fromordinal(day + EPOCH).isoformat()


def trimester_of(weeks):
    return 1 if weeks < 14 else 2 if weeks < 28 else 3


def gestational_age(body, today):
    inp = _body(body)
    given = [k for k in ("lmp", "edd", "ga_weeks") if _present(inp.get(k))]
    if len(given) != 1:
        raise InputError("give exactly one of lmp (last menstrual period), edd (due date) or "
                         "ga_weeks (with optional ga_days)")
    sent = _present(inp.get("reference_date"))
    ref = _day_number(inp["reference_date"] if sent else today)
    if ref is None:
        raise InputError("'reference_date' must be a real date written YYYY-MM-DD" if sent
                         else "no reference date: send reference_date (YYYY-MM-DD)")
    if given[0] == "ga_weeks":
        v = _read(inp, {"ga_weeks": (0, 45, True), "ga_days": (0, 6)})
        if not v["ga_weeks"].is_integer():
            raise InputError("'ga_weeks' must be a whole number; put the extra days in 'ga_days' "
                             "(0 to 6)")
        if v["ga_days"] is not None and not v["ga_days"].is_integer():
            raise InputError("'ga_days' must be a whole number from 0 to 6")
        lmp = ref - int(v["ga_weeks"] * 7 + (v["ga_days"] or 0))
    else:
        found = _day_number(inp[given[0]])
        if found is None:
            raise InputError(f"'{given[0]}' must be a real date written YYYY-MM-DD")
        lmp = found if given[0] == "lmp" else found - 280
    total = ref - lmp
    if total < 0:
        raise InputError("the reference date is before the last menstrual period (or the due date "
                         "is more than 280 days after the reference date)")
    if total > 45 * 7:
        raise InputError("that is over 45 weeks of gestation. Check the dates.")
    weeks, days, exact = total // 7, total % 7, total / 7
    edd = lmp + 280
    warnings, notes = [], []
    if total > 294:
        warnings.append("Over 42 weeks: post-term.")
    elif 259 <= total < 280:
        notes.append("Term (37 weeks or more).")
    notes.append("Dating conventions are not from the chapter: 280 days from the last menstrual "
                 "period; trimester 1 under 14 weeks, 2 from 14 to under 28, 3 from 28 weeks.")
    try:
        dates = {"lmp": _iso(lmp), "edd": _iso(edd), "reference_date": _iso(ref)}
    except (ValueError, OverflowError):
        raise InputError("that date is out of range") from None
    return _plain({
        **dates,
        "gestational_age": {"weeks": weeks, "days": days, "total_days": total,
                            "display": f"{weeks}w{days}d", "decimal_weeks": round_to(exact, 2)},
        "trimester": trimester_of(exact),
        "weeks_to_edd": round_to((edd - ref) / 7, 1), "days_to_edd": edd - ref,
        "milestones": {
            "first_trimester_weight_gain_window": exact < 14,
            "weight_gain_rate_phase": exact >= 14,
            "protein_phase": "first_half" if exact < 20 else "second_half",
            "gdm_screening_window": {
                "weeks": [24, 28],
                "status": "not_yet" if exact < 24 else
                "in_window" if exact <= 28 + 6 / 7 else "past"},
            "preeclampsia_criteria_apply": exact >= 20,
        },
        "warnings": warnings, "notes": notes,
        "sources": [f"{SOURCE} (dating conventions are not from the chapter)"],
        "disclaimer": NOT_ADVICE,
    })


def _gestation_from(inp, today):
    keys = ("lmp", "edd", "ga_weeks", "ga_days", "reference_date")
    try:
        return gestational_age({k: inp.get(k) for k in keys}, today)
    except InputError as error:
        raise InputError(f"gestational age: {error}") from None


# ── pre-pregnancy BMI category and weight gain ───────────────────────────────

def category_of(bmi):
    return "underweight" if bmi < 18.5 else "normal" if bmi < 25 else \
        "overweight" if bmi < 30 else "obese"


def _bmi(kg, cm):
    return kg / (cm / 100) ** 2


def _multiples(value):
    multiples = 1.0 if value is None else value
    if not multiples.is_integer():
        raise InputError("'multiples' must be a whole number: 1, 2, 3 or 4")
    return int(multiples)


def weight_gain(body, ref, today):
    inp = _body(body)
    v = _read(inp, {"pre_pregnancy_weight_kg": (30, 250), "height_cm": (120, 210),
                    "prepregnancy_bmi": (12, 70), "multiples": (1, 4), "age_years": (10, 55),
                    "current_weight_kg": (30, 300)})
    warnings, notes = [], []
    weight, height = v["pre_pregnancy_weight_kg"], v["height_cm"]
    if v["prepregnancy_bmi"] is not None:
        if weight is not None:
            raise InputError("give prepregnancy_bmi or pre_pregnancy_weight_kg with height_cm, "
                             "not both")
        bmi = v["prepregnancy_bmi"]
    else:
        if weight is None or height is None:
            raise InputError("give pre_pregnancy_weight_kg and height_cm, or prepregnancy_bmi")
        bmi = _bmi(weight, height)
    multiples = _multiples(v["multiples"])
    cat = category_of(bmi)
    g = ref.need("weight_gain", cat)
    data = {
        "inputs_used": {"bmi": round_to(bmi, 1), "pre_pregnancy_weight_kg": weight,
                        "height_cm": height, "multiples": multiples, "age_years": v["age_years"]},
        "prepregnancy_category": {"id": cat, "label": g["label"],
                                  "source": "Table 14.11 and Appendix 3"},
        "warnings": warnings, "notes": notes,
    }
    if v["age_years"] is not None and v["age_years"] < 19:
        data["adolescent_risk_factors"] = ref.need("adolescent", "weight_gain")["items"]
        notes.append("Pregnant adolescent: the chapter prints no separate gain figures or BMI "
                     "categories, so the adult bands and IOM ranges are used. Box 14.3 lists risk "
                     "factors for poor outcome.")
    first = ref.need("first_trimester_gain", "obese" if cat == "obese" else "standard")
    total_kg = None
    if multiples == 1:
        total_kg = g["singleton_kg"]
        data["total_gain"] = {"kg": _range(*total_kg, 1), "lb": _range(*g["singleton_lb"], 1)}
        data["first_trimester_allowance"] = {
            "kg": _range(*first, 1), "lb": _range(*(_pounds(x) for x in first), 1),
            "note": "The weekly rates assume this first-trimester gain."}
        data["weekly_rate_2nd_3rd_trimester"] = {
            "kg_mean": g["rate_kg"]["mean"], "kg": _range(*g["rate_kg"]["range"], 2),
            "lb_mean": g["rate_lb"]["mean"], "lb": _range(*g["rate_lb"]["range"], 2)}
    elif multiples == 2:
        if not g.get("twins_lb"):
            data["total_gain"] = None
            notes.append("Underweight with twins: the chapter has insufficient information for a "
                         "guideline. No range is given.")
        else:
            total_kg = g["twins_kg"]
            data["total_gain"] = {"kg": _range(*total_kg, 1), "lb": _range(*g["twins_lb"], 1),
                                  "provisional": True}
            notes.append("Twin guidelines are provisional (IOM). No weekly rate is printed for "
                         "twins.")
    else:
        data["total_gain"] = None
        data["multiples_note"] = ref.text("multiples_note", str(multiples))
        notes.append("For triplets and quadruplets the chapter gives only the figures in "
                     "multiples_note, not a BMI-based range.")
    low, high = total_kg if total_kg else (None, None)

    def expected(weeks):
        share = min(1, (weeks - 13) / 27)
        return (first[0] + (low - first[0]) * share, first[1] + (high - first[1]) * share)

    def status_of(gain, weeks):
        if low is None:
            return {"status": "no_guideline"}
        if multiples != 1:
            return {"status": "above_total_range" if gain > high else
                    "at_or_above_minimum" if gain >= low else "below_total_range_so_far"}
        if weeks < 13:
            return {"status": "above_first_trimester_allowance" if gain > first[1]
                    else "within_or_below_first_trimester_allowance",
                    "allowance_kg": _range(*first, 1)}
        least, most = expected(weeks)
        return {"status": "below" if gain < least else "above" if gain > most else "within",
                "expected_kg": _range(least, most, 1)}

    current = v["current_weight_kg"]
    if current is not None:
        if weight is None:
            raise InputError("current_weight_kg needs pre_pregnancy_weight_kg to work out the gain")
        ga = _gestation_from(inp, today)
        gain, weeks = current - weight, ga["gestational_age"]["decimal_weeks"]
        status = status_of(gain, weeks)
        data["current"] = {
            "gestational_age": ga["gestational_age"], "trimester": ga["trimester"],
            "current_weight_kg": current, "gain_kg": round_to(gain, 1),
            "gain_lb": round_to(_pounds(gain), 1), **status}
        if multiples == 1 and weeks >= 13:
            notes.append("The expected range at this week is approximate: a straight line from the "
                         "first-trimester allowance at 13 weeks to the printed total at 40 weeks. "
                         "The chapter prints no weekly curve.")
        if status["status"] == "below":
            warnings.append("Gain is below the expected range. Low gain, especially with a low "
                            "pre-pregnancy weight, is linked to small-for-gestational-age babies "
                            "and spontaneous preterm delivery.")
        over = ("above", "above_total_range")
        if status["status"] in (*over, "above_first_trimester_allowance"):
            warnings.append("Gain is above the expected range. Excess gain often leads to "
                            "large-for-gestational-age babies, with increased risk at delivery, "
                            "and is the strongest predictor of later maternal obesity.")
        if status["status"] in over:
            notes.append("The aim is gain within the range from here on, not weight loss. Adjust "
                         "food quality and activity rather than restricting energy sharply.")

    weigh_ins = inp.get("weigh_ins")
    if isinstance(weigh_ins, list) and weigh_ins:
        data.update(_series(inp, weigh_ins, weight, multiples, g, status_of))
    data["sources"] = [f"{SOURCE} - Table 14.11 (IOM), Table 14.12, Appendix 3"]
    data["disclaimer"] = NOT_ADVICE
    return _plain(data)


def _series(inp, weigh_ins, weight, multiples, g, status_of):
    if weight is None:
        raise InputError("weigh_ins need pre_pregnancy_weight_kg")
    if len(weigh_ins) > 60:
        raise InputError("at most 60 weigh-ins")
    if not _present(inp.get("lmp")) and not _present(inp.get("edd")):
        raise InputError("weigh_ins need lmp or edd so each date has a gestational age")
    if _present(inp.get("lmp")):
        base = _day_number(inp["lmp"])
    else:
        due = _day_number(inp["edd"])
        base = None if due is None else due - 280
    if base is None:
        raise InputError("'lmp' or 'edd' must be a real date written YYYY-MM-DD")
    points = []
    for i, w in enumerate(weigh_ins):
        w = w if isinstance(w, dict) else {}
        day, kg = _day_number(w.get("date")), _num(w.get("weight_kg"))
        if day is None:
            raise InputError(f"weigh_ins[{i}].date must be a real date written YYYY-MM-DD")
        if not 30 <= kg <= 300:
            raise InputError(f"weigh_ins[{i}].weight_kg must be between 30 and 300")
        if day < base or day - base > 45 * 7:
            raise InputError(f"weigh_ins[{i}].date is outside the pregnancy")
        points.append((day, kg, w["date"]))
    points.sort(key=lambda p: p[0])
    out = {"series": [
        {"date": date, "gestational_weeks": round_to((day - base) / 7, 1), "weight_kg": kg,
         "gain_kg": round_to(kg - weight, 1), **status_of(kg - weight, (day - base) / 7)}
        for day, kg, date in points]}
    if len(points) >= 2:
        (day1, kg1, _), (day2, kg2, _) = points[-2:]
        if day2 - day1 >= 7 and (day2 - base) / 7 >= 14 and multiples == 1:
            rate = (kg2 - kg1) / ((day2 - day1) / 7)
            least, most = g["rate_kg"]["range"]
            out["recent_rate"] = {
                "kg_per_week": round_to(rate, 2), "lb_per_week": round_to(_pounds(rate), 2),
                "guideline_kg_per_week": _range(least, most, 2),
                "status": "below" if rate < least else "above" if rate > most else "within",
                "note": "Rate between the last two weigh-ins at least a week apart, in the second "
                        "or third trimester. Single intervals are noisy; look at the trend."}
    return out


# ── plan ─────────────────────────────────────────────────────────────────────

KEY_NUTRIENTS = (
    "protein_g", "carbs_g", "fiber_g", "water_l", "linoleic_acid_g", "ala_g", "folate_mcg",
    "iron_mg", "calcium_mg", "vitd_mcg", "iodine_mcg", "choline_mg", "vitb12_mcg", "vitb6_mg",
    "vita_rae_mcg", "vitc_mg", "vite_mg", "zinc_mg", "magnesium_mg", "selenium_mcg", "copper_mcg")
ENGINE_KEYS = ("pal", "pal_category", "activities", "activity_factor", "activity_position")
PREGNANCY_ADD = {1: 0, 2: 340, 3: 452}


def _target(values):
    if not values:
        return None
    return values["rda"] if values.get("rda") is not None else values.get("ai")


def _protein_rda(age, kind):
    stage = dietary.life_stage(age, "female", kind)
    values = dietary.VALUES.get(stage["code"], {}) if stage else {}
    return (values.get("protein_g") or {}).get("rda")


def _dri_targets(age, kind):
    stage = dietary.life_stage(age, "female", kind)
    base = dietary.life_stage(age, "female", "normal")
    if not stage:
        raise InputError(f"no DRI life stage for age {js(age)} (the DRI pregnancy and lactation "
                         "stages cover ages 14 to 50)")
    values = dietary.VALUES.get(stage["code"], {})
    others = dietary.VALUES.get(base["code"], {}) if base else {}
    rows = []
    for key in KEY_NUTRIENTS:
        found = values.get(key)
        if not found:
            continue
        meta = dietary.NUTRIENTS.get(key, {})
        target, before = _target(found), _target(others.get(key))
        rows.append({
            "key": key, "label": meta.get("label") or key, "unit": meta.get("unit") or None,
            "rda": found.get("rda"), "ai": found.get("ai"), "ear": found.get("ear"),
            "ul": found.get("ul"), "nonpregnant_target": before,
            "percent_of_nonpregnant":
                round_to(target / before * 100) if target is not None and before else None})
    return {"stage": {"code": stage["code"], "label": stage["label"]},
            "nonpregnant_stage": {"code": base["code"], "label": base["label"]} if base else None,
            "rows": rows}


def _engine(body):
    """The energy engine's answer, or its complaint."""
    try:
        return energy.requirements(body), None
    except InputError as error:
        return None, str(error)


def _supplied(value, add, suffix=""):
    kcal = _num(value)
    if not 1000 <= kcal <= 6000:
        raise InputError(f"'maintenance_kcal' must be between 1000 and 6000{suffix}")
    return {"kcal": round_to(kcal + add), "pre_pregnancy_kcal": round_to(kcal), "add_on_kcal": add,
            "source": "supplied pre-pregnancy requirement plus the chapter's add-on",
            "estimate_id": None}


def _estimated(found, add):
    best = found["recommended"]
    return {"kcal": best["kcal"], "pre_pregnancy_kcal": best["kcal"] - add, "add_on_kcal": add,
            "source": "POST /energy/requirements (chapter 2 engine)", "estimate_id": best["id"],
            "reason": best["reason"]}


CANNOT_ESTIMATE = "energy could not be estimated from these inputs. Send an activity level "


def plan(body, ref, today):
    inp = _body(body)
    raw = inp.get("status")
    status = raw.strip().lower() if isinstance(raw, str) else ""
    if status not in ("pregnant", "lactating"):
        raise InputError("'status' is required: pregnant or lactating")
    v = _read(inp, {
        "age_years": (14, 50, True, "the DRI pregnancy and lactation stages"),
        "pre_pregnancy_weight_kg": (30, 250, True, "kilograms before pregnancy"),
        "height_cm": (120, 210, True), "current_weight_kg": (30, 300),
        "months_postpartum": (0, 24), "multiples": (1, 4)})
    age, weight, height = v["age_years"], v["pre_pregnancy_weight_kg"], v["height_cm"]
    warnings, notes = [], []
    bmi = _bmi(weight, height)
    cat = category_of(bmi)
    head = {"status": status,
            "inputs_used": {"age_years": age, "pre_pregnancy_weight_kg": weight,
                            "height_cm": height, "prepregnancy_bmi": round_to(bmi, 1)},
            "prepregnancy_category": {"id": cat, "label": ref.need("weight_gain", cat)["label"]}}
    if age < 19:
        head["adolescent_risk_factors"] = ref.need("adolescent", "weight_gain")["items"]
        notes.append("Pregnant adolescent: the chapter prints no separate adult-style BMI "
                     "categories for teens, so adult bands are used. Box 14.3 lists risk factors "
                     "for poor outcome.")
    engine = {"sex": "female", "age_years": age, "weight_kg": weight, "height_cm": height}
    engine |= {k: inp[k] for k in ENGINE_KEYS if _present(inp.get(k))}
    build = _pregnant_plan if status == "pregnant" else _lactation_plan
    return _plain(build(inp, v, head, engine, ref, today, warnings, notes))


def _pregnant_plan(inp, v, head, engine, ref, today, warnings, notes):
    age, weight, height = v["age_years"], v["pre_pregnancy_weight_kg"], v["height_cm"]
    multiples = _multiples(v["multiples"])
    ga = _gestation_from(inp, today)
    weeks, trimester = ga["gestational_age"]["decimal_weeks"], ga["trimester"]
    current = v["current_weight_kg"]
    now = weight if current is None else current
    if current is None:
        notes.append("No current_weight_kg: protein per kg uses the pre-pregnancy weight. The "
                     "chapter's protein RDA is per kg of current weight.")
    dri = _dri_targets(age, "pregnancy")
    found, problem = _engine(engine | {"pregnancy": {"trimester": trimester}})
    supplied = inp.get("maintenance_kcal")
    if not _present(supplied) and problem:
        raise InputError(f"energy: {problem}")
    add = PREGNANCY_ADD[trimester]
    if _present(supplied):
        total = _supplied(supplied, add, " (the pre-pregnancy requirement)")
    elif found["recommended"]:
        total = _estimated(found, add) | {"components": found["components"]}
    else:
        raise InputError(f"{CANNOT_ESTIMATE}(pal_category: sedentary, low_active, active or "
                         "very_active), an activity_factor, or maintenance_kcal.")
    if trimester == 1:
        notes.append("No extra energy is needed in the first trimester.")
    per_kg = 0.8 if weeks < 20 else 1.1
    protein = {
        "g_per_kg": per_kg, "grams": round_to(per_kg * now),
        "basis": "pre-pregnancy weight (no current weight given)" if current is None
        else "current weight",
        "phase": "first half (under 20 weeks)" if weeks < 20
        else "second half (20 weeks and over)",
        "dri_reference_woman_g": _protein_rda(age, "pregnancy"),
        "note": "RDA of 0.8 g/kg in the first half and 1.1 g/kg in the second half. Amino acid "
                "oxidation studies cited in the chapter suggest higher needs late in pregnancy "
                "(about 1.2 to 1.52 g/kg). The RDA is not overridden here."}
    protein["percent_of_energy"] = round_to(protein["grams"] * 4 / total["kcal"] * 100, 1)
    goal = {"pre_pregnancy_weight_kg": weight, "height_cm": height, "multiples": multiples,
            "age_years": age}
    if current is not None:
        goal |= {"current_weight_kg": current, "lmp": ga["lmp"],
                 "reference_date": ga["reference_date"]}
    data = {
        **head,
        "gestational_age": {**ga["gestational_age"], "trimester": trimester, "edd": ga["edd"]},
        "trimester": trimester, "multiples": multiples,
        "energy": total if multiples == 1 else {
            "singleton_estimate_not_for_multiples": total,
            "note": "The engine's add-ons are for singleton pregnancies. For twins use the twin "
                    "table below."},
        "protein": protein, "dri_targets": dri,
        "nutrient_notes": list(ref.table("nutrient_note").values()),
        "weight_gain_goal": weight_gain(goal, ref, today),
        "warnings": warnings, "notes": notes,
    }
    if multiples == 2:
        data["twins"] = _twins(ref, head["prepregnancy_category"]["id"], now, current is None)
    elif multiples >= 3:
        data["multiples_note"] = ref.text("multiples_note", str(multiples))
        notes.append("The chapter gives no energy or nutrient table for triplets or more; a "
                     "clinician or dietitian should individualize.")
    data["sources"] = [(f"{SOURCE} - Energy, Protein, Weight Gain, Table 14.12; DRI tables "
                       "(GET /dri); chapter 2 energy engine")]
    data["disclaimer"] = NOT_ADVICE
    return data


def _twins(ref, cat, weight, before):
    per_kg = ref.need("twins", "kcal_per_kg")
    out = {
        "category": cat,
        "energy_kcal": _range(*ref.need("twins", "energy_kcal")[cat]),
        "protein_g": ref.need("twins", "protein_g")[cat],
        "carbohydrate_g": ref.need("twins", "carbohydrate_g")[cat],
        "fat_g": ref.need("twins", "fat_g")[cat],
        "per_kg_estimate": {"kcal": _range(per_kg[0] * weight, per_kg[1] * weight),
                            "basis": "pre-pregnancy weight" if before else "current weight"},
        "split_percent": ref.need("twins", "split_percent"),
        "nutrients": list(ref.table("twin_nutrient").values()),
        "notes": [row["text"] for row in ref.table("twin_note").values()],
    }
    if cat == "underweight":
        out["notes"].append("Underweight with twins has no weight-gain guideline in the chapter.")
    return out


def _lactation_plan(inp, v, head, engine, ref, today, warnings, notes):
    age, months = v["age_years"], v["months_postpartum"]
    if months is None:
        raise InputError("'months_postpartum' is required for status lactating (0 to 24)")
    dri = _dri_targets(age, "lactation")
    found, problem = _engine(engine | {"lactation": {"months_postpartum": months}})
    add = 330 if months <= 6 else 400
    supplied = inp.get("maintenance_kcal")
    if _present(supplied):
        total = _supplied(supplied, add)
    elif found and found["recommended"]:
        total = _estimated(found, add)
    else:
        raise InputError(f"energy: {problem}" if problem else
                         f"{CANNOT_ESTIMATE}(pal_category), an activity_factor, or "
                         "maintenance_kcal.")
    minimum = 1800
    if total["kcal"] < minimum:
        warnings.append(f"The estimate is below {minimum} kcal/day, the chapter's minimum for "
                        "breastfeeding. Milk production decreases when intake is under about 1500 "
                        "to 1800 kcal/day.")
    base = _protein_rda(age, "normal")
    base = 46 if base is None else base
    notes_for_lactation = [n for n in ref.table("nutrient_note").values()
                           if n["nutrient"] in ("Iron", "Calcium", "DHA", "Caffeine")]
    return {
        **head, "months_postpartum": months,
        "energy": {**total, "minimum_kcal": minimum,
                   "add_on_rule": "+330 kcal/day for months 0 to 6 and +400 kcal/day for months 7 "
                                  "to 12 (the engine's figures; the chapter's figures agree)"},
        "protein": {
            "additional_g": 25,
            "note": "About an additional 25 g/day over the pre-pregnancy base, which often means "
                    "20% of energy from protein.",
            "reference_base_g": base, "approximate_total_g": round_to(base + 25),
            "percent_of_energy_if_total": round_to((base + 25) * 4 / total["kcal"] * 100, 1)},
        "fat_stores": "A mother can draw about 100 to 150 kcal/day from pregnancy fat stores, "
                      "which is part of why the add-on is smaller than the energy cost of milk.",
        "weight_loss": {
            "advised_early": False,
            "rule": "Intentional weight loss is not advised before breastfeeding is well "
                    "established (about 2 months). Healthy breastfeeding women can lose as much "
                    "as 1 lb (0.45 kg) a week and still supply enough milk, and exclusive "
                    "breastfeeding was linked to greater postpartum weight loss.",
            "months_postpartum": months, "loss_may_be_considered": months >= 2},
        "dha": "DHA from fatty fish low in methylmercury twice a week.",
        "dri_targets": dri, "nutrient_notes": notes_for_lactation,
        "warnings": warnings, "notes": notes,
        "sources": [(f"{SOURCE} - Lactation, Box 14.14; DRI tables (GET /dri); chapter 2 energy "
                    "engine")],
        "disclaimer": NOT_ADVICE,
    }


# ── assessment ───────────────────────────────────────────────────────────────

def _altitude(rows, metres):
    feet = metres * 3.28084
    sea_level = rows[0]
    if feet < 3000:
        return sea_level
    if feet <= 11000:
        # The old API matched both ends of a band, so 3999.3 ft fell between two and got nothing.
        return [r for r in rows if r.get("ft") and r["ft"][0] <= feet][-1]
    higher = [r for r in rows if r.get("m") and metres >= r["m"]]
    if higher:
        return higher[-1]
    return next((r for r in rows if r.get("ft") and r["ft"][0] == 10000), sea_level)


def _anaemia(inp, trimester, ref):
    v = _read(inp, {"hemoglobin_g_dl": (3, 22), "hematocrit_percent": (10, 65),
                    "altitude_m": (-100, 6000), "cigarettes_per_day": (0, 100)})
    hb, hct = v["hemoglobin_g_dl"], v["hematocrit_percent"]
    if hb is None and hct is None:
        raise InputError("give hemoglobin_g_dl and/or hematocrit_percent")
    if trimester is None:
        raise InputError("the trimester is needed (send lmp, edd, ga_weeks or trimester)")
    base = ref.need("anemia_cutpoint", str(trimester))
    bands = list(ref.table("altitude").values())
    metres = v["altitude_m"]
    high_up = bands[0] if metres is None else _altitude(bands, metres)
    smoke = None
    cigarettes = v["cigarettes_per_day"]
    if _flag(inp.get("smoker")) or (cigarettes is not None and cigarettes > 0):
        packs = 0 if cigarettes is None else cigarettes / 20
        key = "two_plus" if packs >= 2 else "one_to_two" if packs >= 1 else \
            "half_to_one" if packs >= 0.5 else "all"
        smoke = ref.need("smoking", key)
    add_hb, add_hct = (smoke["hb"], smoke["hct"]) if smoke else (0, 0)
    out = {
        "trimester": trimester,
        "sea_level_cutpoints": {"hemoglobin_g_dl": base["hb"], "hematocrit_percent": base["hct"]},
        "altitude": None if metres is None else {
            "altitude_m": metres, "band": high_up["label"],
            "add_hemoglobin_g_dl": high_up["hb"], "add_hematocrit_percent": high_up["hct"]},
        "smoking": {"band": smoke["label"], "add_hemoglobin_g_dl": add_hb,
                    "add_hematocrit_percent": add_hct} if smoke else None,
        "notes": [("Cut-points are the maximum values for a prenatal anemia diagnosis: a value "
                  "below the (adjusted) cut-point is anemic."),
                  "Altitude and smoking adjustments are added to the sea-level cut-points (CDC)."],
    }
    found = []
    if hb is not None:
        low, high = (base["hb"] + high_up["hb"][i] + add_hb for i in (0, 1))
        status = "anemia" if hb < low else \
            "borderline_altitude_adjustment_is_a_range" if hb < high else "not_anemic"
        out["hemoglobin"] = {
            "value_g_dl": hb,
            "adjusted_cutpoint_g_dl": round_to(low, 1) if low == high else _range(low, high, 1),
            "status": status}
        found.append(status)
    if hct is not None:
        cut = base["hct"] + high_up["hct"] + add_hct
        status = "anemia" if hct < cut else "not_anemic"
        out["hematocrit"] = {"value_percent": hct, "adjusted_cutpoint_percent": round_to(cut, 1),
                             "status": status}
        found.append(status)
    out["anemia"] = "anemia" if "anemia" in found else "borderline" \
        if "borderline_altitude_adjustment_is_a_range" in found else "not_anemic"
    if out["anemia"] == "anemia":
        out["notes"].append(
            "Anemia in pregnancy needs a cause: iron deficiency is the most common, but folate, "
            "vitamin B12 and other causes also occur. Iron needs are 27 mg/day (DRI); the chapter "
            "notes higher intakes may be needed to treat anemia, and ferrous salts are usually "
            "prescribed.")
    return out


def _against(bounds, value):
    if bounds is None:
        return None
    low, high = bounds
    if low is not None and value < low:
        return "below"
    return "above" if high is not None and value > high else "within"


def _labs(inp, trimester, ref):
    labs = inp.get("labs")
    if not isinstance(labs, dict):
        raise InputError("'labs' must be an object of values, for example { ferritin_ng_ml: 12 }")
    if not labs:
        raise InputError("'labs' is empty")
    ranges = ref.table("lab_range")
    rows = []
    for key, raw in labs.items():
        known = ranges.get(key)
        if not known:
            raise InputError(f"unknown lab '{key[:40]}'. Use {', '.join(ranges)}")
        value = _num(raw)
        if not 0 <= value <= 100000:
            raise InputError(f"labs.{key} must be a number")
        bounds = None if trimester is None else known[f"t{trimester}"]
        usual = known["nonpregnant"]
        row = {
            "lab": key, "label": known["label"], "unit": known["unit"], "value": value,
            "trimester_range": {"min": bounds[0], "max": bounds[1]} if bounds else None,
            "status_for_trimester": _against(bounds, value),
            "nonpregnant_range": {"min": usual[0], "max": usual[1]},
            "status_vs_nonpregnant": _against(usual, value)}
        if trimester is not None and not bounds:
            row["note"] = "No range is printed for this trimester."
        rows.append(row)
    return {"trimester": trimester, "results": rows, "notes": [
        ("Table 14.4 reference ranges: many values shift in pregnancy because of hemodilution and "
        "hormonal change, so non-pregnant ranges can mislabel a normal result. Ranges are not a "
        "diagnosis.")]}


TIMES = {"fasting_mg_dl": "fasting", "one_hour_mg_dl": "one_hour", "two_hour_mg_dl": "two_hour",
         "three_hour_mg_dl": "three_hour"}


def _reached(value, cut):
    return value is not None and value >= cut


def _glucose(inp, ga, ref):
    raw = inp.get("test")
    test = raw.strip().lower() if isinstance(raw, str) else ""
    if test not in ("screen_50g", "ogtt_100g", "ogtt_75g", "random"):
        raise InputError("'test' is required: screen_50g, ogtt_100g, ogtt_75g or random")
    v = _read(inp, {**{key: (20, 700) for key in TIMES}, "random_mg_dl": (20, 1000)})
    out = {"test": test, "notes": []}
    if ga:
        out["screening_window"] = {
            "status": ga["milestones"]["gdm_screening_window"]["status"], "weeks": "24 to 28",
            "note": "Universal screening is done at 24 to 28 weeks. Earlier testing is for women "
                    "at high risk."}
    if test == "screen_50g":
        value = v["one_hour_mg_dl"]
        if value is None:
            raise InputError("screen_50g needs one_hour_mg_dl")
        cuts = ref.need("gdm", "screen_50g_one_hour")
        out["thresholds"] = [{"cutpoint_mg_dl": c, "positive": value >= c} for c in cuts]
        out["result"] = "positive_at_all_cutpoints" if value >= max(cuts) else \
            "positive_at_some_cutpoints" if value >= min(cuts) else "negative_at_all_cutpoints"
        out["notes"].append(ref.text("gdm_note", "screen_50g"))
    elif test == "ogtt_100g":
        if all(v[key] is None for key in TIMES):
            raise InputError(f"ogtt_100g needs at least one of {', '.join(TIMES)}")
        sets = ref.need("gdm", "ogtt_100g")
        for name in ("carpenter_coustan", "nddg"):
            cuts = sets[name]
            hit = [time for key, time in TIMES.items() if _reached(v[key], cuts[time])]
            out[name] = {"cutpoints": cuts, "values_at_or_above": hit, "gdm": len(hit) >= 2}
        met = out["carpenter_coustan"]["gdm"] or out["nddg"]["gdm"]
        out["result"] = "gdm_criteria_met" if met else "gdm_criteria_not_met"
        out["notes"].append(
            "100 g test: GDM when two or more values reach the cut-points (Carpenter-Coustan or "
            "the more lenient NDDG set). Missing time points count as not reached, so supply all "
            "four for a complete read.")
    elif test == "ogtt_75g":
        fasting, one, two = v["fasting_mg_dl"], v["one_hour_mg_dl"], v["two_hour_mg_dl"]
        if fasting is None and one is None and two is None:
            raise InputError("ogtt_75g needs at least one of fasting_mg_dl, one_hour_mg_dl, "
                             "two_hour_mg_dl")
        sets = ref.need("gdm", "ogtt_75g")
        i, w = sets["iadpsg"], sets["who"]
        names = ("fasting", "one_hour", "two_hour")
        first = [n for n, x in zip(names, (fasting, one, two), strict=True) if _reached(x, i[n])]
        lower = (w["fasting"][0], w["one_hour"], w["two_hour"][0])
        second = [n for n, x, c in zip(names, (fasting, one, two), lower, strict=True)
                  if _reached(x, c)]
        diabetes = (fasting is not None and fasting > w["fasting"][1]) or \
            (two is not None and two > w["two_hour"][1])
        out["iadpsg"] = {"cutpoints": {n: i[n] for n in names}, "values_at_or_above": first,
                         "gdm": bool(first)}
        out["who"] = {"fasting_mg_dl": w["fasting"], "one_hour_mg_dl": w["one_hour"],
                      "two_hour_mg_dl": w["two_hour"], "values_at_or_above": second,
                      "gdm_or_above": bool(second), "diabetes_in_pregnancy_range": diabetes}
        out["result"] = "diabetes_in_pregnancy_range" if diabetes else \
            "gdm_criteria_met" if first or second else "gdm_criteria_not_met"
        out["notes"].append(ref.text("gdm_note", "ogtt_75g"))
    else:
        value = v["random_mg_dl"]
        if value is None:
            raise InputError("random needs random_mg_dl")
        high = value >= ref.need("gdm", "random_diabetes")
        out["result"] = "below_200" if not high else "diabetes_in_pregnancy_range" \
            if _flag(inp.get("symptoms")) else "high_without_symptoms_needs_confirmation"
        out["notes"].append(ref.text("gdm_note", "random"))
    return out


def _blood_pressure(inp, ga, ref):
    v = _read(inp, {
        "systolic_mmhg": (50, 300, True), "diastolic_mmhg": (30, 200, True),
        "urine_protein_24h_mg": (0, 50000), "protein_creatinine_ratio": (0, 100),
        "dipstick_plus": (0, 4)})
    weeks = ga["gestational_age"]["decimal_weeks"] if ga else None
    confirmed = _flag(inp.get("bp_confirmed"))
    systolic, diastolic = v["systolic_mmhg"], v["diastolic_mmhg"]
    severe = systolic >= 160 or diastolic >= 110
    after_20 = weeks is not None and weeks >= 20
    raised = systolic >= 140 or diastolic >= 90
    before = inp.get("previously_normal")
    was_normal = before is not False and before != "false"
    criterion = severe or (after_20 and raised and was_normal)
    protein = any(v[key] is not None and v[key] >= cut for key, cut in (
        ("urine_protein_24h_mg", 300), ("protein_creatinine_ratio", 0.3), ("dipstick_plus", 2)))
    lab = inp.get("labs") if isinstance(inp.get("labs"), dict) else {}
    features = []
    if _num(lab.get("platelets_per_ul")) < 100000:
        features.append("platelets under 100,000/µL")
    if _num(lab.get("creatinine_mg_dl")) > 1.1:
        features.append("serum creatinine over 1.1 mg/dL")
    for present, text in (
            (lab.get("creatinine_doubled"), "doubling of serum creatinine"),
            (lab.get("transaminases_twice_normal"), "transaminases at twice normal"),
            (inp.get("pulmonary_edema"), "pulmonary edema"),
            (inp.get("cerebral_or_visual_symptoms"), "cerebral or visual symptoms")):
        if _flag(present):
            features.append(text)
    if not criterion:
        status = "elevated_bp_before_20_weeks_or_gestation_unknown" if raised and not after_20 \
            else "blood_pressure_criterion_not_met"
    elif protein or features:
        status = "preeclampsia_criteria_met" if confirmed \
            else "preeclampsia_criteria_possible_if_bp_confirmed"
    else:
        status = "blood_pressure_criterion_met_without_proteinuria_or_organ_feature"
    out = {
        "gestational_weeks": weeks, "bp_criterion_met": criterion, "severe_range": severe,
        "bp_confirmed": confirmed, "proteinuria_met": protein, "new_onset_features": features,
        "status": status, "criteria": ref.need("preeclampsia", "criteria"),
        "notes": [
            ("Box 14.4 requires the blood pressure to be confirmed (over a few minutes for the "
            "160/110 range, over 4 hours otherwise). Send bp_confirmed: true only if it was."),
            ("A diagnosis needs a clinician. The nutrition chapter notes that low-dose aspirin may "
            "help prevention (ACOG), that calcium supplements may reduce severity if baseline "
            "intake is under 600 mg/day, and that vitamin C and E supplements do not prevent it.")]}
    if weeks is None:
        out["notes"].append("Gestational age was not given, so the 140/90 criterion (which applies "
                            "after 20 weeks) could not be applied. Only the 160/110 range was "
                            "checked.")
    return out


PREECLAMPSIA_LABS = ("platelets_per_ul", "creatinine_mg_dl", "creatinine_doubled",
                     "transaminases_twice_normal")


def assess(body, ref, today):
    inp = _body(body)
    ga = trimester = None
    notes = []
    if any(_present(inp.get(k)) for k in ("lmp", "edd", "ga_weeks")):
        ga = _gestation_from(inp, today)
        trimester = ga["trimester"]
    elif _present(inp.get("trimester")):
        sent = _num(inp["trimester"])
        if sent not in (1, 2, 3):
            raise InputError("'trimester' must be 1, 2 or 3")
        trimester = int(sent)
    sections, errors, skipped = {}, {}, []

    def run(name, build):
        try:
            sections[name] = build()
        except InputError as error:
            errors[name] = str(error)

    def skip(name, reason):
        skipped.append({"section": name, "reason": reason})

    if _present(inp.get("hemoglobin_g_dl")) or _present(inp.get("hematocrit_percent")):
        run("anemia", lambda: _anaemia(inp, trimester, ref))
    else:
        skip("anemia", "needs hemoglobin_g_dl or hematocrit_percent")
    pressure, labs = inp.get("blood_pressure"), inp.get("labs")
    if not _present(labs):
        skip("labs", "needs labs { name: value }")
    elif not (isinstance(pressure, dict) and isinstance(labs, dict)
              and all(k in PREECLAMPSIA_LABS for k in labs)):
        run("labs", lambda: _labs(inp, trimester, ref))
    if isinstance(inp.get("glucose"), dict):
        run("glucose", lambda: _glucose(inp["glucose"], ga, ref))
    else:
        skip("glucose", "needs glucose { test: screen_50g | ogtt_100g | ogtt_75g | random, ... }")
    if isinstance(pressure, dict):
        shared = pressure.get("labs")
        if shared is None:
            shared = labs if isinstance(labs, dict) else None
        run("blood_pressure", lambda: _blood_pressure(pressure | {"labs": shared}, ga, ref))
    else:
        skip("blood_pressure", "needs blood_pressure { systolic_mmhg, diastolic_mmhg, ... }")
    if not sections and not errors:
        raise InputError("nothing to assess. Send hemoglobin_g_dl or hematocrit_percent, labs, "
                         "glucose, or blood_pressure.")
    if trimester is None:
        notes.append("No gestational age or trimester was given, so trimester-specific cut-points "
                     "and ranges could not be used.")
    return _plain({
        "gestational_age": ga["gestational_age"] if ga else None, "trimester": trimester,
        "sections": sections, "errors": errors, "not_assessed": skipped, "notes": notes,
        "sources": [f"{SOURCE} - Tables 14.4, 14.5, 14.14, Box 14.4"], "disclaimer": NOT_ADVICE})


# ── reference ────────────────────────────────────────────────────────────────

def _rows(ref, topic):
    return list(ref.table(topic).values())


SECTIONS = {
    "weight_gain": lambda ref: {
        "table": "Table 14.11 (IOM) and Appendix 3", "categories": ref.table("weight_gain"),
        "bmi_cut_points": "under 18.5, 18.5 to 24.9, 25.0 to 29.9, 30 or more (BMI = kg / m2, or "
                          "lb / in2 x 703)",
        "first_trimester_gain_kg": ref.table("first_trimester_gain"),
        "multiples_notes": {k: v["text"] for k, v in ref.table("multiples_note").items()},
        "note": "Rates are per week in trimesters 2 and 3 for singletons. Twin guidelines are "
                "provisional."},
    "energy": lambda ref: {
        "add_on_kcal_per_day": {"trimester_1": 0, "trimester_2": 340, "trimester_3": 452,
                                "lactation_0_to_6_months": 330, "lactation_7_to_12_months": 400},
        "lactation_minimum_kcal": 1800,
        "via": "POST /energy/requirements with pregnancy {trimester} or lactation "
               "{months_postpartum}; POST /pregnancy/plan works the trimester out from "
               "gestational age",
        "twins_kcal_per_kg": ref.need("twins", "kcal_per_kg")},
    "protein": lambda ref: {
        "rda_g_per_kg_current_weight": {"first_half": 0.8, "second_half": 1.1},
        "reference_woman_g_per_day": 71,
        "lactation": "about an additional 25 g/day, often 20% of energy",
        "twins_split_percent": ref.need("twins", "split_percent"),
        "note": "Amino acid oxidation studies suggest higher late-pregnancy needs (about 1.2 to "
                "1.52 g/kg)."},
    "twins": lambda ref: {
        "table": "Table 14.12",
        **{k: ref.need("twins", k) for k in (
            "energy_kcal", "protein_g", "carbohydrate_g", "fat_g", "kcal_per_kg",
            "split_percent")},
        "nutrients": _rows(ref, "twin_nutrient")},
    "lab_ranges": lambda ref: {
        "table": "Table 14.4",
        "order": "[min, max] by nonpregnant, trimester 1, 2, 3; null means open or not printed",
        "ranges": ref.table("lab_range")},
    "anemia": lambda ref: {
        "table": "Table 14.5", "sea_level_cutpoints": ref.table("anemia_cutpoint"),
        "altitude_adjustments_to_add": _rows(ref, "altitude"),
        "smoking_adjustments_to_add": _rows(ref, "smoking")},
    "gdm": lambda ref: {"table": "Table 14.14", **ref.table("gdm")},
    "preeclampsia": lambda ref: {
        "box": "Box 14.4", **ref.need("preeclampsia", "criteria"),
        "nutrition_notes": [n for n in _rows(ref, "nutrient_note")
                            if n["nutrient"] in ("Calcium", "Vitamins C and E")]},
    "nutrients": lambda ref: {
        "notes": _rows(ref, "nutrient_note"),
        "dri": "GET /dri?life_stage=pregnancy_19_30 (and the other pregnancy_ and lactation_ "
               "stages); GET /dri/compare for intake against them"},
    "adolescent": lambda ref: {"box": "Box 14.3",
                               "risk_factors": ref.need("adolescent", "reference")["items"]},
    "lactation": lambda ref: ref.need("lactation", "box"),
    "known_issues": lambda ref: _rows(ref, "known_issue"),
}
RELATED = [
    "POST /energy/requirements (energy with pregnancy or lactation add-ons, reused)",
    "GET /dri and GET /dri/compare (pregnancy and lactation life stages, reused)",
    "POST /fhir/Observation/$assess-nutrition (pre-pregnancy BMI category, MUAC)",
    "POST /weight-management/assess (non-pregnant BMI)",
    "POST /meals/analyze (nutrients eaten)"]


def reference_catalog(section, ref):
    if _present(section):
        wanted = section.strip().lower()
        if wanted not in SECTIONS:
            raise InputError(f"unknown section '{section[:40]}'. Use {', '.join(SECTIONS)}")
        return {"source": SOURCE, "section": wanted, wanted: SECTIONS[wanted](ref),
                "disclaimer": NOT_ADVICE}
    return {"source": SOURCE, "sections": list(SECTIONS), "disclaimer": NOT_ADVICE,
            **{name: build(ref) for name, build in SECTIONS.items()},
            "related_endpoints": RELATED}
