"""Paediatric energy, protein and maintenance fluid. A straight port of the old API's paediatric.js.

Estimates only: a dietitian should review a sick child's targets.
"""

import math
import re

from cnr_api.clinical import energy as adult
from cnr_api.clinical import muac
from cnr_api.clinical.growth import rnd
from cnr_api.clinical.muac import InputError

MAX_MONTHS = 216  # 18 years

SOURCES = {
    "holliday_segar": "Holliday MA, Segar WE. Pediatrics 1957 (maintenance fluid by body weight)",
    "iom_protein": "Institute of Medicine Dietary Reference Intakes, protein RDA/AI for healthy "
    "growth (2005)",
    "aspen_protein": "ASPEN guidance for sick children (protein dose)",
}
# (label, from month, up to but not including, g/kg/day, type) - IOM, healthy growth
PROTEIN_RDA = (
    ("1-6 months", 0, 6, 1.52, "AI"),
    ("6-12 months", 6, 12, 1.5, "RDA"),
    ("1-3 years", 12, 48, 1.1, "RDA"),
    ("4-13 years", 48, 168, 0.95, "RDA"),
    ("14-18 years", 168, 217, 0.85, "RDA"),
)
# (label, from month, up to but not including, min, max) - ASPEN, sick child
PROTEIN_SICK = (
    ("0-2 years", 0, 24, 3, 3),
    ("2-13 years", 24, 156, 1.5, 2),
    ("13-18 years", 156, 217, 1.5, 1.5),
)
SEXES = {"male": "male", "m": "male", "man": "male", "men": "male", "boy": "male", "boys": "male",
         "female": "female", "f": "female", "woman": "female", "women": "female",
         "girl": "female", "girls": "female"}


def num(value):
    """A JSON value as a number, or NaN, as the old API read it."""
    if value is None or value == "":
        return float("nan")
    if isinstance(value, (bool, int, float)):
        return float(value)
    return muac._number(value) if isinstance(value, str) else float("nan")


def given(body, name):
    return body.get(name) is not None and body.get(name) != ""


def check_object(body):
    if not isinstance(body, dict):
        raise InputError("Body must be a JSON object")


def parse_child(body, weight_required=True):
    """Returns (sex, age_months, weight_kg, height_cm or None)."""
    check_object(body)
    sex = SEXES.get(str(body.get("sex") or "").strip().lower())
    if not sex:
        raise InputError("'sex' is required: male or female (boy or girl)")
    if given(body, "age_months"):
        age = num(body["age_months"])
        if not 0 <= age <= MAX_MONTHS:
            raise InputError("'age_months' must be 0-216 (birth to 18 years)")
    elif given(body, "age_years"):
        years = num(body["age_years"])
        if not 0 <= years <= 18:
            raise InputError("'age_years' must be 0-18")
        age = years * 12
    else:
        raise InputError("'age_months' (or 'age_years') is required")
    if given(body, "weight_kg"):
        weight = num(body["weight_kg"])
    elif given(body, "weight_g"):
        weight = num(body["weight_g"]) / 1000
    elif weight_required:
        raise InputError("'weight_kg' (or 'weight_g') is required")
    else:
        weight = None
    if weight is not None and not 0.3 <= weight <= 150:
        raise InputError("weight must be 0.3-150 kg. Check you did not pass grams as weight_kg")
    height = None
    if given(body, "height_cm"):
        height = num(body["height_cm"])
        if not 25 <= height <= 220:
            raise InputError("'height_cm' (length for under 2 years) must be 25-220")
    return sex, age, weight, height


def in_band(bands, age):
    return next(b for b in bands if b[1] <= age < b[2])


def protein(body):
    check_object(body)
    body = {"sex": "male", **body}  # protein does not depend on sex
    _, age, weight, _ = parse_child(body)
    status = "sick" if body.get("clinical_status") == "sick" else "healthy"
    if body.get("clinical_status") not in (None, "healthy", "sick"):
        raise InputError("'clinical_status' must be healthy or sick")

    rda_label, _, _, rda, rda_type = in_band(PROTEIN_RDA, age)
    sick_label, _, _, low, high = in_band(PROTEIN_SICK, age)
    healthy = {"band": rda_label, "type": rda_type, "g_per_kg_day": rda,
               "g_per_day": rnd(rda * weight, 1), "source": SOURCES["iom_protein"]}
    sick = {"band": sick_label, "g_per_kg_day": {"min": low, "max": high},
            "g_per_day": {"min": rnd(low * weight, 1), "max": rnd(high * weight, 1)},
            "source": SOURCES["aspen_protein"]}
    notes = []
    if age < 1:
        notes.append("The IOM infant value (AI 1.52 g/kg/day) covers 0-6 months. It is applied "
                     "from birth.")
    notes.append("Protein targets for the sick child assume adequate energy is also given. In "
                 "kidney or liver disease the dose is adjusted by the clinical team.")

    check = None
    kcal = num(body.get("energy_kcal"))
    if 0 < kcal < float("inf"):
        grams = (low + high) / 2 * weight if status == "sick" else rda * weight
        percent = rnd(grams * 4 / kcal * 100, 1)
        amdr = [7, 16] if age < 12 else [5, 20] if age < 48 else [10, 30]
        check = {"protein_g_used": rnd(grams, 1), "percent_of_energy": percent,
                 "amdr_percent": amdr, "within_amdr": amdr[0] <= percent <= amdr[1],
                 "note": "Uses the middle of the sick-child range." if status == "sick" else None}

    chosen = sick if status == "sick" else healthy
    return {
        "inputs_used": {"age_months": rnd(age, 1), "weight_kg": weight, "clinical_status": status},
        "healthy_child": healthy,
        "sick_child": sick,
        "recommended": {"basis": f"{status}_child", "g_per_kg_day": chosen["g_per_kg_day"],
                        "g_per_day": chosen["g_per_day"]},
        "protein_vs_energy": check,
        "notes": notes,
        "sources": [SOURCES["iom_protein"], SOURCES["aspen_protein"]],
    }


def maintenance_fluid(weight):
    """Returns (min, max, standard, formula) in mL/day."""
    if weight <= 10:
        return (100 * weight, 150 * weight, 100 * weight,
                "0-10 kg: 100-150 mL/kg/day (Holliday-Segar 100 mL/kg)")
    if weight <= 20:
        volume = 1000 + 50 * (weight - 10)
        return (volume, volume, volume,
                "11-20 kg: 1000 mL + 50 mL for each kg above 10 kg")
    volume = 1500 + 20 * (weight - 20)
    return (volume, volume, volume,
            "Above 20 kg: 1500 mL + 20 mL for each kg above 20 kg")


def fluid(body):
    check_object(body)
    weight = num(body.get("weight_kg"))
    if math.isnan(weight) and body.get("weight_g") is not None:
        weight = num(body["weight_g"]) / 1000
    if not 0.3 <= weight <= 150:
        raise InputError("'weight_kg' is required (0.3-150)")
    low, high, standard, formula = maintenance_fluid(weight)
    notes = []
    if standard > 2400:
        notes.append("This is above 2400 mL/day, the usual upper limit used for large children "
                     "and adults. Check the local protocol.")
    notes.append("Maintenance fluid for a child with normal losses. Fever, vomiting, diarrhoea, "
                 "burns, heart, kidney or brain conditions change the need. Fluid from feeds "
                 "counts toward the total.")
    values = {"min": low, "max": high, "standard": standard}
    return {
        "weight_kg": weight,
        "formula": formula,
        "daily_ml": {k: int(rnd(v, 0)) for k, v in values.items()},
        "ml_per_kg_day": {k: rnd(v / weight, 1) for k, v in values.items()},
        "ml_per_hour": {k: rnd(v / 24, 1) for k, v in values.items()},
        "notes": notes,
        "sources": [SOURCES["holliday_segar"]],
    }


# ── energy ───────────────────────────────────────────────────────────────────

SOURCES |= {
    "schofield": "Schofield WN. Hum Nutr Clin Nutr 1985 (basal metabolic rate, weight and height "
    "equations)",
    "who_1985": "WHO Technical Report Series 724, 1985 (basal metabolic rate from weight)",
    "dri_fao_2004": "FAO Human Energy Requirements, Food and Nutrition Technical Report Series 1, "
    "2004 (total energy expenditure, kcal/kg/day)",
    "iom_eer": "Institute of Medicine Dietary Reference Intakes, estimated energy requirement "
    "(2005/2006)",
    "iom_amdr": "Institute of Medicine Dietary Reference Intakes, acceptable macronutrient "
    "distribution ranges (2005)",
}
# key: (label, min, max)
ACTIVITY_LEVELS = {
    "confined_to_bed": ("Confined to bed", 1, 1.1),
    "light": ("Light activity", 1.3, 1.5),
    "moderate": ("Moderate activity", 1.5, 1.85),
    "vigorous": ("High or vigorous activity", 1.8, 2.15),
}
STRESS_CONDITIONS = {
    "starvation": ("Starvation", 0.7, 0.85),
    "surgery": ("Surgery", 1.05, 1.5),
    "infection_sepsis": ("Infection / sepsis", 1.2, 1.6),
    "closed_head_injury": ("Closed head injury", 1.3, 1.3),
    "trauma": ("Trauma", 1.1, 1.8),
    "burn": ("Burn", 1.5, 2.5),
    "growth_failure": ("Growth failure", 1.5, 2),
}
# (from year, to year, {sex: coefficients})
SCHOFIELD = (
    (0, 3, {"male": (0.167, 15.174, -617.6), "female": (16.252, 10.232, -413.5)}),
    (3, 10, {"male": (19.59, 1.303, 414.9), "female": (16.969, 1.618, 371.2)}),
    (10, 18.0001, {"male": (16.25, 1.372, 515.5), "female": (8.365, 4.65, 200)}),
)
WHO_1985 = (
    (0, 3, {"male": (60.9, -54), "female": (61, -51)}),
    (3, 10, {"male": (22.7, 495), "female": (22.5, 499)}),
    (10, 18.0001, {"male": (17.5, 651), "female": (12.2, 746)}),
)
# kcal/kg/day as (female, male): completed months 0-11, then completed years 1-17
TEE_MONTHS = ((107, 113), (101, 104), (94, 95), (84, 82), (83, 81), (82, 81), (78, 79), (78, 79),
              (78, 79), (79, 80), (79, 80), (79, 81))
TEE_YEARS = ((80, 82), (81, 84), (77, 80), (74, 77), (72, 75), (69, 73), (67, 71), (64, 69),
             (61, 67), (58, 65), (55, 62), (52, 60), (49, 58), (47, 56), (45, 53), (44, 52),
             (44, 50))


def factor(body, number_key, low, high, level_key, table, position_key):
    """An activity or stress factor, from a number or a named range."""
    if given(body, number_key):
        value = num(body[number_key])
        if not low <= value <= high:
            raise InputError(f"'{number_key}' must be a number {low}-{high}")
        kind = "Activity" if number_key == "activity_factor" else "Stress"
        return {"id": "custom", "label": f"{kind} factor supplied", "min": value, "max": value,
                "value": value}
    if not given(body, level_key):
        return None
    key = body[level_key]
    if not isinstance(key, str) or key not in table:
        raise InputError(f"'{level_key}' must be one of: {', '.join(table)}")
    label, bottom, top = table[key]
    fraction, where = adult.position(body.get(position_key), position_key)
    return {"id": key, "label": label, "min": bottom, "max": top, "position": where,
            "value": rnd(bottom + fraction * (top - bottom), 3)}


def band_for(bands, years):
    start, end, coefficients = next(b for b in bands if b[0] <= years < b[1])
    return coefficients, f"{start}-{min(end, 18):g} years"


def dri_fao(sex, age_months):
    column = 0 if sex == "female" else 1
    if age_months < 12:
        month = int(age_months)
        return TEE_MONTHS[month][column], f"{month}-{month + 1} months"
    year = int(age_months // 12)
    if year >= 18:
        return None
    return TEE_YEARS[year - 1][column], f"{year}-{year + 1} years"


def macro_grams(kcal, age_months):
    if age_months < 12:
        label, shares = "Full-term infant (0-12 months)", ([35, 65], [30, 55], [7, 16])
    elif age_months < 48:
        label, shares = "1-3 years", ([45, 65], [30, 40], [5, 20])
    else:
        label, shares = "4-18 years", ([45, 65], [25, 35], [10, 30])
    percent = dict(zip(("carbohydrate", "fat", "protein"), shares, strict=True))
    per_gram = {"carbohydrate": 4, "fat": 9, "protein": 4}
    grams = {
        name: {"min": rnd(kcal * low / 100 / per_gram[name], 0),
               "max": rnd(kcal * high / 100 / per_gram[name], 0)}
        for name, (low, high) in percent.items()
    }
    return {"reference": label, "source": SOURCES["iom_amdr"], "percent_of_energy": percent,
            "grams_per_day": grams}


def whole(value):
    return int(rnd(value, 0))


def energy(body):
    sex, age, weight, height = parse_child(body)
    years = age / 12
    warnings, notes = [], []
    activity = factor(body, "activity_factor", 0.8, 2.5, "activity_level", ACTIVITY_LEVELS,
                      "activity_position")
    stress = factor(body, "stress_factor", 0.5, 3, "stress_condition", STRESS_CONDITIONS,
                    "stress_position")

    bmrs = []
    if height is not None:
        coefficients, label = band_for(SCHOFIELD, years)
        per_kg, per_cm, constant = coefficients[sex]
        bmrs.append({"id": "schofield_1985", "label": "Schofield (1985), weight and height",
                     "kcal": per_kg * weight + per_cm * height + constant, "band": label,
                     "source": SOURCES["schofield"]})
    else:
        notes.append("Add height_cm (length under 2 years) for the Schofield equation.")
    coefficients, label = band_for(WHO_1985, years)
    per_kg, constant = coefficients[sex]
    bmrs.append({"id": "who_1985", "label": "WHO (1985), weight only",
                 "kcal": per_kg * weight + constant, "band": label,
                 "source": SOURCES["who_1985"]})

    def total(bmr):
        def times(key):
            return bmr * (activity[key] if activity else 1) * (stress[key] if stress else 1)

        return {"low": whole(times("min")), "selected": whole(times("value")),
                "high": whole(times("max"))}

    estimates = []
    for bmr in bmrs:
        item = {"id": bmr["id"], "label": bmr["label"], "source": bmr["source"],
                "age_band": bmr["band"], "bmr_kcal": whole(bmr["kcal"])}
        if activity or stress:
            steps = [f"BMR {whole(bmr['kcal'])}"]
            steps += [f"x {adult.js(f['value'])} ({f['label']})" for f in (activity, stress) if f]
            item |= {"tee_kcal": total(bmr["kcal"]), "steps": steps}
        estimates.append(item)
    if not activity and not stress:
        notes.append("Add activity_level (or activity_factor) and/or stress_condition (or "
                     "stress_factor) to turn the BMR into a total energy estimate.")
    if activity and stress:
        warnings.append("Both an activity factor and a stress factor were applied. In hospital "
                        "many teams use one or the other. Check which fits the child.")

    fao = None
    found = dri_fao(sex, age)
    if found:
        per_kg, label = found
        fao = {"id": "dri_fao_2004", "label": "DRI/FAO (2004) total energy expenditure by age",
               "kcal_per_kg_day": per_kg, "age_band": label, "kcal": whole(per_kg * weight),
               "source": SOURCES["dri_fao_2004"]}

    iom = None
    engine_input = {"sex": sex, "age_months": math.floor(age), "weight_kg": weight}
    if height is not None:
        engine_input["height_cm"] = height
    for name in ("pal_category", "bmi_for_age_percentile"):
        if given(body, name):
            engine_input[name] = body[name]
    try:
        result = adult.requirements(engine_input)
    except InputError:
        if age >= 36:
            notes.append("The IOM EER needs height_cm and pal_category (sedentary, low_active, "
                         "active, very_active) from 3 years.")
    else:
        first = next((e for e in result["estimates"] if e["id"].startswith(("eer_", "tee_"))),
                     None)
        if first:
            iom = {k: first[k] for k in ("id", "label", "kcal", "kind", "steps") if k in first}
            iom["source"] = SOURCES["iom_eer"]
        notes += [n for n in result["notes"]
                  if re.search("PAL|height_cm is needed|No PAL", n)]
        warnings += result["warnings"]

    recommended = None
    if activity or stress:
        chosen = total(bmrs[0]["kcal"])
        recommended = {"id": bmrs[0]["id"], "kcal": chosen["selected"],
                       "range_kcal": [chosen["low"], chosen["high"]],
                       "reason": "Activity and/or stress factors were supplied, so the BMR-based "
                       "estimate is used. The IOM and DRI/FAO values describe healthy children."}
    elif iom:
        recommended = {"id": iom["id"], "kcal": iom["kcal"],
                       "reason": "Healthy-child estimate from the IOM EER."}
    elif fao:
        recommended = {"id": fao["id"], "kcal": fao["kcal"],
                       "reason": "Healthy-child estimate from the DRI/FAO energy table "
                       "(kcal/kg/day x weight)."}
    if iom and fao and abs(iom["kcal"] - fao["kcal"]) / max(iom["kcal"], fao["kcal"]) > 0.2:
        warnings.append(f"The IOM EER ({iom['kcal']} kcal) and the DRI/FAO table ({fao['kcal']} "
                        "kcal) differ by more than 20%. Check the weight, height and activity "
                        "level.")
    return {
        "inputs_used": {"sex": sex, "age_months": rnd(age, 1), "weight_kg": weight,
                        "height_cm": height},
        "bmr_estimates": estimates,
        "activity_factor": activity,
        "stress_factor": stress,
        "dri_fao_2004": fao,
        "iom_eer": iom,
        "recommended": recommended,
        "macronutrient_distribution": macro_grams(recommended["kcal"], age)
        if recommended else None,
        "warnings": warnings,
        "notes": notes,
        "sources": [SOURCES[k] for k in ("schofield", "who_1985", "dri_fao_2004", "iom_eer")],
        "disclaimer": "Estimates. Re-assess against weight gain and clinical course. A dietitian "
        "should review a sick child's targets.",
    }


# ── preterm ──────────────────────────────────────────────────────────────────

SOURCES |= {
    "aspen_handbook": "ASPEN Pediatric and Neonatal Nutrition Support Handbook, 3rd ed. (2024)",
    "preterm": "ESPGHAN (European Society for Paediatric Gastroenterology, Hepatology and "
    "Nutrition) preterm enteral nutrition guidelines",
    "catch_up": "Standard clinical catch-up growth method: requirement for weight-age x ideal "
    "weight for length/height / actual weight",
}
# (label, upper weight in g, upper weight included, protein min, max) g/kg/day
PRETERM_BANDS = (
    ("Birth/current weight < 1000 g", 1000, False, 3.5, 4.5),
    ("1000-1500 g", 1500, True, 3.5, 4.5),
    ("1500-2000 g", 2000, True, 3, 4),
    ("2000-2500 g", 2500, True, 2.5, 3.5),
    ("> 2500 g", math.inf, True, 2, 2.5),
)


def monitoring(values):
    """Weight loss, regain and growth rates against the preterm targets."""
    def read(*names):
        found = [num(values.get(name)) for name in names] if isinstance(values, dict) else []
        return found if found and all(math.isfinite(v) for v in found) else None

    out = {}
    if (found := read("birth_weight_g", "nadir_weight_g")) and found[0] > 0:
        birth, nadir = found
        loss = rnd((birth - nadir) / birth * 100, 1)
        out["initial_weight_loss"] = {"percent": loss, "limit_percent": 15,
                                      "status": "within_limit" if loss <= 15 else "above_limit"}
    if found := read("days_to_regain_birth_weight"):
        out["regain_birth_weight"] = {"days": found[0], "expected_days": {"min": 10, "max": 14},
                                      "status": "on_time" if found[0] <= 14 else "late"}
    span = read("days")
    days = span[0] if span and span[0] > 0 else None
    if days and (found := read("weight_g_start", "weight_g_end")) and found[0] > 0:
        start, end = found
        rate = rnd((end - start) / days / ((start + end) / 2 / 1000), 1)
        status = "below_target" if rate < 15 else "above_target" if rate > 20 else "within_target"
        out["weight_gain"] = {"g_per_kg_day": rate, "target": {"min": 15, "max": 20},
                              "g_per_day": rnd((end - start) / days, 1), "status": status,
                              "basis": "Uses the average of the start and end weight."}
    if days and (found := read("length_cm_start", "length_cm_end")):
        weekly = rnd((found[1] - found[0]) / days * 7, 2)
        out["length"] = {"cm_per_week": weekly, "target": "more than 1 cm/week",
                         "status": "meets_target" if weekly > 1 else "below_target"}
    if days and (found := read("hc_cm_start", "hc_cm_end")):
        weekly = rnd((found[1] - found[0]) / days * 7, 2)
        status = ("below_target" if weekly < 0.8
                  else "above_target" if weekly > 1 else "within_target")
        out["head_circumference"] = {"cm_per_week": weekly, "target": {"min": 0.8, "max": 1},
                                     "status": status}
    if not out:
        raise InputError("'monitoring' had no complete set of values. See GET "
                         "/paediatric/reference?section=preterm")
    return out


def preterm(body):
    check_object(body)
    grams = num(body.get("weight_g"))
    if math.isnan(grams) and body.get("weight_kg") is not None:
        grams = num(body["weight_kg"]) * 1000
    if not 300 <= grams <= 6000:
        raise InputError("'weight_g' is required: the birth or current weight in grams (300-6000)")
    kg = grams / 1000
    label, _, _, low, high = next(
        b for b in PRETERM_BANDS if (grams <= b[1] if b[2] else grams < b[1]))
    data = {
        "weight_g": grams,
        "requirements": {
            "fluid": {"ml_per_kg_day": {"min": 120, "max": 200},
                      "ml_per_day": {"min": whole(120 * kg), "max": whole(200 * kg)}},
            "energy": {"kcal_per_kg_day": {"min": 110, "max": 130},
                       "kcal_per_day": {"min": whole(110 * kg), "max": whole(130 * kg)}},
            "protein": {"band": label, "g_per_kg_day": {"min": low, "max": high},
                        "g_per_day": {"min": rnd(low * kg, 1), "max": rnd(high * kg, 1)}},
        },
        "protein_energy_ratio": {
            "protein_kcal_percent_at_mid": rnd((low + high) / 2 * 4 / 120 * 100, 1)},
        "monitoring_targets": {
            "initial_weight_loss": "Up to 15% of birth weight, regained within 10-14 days",
            "weight": "Daily, gain 15-20 g/kg/day",
            "length": "Weekly, more than 1 cm/week",
            "head_circumference": "Weekly, 0.8-1 cm/week",
        },
        "notes": [("Enteral requirements. Parenteral nutrition and fortifier choices follow the "
                  "unit's protocol. Plot growth on a preterm chart (POST "
                  "/fenton-preterm/profile).")],
        "sources": [SOURCES["preterm"], SOURCES["aspen_handbook"]],
    }
    if isinstance(body.get("monitoring"), (dict, list)):
        data["monitoring"] = monitoring(body["monitoring"])
    return data


# ── catch-up growth ──────────────────────────────────────────────────────────


def ideal_weight_lookup(body):
    """What to look up in the WHO weight-for-length/height table, or None."""
    if not isinstance(body, dict) or given(body, "ideal_weight_kg"):
        return None
    sex = SEXES.get(str(body.get("sex") or "").strip().lower())
    age = body.get("age_months")
    if age is None:
        age = num(body.get("age_years")) * 12
    age, height = num(age), num(body.get("height_cm"))
    if not sex or not math.isfinite(age) or not math.isfinite(height) or age > 60:
        return None
    measured = body.get("measured")
    return {"sex": "girls" if sex == "female" else "boys", "age_months": math.floor(age),
            "height_cm": height,
            "measured": measured if measured in ("lying", "standing") else None}


def catch_up(body, found=None, tables=None):
    """Energy and protein for a child below the ideal weight for length/height.

    found is (ideal weight in kg, source) from the route's WHO lookup. tables is from
    handbook_tables().
    """
    sex, age, weight, height = parse_child(body)
    if given(body, "ideal_weight_kg"):
        ideal = num(body["ideal_weight_kg"])
        if not 0.5 <= ideal <= 150:
            raise InputError("'ideal_weight_kg' must be 0.5-150")
        ideal_source = "supplied by the caller"
    elif found:
        ideal, ideal_source = found
    else:
        raise InputError(
            "The ideal weight for length/height is needed. Send 'ideal_weight_kg', or for a child "
            "under 5 years send 'height_cm' (length if under 2 years) and the WHO median is "
            "looked up. For older children use the median BMI-for-age weight at the child's height")

    weight_age = age
    age_note = ("Chronological age was used as the weight-age. If the child is much smaller than "
                "expected for age, send weight_age_months (the age at which this weight is the "
                "median).")
    if given(body, "weight_age_months"):
        weight_age = num(body["weight_age_months"])
        if not 0 <= weight_age <= MAX_MONTHS:
            raise InputError("'weight_age_months' must be 0-216")
        age_note = "Weight-age supplied by the caller."
    fao = dri_fao(sex, weight_age)
    if not fao:
        raise InputError("Could not find the energy or protein reference for that weight-age")
    kcal_reference, band = fao
    protein_reference = in_band(PROTEIN_RDA, weight_age)[3]

    energy_per_kg = kcal_reference * ideal / weight
    protein_per_kg = protein_reference * ideal / weight
    percent_ideal = rnd(weight / ideal * 100, 1)
    waterlow = ("no wasting" if percent_ideal >= 90 else "mild wasting" if percent_ideal >= 80
                else "moderate wasting" if percent_ideal >= 70 else "severe wasting")

    years = age / 12
    coefficients, _ = band_for(SCHOFIELD if height is not None else WHO_1985, years)
    if height is not None:
        per_kg, per_cm, constant = coefficients[sex]
        bmr = per_kg * weight + per_cm * height + constant
    else:
        per_kg, constant = coefficients[sex]
        bmr = per_kg * weight + constant
    _, low, high = STRESS_CONDITIONS["growth_failure"]

    kcal_day = whole(energy_per_kg * weight)
    percent_protein = rnd(protein_per_kg * weight * 4 / kcal_day * 100, 1)
    amdr = [7, 16] if age < 12 else [5, 20] if age < 48 else [10, 30]
    warnings = []
    if percent_ideal >= 100:
        warnings.append("The weight is at or above the ideal weight for length/height, so "
                        "catch-up weight gain is not indicated by this method.")
    if percent_ideal < 70:
        warnings.append("Severe wasting. Start with a stabilisation protocol (for example for "
                        "severe acute malnutrition) and watch for refeeding syndrome before "
                        "moving to catch-up targets.")
    if energy_per_kg > 220:
        warnings.append("The calculated energy is very high. Check the weight, height and ideal "
                        "weight.")
    return {
        "inputs_used": {"sex": sex, "age_months": rnd(age, 1), "weight_kg": weight,
                        "height_cm": height, "weight_age_months": rnd(weight_age, 1)},
        "ideal_weight_kg": rnd(ideal, 2),
        "ideal_weight_source": ideal_source,
        "weight_deficit_kg": rnd(max(0, ideal - weight), 2),
        "percent_of_ideal_weight": percent_ideal,
        "waterlow_weight_for_height": waterlow,
        "energy": {
            "reference_kcal_per_kg_day_for_weight_age": kcal_reference,
            "reference_age_band": band,
            "catch_up_kcal_per_kg_day": rnd(energy_per_kg, 0),
            "catch_up_kcal_per_day": kcal_day,
            "formula": "Reference kcal/kg for weight-age x ideal weight for length/height / "
                       "actual weight",
            "source": SOURCES["dri_fao_2004"],
        },
        "protein": {
            "reference_g_per_kg_day_for_weight_age": protein_reference,
            "catch_up_g_per_kg_day": rnd(protein_per_kg, 2),
            "catch_up_g_per_day": rnd(protein_per_kg * weight, 1),
            "percent_of_energy": percent_protein,
            "amdr_percent": amdr,
            "formula": "Reference g/kg for weight-age x ideal weight for length/height / actual "
                       "weight",
            "source": SOURCES["iom_protein"],
        },
        "alternative_stress_factor_method": {
            "label": "BMR x growth-failure stress factor (1.5-2)",
            "bmr_method": "Schofield (1985)" if height is not None else "WHO (1985)",
            "bmr_kcal": whole(bmr),
            "kcal_per_day": {"low": whole(bmr * low), "high": whole(bmr * high)},
            "kcal_per_kg_day": {"low": rnd(bmr * low / weight, 0),
                                "high": rnd(bmr * high / weight, 0)},
        },
        "reference_normal_velocity": velocity_range(sex, age, tables),
        "goal": "Catch-up growth means gaining faster than the reference velocity until the "
                "weight reaches the ideal weight for length/height. Re-weigh at least weekly and "
                "adjust.",
        "warnings": warnings,
        "notes": [age_note, ("The two methods are different ways to the same target. Use the one "
                  "your unit prefers and check the child's weight gain.")],
        "sources": [SOURCES[k] for k in (
            "catch_up", "dri_fao_2004", "iom_protein", "schofield", "who_1985")],
    }


# ── plan ─────────────────────────────────────────────────────────────────────


def plan(body, tables=None):
    """Energy, protein and fluid in one call, plus catch-up when an ideal weight is sent."""
    estimate = energy(body)
    recommended = estimate["recommended"]
    targets = protein({**body, "energy_kcal": recommended["kcal"] if recommended else None})
    water = fluid(body)
    data = {
        "inputs_used": estimate["inputs_used"],
        "energy": {k: estimate[k] for k in (
            "recommended", "dri_fao_2004", "iom_eer", "bmr_estimates")},
        "protein": targets["recommended"],
        "protein_detail": {k: targets[k] for k in (
            "healthy_child", "sick_child", "protein_vs_energy")},
        "fluid": {k: water[k] for k in ("daily_ml", "ml_per_kg_day", "ml_per_hour", "formula")},
        "macronutrient_distribution": estimate["macronutrient_distribution"],
        "warnings": estimate["warnings"],
        "notes": list(estimate["notes"]),
        "sources": list(dict.fromkeys(
            estimate["sources"] + targets["sources"] + water["sources"])),
    }
    if given(body, "ideal_weight_kg"):
        try:
            found = catch_up(body)
        except InputError as error:
            data["notes"].append(f"Catch-up not calculated: {error}")
        else:
            data["catch_up"] = {k: found[k] for k in (
                "ideal_weight_kg", "percent_of_ideal_weight", "energy", "protein", "warnings")}
    if given(body, "feeding_route"):
        try:
            feeds = enteral_feeds(
                {**body, "route": body["feeding_route"],
                 "energy_target_kcal": recommended["kcal"] if recommended else None}, tables)
        except (InputError, TablesMissing) as error:
            data["notes"].append(f"Enteral feeds not calculated: {error}")
        else:
            data["enteral_feeds"] = {k: feeds[k] for k in ("age_group", "feeds")}
    data["disclaimer"] = ("Planning estimates for a dietitian or doctor to review. A sick "
                          "child's targets change with the clinical course.")
    return data


# ── reference tables ─────────────────────────────────────────────────────────


def ranges(table):
    return {key: {"label": label, "min": low, "max": high}
            for key, (label, low, high) in table.items()}


def reference_sections(tables=None):
    """The tables these calculators use. Handbook tables appear only when they are loaded."""
    def equations(bands, names):
        return [{"years": f"{start}-{min(end, 18):g}",
                 **{sex: dict(zip(names, found[sex], strict=True)) for sex in ("male", "female")}}
                for start, end, found in bands]

    def age_rows(rows, first, unit):
        return [{"age": f"{n}-{n + 1} {unit}", "girls": girls, "boys": boys}
                for n, (girls, boys) in enumerate(rows, first)]

    shares = (
        ("Full-term infant (0-12 months)", [35, 65], [30, 55], [7, 16]),
        ("1-3 years", [45, 65], [30, 40], [5, 20]),
        ("4-18 years", [45, 65], [25, 35], [10, 30]),
    )
    return {
        "fluid": {"source": SOURCES["holliday_segar"], "table": [
            {"body_weight": "0-10 kg", "maintenance": "100-150 mL/kg/day"},
            {"body_weight": "11-20 kg",
             "maintenance": "1000 mL + 50 mL for each kg above 10 kg"},
            {"body_weight": "Above 20 kg",
             "maintenance": "1500 mL + 20 mL for each kg above 20 kg"},
        ]},
        "energy_equations": {
            "schofield_1985": {"source": SOURCES["schofield"],
                               "unit": "kcal/day = w x kg + h x cm + c",
                               "bands": equations(SCHOFIELD, ("w", "h", "c"))},
            "who_1985": {"source": SOURCES["who_1985"], "unit": "kcal/day = w x kg + c",
                         "bands": equations(WHO_1985, ("w", "c"))},
            "iom_eer": {"source": SOURCES["iom_eer"], "note": (
                "Calculated by the energy engine (POST /energy/requirements). 0-35 months: "
                "(89 x kg - 100) + 175, 56, 22 or 20 kcal by age. 3-18 years: sex-specific "
                "equations with a PA coefficient. PA: boys 1.0/1.13/1.26/1.42, girls "
                "1.0/1.16/1.31/1.56 (sedentary, low active, active, very active).")},
        },
        "activity_factors": ranges(ACTIVITY_LEVELS),
        "stress_factors": ranges(STRESS_CONDITIONS),
        "dri_fao_2004_tee": {"source": SOURCES["dri_fao_2004"], "unit": "kcal/kg/day",
                             "months_0_12": age_rows(TEE_MONTHS, 0, "months"),
                             "years_1_18": age_rows(TEE_YEARS, 1, "years")},
        "macronutrient_distribution": {
            "source": SOURCES["iom_amdr"], "unit": "% of energy",
            "ranges": [dict(zip(("age", "carbohydrate", "fat", "protein"), row, strict=True))
                       for row in shares]},
        "protein": {
            "healthy_growth": {"source": SOURCES["iom_protein"], "unit": "g/kg/day", "table": [
                {"age": label, "value": value, "type": kind}
                for label, _, _, value, kind in PROTEIN_RDA]},
            "sick_child": {"source": SOURCES["aspen_protein"], "unit": "g/kg/day", "table": [
                {"age": label, "min": low, "max": high}
                for label, _, _, low, high in PROTEIN_SICK]},
        },
        "preterm": {
            "source": SOURCES["preterm"],
            "fluid_ml_per_kg_day": {"min": 120, "max": 200},
            "energy_kcal_per_kg_day": {"min": 110, "max": 130},
            "protein_g_per_kg_day": [{"weight": label, "min": low, "max": high}
                                     for label, _, _, low, high in PRETERM_BANDS],
            "monitoring": {
                "initial_weight_loss_max_percent": 15,
                "regain_birth_weight_days": {"min": 10, "max": 14},
                "weight_gain_g_per_kg_day": {"min": 15, "max": 20},
                "length_cm_per_week_min": 1,
                "head_circumference_cm_per_week": {"min": 0.8, "max": 1},
            },
            "note": "Weight-band boundaries: an exact boundary belongs to the lower band, except "
                    "1000 g, which belongs to 1000-1500 g.",
        },
        **handbook_sections(tables or {}),
        "sources": SOURCES,
    }


def reference_catalog(section=None, tables=None):
    sections = reference_sections(tables)
    if not section:
        return {"sections": list(sections), **sections}
    if section not in sections:
        raise InputError(f"Unknown section '{section}'. Valid: {', '.join(sections)}")
    return {"section": section, section: sections[section]}


# ── handbook tables ──────────────────────────────────────────────────────────
# Growth velocity and enteral feed tables are not in this public repo. They are
# rows of clinical_reference_values with condition 'paediatric'.


class TablesMissing(Exception):
    """The private reference rows have not been loaded."""


def age_of(value):
    number = float(value)
    return int(number) if number.is_integer() else number


def handbook_tables(rows):
    """The velocity and feeding tables found in the rows. A missing table has no key."""
    tables = {}
    for row in sorted(rows, key=lambda r: r.get("sort_order") or 0):
        topic, value = row["topic"], row["value"]
        if topic == "enteral":
            tables.setdefault(topic, {})[row["item_key"]] = value
        elif topic in ("velocity_infant", "velocity_child"):
            span = {"from": age_of(row["band_min"]), "to": age_of(row["band_max"])}
            tables.setdefault(topic, []).append(span | value)
    return tables


def velocity_range(sex, age_months, tables):
    """The reference velocity at this age, or None when there is none to compare with."""
    tables = tables or {}
    infant = age_months < 24
    rows = tables.get("velocity_infant" if infant else "velocity_child", [])
    age = age_months if infant else age_months / 12
    row = next((r for r in rows if r["from"] <= age < r["to"]), None)
    if not row:
        return None
    if infant:
        found = row["girls" if sex == "female" else "boys"]
        band, weight, length = f"{row['from']}-{row['to']} months", found["w"], found["l"]
    else:
        band, weight, length = f"{row['from']}-<{row['to']} years", row["w"], row["h"]
    return {"band": band, "weight_g_per_day": weight, "length_mm_per_day": length}


def judge(value, limits):
    if limits is None:
        return "no_reference"
    if value < limits[0]:
        return "below_reference"
    return "above_reference" if value > limits[1] else "within_reference"


def growth_velocity(body, tables=None):
    sex, age, _, _ = parse_child(body, weight_required=False)
    tables = tables or {}
    if not tables.get("velocity_infant") or not tables.get("velocity_child"):
        raise TablesMissing("the growth velocity table is not loaded yet.")
    ref = velocity_range(sex, age, tables)
    if not ref:
        raise InputError("The reference velocity table covers birth to under 11 years. Use "
                         "/weight-velocity/classify or /length-velocity/classify (WHO increments) "
                         "for other ages")
    days = num(body.get("days"))

    def rate(start, end, scale=1):
        if not (math.isfinite(start) and math.isfinite(end)):
            return None
        if not (math.isfinite(days) and days > 0):
            raise InputError("'days' (length of the interval, over 0) is required with start and "
                             "end values")
        return (end - start) * scale / days

    def grams(point):
        kg = body.get(f"weight_kg_{point}")
        return num(kg) * 1000 if kg is not None else num(body.get(f"weight_g_{point}"))

    def centimetres(point):
        height = body.get(f"height_cm_{point}")
        return num(height if height is not None else body.get(f"length_cm_{point}"))

    if given(body, "weight_gain_g_per_day"):
        weight = num(body["weight_gain_g_per_day"])
    else:
        weight = rate(grams("start"), grams("end"))
    if given(body, "length_mm_per_day"):
        length = num(body["length_mm_per_day"])
    else:
        length = rate(centimetres("start"), centimetres("end"), 10)
    if weight is None and length is None:
        raise InputError("Send weight and/or length/height at the start and end with 'days', or "
                         "weight_gain_g_per_day / length_mm_per_day")
    if any(v is not None and not math.isfinite(v) for v in (weight, length)):
        raise InputError("Velocity values must be numbers")

    notes = [(f"Compared with the reference for the age at the start of the interval "
             f"({ref['band']}).")]
    if math.isfinite(days) and days < 14:
        notes.append("An interval under 2 weeks is too short for length or height velocity. "
                     "Weight velocity over a short interval is also noisy.")
    if ref["weight_g_per_day"] is None:
        notes.append("No usable reference weight range for girls aged 3-6 months in the data held "
                     "(the printed range is not valid), so weight velocity is not judged. Use "
                     "/weight-velocity/classify (WHO).")
    out = {
        "inputs_used": {"sex": sex, "age_months_at_start": rnd(age, 1),
                        "days": days if math.isfinite(days) else None},
        "reference_band": ref["band"],
        "weight": None if weight is None else {
            "g_per_day": rnd(weight, 2), "reference_g_per_day": ref["weight_g_per_day"],
            "status": judge(weight, ref["weight_g_per_day"])},
        "length_height": None if length is None else {
            "mm_per_day": rnd(length, 3), "reference_mm_per_day": ref["length_mm_per_day"],
            "status": judge(length, ref["length_mm_per_day"])},
        "notes": notes,
        "sources": [SOURCES["aspen_handbook"]],
        "disclaimer": "Screening against reference velocity. Interpret with the growth chart "
                      "(z-scores), the child's history and the clinical picture. For WHO z-scores "
                      "use POST /growth/assess.",
    }
    flags = [out[k]["status"] for k in ("weight", "length_height") if out[k]]
    if "below_reference" in flags:
        out["summary"] = ("Growth velocity is below the reference range. Look for inadequate "
                          "intake, illness or other causes.")
    elif "above_reference" in flags:
        out["summary"] = ("Growth velocity is above the reference range. This can be expected "
                          "during catch-up growth or fluid shifts.")
    elif all(f == "within_reference" for f in flags):
        out["summary"] = "Growth velocity is within the reference range."
    else:
        out["summary"] = "Not enough reference data to judge all measures."
    return out


def enteral_feeds(body, tables=None):
    """Starting rate, advancement and goal for the child's age and weight."""
    check_object(body)
    body = {"sex": "male", **body}
    _, age, weight, _ = parse_child(body)
    stage_id = "infant" if age < 12 else "child_1_6" if age < 84 else "child_7_plus"
    stage = (tables or {}).get("enteral", {}).get(stage_id)
    if not stage:
        raise TablesMissing("the enteral feeding table is not loaded yet.")
    routes = [body["route"]] if given(body, "route") else ["continuous", "bolus"]
    if any(r not in ("continuous", "bolus") for r in routes):
        raise InputError("'route' must be continuous or bolus")
    density = num(body.get("formula_kcal_per_ml"))
    if given(body, "formula_kcal_per_ml") and not 0.3 <= density <= 2.5:
        raise InputError("'formula_kcal_per_ml' must be 0.3-2.5")
    target = num(body.get("energy_target_kcal"))

    feeds = {}
    for route in routes:
        source = stage[route]
        unit = "mL/hr" if route == "continuous" else "mL per feed"

        def scaled(part, source=source):
            factor = weight if "/kg" in source[part]["unit"] else 1
            return {k: rnd(source[part][k] * factor, 0) for k in ("min", "max")}

        def block_for(part, values, source=source, unit=unit):
            every = source[part].get("every_hours")
            return {**values, "unit": unit, **({"every_hours": every} if every else {})}

        start, step, goal = scaled("initiation"), scaled("advancement"), scaled("goal")
        fast = max(0, math.ceil((goal["min"] - start["max"]) / (step["max"] or 1)))
        slow = max(0, math.ceil((goal["max"] - start["min"]) / (step["min"] or 1)))
        every = source["advancement"].get("every_hours")
        block = {
            "initiation": block_for("initiation", start),
            "advancement": block_for("advancement", step),
            "goal": block_for("goal", goal) | (
                {"up_to": True} if source["goal"].get("up_to") else {}),
            "steps_to_goal": {"min": fast, "max": slow},
        }
        if every:
            block["hours_to_goal"] = {"min": fast * every["min"], "max": slow * every["max"]}
        if route == "continuous":
            daily = {k: whole(goal[k] * 24) for k in ("min", "max")}
        else:
            apart = source["goal"]["every_hours"]
            daily = {"min": whole(goal["min"] * (24 / apart["max"])),
                     "max": whole(goal["max"] * (24 / apart["min"]))}
        block["goal_volume_ml_per_day"] = daily
        block["goal_volume_ml_per_kg_day"] = {k: rnd(v / weight, 0) for k, v in daily.items()}
        if math.isfinite(density):
            block["goal_energy"] = {
                "kcal_per_day": {k: whole(v * density) for k, v in daily.items()},
                "kcal_per_kg_day": {
                    k: rnd(v * density / weight, 0) for k, v in daily.items()},
            }
            if math.isfinite(target) and target > 0:
                block["goal_energy"]["percent_of_energy_target"] = {
                    k: rnd(v * density / target * 100, 0) for k, v in daily.items()}
        feeds[route] = block

    low, high, _, _ = maintenance_fluid(weight)
    notes = [
        ("Advancement for continuous feeds is read as an increase in the hourly rate (per kg where "
        "the unit is per kg) every 2-8 hours, as tolerated."),
        ("Range ends are shown as printed: the low end of the daily volume uses the longest "
        "interval and smallest goal, the high end the shortest interval and largest goal."),
        ("Advance only if the child tolerates the feeds (no vomiting, distension or rising gastric "
        "residuals). Count feed volume toward the daily fluid."),
    ]
    if 72 <= age < 84:
        notes.append("Age 6 to under 7 years falls between the printed 1-6 year and over-7 year "
                     "groups, so the 1-6 year group is used until 7 years.")
    return {
        "inputs_used": {"age_months": rnd(age, 1), "weight_kg": weight},
        "age_group": stage["label"],
        "feeds": feeds,
        "maintenance_fluid_ml_per_day": {"min": whole(low), "max": whole(high)},
        "notes": notes,
        "sources": [SOURCES["aspen_handbook"]],
    }


def handbook_sections(tables):
    sections = {}
    infants, children = tables.get("velocity_infant"), tables.get("velocity_child")
    if infants and children:
        sections["growth_velocity"] = {
            "source": SOURCES["aspen_handbook"],
            "infants_0_24_months": [
                {"months": f"{r['from']}-{r['to']}", "girls": r["girls"], "boys": r["boys"]}
                for r in infants],
            "children_2_to_under_11_years": [
                {"years": f"{r['from']}-<{r['to']}", "weight_g_per_day": r["w"],
                 "height_mm_per_day": r["h"]} for r in children],
            "units": "weight g/day, length or height mm/day",
            "known_issue": "Girls 3-6 months weight is printed as '21-21' in the data supplied, "
                           "which is not a usable range, so no reference is held for it.",
        }
    if tables.get("enteral"):
        sections["enteral_feeds"] = {"source": SOURCES["aspen_handbook"],
                                     "groups": tables["enteral"]}
    return sections
