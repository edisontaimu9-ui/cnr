"""Paediatric protein and maintenance fluid. A straight port of the old API's paediatric.js.

Estimates only: a dietitian should review a sick child's targets.
"""

import math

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


def parse_child(body):
    """Returns (age_months, weight_kg)."""
    check_object(body)
    if str(body.get("sex") or "").strip().lower() not in SEXES:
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
    else:
        raise InputError("'weight_kg' (or 'weight_g') is required")
    if not 0.3 <= weight <= 150:
        raise InputError("weight must be 0.3-150 kg. Check you did not pass grams as weight_kg")
    if given(body, "height_cm") and not 25 <= num(body["height_cm"]) <= 220:
        raise InputError("'height_cm' (length for under 2 years) must be 25-220")
    return age, weight


def in_band(bands, age):
    return next(b for b in bands if b[1] <= age < b[2])


def protein(body):
    check_object(body)
    body = {"sex": "male", **body}  # protein does not depend on sex
    age, weight = parse_child(body)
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
