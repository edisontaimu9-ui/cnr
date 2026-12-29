"""Fenton preterm growth chart, ported from chakudya-api (src/fentonPreterm.js, fentonChart.js).

Pure: no I/O. The LMS rows come from the fenton_preterm_lms table and none of them is in this
repo. Licence (CC BY-NC-ND 4.0, data shared by Dr. Tanis Fenton for this application only):
callers get computed results or a rendered chart, never L, M, S or a table row.

The formulas follow Dr. Fenton's "Calculator for exact age": days are counted from 22 completed
weeks, the row at or just below the age is used (no interpolation), and only weight gets the
WHO SD23 correction beyond 3 SD.
"""

import itertools
import math
import re
from decimal import ROUND_HALF_UP, Decimal

from cnr_api.clinical import growth, muac
from cnr_api.clinical.muac import InputError

MIN_DAYS, MAX_DAYS = 0, 196  # 22.0 to 50.0 weeks
YEARS = (2013, 2025)
METRICS = ("weight", "length", "hc")
UNIT = {"weight": "grams", "length": "cm", "hc": "cm"}
# Earliest tabulated age per (reference year, metric), in days since 22 weeks.
FIRST_DAY = {
    2013: {"weight": 4.0, "length": 10.5, "hc": 10.5},
    2025: {"weight": 3.5, "length": 10.5, "hc": 3.5},
}
MAX_POINTS = 50

NOTE = (
    "Screening aid only, not a diagnosis. SGA/LGA labels are only valid AT BIRTH per Fenton's own "
    "guidance; 'status' is a generic +/-2SD read usable at any age for interval growth monitoring. "
    "Weight includes the WHO SD23 correction for extreme values; length/HC do not (matches "
    "Fenton's own calculator)."
)


class NoRows(Exception):
    """No reference row for this age, year, sex and metric."""


def plain(value):
    """Whole numbers are printed without a decimal point."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


# ── input ────────────────────────────────────────────────────────────────────

MISSING = object()


def _number(value):
    """Number() of the old API, except that true and false are not numbers."""
    if value is None:
        return 0.0
    if isinstance(value, str):
        return muac._number(value)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return math.nan
    try:
        return float(value)
    except OverflowError:
        return math.nan


def _positive(value):
    return math.isfinite(value) and value > 0


def _word(raw, table):
    text = raw.strip().lower() if isinstance(raw, str) else ""
    return next((name for name, words in table.items() if text in words), None)


def sex_of(raw):
    sex = _word(raw, {"girls": ("girls", "girl", "female", "f"),
                      "boys": ("boys", "boy", "male", "m")})
    if not sex:
        raise InputError("'sex' is required: boys or girls")
    return sex


def metric_of(raw):
    metric = _word(raw, {"weight": ("weight", "wt"), "length": ("length", "lt", "len"),
                         "hc": ("hc", "head_circumference", "head circumference",
                                "headcircumference")})
    if not metric:
        raise InputError("'metric' is required: weight, length, or hc")
    return metric


def year_of(raw):
    year = 2025.0 if raw is None or raw == "" else _number(raw)
    if year not in YEARS:
        raise InputError("'reference_year' must be 2013 or 2025 (default 2025)")
    return int(year)


def _day(raw):
    return 0.0 if raw is None or raw == "" else _number(raw)


def age_in_days(weeks, day, metric, year):
    if not math.isfinite(weeks):
        raise InputError("'gest_age_weeks' is required: gestational/postmenstrual age in "
                         "completed weeks (22-50)")
    if not (day.is_integer() and 0 <= day <= 6):
        raise InputError("'day' must be a whole number 0-6 (day of the gestational week)")
    days = (weeks - 22) * 7 + day
    if not MIN_DAYS <= days <= MAX_DAYS:
        raise InputError("Age must be within 22.0-50.0 weeks gestation "
                         f"(got {plain(weeks)}w{int(day)}d)")
    first = FIRST_DAY[year][metric]
    if days < first:
        weeks_from = growth.rnd((22 + first / 7) * 10, 0) / 10
        raise InputError(f"'{metric}' reference data ({year}) starts at {plain(weeks_from)} "
                         "weeks; try an older age")
    return days


# ── calculation ──────────────────────────────────────────────────────────────

def classify(row, value, metric):
    """z-score, percentile and status from one LMS row, or None if it cannot be classified."""
    power, median, spread = float(row["l"]), float(row["m"]), float(row["s"])
    try:
        if power != 0:
            z = (math.pow(value / median, power) - 1) / (power * spread)
        else:
            z = math.log(value / median) / spread
        if metric == "weight" and (z > 3 or z < -3):
            sign = 1 if z > 3 else -1
            sd3 = median * math.pow(1 + power * spread * (3 * sign), 1 / power)
            sd2 = median * math.pow(1 + power * spread * (2 * sign), 1 / power)
            step = sd3 - sd2 if sign > 0 else sd2 - sd3
            z = 3 * sign + (value - sd3) / step
    except (ValueError, ZeroDivisionError, OverflowError):
        return None
    if not math.isfinite(z):
        return None
    percentile = growth.rnd(growth_cdf(z) * 1000, 0) / 10
    z = growth.rnd(z, 2) + 0  # the status is read from the z-score as shown
    status = "small" if z < -2 else "large" if z > 2 else "appropriate"
    return {"z": plain(z), "percentile": plain(percentile), "status": status}


def growth_cdf(z):
    """Standard normal CDF (Abramowitz and Stegun 7.1.26), as the old API computed it."""
    x = z / math.sqrt(2)
    sign = -1 if x < 0 else 1
    x = abs(x)
    t = 1 / (1 + 0.3275911 * x)
    y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t
             + 0.254829592) * t * math.exp(-x * x)
    return 0.5 * (1 + sign * y)


def _classified(find, year, sex, metric, days, value):
    """find(year, sex, metric, days) returns the LMS row, or None."""
    row = find(year, sex, metric, days)
    if not row:
        raise NoRows
    result = classify(row, value, metric)
    if result is None:
        raise InputError(f"The {metric} value is outside what the Fenton reference can classify.")
    return result


def classify_query(query, find):
    sex, metric = sex_of(query.get("sex")), metric_of(query.get("metric"))
    year = year_of(query.get("reference_year"))
    weeks, day = _number(query.get("gest_age_weeks")), _day(query.get("day"))
    days = age_in_days(weeks, day, metric, year)
    value = _number(query.get("value"))
    if not _positive(value):
        raise InputError(f"'value' is required: the measured {metric} in {UNIT[metric]}")
    return {"sex": sex, "metric": metric, "reference_year": year,
            "gest_age_weeks": plain(weeks), "day": int(day), "value": plain(value),
            **_classified(find, year, sex, metric, days, value), "note": NOTE}


def _object(body):
    if isinstance(body, list):
        return {}
    if not isinstance(body, dict):
        raise InputError("JSON body required.")
    return body


def profile(body, find):
    body = _object(body)
    sex, year = sex_of(body.get("sex")), year_of(body.get("reference_year"))
    weeks = _number(body.get("gest_age_weeks", MISSING))
    day = _day(body.get("day"))
    values = {}
    for metric in METRICS:
        raw = body.get(metric)
        if raw is None or raw == "":
            continue
        values[metric] = _number(raw)
        if not _positive(values[metric]):
            raise InputError(f"'{metric}' must be a positive number")
    if not values:
        raise InputError("Provide at least one of: weight, length, hc.")
    ages = {}
    for metric in values:
        try:
            ages[metric] = age_in_days(weeks, day, metric, year)
        except InputError as error:
            raise InputError(f"{metric}: {error}") from None
    results = {metric: {"value": plain(value),
                        **_classified(find, year, sex, metric, ages[metric], value)}
               for metric, value in values.items()}
    return {"sex": sex, "reference_year": year, "gest_age_weeks": plain(weeks), "day": int(day),
            "metrics": results, "note": NOTE}


def _series(body):
    body = _object(body)
    sex, metric = sex_of(body.get("sex")), metric_of(body.get("metric"))
    year = year_of(body.get("reference_year"))
    measurements = body.get("measurements")
    if not isinstance(measurements, list) or not measurements:
        raise InputError("'measurements' is required: an array of {gest_age_weeks, day, value}")
    if len(measurements) > MAX_POINTS:
        raise InputError(f"'measurements' is limited to {MAX_POINTS} points per request")
    points = []
    for i, m in enumerate(measurements):
        m = m if isinstance(m, dict) else {}
        weeks = _number(m.get("gest_age_weeks", MISSING))
        day = _day(m.get("day"))
        value = _number(m.get("value", MISSING))
        if not _positive(value):
            raise InputError(f"measurements[{i}].value must be a positive number")
        try:
            days = age_in_days(weeks, day, metric, year)
        except InputError as error:
            raise InputError(f"measurements[{i}]: {error}") from None
        points.append((days, {"gest_age_weeks": plain(weeks), "day": int(day),
                              "value": plain(value)}))
    points.sort(key=lambda p: p[0])
    return sex, metric, year, points


def trend(points):
    scores = [p["z"] for p in points]
    drops = []
    for before, after in itertools.pairwise(points):
        change = after["z"] - before["z"]
        if change <= -0.67:
            drops.append({"from_gest_age_weeks": before["gest_age_weeks"],
                          "to_gest_age_weeks": after["gest_age_weeks"],
                          "z_change": plain(growth.rnd(change, 2))})
    return {
        "first_z": scores[0],
        "last_z": scores[-1],
        "z_change_overall": plain(growth.rnd(scores[-1] - scores[0], 2)),
        "min_z": min(scores),
        "max_z": max(scores),
        "notable_drops": drops,
        "note": "Descriptive only — a z-score drop of >=0.67 between consecutive points is flagged "
                "as a notable percentile-band crossing (roughly one major centile line), not a "
                "clinical threshold or diagnosis. Use clinical judgement / local guidance for "
                "growth-faltering assessment.",
    }


def series(body, find):
    sex, metric, year, measured = _series(body)
    points = [{**point, **_classified(find, year, sex, metric, days, point["value"])}
              for days, point in measured]
    return {"sex": sex, "metric": metric, "reference_year": year, "points": points,
            "trend": trend(points), "note": NOTE}


def velocity(body):
    """Growth between consecutive measurements. Needs no reference rows."""
    sex, metric, year, measured = _series(body)
    if len(measured) < 2:
        raise InputError("'measurements' needs at least 2 points to compute a velocity.")
    intervals = []
    for (day1, first), (day2, second) in itertools.pairwise(measured):
        days = day2 - day1
        if days <= 0:
            raise InputError("Measurements must be in chronological order with different ages.")
        change = second["value"] - first["value"]
        if metric == "weight":
            average_kg = (first["value"] + second["value"]) / 2 / 1000
            found = {"velocity": plain(growth.rnd(change / average_kg / days, 1)),
                     "unit": "g/kg/day", "days": plain(days),
                     "method": "average-weight method: (delta weight) / (average weight in kg) "
                               "/ days"}
        else:
            found = {"velocity": plain(growth.rnd(change / days * 7, 2)),
                     "unit": "cm/week", "days": plain(days),
                     "method": "simple: (delta value / days) * 7"}
        intervals.append({"from": first, "to": second, **found})
    return {"sex": sex, "metric": metric, "reference_year": year, "intervals": intervals}


# ── chart ────────────────────────────────────────────────────────────────────

POINT = re.compile(r"([0-9]+(?:\.[0-9]+)?)w(?:([0-6])d)?:([0-9]+(?:\.[0-9]+)?)")
# percentile, z, colour, line width
CURVES = ((3, -1.8808, "#c0392b", 1.2), (10, -1.2816, "#e67e22", 1.2), (50, 0, "#2c3e50", 1.8),
          (90, 1.2816, "#e67e22", 1.2), (97, 1.8808, "#c0392b", 1.2))
LABEL = {"weight": "Weight (g)", "length": "Length (cm)", "hc": "Head circumference (cm)"}


def parse_chart(query):
    sex, metric = sex_of(query.get("sex")), metric_of(query.get("metric"))
    year = year_of(query.get("reference_year"))
    points = []
    for chunk in filter(None, (query.get("points") or "").split(",")):
        found = POINT.fullmatch(chunk.strip())
        if not found:
            raise InputError(f'Invalid \'points\' entry "{chunk[:40]}". '
                             "Expected e.g. 28w0d:900 or 28w:900.")
        weeks, day, value = float(found[1]), int(found[2] or 0), float(found[3])
        if not (math.isfinite(weeks) and math.isfinite(value)):
            raise InputError("'points' numbers are too large")
        points.append((weeks + day / 7, value))
    if len(points) > MAX_POINTS:
        raise InputError(f"'points' is limited to {MAX_POINTS} points per request")
    return sex, metric, year, points


def _fixed(value):
    return str(Decimal(value).quantize(Decimal("0.01"), ROUND_HALF_UP))


def _value_at(row, z):
    power, median, spread = float(row["l"]), float(row["m"]), float(row["s"])
    if power != 0:
        return median * math.pow(1 + power * spread * z, 1 / power)
    return median * math.exp(spread * z)


def chart_svg(rows, sex, metric, year, points):
    """The chart as SVG. The curves are only ever drawn, never returned as numbers."""
    width, height = 900, 560
    top, right, bottom, left = 50, 100, 60, 70
    plot_w, plot_h = width - left - right, height - top - bottom
    x0, x1 = MIN_DAYS / 7 + 22, MAX_DAYS / 7 + 22

    curves = [(p, colour, line,
               [(22 + float(r["time_days"]) / 7, _value_at(r, z)) for r in rows])
              for p, z, colour, line in CURVES]
    points = sorted(points, key=lambda p: p[0])
    every = [v for curve in curves for _, v in curve[3]] + [v for _, v in points]
    low, high = min(every), max(every)
    pad = (high - low) * 0.06 or 1
    low, high = low - pad, high + pad

    def x(weeks):
        return left + ((weeks - x0) / (x1 - x0)) * plot_w

    def y(value):
        return top + plot_h - ((value - low) / (high - low)) * plot_h

    def path(values):
        return " ".join(f"{'M' if i == 0 else 'L'} {_fixed(x(w))} {_fixed(y(v))}"
                        for i, (w, v) in enumerate(values))

    x_ticks = range(math.ceil(x0 / 4) * 4, int(x1) + 1, 4)
    y_ticks = [low + ((high - low) * i) / 6 for i in range(7)]

    curve_paths = "\n".join(
        f'<path d="{path(values)}" fill="none" stroke="{colour}" stroke-width="{line}" />'
        f'<text x="{plain(x(values[-1][0]) + 6)}" y="{plain(y(values[-1][1]) + 4)}" '
        f'font-size="11" fill="{colour}">P{p}</text>'
        for p, colour, line, values in curves)

    overlay = ""
    if points:
        line = (f'<path d="{path(points)}" fill="none" stroke="#1a6fbd" stroke-width="2" '
                'stroke-dasharray="4 3" />') if len(points) > 1 else ""
        dots = "\n".join(
            f'<circle cx="{_fixed(x(w))}" cy="{_fixed(y(v))}" r="4.5" fill="#1a6fbd" '
            'stroke="#fff" stroke-width="1.5" />' for w, v in points)
        overlay = f"{line}\n{dots}"

    grid = "\n".join(
        f'<line x1="{left}" y1="{_fixed(y(t))}" x2="{width - right}" y2="{_fixed(y(t))}" '
        'stroke="#e5e5e5" stroke-width="1" />' for t in y_ticks)
    y_labels = "\n".join(
        f'<text x="{left - 8}" y="{_fixed(y(t) + 4)}" font-size="11" text-anchor="end" '
        f'fill="#444">{math.floor(t + 0.5)}</text>' for t in y_ticks)
    x_labels = "\n".join(
        f'<text x="{_fixed(x(w))}" y="{height - bottom + 20}" font-size="11" '
        f'text-anchor="middle" fill="#444">{w}w</text>' for w in x_ticks)
    x_marks = "\n".join(
        f'<line x1="{_fixed(x(w))}" y1="{height - bottom}" x2="{_fixed(x(w))}" '
        f'y2="{height - bottom + 5}" stroke="#888" />' for w in x_ticks)

    title = (f"Fenton {year} Preterm Growth Chart — {LABEL[metric]} — "
             f"{'Girls' if sex == 'girls' else 'Boys'}")
    middle = plain(top + plot_h / 2)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" \
viewBox="0 0 {width} {height}" font-family="Helvetica, Arial, sans-serif">
  <rect width="{width}" height="{height}" fill="#ffffff" />
  <text x="{width // 2}" y="24" font-size="16" font-weight="bold" text-anchor="middle" \
fill="#1a1a1a">{title}</text>
  {grid}
  <line x1="{left}" y1="{top}" x2="{left}" y2="{height - bottom}" stroke="#333" />
  <line x1="{left}" y1="{height - bottom}" x2="{width - right}" y2="{height - bottom}" \
stroke="#333" />
  {x_marks}
  {x_labels}
  {y_labels}
  <text x="{width // 2}" y="{height - 14}" font-size="12" text-anchor="middle" fill="#444">\
Gestational / postmenstrual age (weeks)</text>
  <text x="18" y="{middle}" font-size="12" text-anchor="middle" fill="#444" \
transform="rotate(-90 18 {middle})">{LABEL[metric]}</text>
  {curve_paths}
  {overlay}
  <text x="{width - right}" y="{height - 8}" font-size="9" text-anchor="end" fill="#999">\
Fenton {year} reference. Licensed, non-commercial use only. Screening aid, not a diagnosis.</text>
</svg>"""


# ── static metadata ──────────────────────────────────────────────────────────

_RANGE = {"min": 23.5, "max": 50.0}
REFERENCES = {
    "reference_years": [
        {"year": 2013,
         "citation": "Fenton TR, Kim JH. A systematic review and meta-analysis to revise the "
                     "Fenton growth chart for preterm infants. BMC Pediatrics. 2013;13:59.",
         "doi": "10.1186/1471-2431-13-59"},
        {"year": 2025,
         "citation": "Fenton TR, Elmrayed S, Alshaikh BN, et al. Fenton preterm growth chart, 3rd "
                     "generation. Paediatric and Perinatal Epidemiology. 2025.",
         "doi": "10.1111/ppe.70035", "pmid": 40534585},
    ],
    "default_reference_year": 2025,
    "sexes": ["boys", "girls"],
    "metrics": [
        {"metric": "weight", "unit": "grams"},
        {"metric": "length", "unit": "cm"},
        {"metric": "hc", "unit": "cm", "label": "head circumference"},
    ],
    "overall_age_range_weeks": {"min": 22, "max": 50},
    "metric_age_ranges_weeks": {
        "2013": {"weight": {"min": 22.6, "max": 50}, "length": _RANGE, "hc": _RANGE},
        "2025": {"weight": {"min": 22.5, "max": 50}, "length": _RANGE,
                 "hc": {"min": 22.5, "max": 50}},
    },
    "license": {
        "type": "CC BY-NC-ND 4.0",
        "url": "https://creativecommons.org/licenses/by-nc-nd/4.0/",
        "scope": "Non-commercial use within this application only.",
        "conditions": ["Underlying LMS reference data is never exposed to end users.",
                       "Not shared with other hospitals or organizations."],
        "source": "Dr. Tanis Fenton, Cumming School of Medicine, University of Calgary (data "
                  "shared by email, 2026-09-23).",
    },
    "endpoints": [
        "GET /fenton-preterm/classify — single measurement",
        "POST /fenton-preterm/profile — weight+length+HC at one timepoint",
        "POST /fenton-preterm/growth — a series of same-metric measurements over time",
        "POST /fenton-preterm/velocity — growth velocity between measurements",
        "GET /fenton-preterm/chart — rendered SVG chart image",
    ],
}
