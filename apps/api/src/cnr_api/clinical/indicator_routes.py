"""One route set per WHO indicator: the list, /classify and /bulk.

Ported from handleBmiForAge, handleHcVelocity, handleLengthVelocity, handleWeightVelocity,
handleMuacForAge, handleLengthHeightForAge, handleWeightForAge, handleWeightForLengthHeight,
handleBmiForAgeUnder5 and handleHcForAge. The sums are the ones /growth/assess uses.
/bmi-for-age/classify is in routes.py. Screening aids only, not diagnoses.
"""

import json
import math
from itertools import pairwise
from pathlib import Path

from fastapi import APIRouter, Request

from cnr_api.clinical import growth, muac, reference
from cnr_api.clinical.routes import database, failure, first_values
from cnr_api.foods.manage import listing
from cnr_api.foods.tables import Table, create_many, page

router = APIRouter(tags=["growth"])
NOTES = json.loads((Path(__file__).parent / "indicator_notes.json").read_text(encoding="utf-8"))
InputError = muac.InputError
given, rnd = growth.given, growth.rnd


# ── input ────────────────────────────────────────────────────────────────────

def sex_of(params):
    sex = growth.SEXES.get((params.get("sex") or "").strip().lower())
    if not sex:
        raise InputError("'sex' is required: girls or boys")
    return sex


def whole_of(value):
    number = muac._number(value) if value else math.nan
    return int(number) if math.isfinite(number) and number.is_integer() else None


def age_of(params, low, high, why):
    age = whole_of(params.get("age_months"))
    if age is None:
        raise InputError("'age_months' is required (whole completed months, e.g. "
                         "1 year 6 months = 18)")
    if not low <= age <= high:
        raise InputError(f"'age_months' must be {low} to {high} ({why})")
    return age


def measurement(params, units, missing, low, high, implausible):
    value = growth.first_value(params, units)
    if value is None:
        raise InputError(missing)
    return growth.plausible(value, low, high, implausible)


def weight_of(params, high, missing, implausible):
    return measurement(params, (("weight_kg", 1), ("weight_g", 1000)), missing, 0.5, high,
                       implausible)


def length_of(params, low, high, implausible,
              missing="Provide 'length_cm' or 'height_cm' (centimetres; or the _mm versions)"):
    return measurement(params, growth.LENGTH_UNITS, missing, low, high, implausible)


# ── age indicators ───────────────────────────────────────────────────────────

LONG_LENGTH = "Length/height is not plausible (check you did not pass millimetres as cm)"


def muac_for_age(params, sex, fetch):
    age = age_of(params, 3, 60, "the WHO arm circumference-for-age standards cover 3 months "
                                "to 5 years")
    measurement(params, (("muac_cm", 1), ("muac_mm", 10)),
                "Provide 'muac_cm' (centimetres) or 'muac_mm' (millimetres)", 5, 30,
                "MUAC is not plausible (expected roughly 8 to 25 cm; check you did not pass "
                "millimetres as muac_cm)")
    return age, {}, growth.muac_for_age(params, sex, age, fetch)


def length_height_for_age(params, sex, fetch):
    age = age_of(params, 0, 228, "birth to 19 years: WHO standards to 60 months, WHO 2007 "
                                 "reference from 61 to 228")
    value = length_of(params, 20, 230, "Length/height is not plausible (expected roughly 40 to "
                      "200 cm; check you did not pass millimetres as cm)")
    measured = growth.measured_as(params, age)
    extra = {"measured": measured, "entered_cm": rnd(value, 3)}
    return age, extra, growth.length_for_age(params, sex, age, fetch)


def weight_for_age(params, sex, fetch):
    age = age_of(params, 0, 120, "WHO publishes weight-for-age to 10 years; for older children "
                                 "use /bmi-for-age/classify")
    weight_of(params, 100, "Provide 'weight_kg' (kilograms) or 'weight_g' (grams)",
              "Weight is not plausible (expected roughly 1 to 60 kg for these ages; check you "
              "did not pass grams as weight_kg)")
    return age, {}, growth.weight_for_age(params, sex, age, fetch)


def weight_for_length_height(params, sex, fetch):
    age = age_of(params, 0, 60, "WHO weight-for-length/height covers birth to 5 years; for "
                                "older children use /bmi-for-age/classify")
    weight_of(params, 40, "Provide 'weight_kg' (kilograms) or 'weight_g' (grams)",
              "Weight is not plausible (expected roughly 1 to 30 kg at these ages; check you "
              "did not pass grams as weight_kg)")
    length = rnd(length_of(params, 30, 160, LONG_LENGTH), 3)
    measured = growth.measured_as(params, age)
    table, cm, _ = growth.to_table_position(length, measured, age)
    cm = rnd(cm, 1)
    low, high = (45, 110) if table == "lying" else (65, 120)
    if not low <= cm <= high:
        name = "weight-for-length" if table == "lying" else "weight-for-height"
        return failure(f"Length/height {cm:g} cm is outside the WHO {name} table ({low} to "
                       f"{high} cm) for this age. Check the measurement and the age.", 422)
    extra = {"measured": measured, "entered_length_height_cm": length,
             "lookup_length_height_cm": cm}
    return age, extra, growth.weight_for_length(params, sex, age, fetch)


def bmi_under_5(params, sex, fetch):
    age = age_of(params, 0, 60, "this is the under-5 WHO standard; for 5 to 19 years use "
                                "/bmi-for-age/classify")
    measured = growth.measured_as(params, age)
    table = "lying" if age < 24 else "standing"
    found, used = None, {}
    if given(params, "bmi"):
        bmi = muac._number(params["bmi"])
        growth.plausible(bmi, 5, 40, "BMI is not plausible (expected roughly 9 to 25 kg/m2 for "
                                     "under-5s)")
    else:
        weight = weight_of(
            params, 40,
            "Provide 'bmi', or 'weight_kg' (or 'weight_g') together with 'length_cm' or "
            "'height_cm'",
            "Weight is not plausible (check you did not pass grams as weight_kg)")
        weight = rnd(weight, 4)
        length = rnd(length_of(
            params, 30, 160, LONG_LENGTH,
            "Provide 'length_cm' or 'height_cm' with the weight (or pass 'bmi' directly)"), 3)
        table, cm, delta = growth.to_table_position(length, measured, age)
        bmi = weight / (cm / 100) ** 2
        if not math.isfinite(bmi) or not 5 <= bmi <= 40:
            return failure("Computed BMI is not plausible (check the weight and the "
                           "length/height units)")
        used = {"weight_kg": weight, "entered_length_height_cm": length,
                "used_length_height_cm": rnd(cm, 3)}
        if delta:
            found = growth.adjustment(measured, table, delta, " before computing BMI")
    extra = {"bmi_computed_from_weight_and_length_height": bool(used), **used}
    rows = fetch("who_bmi_for_age_under_5",
                 {"sex": sex, "age_months": age, "measured": table}, 1)
    if not rows:
        return age, extra, growth.missing_row("BMI-for-age (under 5)")
    row = rows[0]
    c = growth.cutoffs_of(row)
    reference_name = "BMI-for-age (length, lying down)" if row["measured"] == "lying" else (
        "BMI-for-age (height, standing)")
    return age, extra, growth.with_adjustment(found, {
        "status": growth.band(bmi, c, ("severe wasting", "moderate wasting"), ("+1SD", "normal"),
                              growth.HEAVY),
        "reference": reference_name,
        "bmi": rnd(bmi, 2),
        **growth.scored(row, bmi, True, lambda z: z < -5 or z > 5),
        "cutoffs": c,
    })


def head_for_age(params, sex, fetch):
    age = age_of(params, 0, 60, "the WHO head circumference standards cover birth to 5 years")
    measurement(params, (("hc_cm", 1), ("hc_mm", 10)),
                "Provide 'hc_cm' (centimetres) or 'hc_mm' (millimetres)", 20, 65,
                "Head circumference is not plausible (expected roughly 30 to 56 cm; check you "
                "did not pass millimetres as hc_cm)")
    return age, {}, growth.head_for_age(params, sex, age, fetch)


# ── 6-month increments ───────────────────────────────────────────────────────

def approx_z(c, x):
    """Straight lines between the printed SD points; None beyond -3 or +3."""
    points = [c[k] for k in ("-3SD", "-2SD", "-1SD", "median", "+1SD", "+2SD", "+3SD")]
    if x < points[0] or x > points[6]:
        return None
    for i, (low, high) in enumerate(pairwise(points)):
        if low <= x <= high:
            return i - 3 if high == low else rnd(i - 3 + (x - low) / (high - low), 2)
    return None


def increment_band(x, c):
    return growth.band(x, c, ("very low increment", "low increment"),
                       ("+2SD", "within expected range"),
                       (("+3SD", "high increment"), (None, "very high increment")))


def start_of(params, what):
    start = whole_of(params.get("start_age_months"))
    if start is None:
        raise InputError(f"'start_age_months' is required (whole months at the FIRST {what}, "
                         "e.g. a 3-month to 9-month window = 3)")
    if not 0 <= start <= 18:
        raise InputError("'start_age_months' must be 0 to 18 (the WHO tables cover 6-month "
                         "windows from 0-6 months up to 18-24 months)")
    if given(params, "end_age_months") and muac._number(params["end_age_months"]) != start + 6:
        raise InputError("'end_age_months' must be exactly 6 months after 'start_age_months' "
                         "(the WHO tables are 6-month increments only)")
    return start


def increment_of(params, name, first, last, missing):
    """(given increment, None) or (None, (start, end)) measurements."""
    if given(params, name):
        return muac._number(params[name]), None
    a, b = (muac._number(params.get(n) or "") for n in (first, last))
    if not (a > 0 and b > 0):
        raise InputError(missing)
    return None, (a, b)


def length_like(kind, prefix, high, implausible, missing, what="measurement"):
    def run(params, sex, fetch):
        start = start_of(params, what)
        increment, pair = increment_of(params, "increment_cm", f"{prefix}_start_cm",
                                       f"{prefix}_end_cm", missing)
        if pair:
            increment = pair[1] - pair[0]
        growth.plausible(increment, -5, high, implausible)
        increment = rnd(increment, 2)
        rows = fetch(f"who_{kind}_velocity", {"sex": sex, "interval_start_months": start}, 1)
        if not rows:
            return None, {}, None
        c = growth.cutoffs_of(rows[0])
        return rows[0], {}, {"status": increment_band(increment, c), "increment_cm": increment,
                             "z_approx": approx_z(c, increment), "cutoffs": c}

    return run


def weight_velocity(params, sex, fetch):
    start = start_of(params, "weighing")
    increment, pair = increment_of(
        params, "increment_g", "weight_start_kg", "weight_end_kg",
        "Provide 'increment_g', or both 'weight_start_kg' and 'weight_end_kg' (weight at the "
        "start and end of the 6-month window, in kg)")
    if pair:
        increment = (pair[1] - pair[0]) * 1000
    growth.plausible(increment, -2000, 12000,
                     "Weight increment is not plausible (expected roughly 0 to 7000 g over 6 "
                     "months; check you passed kg for weights and grams for increment_g)")
    increment = rnd(increment, 1)
    rows = fetch("who_weight_velocity", {"sex": sex, "interval_start_months": start}, 1)
    if not rows:
        return None, {}, None
    row = rows[0]
    c = growth.cutoffs_of(row)
    z = growth.z_score(row, increment + float(row["delta_g"]), False)
    return row, {}, {
        "status": increment_band(increment, c), "increment_g": increment,
        "z_score": None if z is None else rnd(z, 2) + 0,
        "percentile": None if z is None else rnd(growth.normal_cdf(z) * 1000, 0) / 10,
        "cutoffs": c,
    }


# ── routes ───────────────────────────────────────────────────────────────────

def source_of(fetch, seen):
    """fetch, remembering the rows it returned so the answer can name their source."""
    def run(table, filters, limit):
        rows = fetch(table, filters, limit)
        seen.extend(rows)
        return rows

    return run


def answer(path, message, sex, data):
    data = {"sex": sex, **data, "note": NOTES[path]}
    return {"status": "success", "message": f"{message} classification", "data": data}


def add_age_classify(path, function, message, missing):
    @router.get(f"/{path}/classify")
    def classify(request: Request):
        params = first_values(request)
        try:
            sex = sex_of(params)
            seen = []
            with database() as conn:
                done = function(params, sex, source_of(reference.fetcher(conn), seen))
        except InputError as error:
            return failure(str(error))
        if not isinstance(done, tuple):
            return done
        age, extra, result = done
        if "error" in result:
            return failure(f"{missing} not found", 404)
        row = next((r for r in seen if r.get("measured") == result.get("measured")), seen[0])
        return answer(path, message, sex,
                      {"age_months": age, **extra, **result, "source": row.get("source")})


def add_velocity_classify(path, function, message, missing):
    @router.get(f"/{path}/classify")
    def classify(request: Request):
        params = first_values(request)
        try:
            sex = sex_of(params)
            with database() as conn:
                row, _, result = function(params, sex, reference.fetcher(conn))
        except InputError as error:
            return failure(str(error))
        if result is None:
            return failure(f"{missing} not found", 404)
        start, end = row["interval_start_months"], row["interval_end_months"]
        return answer(path, message, sex, {
            "interval": f"{start}-{end} months", "interval_start_months": start,
            "interval_end_months": end, **result, "source": row.get("source")})


def filters_of(params, whole_column):
    """(where, None) or (None, refusal)."""
    where = []
    if params.get("sex"):
        sex = growth.SEXES.get(params["sex"].strip().lower())
        if not sex:
            return None, "'sex' must be girls or boys"
        where.append(("sex = %s", sex))
    if whole_column:
        name, column = whole_column
        if params.get(name):
            number = whole_of(params[name])
            if number is None:
                return None, f"'{name}' must be a whole number"
            where.append((f"{column} = %s", number))
        return where, None
    if params.get("measured"):
        if params["measured"] not in ("lying", "standing"):
            return None, "'measured' must be lying or standing"
        where.append(("measured = %s", params["measured"]))
    if params.get("length_height_cm"):
        number = muac._number(params["length_height_cm"])
        if not math.isfinite(number):
            return None, "'length_height_cm' must be a number"
        where.append(("length_height_cm = %s::numeric", f"{number:.1f}"))
    return where, None


def add_list_and_bulk(path, name, label, order, whole_column):
    table = Table(f"/{path}", name, label, *[""] * 5, order=order, required="sex")

    @router.get(f"/{path}")
    def list_rows(request: Request):
        where, refused = filters_of(first_values(request), whole_column)
        if refused:
            return failure(refused)

        def fetch(conn, limit, offset, cursor):
            return page(conn, table, where, limit, offset, cursor)

        return listing(request, fetch, with_servings=False)

    @router.post(f"/{path}/bulk")
    async def bulk(request: Request):
        return await create_many(table, request)


AGE = ("age_months", "age_months")
START = ("start_age_months", "interval_start_months")

# path, table, bulk label, order, whole-number filter
LISTS = (
    ("bmi-for-age", "bmi_for_age", "BMI-for-age rows", "age_months", AGE),
    ("hc-velocity", "who_hc_velocity", "HC velocity rows", "interval_start_months", START),
    ("length-velocity", "who_length_velocity", "length velocity rows",
     "interval_start_months", START),
    ("weight-velocity", "who_weight_velocity", "weight velocity rows",
     "interval_start_months", START),
    ("muac-for-age", "who_muac_for_age", "MUAC-for-age rows", "age_months", AGE),
    ("length-height-for-age", "who_length_height_for_age", "length/height-for-age rows",
     "age_months", AGE),
    ("weight-for-age", "who_weight_for_age", "weight-for-age rows", "age_months", AGE),
    ("weight-for-length-height", "who_weight_for_length_height",
     "weight-for-length/height rows", "length_height_cm", None),
    ("bmi-for-age-under-5", "who_bmi_for_age_under_5", "BMI-for-age (under 5) rows",
     "age_months", AGE),
    ("hc-for-age", "who_hc_for_age", "head circumference-for-age rows", "age_months", AGE),
)
for entry in LISTS:
    add_list_and_bulk(*entry)

for path, function, message, missing in (
    ("muac-for-age", muac_for_age, "MUAC-for-age", ("MUAC-for-age reference row (has sql/021 "
     "been run and the table seeded for this age?)")),
    ("length-height-for-age", length_height_for_age, "Length/height-for-age",
     "Length/height-for-age reference row (has sql/022 been run and the table seeded?)"),
    ("weight-for-age", weight_for_age, "Weight-for-age",
     "Weight-for-age reference row (has sql/024 been run and the table seeded?)"),
    ("weight-for-length-height", weight_for_length_height, "Weight-for-length/height",
     ("Weight-for-length/height reference row (has sql/025 been run and all five seed parts "
      "loaded?)")),
    ("bmi-for-age-under-5", bmi_under_5, "BMI-for-age (under 5)",
     "BMI-for-age (under 5) reference row (has sql/026 been run and the table seeded?)"),
    ("hc-for-age", head_for_age, "Head circumference-for-age",
     "Head circumference-for-age reference row (has sql/027 been run and the table seeded?)"),
):
    add_age_classify(path, function, message, missing)

for path, function, message, missing in (
    ("hc-velocity", length_like(
        "hc", "hc", 20,
        "Head circumference increment is not plausible (expected roughly 0 to 13 cm over 6 "
        "months)",
        "Provide 'increment_cm', or both 'hc_start_cm' and 'hc_end_cm' (head circumference at "
        "the start and end of the 6-month window)"),
     "Head circumference velocity",
     "HC velocity reference row (has sql/018 been run and the table seeded?)"),
    ("length-velocity", length_like(
        "length", "length", 30,
        "Length increment is not plausible (expected roughly 3 to 22 cm over 6 months)",
        "Provide 'increment_cm', or both 'length_start_cm' and 'length_end_cm' (length at the "
        "start and end of the 6-month window)"),
     "Length velocity",
     "Length velocity reference row (has sql/019 been run and the table seeded?)"),
    ("weight-velocity", weight_velocity, "Weight velocity",
     "Weight velocity reference row (has sql/020 been run and the table seeded?)"),
):
    add_velocity_classify(path, function, message, missing)
