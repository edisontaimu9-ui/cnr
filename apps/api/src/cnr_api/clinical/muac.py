"""MUAC classification by fixed cut-offs. Screening aid only, not a diagnosis.

A straight port of the old API's muacFixed.js. Ages are whole completed months.
"""

import math
import re

SCHEMES = ("impow", "who_hiv_2008", "cmam")
MATERNAL_STATUSES = ("pregnant", "breastfeeding")
MIN_MONTHS, MAX_MONTHS = 6, 1200
CMAM_MAX_MONTHS = 59
MATERNAL_MIN_MONTHS = 120

# (label, from month, to month, severe below, normal at or above)
# Malawi IMPOW, 3rd edition (January 2025), Tables 5 and 6. For 5-9 years Table 6
# is followed; the community screening section prints 13.0 cm instead of 13.5.
IMPOW_GROUPS = (
    ("6-59 months", 6, 59, 11.5, 12.5),
    ("5-9 years", 60, 119, 13.5, 14.5),
    ("10-14 years", 120, 179, 16, 18.5),
)
# Malawi NCST guidelines for adolescents and adults, 2nd edition (November 2017).
NCST_GROUPS = (
    ("15-18 years", 180, 227, 18.5, 22),
    ("adults", 228, math.inf, 19, 22),
)
# IMPOW Table 8.
MATERNAL_GROUP = ("pregnant or breastfeeding", 0, math.inf, 19, 22)
# WHO 2008 (HIV), where "moderate" includes the upper value:
# (label, from, to, severe below, moderate up to and including)
WHO_HIV_GROUPS = (
    ("6-11 months", 6, 11, 11, 12),
    ("12-59 months", 12, 59, 11, 13),
    ("5-9 years", 60, 119, 13.5, 14.5),
    ("10-14 years", 120, 179, 16, 18),
    ("adults", 180, math.inf, 18, 21),
)

SOURCES = {
    "impow": "Malawi Ministry of Health, Guidelines for Integrated Management and Prevention of "
    "Nutritional Oedema and Wasting (IMPOW), 3rd edition, January 2025",
    "ncst": "Malawi Ministry of Health, National Guidelines on Nutrition Care, Support, and "
    "Treatment (NCST) for Adolescents and Adults, 2nd edition, November 2017",
    "cmam": "WHO/UNICEF community screening MUAC cut-offs for 6-59 months (115 mm / 125 mm)",
    "who_hiv_2008": "WHO, Guideline for Integrated Approach to the National Care of HIV Infected "
    "Children (6 months - 14 years), 2008, as reproduced in the FANTA Ethiopia MUAC "
    "classification chart",
}
NOTE = (
    "Screening aid only, not a diagnosis. Check for bilateral pitting oedema and assess "
    "weight-for-height/length or BMI-for-age. IMPOW cut-offs cover 6 months to under 15 years, "
    "and pregnant or breastfeeding women with maternal_status; other people aged 15 years and "
    "over use the Malawi NCST 2017 cut-offs."
)

NUMBER = re.compile(r"[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?")


class InputError(ValueError):
    pass


def _number(text):
    text = text.strip()
    if not text:
        return 0.0
    return float(text) if NUMBER.fullmatch(text) else math.nan


def parse(params):
    """params: {name: first value}. Returns (age_months, muac_cm, scheme, maternal_status)."""
    age_raw = params.get("age_months") or ""
    age = _number(age_raw)
    if not age_raw or not math.isfinite(age) or not age.is_integer():
        raise InputError(
            "'age_months' is required (whole completed months; adults: years x 12, "
            "e.g. 30 years = 360)"
        )
    age = int(age)
    if not MIN_MONTHS <= age <= MAX_MONTHS:
        raise InputError(
            f"'age_months' must be {MIN_MONTHS} or more (these cut-offs start at 6 months)"
        )
    if params.get("muac_cm"):
        muac = _number(params["muac_cm"])
    elif params.get("muac_mm"):
        muac = _number(params["muac_mm"]) / 10
    else:
        raise InputError("Provide 'muac_cm' (centimetres) or 'muac_mm' (millimetres)")
    if not math.isfinite(muac) or not 5 <= muac <= 60:
        raise InputError("MUAC is not plausible (check you did not pass millimetres as muac_cm)")
    scheme = (params.get("scheme") or "impow").strip().lower()
    if scheme not in SCHEMES:
        raise InputError(f"'scheme' must be one of: {', '.join(SCHEMES)}")
    if scheme == "cmam" and age > CMAM_MAX_MONTHS:
        raise InputError(
            f"scheme=cmam only covers {MIN_MONTHS} to {CMAM_MAX_MONTHS} months; "
            "use the default scheme for older ages"
        )
    maternal = (params.get("maternal_status") or "").strip().lower() or None
    if maternal:
        if maternal not in MATERNAL_STATUSES:
            raise InputError(f"'maternal_status' must be one of: {', '.join(MATERNAL_STATUSES)}")
        if scheme != "impow":
            raise InputError("'maternal_status' works with scheme=impow only")
        if age < MATERNAL_MIN_MONTHS:
            raise InputError(f"'maternal_status' needs age_months of {MATERNAL_MIN_MONTHS} or more")
    return age, math.floor(muac * 1000 + 0.5) / 1000, scheme, maternal


def _group(groups, age):
    return next((g for g in groups if g[1] <= age <= g[2]), None)


def classify(age, muac, scheme="impow", maternal=None):
    inclusive = False
    if scheme == "impow":
        if maternal:
            group = MATERNAL_GROUP
        elif age >= NCST_GROUPS[0][1]:
            group, scheme = _group(NCST_GROUPS, age), "ncst"
        else:
            group = _group(IMPOW_GROUPS, age)
    elif scheme == "cmam":
        group = IMPOW_GROUPS[0]  # same 11.5 / 12.5 cm cut-offs
    else:
        group, inclusive = _group(WHO_HIV_GROUPS, age), True
    label, _, _, severe, upper = group
    if muac < severe:
        status = "severe"
    elif muac < upper or (inclusive and muac == upper):
        status = "moderate"
    else:
        status = "normal"
    upper_key = "normal_above" if inclusive else "normal_at_or_above"
    return {
        "scheme": scheme,
        "age_group": label,
        "status": status,
        "muac_cm": muac,
        "cutoffs_cm": {"severe_below": severe, upper_key: upper},
    }
