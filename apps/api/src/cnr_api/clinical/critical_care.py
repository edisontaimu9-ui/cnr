"""Critical care (ICU) nutrition calculators, ported from chakudya-api (src/criticalCare.js).

Pure: no I/O. Source: a hospital dietetics ICU nutrition support guideline; ESPEN 2009 for the
fat ceiling. Printed oddities in the source are kept and listed in known_issues.
"""

import json
import math
from pathlib import Path

from cnr_api.clinical.energy import js, num, present, round_to, whole
from cnr_api.clinical.muac import InputError

TEXT = json.loads(Path(__file__).with_name("critical_care_text.json").read_text("utf-8"))
TABLES = TEXT["tables"]
PROTEIN_CEILING_NOTE = "Not often > 16g N (100g protein)/day except in catabolic critical illness."
GLUCOSE_NOTE = "Other sources of glucose, e.g. glucose administration in intravenous fluids."


def _done(data):
    return {**data, "source": TEXT["source"], "disclaimer": TEXT["disclaimer"]}


def _body(body):
    if not isinstance(body, dict):
        raise InputError("Body must be a JSON object")
    return body


def _read(body, key, low=0, high=None, above=True, integer=False, required=False):
    if not present(body.get(key)):
        if required:
            raise InputError(f"'{key}' is required")
        return None
    value = num(body[key])
    if not math.isfinite(value):
        raise InputError(f"'{key}' must be a number")
    if integer and not value.is_integer():
        raise InputError(f"'{key}' must be a whole number")
    if value <= low if above else value < low:
        raise InputError(f"'{key}' must be {'greater than' if above else 'at least'} {js(low)}")
    if high is not None and value > high:
        raise InputError(f"'{key}' must be at most {js(high)}")
    return value


def protein_by_stress(body):
    body = _body(body)
    try:
        level = _read(body, "stress_level", high=3, above=False, integer=True)
    except InputError as error:
        raise InputError(f"{error} (0=Normal, 1=Mild, 2=Moderate, 3=Severe)") from error
    weight = _read(body, "weight_kg")

    def per_day(row):
        if weight is None:
            return dict(row)
        return {**row,
                "protein_g_per_day_low": round_to(row["protein_g_per_kg_low"] * weight, 1),
                "protein_g_per_day_high": round_to(row["protein_g_per_kg_high"] * weight, 1)}

    rows = TABLES["protein_by_stress"]
    if level is not None:
        row = next(r for r in rows if r["stress_level"] == level)
        return _done({**per_day(row), "note": PROTEIN_CEILING_NOTE})
    return _done({"stress_levels": [per_day(r) for r in rows], "note": PROTEIN_CEILING_NOTE})


def npe_nitrogen_ratio(body):
    body = _body(body)
    npe = _read(body, "npe_kcal", required=True)
    protein = _read(body, "protein_g", required=True)
    nitrogen = protein / 6.25
    ratio = npe / nitrogen
    if ratio > 150:
        meaning = "Normal / mildly elevated"
    elif ratio >= 100:
        meaning = "Moderate stress"
    elif ratio >= 80:
        meaning = "Severe stress"
    else:
        meaning = "Below the charted range (<80:1): very severe stress, not covered by the source table"
    return _done({
        "npe_kcal": npe, "protein_g": protein, "nitrogen_g": round_to(nitrogen, 2),
        "npe_to_n2_ratio": f"{whole(ratio)}:1", "interpretation": meaning,
        "formula": "g N2 = g protein / 6.25; ratio = NPE kcal / g N2",
        "bands": ">150:1 normal/mildly elevated; 100-150:1 moderate stress; 80-100:1 severe stress",
    })


def nitrogen_balance(body):
    body = _body(body)
    volume = _read(body, "urine_volume_l", required=True)
    urea = _read(body, "urinary_urea_mmol_l", above=False, required=True)
    urinary = volume * urea * 0.028
    total_urinary = urinary * 1.2
    output = total_urinary + 4
    # bands of the urinary nitrogen table: < 5, 5-10, over 10 to 15, over 15
    index = 0 if output < 5 else 1 if output <= 10 else 2 if output <= 15 else 3
    band = TABLES["urinary_nitrogen"][index]
    return _done({
        "urine_volume_l": volume, "urinary_urea_mmol_l": urea,
        "urinary_nitrogen_g": round_to(urinary, 2),
        "total_urinary_nitrogen_g_per_24h": round_to(total_urinary, 2),
        "total_nitrogen_output_g_per_24h": round_to(output, 2),
        "formulas": {
            "urinary_nitrogen": ("urine_volume_L x urinary_urea_mmol_L x 0.028 = g N "
                                 "(urea-derived only)"),
            "total_urinary_nitrogen": "urinary_nitrogen_g x 1.2 = g N/24h",
            "total_nitrogen_output": "total_urinary_nitrogen_g + 4g N/24h obligatory losses",
        },
        "interpretation": {k: band[k] for k in
                           ("stress_level", "label", "protein_g_per_kg_range")},
        "caution": ("May be inaccurate in unstable patients: affected by changes in hydration "
                    "status, impaired liver and renal function, gastrointestinal haemorrhage, and "
                    "catabolic critical illness. Does not account for losses from wounds/fistulae. "
                    "Burn patients use a different (UUN-based) formula."),
    })


def carbohydrate(body):
    weight = _read(_body(body), "weight_kg")

    def grams(key, mg_per_kg_min):
        return {} if weight is None else {key: round_to(mg_per_kg_min * weight * 1.44, 1)}

    return _done({
        "usual_requirements": {
            "text": "60-70% of NPE OR 30-70% of total energy OR 2-4 mg/kg/min OR 3-5 g/kg/min",
            **grams("usual_low_g_per_day", 2), **grams("usual_high_g_per_day", 4),
            "unit_warning": ("The source prints '3-5 g/kg/min', which cannot be right. Kept as "
                             "printed. g/day here uses the mg/kg/min figure."),
        },
        "minimum_requirements": {"text": "150 - 200 g/24h"},
        "maximum_recommendations": {
            "no_metabolic_stress": {"text": "6-7 mg/kg/min", **grams("g_per_day", 6.5)},
            "severe_stress": {"text": "4-5 mg/kg/min (7.2 g/kg/day)", **grams("g_per_day", 4.5)},
            "tpn": {"text": "4-5 mg/kg/min", **grams("g_per_day", 4.5)},
        },
        "note": ("mg/kg/min -> g/day conversion: mg/kg/min x weight_kg x 1440 min/day / 1000 "
                 "mg/g. g/day uses the midpoint of each range (6.5 and 4.5 mg/kg/min)."),
        "consider": GLUCOSE_NOTE,
    })


def fat():
    return _done(TEXT["fat"])


def cho_fat_ratio():
    return _done(TEXT["cho_fat_ratio"])


def propofol_fat(body):
    body = _body(body)
    sent = body.get("propofol_percent")
    percent = ""
    if present(sent):
        text = js(sent) if isinstance(sent, float) else str(sent)
        percent = text.replace("%", "", 1).strip()
    if percent not in ("1", "2"):
        raise InputError("'propofol_percent' is required and must be 1 or 2 (percent)")
    volume = _read(body, "volume_ml", required=True)
    mg_per_ml = 10 if percent == "1" else 20
    return _done({
        "propofol_percent": f"{percent}%", "volume_ml": volume,
        "propofol_mg_total": round_to(mg_per_ml * volume, 1),
        "fat_g_total": round_to(0.1 * volume, 2),
        "basis": f"1 mL of Propofol {percent}% contains {mg_per_ml} mg propofol and 0.1 g fat",
    })


def electrolytes(body):
    body = _body(body)
    table = TABLES["electrolytes"]
    if not present(body.get("electrolyte")):
        return _done(table)
    key = str(body["electrolyte"]).strip().lower()
    if key not in table:
        raise InputError("'electrolyte' must be phosphate, potassium or magnesium (omit it to get "
                         "all three)")
    return _done({"electrolyte": key, **table[key]})


def potassium_deficit(body):
    serum = _read(_body(body), "serum_k_mmol_l", required=True)
    if 3 <= serum < 4:
        deficit = "100-200 mmol K deficit"
    elif 2 <= serum < 3:
        deficit = "200-400 mmol K deficit"
    else:
        deficit = "Outside the charted bands (2-4 mmol/L): use clinical judgment"
    return _done({
        "serum_k_mmol_l": serum, "estimated_deficit": deficit,
        "expected_rise_per_20mmol_kcl_iv": "0.25 mmol/L",
        "replacement_rate": ("20-80 mmol at 10 mmol/hr via peripheral line, or 20 mmol/hr via "
                             "central line"),
    })


def fluid(body):
    weight = _read(_body(body), "weight_kg", required=True)
    return _done({
        "weight_kg": weight,
        "fluid_ml_per_day_low": whole(30 * weight), "fluid_ml_per_day_high": whole(35 * weight),
        "basis": "30-35 mL/kg (normal adult requirements)",
        "note": ("In the intensive care unit, fluid requirements are normally determined by the "
                 "treating doctor."),
    })


CALCULATORS = {
    "protein-by-stress": protein_by_stress,
    "npe-nitrogen-ratio": npe_nitrogen_ratio,
    "nitrogen-balance": nitrogen_balance,
    "carbohydrate": carbohydrate,
    "propofol-fat": propofol_fat,
    "electrolytes": electrolytes,
    "potassium-deficit": potassium_deficit,
    "fluid": fluid,
}
LOOKUPS = {"fat": fat, "cho-fat-ratio": cho_fat_ratio}


def reference_catalog(section=None):
    credit = {"source": TEXT["source"], "disclaimer": TEXT["disclaimer"]}
    if present(section):
        key = str(section).strip().lower()
        if key not in TABLES:
            raise InputError(f"Unknown section '{section}'. Use one of: {', '.join(TABLES)}.")
        return {"section": key, "data": TABLES[key], **credit}
    return {**TABLES, "sections": list(TABLES), **credit}
