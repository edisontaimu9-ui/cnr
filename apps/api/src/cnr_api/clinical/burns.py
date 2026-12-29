"""Burn nutrition calculators, ported from chakudya-api (src/burnNutrition.js).

Pure: no I/O. The formulas are here. Every coefficient, band, dose and reference text comes
from clinical_reference_values, condition 'burns'. None of those rows is in this repo.
"""

import json
import math
from decimal import ROUND_HALF_UP, Decimal

from cnr_api.clinical.energy import js, num, present, whole
from cnr_api.clinical.muac import InputError

NOT_LOADED = "Load the private burn seed into clinical_reference_values."


class RefError(Exception):
    pass


def _number_or_none(value):
    return float(value) if present(value) else None


class Reference:
    def __init__(self, rows):
        if not rows:
            raise RefError(f"clinical_reference_values has no burns rows. {NOT_LOADED}")
        self.topics = {}
        for raw in sorted(rows, key=lambda r: float(r.get("sort_order") or 0)):
            value = raw.get("value")
            self.topics.setdefault(raw["topic"], []).append({
                **raw,
                "band_min": _number_or_none(raw.get("band_min")),
                "band_max": _number_or_none(raw.get("band_max")),
                "min_inclusive": raw.get("min_inclusive") is not False,
                "max_inclusive": raw.get("max_inclusive") is True,
                "value": json.loads(value) if isinstance(value, str) else value,
            })

    def rows(self, topic):
        return self.topics.get(topic, [])

    def need(self, topic, key):
        for row in self.rows(topic):
            if row["item_key"] == key:
                return row["value"]
        raise RefError(f"Reference value burns/{topic}/{key} is missing. {NOT_LOADED}")

    def band(self, topic, x, keep=lambda row: True):
        for row in self.rows(topic):
            if keep(row) and _in_band(row, x):
                return row
        return None

    def need_band(self, topic, x, keep=lambda row: True):
        row = self.band(topic, x, keep)
        if row is None:
            raise RefError(f"No row in burns/{topic} covers {js(x)}. Check the band columns in "
                           "clinical_reference_values.")
        return row["value"]


def _in_band(row, x):
    low, high = row["band_min"], row["band_max"]
    if low is not None and not (x >= low if row["min_inclusive"] else x > low):
        return False
    return high is None or (x <= high if row["max_inclusive"] else x < high)


def _flag(value):
    return value in (True, "true", 1, "1", "yes")


def _fixed(value, places):
    """JavaScript's toFixed: halves go away from zero."""
    step = Decimal(1).scaleb(-places)
    return str(Decimal(value).quantize(step, rounding=ROUND_HALF_UP))


def _cents(value):
    return whole(value * 100) / 100


def _read(body, specs):
    """specs: key -> dict(low, high, above, required)."""
    if not isinstance(body, dict):
        raise InputError("Send a JSON object")
    out = []
    for key, spec in specs.items():
        if not present(body.get(key)):
            if spec.get("required"):
                raise InputError(f"'{key}' is required")
            out.append(None)
            continue
        value = num(body[key])
        if not math.isfinite(value):
            raise InputError(f"'{key}' must be a number")
        low, high = spec.get("low"), spec.get("high")
        above = spec.get("above", False)
        if low is not None and (value <= low if above else value < low):
            word = "greater than" if above else "at least"
            raise InputError(f"'{key}' must be {word} {js(low)}")
        if high is not None and value > high:
            raise InputError(f"'{key}' must be at most {js(high)}")
        out.append(value)
    return out


POSITIVE = {"low": 0, "above": True}
NEEDED = {**POSITIVE, "required": True}
FROM_ZERO = {"low": 0}
PERCENT = {"low": 0, "high": 100}
NEEDED_PERCENT = {**PERCENT, "required": True}


def _sex(body):
    sex = body.get("sex")
    if sex not in ("male", "female"):
        raise InputError("'sex' must be 'male' or 'female'")
    return sex


def _finish(ref, data, citation, disclaimer="disclaimer_adult"):
    return {**data, "disclaimer": ref.need("meta", disclaimer)["text"],
            "citation": ref.need("citation", citation)["text"]}


def fluid_resuscitation(body, ref):
    weight, tbsa, since = _read(body, {
        "weight_kg": NEEDED, "tbsa_burned_percent": NEEDED_PERCENT,
        "hours_since_burn": FROM_ZERO})
    p = ref.need("parkland", "formula")
    first, total = p["first_period_hours"], p["total_hours"]
    later = total - first

    total_ml = p["ml_per_kg_per_percent_tbsa"] * weight * tbsa
    first_ml = total_ml * p["first_fraction"]
    next_ml = total_ml * (1 - p["first_fraction"])
    first_rate = first_ml / first
    next_rate = next_ml / later

    notes = []
    if tbsa <= p["indicated_above_tbsa_percent"]:
        notes.append(p["note_below_threshold"])

    remaining = None
    if since is not None:
        if since < first:
            remaining = {
                f"remaining_ml_in_first_{js(first)}h_window": max(0, first_ml - since * first_rate),
                f"hours_remaining_in_first_{js(first)}h_window": first - since,
            }
        elif since < total:
            remaining = {
                f"remaining_ml_in_next_{js(later)}h_window":
                    max(0, next_ml - (since - first) * next_rate),
                f"hours_remaining_in_{js(total)}h_period": total - since,
            }
        else:
            notes.append(p["note_window_elapsed"])

    return _finish(ref, {
        f"total_{js(total)}h_ml": whole(total_ml),
        f"first_{js(first)}h_ml": whole(first_ml),
        f"first_{js(first)}h_rate_ml_per_hr": whole(first_rate),
        f"next_{js(later)}h_ml": whole(next_ml),
        f"next_{js(later)}h_rate_ml_per_hr": whole(next_rate),
        **({"remaining": remaining} if remaining else {}),
        "formula": p["formula_text"],
        "notes": notes,
    }, "parkland")


def energy(body, ref):
    weight, height, age, tbsa, intake, temp, days = _read(body, {
        "weight_kg": NEEDED, "height_cm": NEEDED,
        "age_years": {**FROM_ZERO, "required": True}, "tbsa_burned_percent": PERCENT,
        "kcal_intake_past_24h": FROM_ZERO, "body_temp_c": {}, "days_post_burn": FROM_ZERO})
    sex = _sex(body)

    if age < ref.need("population", "adult_from_age_years")["years"]:
        v = ref.need_band("schofield_weight_only", age, lambda r: r["value"]["sex"] == sex)
        return _finish(ref, {
            "population": "pediatric",
            "age_band": v["age_band"],
            "estimated_kcal_per_day": whole(v["slope"] * weight + v["intercept"]),
            "formula": f"Schofield (weight-only, {v['age_band']}): {v['formula']}",
            "note": ref.need("pediatric_equations", "pediatric_note")["text"],
        }, "energy_pediatric")

    wanted = (("tbsa_burned_percent", tbsa), ("kcal_intake_past_24h", intake),
              ("body_temp_c", temp), ("days_post_burn", days))
    missing = [name for name, value in wanted if value is None]
    if missing:
        raise InputError(f"Adult (Toronto equation) requires: {', '.join(missing)}.")

    hb = ref.need("toronto", f"harris_benedict_{sex}")
    basal = hb["const"] + hb["weight"] * weight + hb["height"] * height + hb["age"] * age
    t = ref.need("toronto", "equation")
    ree = (t["intercept"] + t["tbsa"] * tbsa + t["kcal_intake_past_24h"] * intake
           + t["harris_benedict"] * basal + t["body_temp_c"] * temp + t["days_post_burn"] * days)
    rapid = ref.need("toronto", "reference_rapid_formula")
    curreri = ref.need("toronto", "reference_curreri")
    curreri_kcal = curreri["kcal_per_kg"] * weight + curreri["kcal_per_percent_tbsa"] * tbsa

    return _finish(ref, {
        "population": "adult",
        "harris_benedict_basal_kcal": whole(basal),
        "toronto_ree_kcal": whole(ree),
        "formula": t["formula_text"],
        "reference_only_rapid_formula_kcal_range": {
            "low": rapid["kcal_per_kg_low"] * weight,
            "high": rapid["kcal_per_kg_high"] * weight, "note": rapid["note"]},
        "reference_only_curreri_kcal": {
            "value": whole(curreri_kcal), "formula": curreri["formula_text"],
            "note": curreri["note"]},
        "note": t["note"],
    }, "energy_adult")


def protein(body, ref):
    tbsa, weight = _read(body, {"tbsa_burned_percent": NEEDED_PERCENT, "weight_kg": POSITIVE})

    def totals(span):
        if weight is None:
            return {}
        return {"total_grams_per_day_range": {k: whole(v * weight) for k, v in span.items()}}

    if _flag(body.get("is_pediatric")):
        p = ref.need("protein_pediatric", "range")
        span = {"low": p["low"], "high": p["high"]}
        return _finish(ref, {"protein_g_per_kg_per_day_range": span, **totals(span),
                             "note": p["note"]}, "protein_pediatric")

    b = ref.need_band("protein_adult_by_tbsa", tbsa)
    span = {"low": b["low"], "high": b["high"]}
    general = ref.need("protein_adult_general", "range")
    return _finish(ref, {
        "burn_size_band_percent": b["band_label"],
        "protein_g_per_kg_per_day_range": span,
        **totals(span),
        "non_protein_calorie_to_nitrogen_ratio": b["npc_n_ratio"],
        "general_adult_range_g_per_kg_per_day": {
            "low": general["low"], "high": general["high"]},
        "adequacy_can_be_evaluated_by": ref.need("protein_adequacy", "indicators")["items"],
    }, "protein_adult")


def nitrogen_balance(body, ref):
    intake, uun, wound, weight = _read(body, {
        "protein_intake_g": {**FROM_ZERO, "required": True},
        "uun_g": {**FROM_ZERO, "required": True},
        "open_wound_percent": PERCENT, "weight_kg": POSITIVE})
    f = ref.need("nitrogen_balance", "formula")
    balance = intake / f["protein_to_nitrogen_divisor"] - uun / f["uun_divisor"] + f["constant_g"]

    loss = {}
    if wound is not None:
        b = ref.need_band("nitrogen_loss_burned_tissue", wound,
                          lambda r: r["item_key"].startswith("open_"))
        total = {} if weight is None else {
            "total_g_per_day": _cents(b["g_n_per_kg_per_day"] * weight)}
        loss["estimated_burned_tissue_nitrogen_loss"] = {
            "band": b["band_label"],
            "g_nitrogen_per_kg_per_day": b["g_n_per_kg_per_day"],
            **total,
            "note": ref.need("nitrogen_loss_burned_tissue", "note")["text"],
        }
    state = ("positive (anabolic)" if balance > 0
             else "negative (catabolic)" if balance < 0 else "neutral")
    return _finish(ref, {
        "nitrogen_balance_g_per_day": _cents(balance),
        "interpretation": state,
        "formula": f["formula_text"],
        **loss,
    }, "nitrogen_balance")


def micronutrients(body, ref):
    tbsa, bmi, age, _ = _read(body, {
        "tbsa_burned_percent": NEEDED_PERCENT, "bmi": POSITIVE, "age_years": FROM_ZERO,
        "open_wound_percent": PERCENT})
    g = ref.need("micronutrients", "guidance")
    limit = ref.need("micronutrients", "vitamin_a_half_dose_criteria")
    half = ((bmi is not None and bmi < limit["bmi_below"])
            or (age is not None and age < limit["age_below_years"])
            or _flag(body.get("chronically_malnourished")))
    duration = ref.need_band("micronutrients", tbsa,
                             lambda r: r["item_key"].startswith("trace_duration_"))["duration"]
    a, trace = g["vitamin_a"], g["trace_elements"]
    return _finish(ref, {
        "multivitamin": g["multivitamin"],
        "vitamin_a": {
            "standard_dose": a["standard_dose"],
            "half_dose_and_discontinue_recommended": half,
            "half_dose_criteria": a["half_dose_criteria"],
            "discontinue_when": a["discontinue_when"],
            "caution": a["caution"],
        },
        "vitamin_c": g["vitamin_c"],
        "vitamin_d": g["vitamin_d"],
        "vitamin_e": g["vitamin_e"],
        "trace_elements_iv_repletion": {
            "duration_by_burn_size": duration,
            "duration_table": trace["duration_table"],
            "max_daily_iv_intake_vs_rda": trace["max_daily_iv_intake_vs_rda"],
            "note": trace["note"],
        },
    }, "micronutrients")


def glycemic_targets(body, ref):
    weight, total = _read(body, {"weight_kg": POSITIVE, "total_energy_kcal_per_day": POSITIVE})
    t = ref.need("glycemic", "targets")
    ceiling, span = {}, {}
    if weight is not None:
        rate = t["max_rate_mg_per_kg_per_min"]
        ceiling["max_g_per_day"] = whole(rate * weight * (t["minutes_per_day"] / 1000))
    if total is not None:
        span["kcal_per_day_range"] = {
            "low": whole(total * (t["percent_energy_low"] / 100)),
            "high": whole(total * (t["percent_energy_high"] / 100))}
    return _finish(ref, {
        "carbohydrate_delivery": {
            "percent_of_total_energy": {
                "low": t["percent_energy_low"], "high": t["percent_energy_high"]},
            "max_rate_mg_per_kg_per_min": t["max_rate_mg_per_kg_per_min"],
            **ceiling,
            "standard_adult_reference_g_per_kg_per_day": t["standard_adult_g_per_day"],
            **span,
            "note": t["carbohydrate_note"],
        },
        "blood_glucose_target": {
            "mmol_per_l": {
                "low": t["glucose_mmol_per_l_low"], "high": t["glucose_mmol_per_l_high"]},
            "mg_per_dl_equivalent": {
                "low": t["glucose_mg_per_dl_low"], "high": t["glucose_mg_per_dl_high"]},
            "method": t["glucose_method"],
            "note": t["glucose_note"],
        },
    }, "glycemic")


def maintenance_fluid(body, ref):
    (weight,) = _read(body, {"weight_kg": NEEDED})
    tier = ref.need_band("holliday_segar", weight, lambda r: r["item_key"].startswith("tier_"))
    over = weight - tier["over_kg"]
    daily = tier["base_ml"] + tier["ml_per_kg"] * over
    breakdown = tier["breakdown"].replace("{kg}", js(weight), 1).replace("{over}", js(over), 1)
    return _finish(ref, {
        "daily_maintenance_ml": whole(daily),
        "hourly_rate_ml_per_hr": whole(daily / 24 * 10) / 10,
        "breakdown": breakdown,
        "note": ref.need("holliday_segar", "note")["text"],
    }, "maintenance_fluid", "disclaimer_pediatric")


def indirect_calorimetry(body, ref):
    weir = ref.need("indirect_calorimetry", "weir")
    activity = ref.need("indirect_calorimetry", "activity_factor")
    daytime = ref.need("indirect_calorimetry", "daytime_variability")
    vo2, vco2, variability, tbsa = _read(body, {
        "vo2_ml_per_min": NEEDED, "vco2_ml_per_min": NEEDED,
        "daytime_variability_percent": {
            "low": daytime["min_percent"], "high": daytime["max_percent"]},
        "tbsa_burned_percent": PERCENT})
    ree = weir["multiplier"] * (weir["vo2_coef"] * vo2 + weir["vco2_coef"] * vco2)

    result = {"measured_ree_kcal_per_day": whole(ree), "formula": weir["formula_text"]}
    if _flag(body.get("apply_activity_factor")):
        result["total_energy_expenditure_kcal_per_day"] = whole(ree * activity["factor"])
        result["activity_factor_note"] = activity["note"]
    if variability is not None:
        result["daytime_adjusted_ree_kcal_per_day"] = whole(ree * (1 + variability / 100))
    if tbsa is not None:
        result["tbsa_context"] = ref.need_band(
            "indirect_calorimetry", tbsa,
            lambda r: r["item_key"].startswith("tbsa_context_"))["text"]
    return _finish(ref, result, "indirect_calorimetry", "disclaimer_pediatric")


def pediatric_equations(body, ref):
    age, weight, tbsa = _read(body, {
        "age_years": {**FROM_ZERO, "required": True}, "weight_kg": NEEDED,
        "tbsa_burned_percent": PERCENT})
    sex = _sex(body)
    results, skipped = [], []

    def add(name, band, kcal, formula):
        results.append({"equation": name, "age_band": band, "kcal_per_day": whole(kcal),
                        "formula": formula})

    if tbsa is None:
        skipped += [f"{name} (needs tbsa_burned_percent)"
                    for name in ("Curreri Junior", "Galveston", "Mayes")]
    else:
        found = ref.band("curreri_junior", age)
        if found:
            v = found["value"]
            rda, k = v["rda_kcal_per_kg"] * weight, v["kcal_per_percent_tbsa"]
            add("Curreri Junior", v["age_band"], rda + k * tbsa,
                f"RDA({_fixed(rda, 0)}) + ({js(k)} x %TBSA burned)")
        else:
            skipped.append("Curreri Junior (age >15y, outside source's RDA table)")

        g = ref.need("galveston", "bsa_formula")
        bsa = ((g["weight_coef"] * weight + g["constant"])
               / (g["weight_denominator_constant"] + weight))
        burned = bsa * (tbsa / 100)
        v = ref.need_band("galveston", age, lambda r: r["item_key"] != "bsa_formula")
        total_k, burned_k = v["bsa_kcal_per_m2"], v["burned_bsa_kcal_per_m2"]
        add("Galveston", v["age_band"], total_k * bsa + burned_k * burned,
            f"({js(total_k)} x BSA[{_fixed(bsa, 2)}m2]) + "
            f"({js(burned_k)} x burned BSA[{_fixed(burned, 2)}m2])")

        found = ref.band("mayes", age)
        if found:
            m = found["value"]
            add("Mayes", m["age_band"],
                m["constant"] + m["weight"] * weight + m["tbsa"] * tbsa,
                f"{js(m['constant'])} + ({js(m['weight'])} x weight_kg) + "
                f"({js(m['tbsa'])} x %TBSA burned)")
        else:
            skipped.append("Mayes (age >10y, outside source's table)")

    for topic, name in (("schofield_weight_only", "Schofield (weight-only)"),
                        ("who_weight_only", "WHO")):
        found = ref.band(topic, age, lambda r: r["value"]["sex"] == sex)
        if found:
            v = found["value"]
            add(name, v["age_band"], v["slope"] * weight + v["intercept"], v["formula"])

    return _finish(ref, {
        "equations": results,
        "skipped_or_out_of_range": skipped,
        "warning": ref.need("pediatric_equations", "warning")["text"],
    }, "pediatric_equations", "disclaimer_pediatric")


def pharmacology(body, ref):
    (weight,) = _read(body, {"weight_kg": POSITIVE})
    out = {}
    for row in ref.rows("pharmacology"):
        entry = row["value"]
        scaling = entry.get("scaling")
        drug = {}
        for key, value in entry["fields"].items():
            drug[key] = value
            if not scaling or scaling["after"] != key or weight is None:
                continue
            if "per_kg_low" in scaling:
                drug[scaling["field"]] = {
                    "low": _cents(scaling["per_kg_low"] * weight),
                    "high": _cents(scaling["per_kg_high"] * weight)}
            else:
                drug[scaling["field"]] = _cents(scaling["per_kg"] * weight)
        out[entry["output_key"]] = drug
    if not out:
        raise RefError("burns/pharmacology has no rows in clinical_reference_values.")
    return _finish(ref, out, "pharmacology", "disclaimer_pediatric")


CALCULATORS = {
    "fluid-resuscitation": fluid_resuscitation,
    "energy": energy,
    "protein": protein,
    "nitrogen-balance": nitrogen_balance,
    "micronutrients": micronutrients,
    "glycemic-targets": glycemic_targets,
    "maintenance-fluid": maintenance_fluid,
    "indirect-calorimetry": indirect_calorimetry,
    "pediatric-equations": pediatric_equations,
    "pharmacology": pharmacology,
}

_PUBLIC = ("item_key", "band_min", "band_max", "min_inclusive", "max_inclusive", "value")


def reference_catalog(ref, section=None):
    topics = sorted(ref.topics)
    if present(section):
        if section not in ref.topics:
            raise InputError(f"Unknown section '{section}'. Sections: {', '.join(topics)}")
        rows = [{**{k: r[k] for k in _PUBLIC}, "unit": r.get("unit"), "source": r.get("source"),
                 "notes": r.get("notes")} for r in ref.topics[section]]
        return {"section": section, "rows": rows}
    return {
        "condition": "burns",
        "sections": topics,
        "note": ("GET /burns/reference?section=<name> returns the rows of one section. Rows live "
                 "in clinical_reference_values and can be edited in the database."),
        "counts": {t: len(ref.topics[t]) for t in topics},
    }
