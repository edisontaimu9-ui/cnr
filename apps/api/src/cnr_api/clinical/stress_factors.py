"""Harris-Benedict and stress factor calculators, ported from chakudya-api (src/stressFactors.js).

Pure: no I/O. Every coefficient, factor, percentage and text comes from
clinical_reference_values, condition 'stress_factors'. None of those rows is in this repo.
"""

import math

from cnr_api.clinical import burns
from cnr_api.clinical.burns import RefError
from cnr_api.clinical.energy import js, num, present, round_to
from cnr_api.clinical.muac import InputError

NOT_LOADED = "Load the private stress factor seed into clinical_reference_values."
USAGE = ("If a clinical condition applies, look up its factor with GET /stress-factors/conditions "
         "and pass it as stress_factor; for 24h adjustments (ventilation, sedation, activity "
         "level) use GET /stress-factors/adjustments. ")


class Reference(burns.Reference):
    def __init__(self, rows):
        if not rows:
            raise RefError(f"clinical_reference_values has no stress_factors rows. {NOT_LOADED}")
        super().__init__(rows)

    def need(self, topic, key):
        for row in self.rows(topic):
            if row["item_key"] == key:
                return row["value"]
        raise RefError(f"Reference value stress_factors/{topic}/{key} is missing. {NOT_LOADED}")

    def need_rows(self, topic):
        rows = self.rows(topic)
        if not rows:
            raise RefError(f"stress_factors/{topic} has no rows. {NOT_LOADED}")
        return rows


def _read(body, specs):
    """specs: key -> (required, must be positive)."""
    if not isinstance(body, dict):
        raise InputError("Send a JSON object")
    out = []
    for key, (required, positive) in specs.items():
        if not present(body.get(key)):
            if required:
                raise InputError(f"'{key}' is required")
            out.append(None)
            continue
        value = num(body[key])
        if not math.isfinite(value):
            raise InputError(f"'{key}' must be a number")
        if positive and value <= 0:
            raise InputError(f"'{key}' must be greater than 0")
        out.append(value)
    return out


def _finish(ref, data, citation, disclaimer="disclaimer"):
    return {**data, "disclaimer": ref.need("meta", disclaimer)["text"],
            "citation": ref.need("citation", citation)["text"]}


def harris_benedict(body, ref):
    weight, height, age, stress, adjustment, temp = _read(body, {
        "weight_kg": (True, True), "height_cm": (True, True), "age_years": (True, True),
        "stress_factor": (False, True), "adjustment_factor": (False, True),
        "body_temp_c": (False, False)})
    sex = str(body["sex"]).lower() if present(body.get("sex")) else ""
    if sex not in ("male", "female"):
        raise InputError("'sex' must be one of: male, female")

    k = ref.need("harris_benedict", sex)
    bee = k["intercept"] + k["weight"] * weight + k["height"] * height - k["age"] * age
    if bee <= 0:
        raise InputError("Computed BEE is non-positive. Check the input values "
                         "(weight, height, age).")

    running = bee
    applied = []
    if stress is not None:
        running *= stress
        applied.append(f"x {js(stress)} (stress factor)")
    if adjustment is not None:
        running *= adjustment
        applied.append(f"x {js(adjustment)} (24h adjustment factor)")
    if temp is not None:
        t = ref.need("adjustment", "body_temperature")
        per = t["percent_per_degree_c"]
        change = (temp - t["reference_c"]) * per
        running *= 1 + change / 100
        sign = "+" if change >= 0 else ""
        applied.append(f"{sign}{js(round_to(change, 1))}% (body temp {js(temp)}°C vs "
                       f"{js(t['reference_c'])}°C, {js(per)}%/°C)")

    return _finish(ref, {
        "sex": sex, "weight_kg": weight, "height_cm": height, "age_years": age,
        "bee_kcal_per_day": round_to(bee),
        "formula": k["formula"],
        "adjustments_applied": applied or "none",
        "adjusted_kcal_per_day": round_to(running),
        "note": USAGE + ref.need("rules", "stress_factor_usage")["text"],
    }, "harris_benedict")


def fever(body, ref):
    ree, temp_f, temp_c = _read(body, {
        "ree_kcal_per_day": (True, True), "body_temp_f": (False, False),
        "body_temp_c": (False, False)})
    if temp_f is None and temp_c is None:
        raise InputError("Provide body_temp_f or body_temp_c.")

    unit, temp = ("F", temp_f) if temp_f is not None else ("C", temp_c)
    k = ref.need("fever", f"per_degree_{unit.lower()}")
    above = max(0, temp - k["reference"])
    increase = above * k["percent"]
    return _finish(ref, {
        "ree_kcal_per_day": ree,
        "percent_increase": round_to(increase, 1),
        "basis": f"{burns._fixed(above, 1)}°{unit} above {js(k['reference'])}°{unit} x "
                 f"{js(k['percent'])}%/°{unit}",
        "adjusted_ree_kcal_per_day": round_to(ree * (1 + increase / 100)),
    }, "fever", "disclaimer_fever")


def conditions(query, ref):
    rows = ref.need_rows("stress_factor")
    key = query.get("condition_key") or ""
    meta = {"usage_note": ref.need("rules", "stress_factor_usage")["text"]}
    listed = [{"key": r["item_key"], **r["value"]} for r in rows]
    if not key:
        return _finish(ref, {"conditions": listed, **meta}, "barak")
    for row in listed:
        if row["key"] == key:
            return _finish(ref, {**row, **meta}, "barak")
    raise InputError(f"Unknown condition_key '{key[:60]}'. Omit condition_key to see the full "
                     "table of valid keys.")


def adjustments(query, ref):
    out = {r["item_key"]: r["value"]["text"] if r["item_key"] == "instruction" else r["value"]
           for r in ref.need_rows("adjustment")}
    return _finish(ref, out, "adjustments")


def reference_catalog(ref, section):
    topics = sorted(ref.topics)
    if section:
        if section not in ref.topics:
            raise InputError(f"Unknown section '{section}'. Sections: {', '.join(topics)}")
        fields = ("item_key", "band_min", "band_max", "min_inclusive", "max_inclusive", "value",
                  "unit", "source", "notes")
        return {"section": section,
                "rows": [{f: row.get(f) for f in fields} for row in ref.topics[section]]}
    return {
        "condition": "stress_factors",
        "sections": topics,
        "note": "GET /stress-factors/reference?section=<name> returns the rows of one section. "
                "Rows live in clinical_reference_values.",
        "counts": {t: len(ref.topics[t]) for t in topics},
    }


CALCULATORS = {"harris-benedict": harris_benedict, "fever": fever}
LOOKUPS = {"conditions": conditions, "adjustments": adjustments}
