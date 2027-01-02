"""Growth z-scores from the WHO standards (LMS method) and INTERGROWTH-21st, for the MCP tools."""

import math

from cnr_api.clinical.growth import rnd
from cnr_api.mcp.local.tables import table
from cnr_api.mcp.results import Refused
from cnr_api.mcp.results import javascript as js

DAYS = 30.4375  # in a month
WHO = ("Estimate only, computed from WHO growth reference LMS parameters. A single measurement is not "
       "a substitute for tracking growth trajectory over time and clinical assessment.")
INTERGROWTH = (
    "Estimate only, computed from the official INTERGROWTH-21st Postnatal Growth Standards for "
    "Preterm Infants z-score tables (Villar et al, Lancet Glob Health 2015;3:e681-91). Covers 27 to "
    "64 exact postmenstrual weeks only. A single measurement is not a substitute for tracking growth "
    "trajectory over time and clinical assessment.")
BIRTH_TO_5 = "birth to 5 years (WHO Child Growth Standards)"
# standard: the table's short name, what its rows go by, what it covers
STANDARDS = {
    "weight_for_age": ("wfa", "day", BIRTH_TO_5),
    "height_for_age": ("lhfa", "day", BIRTH_TO_5),
    "bmi_for_age_0_5y": ("bfa", "day", BIRTH_TO_5),
    "bmi_for_age_5_19y": ("bmi5to19", "month", "5 to 19 years (WHO Reference 2007)"),
    "head_circumference_for_age": ("hcfa", "day", BIRTH_TO_5),
    "weight_for_length": ("wfl", "cm", ("recumbent length 45-110 cm, i.e. roughly birth to 2 years "
                                       "(WHO Child Growth Standards)")),
    "weight_for_height": ("wfh", "cm", ("standing height 65-120 cm, i.e. roughly 2 to 5 years "
                                       "(WHO Child Growth Standards)")),
}
SEX = {"male": "boys", "female": "girls"}
WEIGHT_FOR_SIZE = ((-3, "severely wasted"), (-2, "wasted"),
                   ((3, "obese"), (2, "overweight"), (1, "possible risk of overweight")))
# the two low words, then the high ones from the highest
WORDS = {
    "weight_for_age": ((-3, "severely underweight"), (-2, "underweight"),
                       ((2, ("possible growth/overweight concern (weight-for-age is not used alone to "
                            "assess overweight)")),)),
    "height_for_age": ((-3, "severely stunted"), (-2, "stunted"), ()),
    "bmi_for_age_0_5y": WEIGHT_FOR_SIZE,
    "weight_for_length": WEIGHT_FOR_SIZE,
    "weight_for_height": WEIGHT_FOR_SIZE,
    "bmi_for_age_5_19y": ((-3, "severely thin"), (-2, "thin"), ((2, "obese"), (1, "overweight"))),
    "head_circumference_for_age": ((-3, "severe microcephaly"), (-2, "microcephaly"),
                                   ((3, "severe macrocephaly"), (2, "macrocephaly"))),
    "preterm": ((-3, "severely small for postmenstrual age"), (-2, "small for postmenstrual age"),
                ((3, "severely large for postmenstrual age"), (2, "large for postmenstrual age"))),
}


def word(z, standard, usual="normal"):
    severe, low, high = WORDS[standard]
    for limit, name in (severe, low):
        if z < limit:
            return name
    return next((name for limit, name in high if z > limit), usual)


def between(rows, key):
    """The row for this key, or one in proportion between its neighbours. None outside the table."""
    if key < rows[0][0] or key > rows[-1][0]:
        return None
    low, high = 0, len(rows) - 1
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (middle, high) if rows[middle][0] <= key else (low, middle)
    under, over = rows[low], rows[high]
    if under[0] == key:
        return under[1:]
    part = (key - under[0]) / (over[0] - under[0])
    return [a + (b - a) * part for a, b in zip(under[1:], over[1:], strict=True)]


def percentile(z):
    t = 1 / (1 + 0.2316419 * abs(z))
    d = 0.3989423 * math.exp(-z * z / 2)
    tail = d * t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274))))
    return (1 - tail if z > 0 else tail) * 100


def who(standard, sex, value, days=None, size=None):
    """The z-score of one measurement. Refuses, with the reason, what the standard does not cover."""
    short, goes_by, covers = STANDARDS[standard]
    if goes_by == "cm":
        if size is None:
            raise Refused(f"{standard} requires length_or_height_cm, not an age.")
        key = size
    else:
        if days is None:
            raise Refused("Provide age_days, age_months, or age_years.")
        key = days / DAYS if goes_by == "month" else days
    found = between(table(f"who_{short}_{SEX[sex]}"), key)
    if not found:
        raise Refused(f"Input is outside this standard's range ({covers}).")
    power, median, spread = found
    if abs(power) < 1e-9:
        z = math.log(value / median) / spread
    else:
        z = (math.pow(value / median, power) - 1) / (power * spread)
    return {
        "standard": standard, "source_range": covers, "sex": sex,
        "age_days": None if goes_by == "cm" else rnd(days, 1),
        "length_or_height_cm": size if goes_by == "cm" else None,
        "value": value, "z_score": rnd(z, 2), "percentile": rnd(percentile(z), 1),
        "classification": word(z, standard),
        "lms_parameters": {"L": power, "M": median, "S": spread},
    }


def who_growth_zscore(args):
    days = args.get("age_days")
    if days is None and args.get("age_months") is not None:
        days = args["age_months"] * DAYS
    if days is None and args.get("age_years") is not None:
        days = args["age_years"] * 365.25
    return {**who(args["standard"], args["sex"], args["value"], days,
                  args.get("length_or_height_cm")), "disclaimer": WHO}, None


def intergrowth_preterm_postnatal_growth_zscore(args):
    measurement, sex, value = args["measurement"], args["sex"], args["value"]
    week = args["postmenstrual_age_weeks"]
    short = {"weight": "wfa", "length": "lfa", "head_circumference": "hcfa"}[measurement]
    columns = between(table(f"intergrowth_{short}_{SEX[sex]}"), week)
    if not columns:
        raise Refused(f"postmenstrual_age_weeks ({js(week)}) is outside the standard's range: 27-64 "
                      "exact weeks.")
    # The columns are the values at -3 to +3 SD; beyond them the last step is carried on
    step = next((i for i in range(6) if value <= columns[i + 1]), 5)
    z = step - 3 + (value - columns[step]) / (columns[step + 1] - columns[step])
    return {
        "measurement": measurement, "unit": "kg" if measurement == "weight" else "cm", "sex": sex,
        "postmenstrual_age_weeks": week, "value": value, "z_score": rnd(z, 2),
        "percentile": rnd(min(100, max(0, percentile(z))), 1),
        "classification": word(z, "preterm", "appropriate for postmenstrual age"),
        "extrapolated": value < columns[0] or value > columns[6], "disclaimer": INTERGROWTH}, None
