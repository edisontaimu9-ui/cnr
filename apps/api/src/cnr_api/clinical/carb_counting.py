"""Carbohydrate counting and mealtime insulin dose, ported from chakudya-api (src/carbCounting.js).

Pure: no I/O. Every list, default and text comes from clinical_reference_values, condition
'carb_counting'. None of it is in this repo.
"""

import math

from cnr_api.clinical.energy import num, present, round_to
from cnr_api.clinical.muac import InputError

NOT_LOADED = "Load the private carb counting seed into clinical_reference_values."


class RefError(Exception):
    pass


class Reference:
    def __init__(self, rows):
        if not rows:
            raise RefError(f"clinical_reference_values has no carb_counting rows. {NOT_LOADED}")
        self.topics = {}
        for row in sorted(rows, key=lambda r: float(r.get("sort_order") or 0)):
            self.topics.setdefault(row["topic"], []).append(row)

    def rows(self, topic):
        if topic not in self.topics:
            raise RefError(f"carb_counting/{topic} has no rows. {NOT_LOADED}")
        return self.topics[topic]

    def value(self, topic, key):
        for row in self.topics.get(topic, []):
            if row["item_key"] == key:
                return row["value"]
        raise RefError(f"Reference value carb_counting/{topic}/{key} is missing. {NOT_LOADED}")

    def texts(self, topic):
        return [row["value"].get("text") for row in self.rows(topic)]


def _finish(ref, data):
    return {**data, "disclaimer": ref.value("meta", "disclaimer")["text"],
            "citation": ref.value("citation", "carb_counting")["text"]}


def _read(data, specs):
    """specs: key -> (max, zero allowed, required)."""
    if not isinstance(data, dict):
        raise InputError("Send a JSON object")
    out = {}
    for key, (high, zero, required) in specs.items():
        if not present(data.get(key)):
            if required:
                raise InputError(f"'{key}' is required")
            out[key] = None
            continue
        value = num(data[key])
        if not math.isfinite(value):
            raise InputError(f"'{key}' must be a number")
        if value < 0 or (value == 0 and not zero):
            raise InputError(f"'{key}' must be {'at least' if zero else 'greater than'} 0")
        if value > high:
            raise InputError(f"'{key}' must be at most {high}")
        out[key] = value
    return out


def carbohydrate_content(data, ref):
    v = _read(data, {"carb_per_100g": (100, True, True), "portion_weight_g": (5000, False, False),
                     "target_carb_g": (1000, False, False)})
    density, weight, target = v.values()
    if weight is None and target is None:
        raise InputError("Provide either portion_weight_g or target_carb_g.")
    if weight is not None and target is not None:
        raise InputError("Provide only one of portion_weight_g or target_carb_g, not both.")
    if weight is not None:
        return _finish(ref, {
            "carb_per_100g": density, "portion_weight_g": weight,
            "carb_in_portion_g": round_to(density / 100 * weight, 1),
            "formula": ref.value("dose", "formula_carb_content")["text"]})
    if density == 0:
        raise InputError("carb_per_100g is 0 — cannot solve for a portion weight with zero "
                         "carbohydrate density.")
    return _finish(ref, {
        "carb_per_100g": density, "target_carb_g": target,
        "required_portion_weight_g": round_to(target / density * 100, 1),
        "formula": ref.value("dose", "formula_portion_weight")["text"]})


def insulin_dose(data, ref):
    v = _read(data, {
        "total_carb_g": (1000, True, True), "icr_units_per_10g": (10, False, True),
        "current_bg_mmol_l": (60, False, False), "target_bg_low_mmol_l": (60, False, False),
        "target_bg_high_mmol_l": (60, False, False), "isf_mmol_l_per_unit": (20, False, False)})
    carbs, icr, current, low, high, isf = v.values()
    step = ref.value("dose", "rounding_step")["units"]

    def to_step(x):
        return round_to(math.floor(x / step + 0.5) * step, 2)

    carb_dose = carbs / 10 * icr
    formula = ref.value("dose", "formula_carb_dose")["text"]
    base = {"total_carb_g": carbs, "icr_units_per_10g": icr, "carb_dose_units": to_step(carb_dose)}
    if current is None and low is None and high is None:
        return _finish(ref, {**base, "correction_dose_units": 0,
                             "total_qa_dose_units": to_step(carb_dose),
                             "formula_carb_dose": formula})
    if current is None or low is None or high is None:
        raise InputError("To include a correction dose, provide all three of current_bg_mmol_l, "
                         "target_bg_low_mmol_l, and target_bg_high_mmol_l.")
    if low >= high:
        raise InputError("target_bg_low_mmol_l must be less than target_bg_high_mmol_l.")
    supplied = isf is not None
    if not supplied:
        isf = ref.value("dose", "isf_default")["value"]
    midpoint = (low + high) / 2
    raw = (current - midpoint) / isf
    correction = max(0, raw)
    note = "note_correction_floored" if raw < 0 else "note_correction_timing"
    return _finish(ref, {
        **base, "current_bg_mmol_l": current, "target_bg_range_mmol_l": [low, high],
        "target_bg_midpoint_mmol_l": midpoint, "isf_mmol_l_per_unit": isf,
        "isf_source": "supplied" if supplied else "default from stored reference values",
        "correction_dose_units": to_step(correction),
        "total_qa_dose_units": to_step(carb_dose + correction),
        "formula_carb_dose": formula,
        "formula_correction_dose": ref.value("dose", "formula_correction_dose")["text"],
        "note": ref.value("dose", note)["text"]})


def _choice(params, key, allowed):
    value = params.get(key)
    if present(value) and value not in allowed:
        raise InputError(f"'{key}' must be one of: {', '.join(allowed)}")
    return value or None


def foods(params, ref):
    names = {"affects_blood_glucose": "foods_affecting_glucose",
             "does_not_affect_blood_glucose": "foods_not_affecting_glucose"}
    chosen = _choice(params, "list", list(names))
    if chosen:
        return _finish(ref, {chosen: ref.texts(names[chosen])})
    out = {name: ref.texts(topic) for name, topic in names.items()}
    return _finish(ref, {**out, "tips": ref.texts("food_tip")})


def handy_measures(params, ref):
    return _finish(ref, {
        "handy_measures": [{"measure": r["value"].get("measure"), "carb_g": r["value"].get("carb_g")}
                           for r in ref.rows("handy_measure")],
        "weighing_rules_of_thumb": [dict(r["value"]) for r in ref.rows("weighing_rule")]})


def insulin_types(params, ref):
    chosen = _choice(params, "category", ["background", "quick_acting"])

    def background():
        return [r["value"].get("name") for r in ref.rows("background_insulin")]

    def quick():
        return [dict(r["value"]) for r in ref.rows("quick_acting_insulin")]

    timing = ref.value("insulin_timing", "quick_acting")["text"]
    if chosen == "background":
        return _finish(ref, {"background_insulins": background()})
    if chosen == "quick_acting":
        return _finish(ref, {"quick_acting_insulins": quick(), "timing_note": timing})
    return _finish(ref, {"background_insulins": background(), "quick_acting_insulins": quick(),
                         "timing_note": timing})


def dose_adjustment(params, ref):
    names = {"stepwise_approach": "stepwise_step",
             "dose_adjustment_checklist": "adjustment_checklist"}
    chosen = _choice(params, "section", list(names))
    wanted = [chosen] if chosen else list(names)
    return _finish(ref, {name: ref.texts(names[name]) for name in wanted})


def reference_catalog(params, ref):
    section = params.get("section")
    topics = sorted(ref.topics)
    if present(section):
        if section not in ref.topics:
            raise InputError(f"Unknown section '{section[:60]}'. Sections: {', '.join(topics)}")
        columns = ("item_key", "band_min", "band_max", "min_inclusive", "max_inclusive", "value",
                   "unit", "source", "notes")
        return {"section": section,
                "rows": [{c: row.get(c) for c in columns} for row in ref.topics[section]]}
    return {"condition": "carb_counting", "sections": topics,
            "note": "GET /carb-counting/reference?section=<name> returns the rows of one section. "
                    "Rows live in clinical_reference_values and can be edited in Supabase.",
            "counts": {t: len(ref.topics[t]) for t in topics}}


CALCULATORS = {"carbohydrate-content": carbohydrate_content, "insulin-dose": insulin_dose}
LOOKUPS = {"foods": foods, "handy-measures": handy_measures, "insulin-types": insulin_types,
           "dose-adjustment": dose_adjustment, "reference": reference_catalog}
