"""Physical activity energy expenditure, ported from chakudya-api (src/activityEnergy.js).

Pure: no I/O. The kcal per hour values (textbook Appendix 10) are rows of
activity_energy_expenditure; none of them is in this repo.

A printed weight is read straight from the row, a weight between two printed ones is interpolated,
and outside 110-250 lb the nearest value is scaled in proportion to weight and flagged. Cells
listed in suspect_weights_lb are left out.
"""

import math
import re

from cnr_api.clinical import energy
from cnr_api.clinical.energy import round_to
from cnr_api.clinical.muac import InputError
from cnr_api.clinical.pregnancy import _num, _plain, _present

SOURCE = ("Krause and Mahan's Food and the Nutrition Care Process, 16th ed., Appendix 10 "
          "(Physical Activity and Calories Expended Per Hour)")
TABLE_WEIGHTS_LB = (110, 130, 150, 170, 190, 210, 230, 250)
KG_PER_LB = 0.45359237
KJ_PER_KCAL = 4.184
# Table 2.4 follows delta PAL per hour = (METs - 1) / 17.5, with METs = kcal per hour / kg.
DELTA_PAL_DIVISOR = 17.5


class Unavailable(Exception):
    """The activity table cannot be used."""

    def __init__(self, message, status):
        super().__init__(message)
        self.status = status


def _norm(value):
    return re.sub(r"\s+", " ", "" if value is None else str(value).lower()).strip()


def parse_weight(inp):
    """(kg, lb) from weight_kg or weight_lb."""
    has_kg, has_lb = _present(inp.get("weight_kg")), _present(inp.get("weight_lb"))
    if has_kg and has_lb:
        raise InputError("give weight_kg or weight_lb, not both")
    if not has_kg and not has_lb:
        raise InputError("weight_kg (or weight_lb) is required")
    kg = _num(inp["weight_kg"]) if has_kg else _num(inp["weight_lb"]) * KG_PER_LB
    if not 20 <= kg <= 250:
        raise InputError("weight must be between 20 and 250 kg (44 to 551 lb)")
    return kg, kg / KG_PER_LB


def _points(row):
    suspect = {int(w) for w in row.get("suspect_weights_lb") or []}
    points = []
    for weight in TABLE_WEIGHTS_LB:
        value = _num(row.get(f"kcal_{weight}"))
        if math.isfinite(value) and value > 0 and weight not in suspect:
            points.append((weight, value))
    return points, sorted(suspect)


def kcal_per_hour(row, pounds):
    """(kcal per hour, how it was found, notes), or None if the row has too few values."""
    points, suspect = _points(row)
    if len(points) < 2:
        return None
    notes = []
    if suspect:
        notes.append(f"The printed value at {', '.join(map(str, suspect))} lb looks like a "
                     "misprint in the source and was not used.")
    for weight, value in points:
        if abs(weight - pounds) < 0.05:
            return value, f"table value at {weight} lb", notes
    (low, low_value), (high, high_value) = points[0], points[-1]
    if pounds < low or pounds > high:
        below = pounds < low
        weight, value = (low, low_value) if below else (high, high_value)
        notes.append(f"Weight is {'below' if below else 'above'} the table range ({low}-{high} "
                     f"lb). The {weight} lb value was scaled in proportion to weight, which is "
                     "an estimate.")
        return value * pounds / weight, f"scaled from {weight} lb (outside table range)", notes
    i = next(i for i in range(1, len(points)) if pounds <= points[i][0])
    (w0, v0), (w1, v1) = points[i - 1], points[i]
    value = v0 + (pounds - w0) / (w1 - w0) * (v1 - v0)
    return value, f"interpolated between {w0} lb and {w1} lb", notes


def find_activity(rows, activity, kind):
    wanted, kind_wanted = _norm(activity), _norm(kind)
    if not wanted:
        raise InputError("activity is required")
    matches = [r for r in rows if _norm(r["activity"]) == wanted]
    if not matches:
        matches = [r for r in rows if wanted in _norm(f"{r['activity']} {r['type']}")]
    if not matches:
        raise InputError(f"unknown activity '{str(activity)[:40]}'. See GET /activity-energy")
    name = matches[0]["activity"]
    types = "; ".join(r["type"] for r in matches)
    if kind_wanted:
        found = [r for r in matches if _norm(r["type"]) == kind_wanted]
        found = found or [r for r in matches if kind_wanted in _norm(r["type"])]
        if not found:
            raise InputError(f"no type '{str(kind)[:40]}' for '{name}'. Types: {types}")
        if len(found) > 1:
            raise InputError(f"type '{str(kind)[:40]}' matches more than one row for '{name}': "
                             + "; ".join(r["type"] for r in found))
        return found[0]
    if len(matches) > 1:
        raise InputError(f"'{name}' has more than one type, so send type. Types: {types}")
    return matches[0]


def list_activities(rows, query=None, activity=None, pounds=None):
    out = rows
    if _present(activity):
        out = [r for r in out if _norm(r["activity"]) == _norm(activity)]
    if _present(query):
        text = _norm(query)
        out = [r for r in out if text in _norm(f"{r['activity']} {r['type']}")]
    listed = []
    for row in out:
        base = {"id": row.get("id"), "activity": row["activity"], "type": row["type"]}
        if pounds is None:
            listed.append(base | {
                "kcal_per_hour_by_weight": {f"{w}_lb": row.get(f"kcal_{w}")
                                            for w in TABLE_WEIGHTS_LB},
                "suspect_weights_lb": row.get("suspect_weights_lb") or []})
        else:
            found = kcal_per_hour(row, pounds)
            listed.append(base | {"kcal_per_hour": round_to(found[0]) if found else None,
                                  "method": found[1] if found else None})
    return _plain(listed)


def _hours(item):
    if _present(item.get("minutes")):
        return _num(item["minutes"]) / 60
    return _num(item.get("hours"))


def compute(body, rows):
    """kcal for each activity and in total."""
    if not isinstance(body, dict):
        raise InputError("body must be a JSON object")
    kg, pounds = parse_weight(body)
    items = body.get("activities")
    if not isinstance(items, list) or not items:
        raise InputError("activities must be a non-empty array of { activity, type?, minutes | "
                         "hours }")
    if len(items) > 50:
        raise InputError("at most 50 activities per request")
    warnings, lines = [], []
    total = total_minutes = 0
    for i, item in enumerate(items):
        if not isinstance(item, (dict, list)):
            raise InputError(f"activities[{i}] must be an object")
        item = item if isinstance(item, dict) else {}
        if _present(item.get("minutes")) == _present(item.get("hours")):
            raise InputError(f"activities[{i}]: give minutes or hours (one of them)")
        hours = _hours(item)
        if not 0 < hours <= 24:
            raise InputError(f"activities[{i}]: duration must be above 0 and at most 24 hours")
        try:
            row = find_activity(rows, item.get("activity"), item.get("type"))
        except InputError as error:
            raise InputError(f"activities[{i}]: {error}") from None
        found = kcal_per_hour(row, pounds)
        if not found:
            raise InputError(f"activities[{i}]: row has too few usable values")
        rate, method, row_notes = found
        kcal = rate * hours
        minutes = round_to(hours * 60, 1)
        total += kcal
        total_minutes += minutes
        lines.append({"activity": row["activity"], "type": row["type"], "minutes": minutes,
                      "kcal_per_hour": round_to(rate, 1), "kcal": round_to(kcal, 1),
                      "method": method, "notes": row_notes})
        warnings += [note for note in row_notes if note not in warnings]
    total_hours = total_minutes / 60
    if total_hours > 24:
        warnings.append("The activities add up to more than 24 hours.")
    if kg < 40:
        warnings.append("The table was built for adult body weights (110 lb / 50 kg and up). "
                        "Treat figures for children with caution.")
    return _plain({
        "weight": {"kg": round_to(kg, 1), "lb": round_to(pounds, 1)},
        "activities": lines,
        "total": {"kcal": energy.whole(total), "kj": energy.whole(total * KJ_PER_KCAL),
                  "minutes": round_to(total_hours * 60, 1)},
        "warnings": warnings,
        "notes": [
            ("Values are kcal per hour as printed in the source table. The source does not say "
            "whether resting energy is included, so do not add resting energy on top without "
            "checking your use."),
            ("Estimates only. Individual energy cost varies with fitness, technique and "
            "conditions."),
        ],
        "sources": [SOURCE],
    })


def check_log(body):
    log = body.get("activity_log")
    if not isinstance(log, list) or not log:
        raise InputError("activity_log must be a non-empty array of { activity, type?, minutes | "
                         "hours }")


def energy_of_log(body, rows):
    """compute() on a request's activity_log, with errors that name activity_log."""
    try:
        return compute({"weight_kg": body.get("weight_kg"),
                        "activities": body.get("activity_log")}, rows)
    except InputError as error:
        message = re.sub(r"^activities\[", "activity_log[", str(error))
        message = re.sub(r"^activities must", "activity_log must", message)
        raise InputError(message) from None


def pal_entries(body, rows):
    """activity_log as (entries for the energy engine's PAL, what to report back)."""
    data = energy_of_log(body, rows)
    kg = data["weight"]["kg"]
    entries, lines = [], []
    for item, line in zip(body["activity_log"], data["activities"], strict=True):
        hours = _hours(item)
        mets = line["kcal_per_hour"] / kg
        per_hour = max(0, (mets - 1) / DELTA_PAL_DIVISOR)
        entries.append({"label": f"{line['activity']} ({line['type']})",
                        "delta_pal_per_hour": round_to(per_hour, 4), "mets": round_to(mets, 2),
                        "hours": hours})
        lines.append(line | {"mets": round_to(mets, 2),
                             "delta_pal_per_hour": round_to(per_hour, 4),
                             "delta_pal": round_to(per_hour * hours, 3)})
    report = _plain({
        "source": SOURCE,
        "method": "kcal per hour at the given weight (Appendix 10) / kg = METs; delta PAL per "
                  "hour = (METs - 1) / 17.5, the relation Krause Table 2.4 follows; PAL = 1 + 0.1 "
                  "(TEF) + sum of delta PAL, as in the chapter.",
        "activities": lines,
        "total_kcal": data["total"]["kcal"],
        "total_minutes": data["total"]["minutes"],
        "warnings": data["warnings"],
        "notes": [
            ("The PAL counts only the activities you list. Add your everyday activities too "
            "(activities with Table 2.4 ids, see GET /energy/factors), otherwise the PAL, and "
            "the IOM estimate, will be low."),
            *data["notes"],
        ],
    })
    return entries, report
