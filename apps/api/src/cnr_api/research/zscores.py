"""childZScores from longitudinal.js: WHO z-scores for single child measurements.

`fetch_many(table, sex, column, values, measured)` returns reference rows as dicts.
"""

import logging
import math

from cnr_api.clinical import growth

log = logging.getLogger(__name__)

CHUNK = 100
TABLES = {
    "wfa": ("who_weight_for_age", "age_months"),
    "lhfa": ("who_length_height_for_age", "age_months"),
    "hc": ("who_hc_for_age", "age_months"),
    "muac": ("who_muac_for_age", "age_months"),
    "bmi519": ("bmi_for_age", "age_months"),
    "bmi5": ("who_bmi_for_age_under_5", "age_months"),
    "wflh": ("who_weight_for_length_height", "length_height_cm"),
}


def table_position(cm, measured, age):
    table = "lying" if age < 24 else "standing"
    if measured == table:
        return table, cm
    step = growth.LYING_STANDING_DIFF_CM
    return table, cm + (-step if table == "standing" else step)


def plan(item):
    """{indicator: (kind, sex, value, table, x)} for one measurement."""
    age, sex = item["age"], item["sex"]
    wanted = {}
    if age is None or age > growth.ASSESS_MAX_MONTHS or not sex:
        return wanted
    weight, height = item["weight"], item["height"]
    measured = item["measured"] or ("lying" if age < 24 else "standing")
    if weight is not None and age <= 120:
        wanted["waz"] = ("wfa", sex, age, None, weight)
    if height is not None:
        wanted["haz"] = ("lhfa", sex, age, None, height)
    if weight is not None and height is not None:
        if age <= 60:
            table, cm = table_position(height, measured, age)
            looked = growth.rnd(cm, 1)
            low, high = (45, 110) if table == "lying" else (65, 120)
            if low <= looked <= high:
                wanted["whz"] = ("wflh", sex, f"{looked:.1f}", table, weight)
            bmi = weight / (cm / 100) ** 2
            if math.isfinite(bmi) and 5 <= bmi <= 40:
                wanted["baz"] = ("bmi5", sex, age, table, bmi)
        else:
            cm = height - growth.LYING_STANDING_DIFF_CM if measured == "lying" else height
            wanted["baz"] = ("bmi519", sex, age, None, weight / (cm / 100) ** 2)
    if item["hc"] is not None and age <= 60:
        wanted["hcz"] = ("hc", sex, age, None, item["hc"])
    if item["muac"] is not None and 3 <= age <= 60:
        wanted["muacz"] = ("muac", sex, age, None, item["muac"])
    return wanted


def key_of(kind, sex, value, table):
    return (kind, sex, table if kind in ("wflh", "bmi5") else None, value)


def load(plans, fetch_many, failed=None):
    needs = {}
    for wanted in plans:
        for kind, sex, value, table, _ in wanted.values():
            group = (kind, sex, table if kind in ("wflh", "bmi5") else None)
            needs.setdefault(group, {})[value] = None
    store, errors = {}, 0
    for (kind, sex, table), values in needs.items():
        name, column = TABLES[kind]
        values = list(values)
        for start in range(0, len(values), CHUNK):
            try:
                rows = fetch_many(name, sex, column, values[start:start + CHUNK], table)
            except Exception:
                log.warning("WHO reference lookup failed: %s", name, exc_info=True)
                errors += 1
                if failed is not None:
                    failed.update(key_of(kind, sex, value, table)
                                  for value in values[start:start + CHUNK])
                continue
            for row in rows:
                value = (f"{float(row[column]):.1f}" if kind == "wflh" else int(row[column]))
                key = (kind, sex, row["measured"] if table else None, value)
                if kind == "lhfa":
                    store.setdefault(key, []).append(row)
                else:
                    store[key] = row
    return store, errors


def between_cutoffs(row, bmi):
    """5 to 19 years: unrounded z between the printed SD cut-offs (bmiPercentile.js)."""
    cuts = list(growth.cutoffs_of(row).values())
    if not all(math.isfinite(c) for c in cuts) or not (math.isfinite(bmi) and bmi > 0):
        return None
    if any(cuts[i] <= cuts[i - 1] for i in range(1, 7)):
        return None
    if bmi <= cuts[0]:
        z = -3 + (bmi - cuts[0]) / (cuts[1] - cuts[0])
    elif bmi >= cuts[6]:
        z = 3 + (bmi - cuts[6]) / (cuts[6] - cuts[5])
    else:
        i = 1
        while bmi > cuts[i]:
            i += 1
        z = i - 4 + (bmi - cuts[i - 1]) / (cuts[i] - cuts[i - 1])
    return z


def interpolated(row, bmi):
    z = between_cutoffs(row, bmi)
    return None if z is None else growth.rnd(z, 2) + 0


def lms(row, x, restrict):
    z = growth.z_score(row, x, restrict)
    return None if z is None else growth.rnd(z, 2) + 0


def score(name, row, x, measured):
    if name == "haz":
        found = next((r for r in row if r["measured"] == measured), None)
        if found is None:
            found = row[0]
            step = growth.LYING_STANDING_DIFF_CM
            x = growth.rnd(x + (-step if measured == "lying" else step), 3)
        return lms(found, x, False)
    if name == "baz" and "lms_l" not in row:
        return interpolated(row, x)
    return lms(row, x, name != "hcz")


def child_z_scores(items, fetch_many):
    """([{indicator: z}] in the order of items, number of failed lookups)."""
    plans = [plan(item) for item in items]
    store, errors = load(plans, fetch_many)
    results = []
    for item, wanted in zip(items, plans, strict=True):
        found = {}
        for name, (kind, sex, value, table, x) in wanted.items():
            row = store.get(key_of(kind, sex, value, table))
            if not row:
                continue
            measured = item["measured"] or ("lying" if item["age"] < 24 else "standing")
            z = score(name, row, x, measured)
            if z is not None:
                found[name] = z
        results.append(found)
    return results, errors
