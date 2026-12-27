"""WHO growth indicators: /growth/assess and /bmi-for-age/classify.

A straight port of the old API's growth modules. `fetch(table, filters, limit)` returns reference
rows as dicts. Screening aid only, not a diagnosis.
"""

import logging
import math

from cnr_api.clinical import muac
from cnr_api.clinical.muac import InputError

log = logging.getLogger(__name__)

ASSESS_MAX_MONTHS = 228
LYING_STANDING_DIFF_CM = 0.7

WEIGHT = ("weight_kg", "weight_g")
LENGTH = ("length_cm", "height_cm", "length_mm", "height_mm")
HC = ("hc_cm", "hc_mm")
MUAC = ("muac_cm", "muac_mm")
# Name and divisor to get centimetres, in the order they are tried.
LENGTH_UNITS = (("length_cm", 1), ("height_cm", 1), ("length_mm", 10), ("height_mm", 10))

SEXES = {"girls": "girls", "girl": "girls", "female": "girls", "f": "girls",
         "boys": "boys", "boy": "boys", "male": "boys", "m": "boys"}


def rnd(value, places):
    """Round halves upward, as the old API did."""
    factor = 10**places
    return math.floor(value * factor + 0.5) / factor


def normal_cdf(z):
    t = 1 / (1 + 0.3275911 * abs(z) / math.sqrt(2))
    poly = t * (0.254829592 + t * (-0.284496736 + t * (
        1.421413741 + t * (-1.453152027 + t * 1.061405429))))
    erf = 1 - poly * math.exp(-(z * z) / 2)
    return 0.5 * (1 + (erf if z >= 0 else -erf))


def cutoffs_of(row):
    keys = (("-3SD", "sd_neg3"), ("-2SD", "sd_neg2"), ("-1SD", "sd_neg1"), ("median", "median"),
            ("+1SD", "sd_pos1"), ("+2SD", "sd_pos2"), ("+3SD", "sd_pos3"))
    return {name: float(row[column]) for name, column in keys}


def z_score(row, x, restrict_tails):
    """LMS z-score. restrict_tails applies the WHO rule beyond 3 SD (weight-based and MUAC)."""
    power, median, spread = float(row["lms_l"]), float(row["lms_m"]), float(row["lms_s"])
    if not (x > 0 and median > 0 and spread > 0):
        return None
    if power == 0:
        z = math.log(x / median) / spread
    else:
        z = (math.pow(x / median, power) - 1) / (power * spread)
    if restrict_tails and math.isfinite(z):
        c = cutoffs_of(row)
        if z > 3:
            z = 3 + (x - c["+3SD"]) / (c["+3SD"] - c["+2SD"])
        elif z < -3:
            z = -3 + (x - c["-3SD"]) / (c["-2SD"] - c["-3SD"])
    return z if math.isfinite(z) else None


def scored(row, x, restrict_tails, implausible=None):
    z = z_score(row, x, restrict_tails)
    result = {
        "z_score": None if z is None else rnd(z, 2) + 0,
        "percentile": None if z is None else rnd(normal_cdf(z) * 1000, 0) / 10,
    }
    if implausible:
        result["implausible"] = None if z is None else implausible(z)
    return result


def band(x, c, below, inside_to, above):
    """below: labels under -3SD and -2SD. inside_to: upper limit of normal. above: (limit, label)."""
    if x < c["-3SD"]:
        return below[0]
    if x < c["-2SD"]:
        return below[1]
    if x <= c[inside_to[0]]:
        return inside_to[1]
    for limit, label in above[:-1]:
        if x <= c[limit]:
            return label
    return above[-1][1]


HEAVY = (("+2SD", "possible risk of overweight"), ("+3SD", "overweight"), (None, "obesity"))


# ── input helpers ────────────────────────────────────────────────────────────

def given(params, name):
    return params.get(name) not in (None, "")


def first_value(params, units):
    for name, divisor in units:
        if given(params, name):
            return muac._number(params[name]) / divisor
    return None


def plausible(value, low, high, message):
    if not math.isfinite(value) or not low <= value <= high:
        raise InputError(message)
    return value


def weight_kg(params, high, missing, implausible):
    value = first_value(params, (("weight_kg", 1), ("weight_g", 1000)))
    if value is None:
        raise InputError(missing)
    return rnd(plausible(value, 0.5, high, implausible), 4)


def measured_as(params, age):
    default = "lying" if age < 24 else "standing"
    value = (params.get("measured") or "").strip().lower()
    if value and value not in ("lying", "standing"):
        raise InputError("'measured' must be lying or standing")
    return value or default


def adjustment(measured, table, delta, tail):
    sign = "+" if delta > 0 else ""
    return {
        "measured": measured,
        "reference_table": table,
        "adjustment_cm": delta,
        "note": f"Measured {measured} but the WHO {table} table applies at this age, "
        f"so {sign}{delta} cm was applied{tail} (WHO convention).",
    }


def with_adjustment(found, result):
    return ({"position_adjustment": found} if found else {}) | result


def missing_row(what):
    return {"error": f"{what} reference row not found (is the table seeded?)"}


# ── indicators ───────────────────────────────────────────────────────────────

def length_for_age(params, sex, age, fetch):
    value = first_value(params, LENGTH_UNITS)
    plausible(value, 20, 230, "Length/height is not plausible (expected roughly 40 to 200 cm; "
              "check you did not pass millimetres as cm)")
    value = rnd(value, 3)
    measured = measured_as(params, age)
    rows = fetch("who_length_height_for_age", {"sex": sex, "age_months": age}, 2)
    if not rows:
        return missing_row("Length/height-for-age")
    row = next((r for r in rows if r["measured"] == measured), None)
    found = None
    if row is None:
        row = rows[0]
        delta = -LYING_STANDING_DIFF_CM if measured == "lying" else LYING_STANDING_DIFF_CM
        value = rnd(value + delta, 3)
        found = adjustment(measured, row["measured"], delta, "")
    c = cutoffs_of(row)
    status = band(value, c, ("severely stunted", "stunted"), ("+2SD", "normal"),
                  (("+3SD", "tall"), (None, "very tall")))
    return with_adjustment(found, {
        "status": status,
        "reference": "length (lying down)" if row["measured"] == "lying" else "height (standing)",
        "value_cm": rnd(value, 2),
        **scored(row, value, False, lambda z: abs(z) > 6),
        "cutoffs": c,
    })


def weight_for_age(params, sex, age, fetch):
    weight = weight_kg(params, 100, "Provide 'weight_kg' (kilograms) or 'weight_g' (grams)",
                       "Weight is not plausible (expected roughly 1 to 60 kg for these ages; "
                       "check you did not pass grams as weight_kg)")
    rows = fetch("who_weight_for_age", {"sex": sex, "age_months": age}, 1)
    if not rows:
        return missing_row("Weight-for-age")
    c = cutoffs_of(rows[0])
    status = band(weight, c, ("severely underweight", "underweight"), ("+2SD", "normal"),
                  (("+3SD", "high weight-for-age"), (None, "very high weight-for-age")))
    return {
        "status": status,
        "weight_kg": rnd(weight, 3),
        **scored(rows[0], weight, True, lambda z: z < -6 or z > 5),
        "cutoffs": c,
    }


def weight_and_length(params, age):
    weight = weight_kg(params, 40, "Provide 'weight_kg' (kilograms) or 'weight_g' (grams)",
                       "Weight is not plausible (expected roughly 1 to 30 kg at these ages; "
                       "check you did not pass grams as weight_kg)")
    length = first_value(params, LENGTH_UNITS)
    plausible(length, 30, 160,
              "Length/height is not plausible (check you did not pass millimetres as cm)")
    return weight, rnd(length, 3), measured_as(params, age)


def to_table_position(length, measured, age):
    """Returns (table, length in that table's position, delta or None)."""
    table = "lying" if age < 24 else "standing"
    if measured == table:
        return table, length, None
    delta = -LYING_STANDING_DIFF_CM if table == "standing" else LYING_STANDING_DIFF_CM
    return table, length + delta, delta


def weight_for_length(params, sex, age, fetch):
    weight, length, measured = weight_and_length(params, age)
    table, cm, delta = to_table_position(length, measured, age)
    cm = rnd(cm, 1)
    low, high = (45, 110) if table == "lying" else (65, 120)
    if cm < low or cm > high:
        return {"error": f"Length/height {cm:g} cm is outside the WHO table "
                f"({low} to {high} cm) for this age"}
    rows = fetch("who_weight_for_length_height",
                 {"sex": sex, "measured": table, "length_height_cm": f"{cm:.1f}"}, 1)
    if not rows:
        return missing_row("Weight-for-length/height")
    row = rows[0]
    c = cutoffs_of(row)
    reference = "weight-for-length (lying down)" if row["measured"] == "lying" else (
        "weight-for-height (standing)")
    found = adjustment(measured, table, delta, "") if delta else None
    return with_adjustment(found, {
        "status": band(weight, c, ("severe wasting", "moderate wasting"), ("+1SD", "normal"), HEAVY),
        "reference": reference,
        "weight_kg": rnd(weight, 3),
        **scored(row, weight, True, lambda z: z < -5 or z > 5),
        "cutoffs": c,
    })


def bmi_under_5(params, sex, age, fetch):
    measured = measured_as(params, age)
    weight = weight_kg(
        params, 40,
        "Provide 'bmi', or 'weight_kg' (or 'weight_g') together with 'length_cm' or 'height_cm'",
        "Weight is not plausible (check you did not pass grams as weight_kg)")
    length = first_value(params, LENGTH_UNITS)
    plausible(length, 30, 160,
              "Length/height is not plausible (check you did not pass millimetres as cm)")
    table, cm, delta = to_table_position(rnd(length, 3), measured, age)
    bmi = weight / (cm / 100) ** 2
    if not math.isfinite(bmi) or not 5 <= bmi <= 40:
        return {"error": "Computed BMI is not plausible (check the units)"}
    rows = fetch("who_bmi_for_age_under_5",
                 {"sex": sex, "age_months": age, "measured": table}, 1)
    if not rows:
        return missing_row("BMI-for-age (under 5)")
    row = rows[0]
    c = cutoffs_of(row)
    reference = "BMI-for-age (length, lying down)" if row["measured"] == "lying" else (
        "BMI-for-age (height, standing)")
    found = adjustment(measured, table, delta, " before computing BMI") if delta else None
    return with_adjustment(found, {
        "status": band(bmi, c, ("severe wasting", "moderate wasting"), ("+1SD", "normal"), HEAVY),
        "reference": reference,
        "bmi": rnd(bmi, 2),
        **scored(row, bmi, True, lambda z: z < -5 or z > 5),
        "cutoffs": c,
    })


def parse_bmi_for_age(params):
    """The 5-19 years query (/bmi-for-age/classify). Returns (sex, age_months, bmi)."""
    sex = SEXES.get((params.get("sex") or "").strip().lower())
    if not sex:
        raise InputError("'sex' is required: girls or boys")
    raw = params.get("age_months")
    age = muac._number(raw or "")
    if not raw or not math.isfinite(age) or not age.is_integer():
        raise InputError(
            "'age_months' is required (whole number: years x 12 + months, e.g. 7y 11m = 95)")
    if not 61 <= age <= 228:
        raise InputError("'age_months' must be 61 (5y 1m) to 228 (19y 0m). Under-5s need the WHO "
                         "child growth standards; adults use adult BMI cut-offs.")
    if given(params, "bmi"):
        bmi = muac._number(params["bmi"])
    else:
        weight = muac._number(params.get("weight_kg") or "")
        height = muac._number(params.get("height_cm") or "")
        if not (weight > 0 and height > 0):
            raise InputError("Provide 'bmi', or both 'weight_kg' and 'height_cm'")
        bmi = weight / (height / 100) ** 2  # unrounded: rounding first can flip a borderline
    if not math.isfinite(bmi) or not 0 < bmi <= 100:
        raise InputError("BMI value is not plausible")
    return sex, int(age), bmi


def classify_bmi_for_age(row, bmi):
    c = cutoffs_of(row)
    status = band(bmi, c, ("severe thinness", "thinness"), ("+1SD", "normal"),
                  (("+2SD", "overweight"), (None, "obesity")))
    return {"status": status, "bmi": rnd(bmi, 1), "cutoffs": c}


def bmi_5_to_19(params, sex, age, fetch):
    if given(params, "weight_kg"):
        weight = muac._number(params["weight_kg"])
    else:
        weight = muac._number(params.get("weight_g") or "") / 1000
    height = first_value(params, (("height_cm", 1), ("length_cm", 1),
                                  ("height_mm", 10), ("length_mm", 10)))
    adjusted = (params.get("measured") or "").lower() == "lying"  # WHO 2007 is standing height
    if adjusted:
        height -= LYING_STANDING_DIFF_CM
    _, _, bmi = parse_bmi_for_age({"sex": sex, "age_months": str(age),
                                   "weight_kg": repr(weight), "height_cm": repr(height)})
    rows = fetch("bmi_for_age", {"sex": sex, "age_months": age}, 1)
    if not rows:
        return missing_row("BMI-for-age (5-19)")
    found = {
        "measured": "lying", "reference_table": "standing",
        "adjustment_cm": -LYING_STANDING_DIFF_CM,
        "note": "Measured lying but the WHO 2007 reference is standing height, so -0.7 cm was "
        "applied before computing BMI.",
    } if adjusted else None
    return with_adjustment(found, {
        "reference": "BMI-for-age 5-19 years (WHO 2007, Malawi MoH Eat Well to Live Well Annex 2)",
        **classify_bmi_for_age(rows[0], bmi),
    })


def head_for_age(params, sex, age, fetch):
    value = first_value(params, (("hc_cm", 1), ("hc_mm", 10)))
    plausible(value, 20, 65, "Head circumference is not plausible (expected roughly 30 to 56 cm; "
              "check you did not pass millimetres as hc_cm)")
    value = rnd(value, 3)
    rows = fetch("who_hc_for_age", {"sex": sex, "age_months": age}, 1)
    if not rows:
        return missing_row("Head circumference-for-age")
    c = cutoffs_of(rows[0])
    status = band(value, c, ("severe microcephaly", "microcephaly"), ("+2SD", "normal"),
                  (("+3SD", "macrocephaly"), (None, "severe macrocephaly")))
    return {"status": status, "hc_cm": rnd(value, 2),
            **scored(rows[0], value, False, lambda z: abs(z) > 5), "cutoffs": c}


def muac_for_age(params, sex, age, fetch):
    value = first_value(params, (("muac_cm", 1), ("muac_mm", 10)))
    plausible(value, 5, 30, "MUAC is not plausible (expected roughly 8 to 25 cm; check you did "
              "not pass millimetres as muac_cm)")
    value = rnd(value, 3)
    rows = fetch("who_muac_for_age", {"sex": sex, "age_months": age}, 1)
    if not rows:
        return missing_row("MUAC-for-age")
    c = cutoffs_of(rows[0])
    status = band(value, c, ("very low", "low"), ("+2SD", "within expected range"),
                  (("+3SD", "high"), (None, "very high")))
    return {"status": status, "muac_cm": value, **scored(rows[0], value, True), "cutoffs": c}


def muac_fixed(params, age, scheme):
    _, value, scheme, _ = muac.parse(
        {"age_months": str(age), "scheme": scheme, **{n: params.get(n) for n in MUAC}})
    return muac.classify(age, value, scheme)


# ── combined assessment ──────────────────────────────────────────────────────

OK = {"normal", "within expected range"}
SEVERE = {"severe wasting", "severe microcephaly", "severe macrocephaly", "severely stunted",
          "severely underweight", "severe thinness", "very low", "severe"}
WATCH = {"possible risk of overweight", "tall", "very tall", "high weight-for-age",
         "very high weight-for-age", "high", "very high"}


def severity_of(status):
    if status in OK:
        return "ok"
    if status in SEVERE:
        return "severe"
    return "watch" if status in WATCH else "concern"


def parse_assess(params):
    sex = SEXES.get((params.get("sex") or "").strip().lower())
    if not sex:
        raise InputError("'sex' is required: girls or boys")
    raw = params.get("age_months")
    age = muac._number(raw or "")
    if not raw or not math.isfinite(age) or not age.is_integer():
        raise InputError(
            "'age_months' is required (whole completed months, e.g. 1 year 6 months = 18)")
    if not 0 <= age <= ASSESS_MAX_MONTHS:
        raise InputError(f"'age_months' must be 0 to {ASSESS_MAX_MONTHS} (birth to 19 years)")
    if not any(given(params, n) for n in WEIGHT + LENGTH + HC + MUAC):
        raise InputError("Provide at least one measurement: weight_kg/weight_g, length_cm/height_cm "
                         "(or _mm), hc_cm/hc_mm, muac_cm/muac_mm")
    scheme = (params.get("muac_scheme") or "impow").strip().lower()
    if scheme not in muac.SCHEMES:
        raise InputError("'muac_scheme' must be impow, who_hiv_2008 or cmam")
    return sex, int(age), scheme


def assess(params, fetch):
    sex, age, scheme = parse_assess(params)
    has_weight, has_length, has_hc, has_muac = (
        any(given(params, n) for n in names) for names in (WEIGHT, LENGTH, HC, MUAC))
    indicators, skipped = {}, []

    def skip(name, reason):
        skipped.append({"indicator": name, "reason": reason})

    def run(name, function, *args):
        try:
            indicators[name] = function(*args)
        except InputError as error:
            indicators[name] = {"error": str(error)}
        except Exception:
            log.exception("growth lookup failed: %s", name)
            indicators[name] = {"error": "Lookup failed"}

    common = (params, sex, age, fetch)
    if not has_length:
        skip("length_height_for_age", "needs length_cm or height_cm")
    else:
        run("length_height_for_age", length_for_age, *common)
    if not has_weight:
        skip("weight_for_age", "needs weight_kg")
    elif age > 120:
        skip("weight_for_age",
             "WHO publishes weight-for-age only to 10 years (120 months); see bmi_for_age")
    else:
        run("weight_for_age", weight_for_age, *common)
    if not (has_weight and has_length):
        skip("weight_for_length_height", "needs weight_kg and length_cm or height_cm")
    elif age > 60:
        skip("weight_for_length_height",
             "WHO weight-for-length/height covers birth to 5 years; see bmi_for_age")
    else:
        run("weight_for_length_height", weight_for_length, *common)
    if not (has_weight and has_length):
        skip("bmi_for_age", "needs weight_kg and length_cm or height_cm")
    else:
        run("bmi_for_age", bmi_under_5 if age <= 60 else bmi_5_to_19, *common)
    if not has_hc:
        skip("hc_for_age", "needs hc_cm")
    elif age > 60:
        skip("hc_for_age", "WHO head circumference-for-age covers birth to 5 years")
    else:
        run("hc_for_age", head_for_age, *common)
    if not has_muac:
        skip("muac_for_age", "needs muac_cm")
        skip("muac_fixed", "needs muac_cm")
    else:
        if age < 3 or age > 60:
            skip("muac_for_age", "WHO arm circumference-for-age covers 3 to 60 months")
        else:
            run("muac_for_age", muac_for_age, *common)
        if age < 6:
            skip("muac_fixed", "fixed MUAC cut-offs start at 6 months")
        elif scheme == "cmam" and age > 59:
            skip("muac_fixed", "muac_scheme=cmam covers 6 to 59 months")
        else:
            run("muac_fixed", muac_fixed, params, age, scheme)

    attention = []
    for name, result in indicators.items():
        if "error" in result or not result.get("status"):
            continue
        severity = severity_of(result["status"])
        if severity != "ok":
            item = {"indicator": name, "status": result["status"], "severity": severity}
            if "z_score" in result:
                item["z_score"] = result["z_score"]
            attention.append(item)
    attention.sort(key=lambda a: ("severe", "concern", "watch").index(a["severity"]))

    return {
        "indicators": indicators,
        "not_assessed": skipped,
        "attention": attention,
        "acute_malnutrition_signals": acute_signals(params, age, indicators, has_muac),
    }


def acute_signals(params, age, indicators, has_muac):
    reasons, levels = [], set()
    wflh = indicators.get("weight_for_length_height")
    wflh_ok = bool(wflh) and "error" not in wflh
    if wflh_ok and wflh.get("z_score") is not None:
        z = f"{wflh['z_score']:g}"
        if wflh["status"] == "severe wasting":
            reasons.append(f"weight-for-length/height z {z} (below -3)")
            levels.add("severe")
        elif wflh["status"] == "moderate wasting":
            reasons.append(f"weight-for-length/height z {z} (-3 to -2)")
            levels.add("moderate")
    muac_used = False
    if has_muac and 6 <= age <= 59:
        try:
            found = muac_fixed(params, age, "impow")
        except InputError:
            pass
        else:
            muac_used = True
            limits = {"severe": "below 11.5 cm", "moderate": "11.5 to below 12.5 cm"}
            if found["status"] in limits:
                reasons.append(f"MUAC {found['muac_cm']:g} cm ({limits[found['status']]})")
                levels.add(found["status"])
    if not (wflh_ok or muac_used):
        return None
    return {
        "level": next((s for s in ("severe", "moderate") if s in levels), "none"),
        "reasons": reasons,
        "oedema_assessed": False,
        "note": "Signals only, using weight-for-length/height z-score (WHO) and MUAC 115/125 mm "
        "(WHO/UNICEF community cut-offs). Severe acute malnutrition is also diagnosed by "
        "bilateral pitting oedema, which this endpoint cannot assess; check for it, and follow "
        "the Malawi IMPOW guideline.",
    }


ASSESS_NOTE = (
    "Screening aid only, not a diagnosis. Each indicator is the same calculation as its own "
    "endpoint (/length-height-for-age, /weight-for-age, /weight-for-length-height, "
    "/bmi-for-age-under-5 or /bmi-for-age, /hc-for-age, /muac-for-age, /muac/classify). "
    "Indicators without the needed measurement, or outside their WHO age range, are listed in "
    "not_assessed. A bad value in one measurement only errors that indicator. attention lists "
    "everything outside the normal range, most serious first (severity: severe, concern, watch). "
    "acute_malnutrition_signals combines weight-for-length/height and MUAC but cannot assess "
    "oedema. Interpret with the child's history, clinical signs and growth trend, and confirm age "
    "and measurements."
)
BMI_NOTE = (
    "Screening aid only, not a diagnosis. Cut-offs: severe thinness < -3SD, thinness < -2SD, "
    "normal -2SD to +1SD, overweight > +1SD, obesity > +2SD."
)
