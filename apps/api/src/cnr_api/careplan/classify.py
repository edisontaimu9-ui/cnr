"""Adult BMI class and weight-loss significance (from the old fhirNcp.js)."""

import math

# (label, days, tolerance, significant from, severe above)
WEIGHT_LOSS_INTERVALS = (
    ("1 week", 7, 3, 1, 2),
    ("1 month", 30, 10, 5, 5),
    ("3 months", 91, 20, 7.5, 7.5),
    ("6 months", 182, 30, 10, 10),
)
BMI_CLASSES = (
    (16, "severe-thinness", "LL"), (17, "moderate-thinness", "LL"), (18.5, "mild-thinness", "L"),
    (25, "normal", "N"), (30, "overweight", "H"), (35, "obesity-class-1", "H"),
    (40, "obesity-class-2", "HH"), (math.inf, "obesity-class-3", "HH"),
)


def adult_bmi_class(bmi):
    code, interp = next((c, i) for limit, c, i in BMI_CLASSES if bmi < limit)
    return {"code": code, "interp": interp}


def _level(loss, significant, severe):
    if loss > severe:
        return "severe"
    return "significant" if loss >= significant else "not-significant"


def weight_loss_significance(loss, days):
    """Only the standard intervals are graded."""
    if not isinstance(days, (int, float)) or not math.isfinite(days) or loss <= 0:
        return None
    for label, standard, tolerance, significant, severe in WEIGHT_LOSS_INTERVALS:
        if abs(days - standard) <= tolerance:
            return {"interval": label, "level": _level(loss, significant, severe)}
    return {"interval": None, "level": "no-standard-threshold"}


def weight_loss_significance_bracketed(loss, days):
    """Other periods are graded against the next longer interval, which can only understate."""
    exact = weight_loss_significance(loss, days)
    if not exact or exact["level"] != "no-standard-threshold":
        return exact
    for label, standard, _, significant, severe in WEIGHT_LOSS_INTERVALS:
        if days < standard:
            shown = int(days) if float(days).is_integer() else days
            return {"interval": f"{shown} days (graded against the {label} threshold)",
                    "level": _level(loss, significant, severe), "graded_against": label}
    return exact
