"""Renal nutrition, ported from chakudya-api (src/renalNutrition.js). Pure: no I/O.

KDOQI 2020 drives every target. The Krause tables (35.9, 35.10, Box 35.3) are printed in a book, so
they are not in this public repo: they are read from clinical_reference_values, condition
'renal_nutrition', and passed in as `tables` (see handbook_tables).
"""

import json
import math
from pathlib import Path

from cnr_api.clinical.biochemistry import _plain
from cnr_api.clinical.energy import js, num, present, round_to
from cnr_api.clinical.muac import InputError

TEXT = json.loads(Path(__file__).with_name("renal_text.json").read_text("utf-8"))
SOURCE_KDOQI = ("KDOQI Clinical Practice Guideline for Nutrition in CKD: 2020 Update (Ikizler et "
                "al., Am J Kidney Dis 76(3) Suppl 1:S1-S107)")
KRAUSE = ("Krause and Mahan's Food and the Nutrition Care Process, ch. 35 (Medical Therapy for "
          "Renal Disorders)")
SOURCE_KRAUSE = f"{KRAUSE}: Table 35.9, Table 35.10, Box 35.3"
SOURCE = f"{SOURCE_KDOQI}; {SOURCE_KRAUSE}"
NOT_ADVICE = ("Screening and planning aid built from guideline tables. It does not replace a renal "
              "dietitian or nephrologist. Targets apply to metabolically stable adults, and every "
              "value needs individual clinical judgement.")

STATUSES = ("ckd_1_2", "ckd_3_5", "hd", "pd", "transplant")
STATUS_LABELS = {
    "ckd_1_2": "CKD stages 1-2, not on dialysis",
    "ckd_3_5": "CKD stages 3-5, not on dialysis",
    "hd": "CKD 5D, maintenance hemodialysis",
    "pd": "CKD 5D, peritoneal dialysis",
    "transplant": "Kidney transplant recipient",
}
DIALYSIS = ("hd", "pd")
NO_TABLE = "Not available: the renal reference rows are not loaded."


class TablesMissing(Exception):
    pass


def handbook_tables(rows):
    """The book tables found in the rows. A missing table has no key."""
    tables = {}
    for row in sorted(rows, key=lambda r: r.get("sort_order") or 0):
        topic, key, value = row["topic"], row["item_key"], row["value"]
        if topic == "legacy_table":
            tables.setdefault("legacy", {})[key] = value["rows"]
        elif topic == "legacy_note":
            tables.setdefault("legacy_notes", {})[key] = value["text"]
        elif topic == "lab":
            tables.setdefault("labs", {})[key] = value
        elif topic == "emergency_diet":
            tables["emergency_diet"] = value
    return tables


def _table(tables, name):
    found = (tables or {}).get(name)
    if not found:
        raise TablesMissing(NO_TABLE)
    return found


def _object(data):
    if not isinstance(data, dict):
        raise InputError("body must be a JSON object")
    return data


def _text(data, key):
    return str(data[key]).strip().lower() if present(data.get(key)) else None


def _flag(value):
    return value is True or value == 1 or value in ("true", "1")


def _times(pair, weight, places=0):
    return {"min": round_to(pair[0] * weight, places), "max": round_to(pair[1] * weight, places)}


def _read(data, specs):
    """specs: key -> (min, max, label of a required value or None, bounds label)."""
    out = {}
    for key, (low, high, required, label) in specs.items():
        note = f" ({label})" if label else ""
        if not present(data.get(key)):
            if required:
                raise InputError(f"'{key}' is required{note}")
            out[key] = None
            continue
        value = num(data[key])
        if not math.isfinite(value):
            raise InputError(f"'{key}' must be a number")
        if not low <= value <= high:
            raise InputError(f"'{key}' must be between {js(low)} and {js(high)}{note}")
        out[key] = value
    return out


def _span(low, high, label=None, required=False):
    return (low, high, required, label)


# -- weight and CKD stage --------------------------------------------------------------


def hamwi_ibw_kg(sex, height_cm, frame):
    inches = height_cm / 2.54
    pounds = (106 if sex == "male" else 100) + (6 if sex == "male" else 5) * (inches - 60)
    kg = pounds * 0.45359237
    return kg * {"small": 0.9, "large": 1.1}.get(frame, 1)


def _weight_block(v, sex, frame, basis, warnings, steps):
    actual = v["weight_kg"] if v["edema_free_weight_kg"] is None else v["edema_free_weight_kg"]
    out = {"actual_kg": v["weight_kg"], "edema_free_kg": v["edema_free_weight_kg"],
           "weight_basis_requested": basis}
    ibw = hamwi_ibw_kg(sex, v["height_cm"], frame) if sex and v["height_cm"] else None
    out["ibw_kg"] = None if ibw is None else round_to(ibw, 1)
    if ibw is None:
        if basis in ("ibw", "adjusted"):
            raise InputError(f"weight_basis '{basis}' needs sex and height_cm")
        out |= {"weight_used_kg": round_to(actual, 1), "basis_used": "actual",
                "percent_of_ibw": None}
        warnings.append("Sex and height_cm were not given, so ideal body weight and the 95%/115% "
                        "adjustment check were not done. The weight sent is used as is, and the "
                        "legacy Krause figures (per kg of IBW) have no totals.")
        steps.append(f"Weight used: {js(round_to(actual, 1))} kg (as sent)")
        return out, None
    percent = actual / ibw * 100
    out["percent_of_ibw"] = round_to(percent, 1)
    general = ibw + (actual - ibw) * 0.25
    edema_free = actual + (ibw - actual) * 0.25
    out["adjusted_bw_kg"] = {
        "rule_for_nutrient_prescriptions": round_to(edema_free, 1),
        "general_formula": round_to(general, 1),
        "note": "KDOQI 2020 prints both formulas; see known issues. Hamwi IBW stands in for the "
                "NHANES II standard weight.",
    }
    outside = percent < 95 or percent > 115
    if basis == "actual":
        used, how = actual, "actual"
    elif basis == "ibw":
        used, how = ibw, "ibw"
    elif basis == "adjusted":
        used, how = general, "adjusted_general_formula"
    elif outside:
        used, how = edema_free, "adjusted_edema_free"
    else:
        used, how = actual, "actual"
    out |= {"weight_used_kg": round_to(used, 1), "basis_used": how}
    framed = f", {frame} frame" if frame != "medium" else ""
    reason = ""
    if basis == "auto":
        reason = " (outside 95-115%, so adjusted)" if outside else (
            " (within 95-115%, so actual weight)")
    steps.append(f"IBW (Hamwi{framed}) {js(round_to(ibw, 1))} kg; weight is "
                 f"{js(round_to(percent, 1))}% of IBW{reason}; weight used "
                 f"{js(round_to(used, 1))} kg")
    if basis == "auto" and outside:
        warnings.append(f"Weight is {js(round_to(percent, 1))}% of ideal body weight, outside the "
                        "95-115% band, so the adjusted weight was used for the per-kg targets. "
                        "Use clinical judgement (KDOQI 1.1.6).")
    return out, ibw


def ckd_epi_2021(creatinine_mg_dl, age_years, sex):
    female = sex == "female"
    kappa, alpha = (0.7, -0.241) if female else (0.9, -0.302)
    ratio = creatinine_mg_dl / kappa
    return (142 * min(ratio, 1) ** alpha * max(ratio, 1) ** -1.2 * 0.9938 ** age_years
            * (1.012 if female else 1))


def g_category(egfr):
    for floor, key, label, stage in (
            (90, "G1", "Normal or high", 1), (60, "G2", "Mildly decreased", 2),
            (45, "G3a", "Mildly to moderately decreased", 3),
            (30, "G3b", "Moderately to severely decreased", 3),
            (15, "G4", "Severely decreased", 4)):
        if egfr >= floor:
            return {"id": key, "label": label, "ckd_stage": stage}
    return {"id": "G5", "label": "Kidney failure", "ckd_stage": 5}


def a_category(acr):
    if acr < 30:
        return {"id": "A1", "label": "Normal to mildly increased"}
    if acr <= 300:
        return {"id": "A2", "label": "Moderately increased"}
    return {"id": "A3", "label": "Severely increased"}


def stage(data):
    data = _object(data)
    sex = str(data.get("sex") or "").strip().lower()
    if sex not in ("male", "female"):
        raise InputError("'sex' is required: male or female")
    v = _read(data, {
        "age_years": _span(18, 120, "adults only", True),
        "creatinine_mg_dl": _span(0.1, 30), "creatinine_umol_l": _span(9, 2650),
        "acr_mg_g": _span(0, 100000),
    })
    mg = v["creatinine_mg_dl"]
    if mg is None:
        if v["creatinine_umol_l"] is None:
            raise InputError("send creatinine_mg_dl or creatinine_umol_l")
        mg = v["creatinine_umol_l"] / 88.4
    egfr = ckd_epi_2021(mg, v["age_years"], sex)
    g = g_category(egfr)
    early = g["ckd_stage"] <= 2
    out = {
        "egfr_ml_min_1_73m2": round_to(egfr, 1), "g_category": g,
        "inputs_used": {"sex": sex, "age_years": v["age_years"],
                        "creatinine_mg_dl": round_to(mg, 2)},
        "equation": "CKD-EPI 2021 creatinine (race-free): 142 x min(Scr/k,1)^a x "
                    "max(Scr/k,1)^-1.200 x 0.9938^age x 1.012 if female; k = 0.7 (female) or 0.9 "
                    "(male), a = -0.241 (female) or -0.302 (male)",
        "requirements_status": "ckd_1_2" if early else "ckd_3_5",
        "requirements_ckd_stage": g["ckd_stage"] if g["ckd_stage"] >= 3 else None,
    }
    notes = [
        ("A CKD diagnosis needs reduced eGFR or markers of kidney damage for more than 3 months. "
        "One value is a screen, not a diagnosis."),
        ("Creatinine-based eGFR is unreliable with low muscle mass, amputation, malnutrition, very "
        "high meat intake or creatine supplements, and in acute kidney injury or on dialysis."),
    ]
    if g["ckd_stage"] == 5:
        notes.append("G5: if the patient is on dialysis, send status 'hd' or 'pd' (CKD 5D) "
                     "instead.")
    if early:
        notes.append("KDOQI 2020 has no protein restriction, sodium or potassium statement for "
                     "CKD 1-2, so /requirements returns those as null.")
    out["notes"] = notes
    if v["acr_mg_g"] is not None:
        out["a_category"] = a_category(v["acr_mg_g"])
    out["sources"] = [("CKD-EPI 2021 (Inker et al., N Engl J Med 2021) and KDIGO 2012/2024 G and A "
                      "categories: not in the supplied KDOQI or Krause documents")]
    out["disclaimer"] = NOT_ADVICE
    return _plain(out)


# -- requirements ----------------------------------------------------------------------


def _legacy_rows(tables, status, weeks):
    legacy = (tables or {}).get("legacy", {})
    if status == "transplant":
        early, late = legacy.get("transplant_early", []), legacy.get("transplant_late", [])
        if weeks is None:
            return [*early, *late]
        return early if weeks < 6 else late
    return legacy.get(status, [])


def _with_totals(row, ibw):
    out = {**row, "source": "Krause Table 35.9 (KDOQI 2000): older than KDOQI 2020, shown for "
                            "comparison only"}
    if not ibw:
        return out
    totals = {"ibw_kg": round_to(ibw, 1)}
    if row.get("kcal_per_kg_ibw"):
        totals["energy_kcal_per_day"] = _times(row["kcal_per_kg_ibw"], ibw)
    if row.get("protein_g_per_kg_ibw"):
        totals["protein_g_per_day"] = _times(row["protein_g_per_kg_ibw"], ibw, 1)
    if row.get("potassium_mg_per_kg_ibw"):
        totals["potassium_mg_per_day"] = round_to(row["potassium_mg_per_kg_ibw"] * ibw)
    if row.get("phosphorus_mg_per_kg_ibw"):
        totals["phosphorus_mg_per_day_by_weight"] = _times(row["phosphorus_mg_per_kg_ibw"], ibw)
    if row.get("phosphorus_mg_per_kg_ibw_max"):
        totals["phosphorus_mg_per_day_by_weight_max"] = round_to(
            row["phosphorus_mg_per_kg_ibw_max"] * ibw)
    out["totals_at_ibw"] = totals
    return out


def _protein(status, diabetes, weight):
    if status == "ckd_1_2":
        return {"restriction": None, "reason": "KDOQI 2020 has no protein-restriction statement "
                "for CKD stages 1-2. Use general adult guidance (DRI RDA 0.8 g/kg) unless the "
                "clinician sets otherwise."}
    if status == "transplant":
        return {"restriction": None, "reason": "KDOQI 2020 has no protein statement for "
                "transplant recipients. The older Krause figures are in legacy_krause."}
    if status == "ckd_3_5" and diabetes:
        out = {"g_per_kg": {"min": 0.6, "max": 0.8}, "statement": "KDOQI 2020 3.0.2",
               "grade": "opinion", "conditions": "close clinical supervision; keep stable "
               "nutritional status and good glycemic control"}
    elif status == "ckd_3_5":
        out = {"g_per_kg": {"min": 0.55, "max": 0.6}, "statement": "KDOQI 2020 3.0.1",
               "grade": "1A (quality of life 2C)",
               "conditions": "metabolically stable, close clinical supervision",
               "alternative_very_low_protein": {
                   "g_per_kg": {"min": 0.28, "max": 0.43},
                   "requires": "keto/amino acid analogs added to meet 0.55-0.60 g/kg",
                   "g_per_day": _times((0.28, 0.43), weight, 1)}}
    else:
        extra = "; higher intake may be needed if at risk of hyper- or hypoglycemia"
        out = {"g_per_kg": {"min": 1.0, "max": 1.2},
               "statement": "KDOQI 2020 3.0.4" if diabetes else "KDOQI 2020 3.0.3",
               "grade": "opinion" if diabetes or status == "pd" else "1C",
               "conditions": "metabolically stable" + (extra if diabetes else "")}
    per_kg = out["g_per_kg"]
    out["g_per_day"] = _times((per_kg["min"], per_kg["max"]), weight, 1)
    return out


def _targets(status, diabetes, weight, ckd_stage, steps):
    targets = {}
    energy = _times((25, 35), weight)
    targets["energy"] = {
        "kcal_per_kg": {"min": 25, "max": 35}, "kcal_per_day": energy,
        "statement": "KDOQI 2020 3.1.1", "grade": "opinion" if status == "transplant" else "1C",
        "note": "Pick within the range by age, sex, activity, body composition, weight goals, "
                "stage and illness. Indirect calorimetry is the gold standard for resting energy "
                "when available (1.4.1).",
    }
    steps.append(f"Energy: 25-35 kcal/kg x {js(weight)} kg = {js(energy['min'])}-"
                 f"{js(energy['max'])} kcal/day")
    protein = targets["protein"] = _protein(status, diabetes, weight)
    if "g_per_kg" in protein:
        per_kg, per_day = protein["g_per_kg"], protein["g_per_day"]
        steps.append(f"Protein: {js(per_kg['min'])}-{js(per_kg['max'])} g/kg x {js(weight)} kg = "
                     f"{js(per_day['min'])}-{js(per_day['max'])} g/day")

    if status == "ckd_1_2":
        targets["sodium"] = {"limit": None, "reason": "KDOQI 2020 sodium statements start at CKD "
                             "3. General adult sodium advice applies."}
        targets["potassium"] = {"target": None,
                                "reason": "No KDOQI 2020 potassium statement for CKD 1-2."}
        targets["phosphorus"] = {"target": None, "reason": "No KDOQI 2020 phosphorus-intake "
                                 "statement for CKD 1-2. Source bioavailability still matters "
                                 "(6.3.2)."}
    else:
        targets["sodium"] = {
            "mg_per_day_max": 2300, "mmol_per_day_max": 100, "salt_g_per_day_max": 5.8,
            "statement": "KDOQI 2020 6.5.1", "grade": "1B" if status == "ckd_3_5" else "1C",
            "purpose": "blood pressure and volume control; also lowers proteinuria in CKD 3-5 "
                       "(6.5.2, 2A)",
            "note": "2.3 g sodium = 100 mmol = about 5.8 g of salt (the salt figure is "
                    "arithmetic, not from the source).",
        }
        targets["potassium"] = {
            "target": "Adjust intake to keep serum potassium in the normal range (3.5-5.5 mEq/L "
                      "on Krause Table 35.10).",
            "statement": "KDOQI 2020 6.4.1 and 6.4.2", "grade": "opinion",
            "note": "No numeric intake target. Use POST /renal-nutrition/labs for the serum "
                    "result and its diet action. Krause's older figures are in legacy_krause.",
        }
        if status == "transplant":
            targets["phosphorus"] = {
                "target": "Consider the absorbability of each source (6.3.2). With low serum "
                          "phosphate after transplant, a high-phosphorus intake can be considered "
                          "(6.3.3).", "grade": "opinion"}
        else:
            targets["phosphorus"] = {
                "target": "Adjust intake to keep serum phosphate in the normal range (2.5-4.8 "
                          "mg/dL; Krause accepts 3-6 mg/dL on dialysis).",
                "statement": "KDOQI 2020 6.3.1", "grade": "1B",
                "note": "Count the absorbability of the source (additives are absorbed most, "
                        "plant phosphorus least; 6.3.2). KDOQI 2020 gives no plant-versus-animal "
                        "preference for protein itself (3.2.1).",
            }

    early_stage = ckd_stage is None or ckd_stage <= 4
    if status == "ckd_3_5" and early_stage:
        targets["calcium"] = {
            "mg_per_day": {"min": 800, "max": 1000}, "statement": "KDOQI 2020 6.2.1",
            "grade": "2B", "applies_to": "CKD 3-4 not taking active vitamin D analogs",
            "note": "Total elemental calcium, counting food, supplements and calcium-based "
                    "binders."}
    elif status == "ckd_3_5":
        targets["calcium"] = {"mg_per_day": None,
                              "reason": "The 800-1,000 mg/day statement covers CKD 3-4 only."}
    elif status in DIALYSIS:
        targets["calcium"] = {
            "target": "Adjust calcium from food, supplements and binders with vitamin D analogs "
                      "and calcimimetics in mind, to avoid hypercalcemia or calcium overload.",
            "statement": "KDOQI 2020 6.2.2", "grade": "opinion"}
    elif status == "transplant":
        targets["calcium"] = {"target": None, "reason": "No KDOQI 2020 calcium statement for "
                              "transplant. Krause lists 1.2 g/day (legacy_krause)."}

    if status not in ("ckd_1_2", "transplant"):
        targets["bicarbonate"] = {
            "serum_mmol_l": {"min": 24, "max": 26},
            "statement": "KDOQI 2020 6.1.3 (target), 6.1.2 (bicarbonate or citrate, 1C)",
            "grade": "opinion"}
    if status == "ckd_1_2" or (status == "ckd_3_5" and early_stage):
        targets["fruit_and_vegetables"] = {
            "suggestion": "More fruit and vegetables can lower net acid production and may lower "
                          "weight and blood pressure.",
            "statement": "KDOQI 2020 3.3.2 and 6.1.1", "grade": "2C",
            "caution": "Check serum potassium before and after increasing them in advanced CKD."}
    targets["fluid"] = {
        "kdoqi_2020": None,
        "reason": "KDOQI 2020 gives no fluid statement. Krause's older figures are in "
                  "legacy_krause. With rapid weight gain between sessions use /adequacy (gain "
                  "over 4% of body weight)."}
    return targets


def requirements(data, tables=None):
    data = _object(data)
    status = str(data.get("status") or "").strip().lower()
    if status not in STATUSES:
        raise InputError(f"'status' is required: {', '.join(STATUSES)}")
    v = _read(data, {
        "weight_kg": _span(25, 300, "kilograms", True),
        "edema_free_weight_kg": _span(25, 300), "height_cm": _span(100, 230),
        "age_years": _span(18, 120, "KDOQI 2020 covers adults"),
        "ckd_stage": _span(3, 5), "weeks_post_transplant": _span(0, 3000),
    })
    sex = _text(data, "sex")
    if sex is not None and sex not in ("male", "female"):
        raise InputError("'sex' must be male or female")
    frame = _text(data, "frame")
    frame = "medium" if frame is None else frame
    if frame not in ("small", "medium", "large"):
        raise InputError("'frame' must be small, medium or large")
    basis = _text(data, "weight_basis")
    basis = "auto" if basis is None else basis
    if basis not in ("auto", "actual", "ibw", "adjusted"):
        raise InputError("'weight_basis' must be auto, actual, ibw or adjusted")
    diabetes = _flag(data.get("diabetes"))
    unstable = data.get("metabolically_stable")
    stable = not (unstable is False or unstable == "false")
    warnings, steps, notes = [], [], []
    if not stable:
        warnings.append("The targets are for metabolically stable adults. Acute illness, "
                        "inflammation or catabolism change energy and protein needs: "
                        "individualize with the renal dietitian.")
    if status == "ckd_3_5" and v["ckd_stage"] is None:
        notes.append("No ckd_stage was sent. The calcium target (CKD 3-4 only) is shown for "
                     "stages 3 and 4; send ckd_stage 5 to see it withheld.")
    block, ibw = _weight_block(v, sex, frame, basis, warnings, steps)
    targets = _targets(status, diabetes, block["weight_used_kg"], v["ckd_stage"], steps)
    legacy = [_with_totals(row, ibw)
              for row in _legacy_rows(tables, status, v["weeks_post_transplant"])]
    note = (tables or {}).get("legacy_notes", {}).get(status)
    if note:
        notes.append(note)
    if status in DIALYSIS:
        notes.append("KDOQI 2020 1.5.1: use the 7-point Subjective Global Assessment in CKD 5D. "
                     "Albumin and nPCR are complementary and are not read alone (1.2.1).")
    if not (tables or {}).get("legacy"):
        notes.append("legacy_krause is empty: the Krause Table 35.9 rows are not loaded.")
    return _plain({
        "status": status, "status_label": STATUS_LABELS[status], "diabetes": diabetes,
        "metabolically_stable": stable, "weight": block, "targets": targets,
        "legacy_krause": legacy, "steps": steps, "warnings": warnings, "notes": notes,
        "known_issues_ref": "GET /renal-nutrition/reference?section=known_issues",
        "sources": [f"{SOURCE_KDOQI} - Guidelines 1, 3 and 6",
                    f"{SOURCE_KRAUSE} (legacy comparison)"],
        "disclaimer": NOT_ADVICE,
    })


# -- labs ------------------------------------------------------------------------------


def _lab_range(spec, context, sex, diabetes, on_epo):
    if context == "general":
        if spec.get("general_female") and sex == "female":
            return spec["general_female"], "normal kidney function, female"
        return spec["general"], "normal kidney function"
    if spec.get("dialysis_epo"):
        if on_epo:
            return spec["dialysis_epo"], "dialysis, on EPO"
        return spec["dialysis_no_epo"], "dialysis, not on EPO"
    if spec.get("dialysis_diabetes") and diabetes:
        return spec["dialysis_diabetes"], "dialysis, with diabetes"
    return spec["dialysis"], "dialysis"


def _status(value, low, high):
    if low is not None and value < low:
        return "low"
    return "high" if high is not None and value > high else "in_range"


def labs(data, tables=None):
    data = _object(data)
    table = _table(tables, "labs")
    sent = data["labs"] if isinstance(data.get("labs"), dict) else data
    context = _text(data, "context")
    if context is None:
        off = present(data.get("on_dialysis")) and not _flag(data["on_dialysis"])
        context = "general" if off else "dialysis"
    if context not in ("dialysis", "general"):
        raise InputError("'context' must be dialysis or general")
    sex = _text(data, "sex")
    diabetes = _flag(data.get("diabetes"))
    on_epo = not (data.get("on_epo") is False or data.get("on_epo") == "false")
    results, converted, values = [], {}, {}
    for key, spec in table.items():
        used = next(((k, f) for k, f in spec["keys"] if present(sent.get(k))), None)
        if used is None:
            continue
        name, factor = used
        raw = num(sent[name])
        if not 0 <= raw < math.inf:
            raise InputError(f"'{name}' must be a non-negative number")
        value = values[key] = raw * factor
        unit = spec["unit"]
        if factor != 1:
            converted[name] = f"{js(raw)} -> {js(round_to(value, 2))} {unit}"
        (low, high), which = _lab_range(spec, context, sex, diabetes, on_epo)
        status = _status(value, low, high)
        row = {"id": key, "label": spec["label"], "value": round_to(value, 2), "unit": unit,
               "range": {"min": low, "max": high}, "range_set": which, "status": status}
        if status != "in_range":
            row["diet_action"] = spec.get(status) or (
                "The table gives no diet action for this direction. Review with the clinician.")
        if key == "albumin":
            row["method_note"] = (
                "Normal ranges depend on the method: bromocresol green 3.5-5 g/dL, bromocresol "
                "purple 3-4.5 g/dL. The range used is the bromocresol green one unless "
                "'albumin_method' is 'bcp'.")
            if context == "general" and str(data.get("albumin_method") or "").lower() == "bcp":
                floor, top = spec["general_bcp"]
                row |= {"range": {"min": floor, "max": top},
                        "range_set": "normal kidney function, bromocresol purple",
                        "status": _status(value, floor, top)}
                if row["status"] == "low":
                    row["diet_action"] = spec["low"]
                else:
                    row.pop("diet_action", None)
            if context == "dialysis":
                target = spec["dialysis_target_min"]
                row["below_dialysis_target"] = (
                    f"below {js(target)} g/dL, the level Krause says triggers nutrition "
                    "intervention in dialysis units" if value < target else None)
            if value < 2.9:
                row["edema_risk"] = ("Below 2.9 g/dL: fluid leaks from vessels into tissue and is "
                                     "harder to remove with dialysis.")
        if key == "co2":
            row["kdoqi_2020_target"] = "24-26 mmol/L (CKD 3-5D)"
        if key == "phosphorus" and context == "dialysis":
            row["kdoqi_2020_target"] = "normal range (2.5-4.8 mg/dL), KDOQI 6.3.1"
        if key == "ferritin" and context == "dialysis" and not on_epo:
            row["range_note"] = ("The table prints '50 mcg/L without EPO'; read here as a lower "
                                 "limit.")
        results.append(row)
    if not results:
        keys = "; ".join(" | ".join(k for k, _ in spec["keys"]) for spec in table.values())
        raise InputError(f"send at least one lab. Keys: {keys}")
    out = {"context": context, "results": results,
           "out_of_range": [f"{r['label']} {r['status']}" for r in results
                            if r["status"] != "in_range"],
           "warnings": []}
    if converted:
        out["unit_conversions"] = converted
    if "calcium" in values and "phosphorus" in values:
        product = values["calcium"] * values["phosphorus"]
        above = product > 59
        out["calcium_phosphorus_product"] = {
            "value": round_to(product, 1), "limit": 59,
            "status": "above_limit" if above else "within_limit",
            "meaning": "A product over 59 raises the risk of calcium deposits in soft tissue."
            if above else "Within the limit of 59.", "source": "Krause Table 35.10"}
    first = (
        "Dialysis ranges are Krause Table 35.10 'normal for people on dialysis'. Where KDOQI 2020 "
        "differs (phosphate, bicarbonate), the result carries kdoqi_2020_target."
        if context == "dialysis" else
        "Ranges are the 'normal' column of Krause Table 35.10 (normal kidney function). Send "
        "context 'dialysis' for the dialysis column.")
    out["notes"] = [first, ("KDOQI 1.2.1: albumin, prealbumin and nPCR are not read alone. Diet is "
                    "only one cause of an abnormal value; treatment, dialysis adequacy, medicines "
                    "and illness all matter.")]
    out["sources"] = [f"{KRAUSE}: Table 35.10",
                      "SI conversion factors are standard and not in the source"]
    out["disclaimer"] = NOT_ADVICE
    return _plain(out)


# -- dialysis adequacy -----------------------------------------------------------------

TARGETS = {"urr_percent_min": 65, "ekt_v_min": 1.2, "kt_v_hd_min": 1.2, "kt_v_pd_weekly_min": 2,
           "npna_g_per_kg_day": [0.8, 1.4], "idwg_percent_max": 4, "idwg_typical_kg": 1.5}


def _urea(v, modality, sections, warnings):
    pre, post, unit = v["pre_bun_mg_dl"], v["post_bun_mg_dl"], "BUN mg/dL"
    if pre is None and v["pre_urea_mmol_l"] is not None:
        pre, post, unit = v["pre_urea_mmol_l"], v["post_urea_mmol_l"], "urea mmol/L"
    if pre is None:
        return
    if post is None:
        raise InputError("send the post-dialysis value as well as the pre-dialysis value")
    if post > pre:
        raise InputError("post-dialysis urea or BUN cannot be higher than pre-dialysis")
    urr = (pre - post) / pre * 100
    sections["urr"] = {
        "percent": round_to(urr, 1), "ratio": round_to(urr / 100, 3),
        "target": "65% or more reduction (Krause)", "adequate": urr >= TARGETS["urr_percent_min"],
        "from": f"{js(pre)} -> {js(post)} ({unit})",
        "note": "URR is unit-free. It does not adjust for urea generation or fluid removal, "
                "unlike Kt/V."}
    if modality == "pd":
        warnings.append("URR is a hemodialysis measure. For peritoneal dialysis use weekly Kt/V.")
    hours, litres, weight = v["session_hours"], v["uf_litres"], v["post_weight_kg"]
    if hours is None or litres is None or weight is None or modality != "hd":
        return
    ratio = post / pre
    inside = ratio - 0.008 * hours
    if inside <= 0:
        raise InputError("post/pre urea ratio is too low for the Daugirdas equation with this "
                         "session length: check the values")
    single = -math.log(inside) + (4 - 3.5 * ratio) * (litres / weight)
    equilibrated = single - 0.6 * single / hours + 0.03
    sections["kinetic_modeling"] = {
        "sp_kt_v": round_to(single, 2), "ekt_v": round_to(equilibrated, 2),
        "ekt_v_adequate": equilibrated >= TARGETS["ekt_v_min"],
        "equation": "spKt/V = -ln(R - 0.008 t) + (4 - 3.5 R) x UF / W; eKt/V = spKt/V - 0.6 "
                    "spKt/V / t + 0.03 (Daugirdas 1993 and 1995, thrice-weekly schedules)",
        "source": "Not in the supplied Krause or KDOQI documents. Krause says Kt/V is normally "
                  "computed by program."}


def adequacy(data):
    data = _object(data)
    modality = str(data.get("modality") or "").strip().lower()
    if modality not in DIALYSIS:
        raise InputError("'modality' is required: hd or pd")
    v = _read(data, {key: _span(low, high) for key, low, high in (
        ("pre_bun_mg_dl", 1, 500), ("post_bun_mg_dl", 0, 500), ("pre_urea_mmol_l", 0.5, 180),
        ("post_urea_mmol_l", 0, 180), ("session_hours", 0.5, 12), ("uf_litres", 0, 15),
        ("post_weight_kg", 25, 300), ("kt_v", 0, 10), ("ekt_v", 0, 10), ("weekly_kt_v", 0, 15),
        ("npna", 0, 5), ("npcr", 0, 5), ("pre_dialysis_weight_kg", 25, 300),
        ("dry_weight_kg", 25, 300))})
    sections, warnings = {}, []
    _urea(v, modality, sections, warnings)
    if v["kt_v"] is not None:
        if modality == "hd":
            sections["kt_v"] = {"value": v["kt_v"], "target": "above 1.2 for hemodialysis",
                                "adequate": v["kt_v"] >= TARGETS["kt_v_hd_min"]}
        else:
            warnings.append("kt_v was ignored for peritoneal dialysis: send weekly_kt_v.")
    if v["ekt_v"] is not None:
        sections["ekt_v_reported"] = {"value": v["ekt_v"], "target": "1.2 or greater",
                                      "adequate": v["ekt_v"] >= TARGETS["ekt_v_min"]}
    if v["weekly_kt_v"] is not None:
        if modality == "pd":
            sections["weekly_kt_v"] = {
                "value": v["weekly_kt_v"],
                "target": "weekly Kt/V of 2 or more for peritoneal dialysis",
                "adequate": v["weekly_kt_v"] >= TARGETS["kt_v_pd_weekly_min"]}
        else:
            warnings.append("weekly_kt_v was ignored for hemodialysis.")
    protein = v["npcr"] if v["npna"] is None else v["npna"]
    if protein is not None:
        low, high = TARGETS["npna_g_per_kg_day"]
        status = _status(protein, low, high)
        sections["npna"] = {
            "value": protein, "target_g_per_kg_day": {"min": low, "max": high}, "status": status,
            "action": {
                "high": "The patient may need to cut protein, or may be catabolic or eating a lot "
                        "of protein.",
                "low": "The patient may need more protein. With residual urine, a small volume "
                       "changes the result a lot: keep a 48-hour urine collection.",
            }.get(status),
            "note": "KDOQI 2020 calls this nPCR. It assumes the patient is not catabolic from "
                    "infection, fever, surgery or trauma, and is a good check of a stable "
                    "patient's protein intake alongside the diet history and albumin."}
    before, dry = v["pre_dialysis_weight_kg"], v["dry_weight_kg"]
    if before is not None or dry is not None:
        if before is None or dry is None:
            raise InputError("send both pre_dialysis_weight_kg and dry_weight_kg (the previous "
                             "post-dialysis weight)")
        gain = before - dry
        percent = gain / dry * 100
        over = percent > TARGETS["idwg_percent_max"]
        sections["interdialytic_weight_gain"] = {
            "kg": round_to(gain, 2), "percent_of_dry_weight": round_to(percent, 1),
            "status": "above_limit" if over else
            "below_dry_weight" if gain < 0 else "within_limit",
            "limit": "under 4% of body weight between sessions; about 1.5 kg is the usual gain "
                     "(Krause Table 35.10)",
            "action": "Cut salty foods and fluid; Krause suggests limiting fluid to about 3 cups "
                      "plus urine output." if over else None}
    if not sections:
        raise InputError("nothing to assess. Send pre_bun_mg_dl + post_bun_mg_dl (or the urea "
                         "mmol/L pair), kt_v, ekt_v, weekly_kt_v, npna, or "
                         "pre_dialysis_weight_kg + dry_weight_kg")
    flags = []
    for name, section in sections.items():
        if section.get("adequate") is False or section.get("ekt_v_adequate") is False:
            flags.append(f"{name} below target")
        if section.get("status") not in (None, "in_range", "within_limit"):
            flags.append(f"{name} {section['status']}")
    return _plain({
        "modality": modality, "sections": sections, "flags": flags, "warnings": warnings,
        "notes": [("Low URR or Kt/V means underdialysis, which also raises BUN and lowers "
                  "appetite. Fix the dialysis dose first; diet changes cannot replace it.")],
        "sources": [f"{KRAUSE}: Table 35.10 and the Evaluation of Dialysis Efficacy text"],
        "disclaimer": NOT_ADVICE,
    })


# -- monitoring, plan, emergency diet and reference ------------------------------------


def monitoring(status, ckd_stage):
    if status in DIALYSIS:
        often = "at least monthly"
    elif status == "transplant":
        often = "at least every 3 months"
    elif status == "ckd_1_2":
        often = "at least every 6 months"
    elif ckd_stage == 3:
        often = "at least every 6 months (CKD 1-3)"
    elif ckd_stage and ckd_stage >= 4:
        often = "at least every 3 months (CKD 4-5)"
    else:
        often = "every 6 months in CKD 3, every 3 months in CKD 4-5"
    out = {"weight_and_bmi": {"frequency": often, "statement": "KDOQI 2020 1.1.5"}}
    if status != "ckd_1_2":
        out["nutrition_screening"] = {"frequency": "at least twice a year",
                                      "statement": "KDOQI 2020 1.0.1"}
        out["full_assessment"] = {
            "frequency": "within 90 days of starting dialysis, then yearly or when screening or "
                         "referral calls for it" if status in DIALYSIS
            else "yearly, or when screening or referral calls for it",
            "statement": "KDOQI 2020 1.0.3"}
        out["diet_record"] = {
            "method": "3-day food record, including dialysis and non-dialysis days",
            "statement": "KDOQI 2020 1.6.2"}
    if status in DIALYSIS:
        out["composite_index"] = {"tool": "7-point Subjective Global Assessment",
                                  "statement": "KDOQI 2020 1.5.1"}
    if status == "hd":
        out["body_composition"] = {
            "tool": "multi-frequency bioimpedance when available, 30 minutes or more after "
                    "dialysis", "statement": "KDOQI 2020 1.1.1"}
    out["labs"] = {"note": "Serum potassium, phosphate, calcium, bicarbonate and albumin per the "
                   "unit's schedule. Use POST /renal-nutrition/labs. Albumin and nPCR are not "
                   "read alone (1.2.1)."}
    return out


def plan(data, tables=None):
    data = _object(data)
    errors, out, notes = {}, {}, []
    status = _text(data, "status")
    ckd_stage = num(data["ckd_stage"]) if present(data.get("ckd_stage")) else None
    if present(data.get("creatinine_mg_dl")) or present(data.get("creatinine_umol_l")):
        try:
            found = out["stage"] = stage(data)
        except InputError as error:
            errors["stage"] = str(error)
        else:
            if status is None:
                status = found["requirements_status"]
                if ckd_stage is None:
                    ckd_stage = found["requirements_ckd_stage"]
                notes.append(f"Status '{status}' was taken from the eGFR stage. Send status to "
                             "override, or hd/pd/transplant if on dialysis or transplanted.")
    if status is None:
        raise InputError("send 'status' (ckd_1_2, ckd_3_5, hd, pd, transplant) or creatinine "
                         "with sex and age_years so the stage can be worked out")
    if status not in STATUSES:
        raise InputError(f"'status' must be {', '.join(STATUSES)}")
    wanted = data.get("ckd_stage") if ckd_stage is None else ckd_stage
    try:
        out["requirements"] = requirements(
            {**data, "status": status, "ckd_stage": wanted}, tables)
    except InputError as error:
        errors["requirements"] = str(error)
    if isinstance(data.get("labs"), dict):
        body = {key: data.get(key) for key in ("diabetes", "sex", "on_epo", "albumin_method")}
        body |= {"labs": data["labs"],
                 "context": "dialysis" if status in DIALYSIS else "general"}
        try:
            out["labs"] = labs(body, tables)
        except (InputError, TablesMissing) as error:
            errors["labs"] = str(error)
    if isinstance(data.get("adequacy"), dict):
        if status in DIALYSIS:
            try:
                out["adequacy"] = adequacy({"modality": status, **data["adequacy"]})
            except InputError as error:
                errors["adequacy"] = str(error)
        else:
            notes.append("adequacy was ignored: it applies to hd and pd only.")
    out["monitoring"] = monitoring(status, ckd_stage)
    if not any(key in out for key in ("requirements", "labs", "adequacy")):
        raise InputError(next(iter(errors.values()), "nothing to calculate"))
    result = {"status": status, **out, "errors": errors, "notes": notes}
    if status in DIALYSIS:
        result["emergency_diet"] = "GET /renal-nutrition/emergency-diet"
    return _plain(result | {"sources": [SOURCE], "disclaimer": NOT_ADVICE})


def emergency_diet(tables=None):
    return {**_table(tables, "emergency_diet"), "source": f"{KRAUSE}: Box 35.3",
            "disclaimer": NOT_ADVICE}


def _legacy_section(tables):
    return {"table": "Krause Table 35.9 (KDOQI 2000, Wiggins 2002)",
            "per_kg_basis": "ideal body weight", "rows": _table(tables, "legacy"),
            "notes": tables.get("legacy_notes", {}),
            "warning": "Older than KDOQI 2020. Use for comparison only."}


def _labs_section(tables):
    shown = {}
    for key, spec in _table(tables, "labs").items():
        dialysis = spec.get("dialysis")
        shown[key] = {"label": spec["label"], "unit": spec["unit"],
                      "input_keys": [k for k, _ in spec["keys"]],
                      "normal_kidney_function": spec["general"],
                      "dialysis": spec.get("dialysis_epo") if dialysis is None else dialysis}
    return {"table": "Krause Table 35.10", "context_options": ["dialysis", "general"],
            "labs": shown}


SECTIONS = {
    "kdoqi_2020": lambda t: {"source": SOURCE_KDOQI, "statements": TEXT["kdoqi_2020"]},
    "legacy_krause": _legacy_section,
    "labs": _labs_section,
    "adequacy": lambda t: {
        "table": "Krause Table 35.10 and Evaluation of Dialysis Efficacy text",
        "targets": TARGETS,
        "formulas": {"urr": "(pre BUN - post BUN) / pre BUN",
                     "kt_v": "K = urea clearance of the dialyzer, t = time, V = urea "
                             "distribution volume",
                     "ekt_v": "equilibrated Kt/V, adjusted for urea rebound after dialysis"}},
    "weight_adjustment": lambda t: {
        "table": "KDOQI 2020 body weight table",
        "hamwi_ibw": "women 100 lb for the first 5 ft + 5 lb per inch; men 106 lb + 6 lb per "
                     "inch; -10% small frame, +10% large frame",
        "adjust_when": "weight under 95% or over 115% of ideal or standard weight",
        "adjusted_bw_general": "IBW + (actual - IBW) x 0.25",
        "adjusted_bw_for_prescriptions": "edema-free weight + (standard - edema-free) x 0.25",
        "percent_usual_bw": "(usual - current) / usual x 100"},
    "monitoring": lambda t: {"statements": [
        s for s in TEXT["kdoqi_2020"]
        if s["id"] in ("1.0.1", "1.0.3", "1.1.5", "1.2.1", "1.5.1", "1.6.2")]},
    "ckd_stages": lambda t: {
        "equation": "CKD-EPI 2021 creatinine (not in the supplied documents)",
        "g_categories": [{"id": i, "egfr": e} for i, e in (
            ("G1", "90 or more"), ("G2", "60-89"), ("G3a", "45-59"), ("G3b", "30-44"),
            ("G4", "15-29"), ("G5", "under 15"))],
        "a_categories": [{"id": i, "acr_mg_g": a} for i, a in (
            ("A1", "under 30"), ("A2", "30-300"), ("A3", "over 300"))],
        "statuses": STATUS_LABELS},
    "emergency_diet": lambda t: _table(t, "emergency_diet"),
    "known_issues": lambda t: TEXT["known_issues"],
}
RELATED = [
    "GET /renal (renal exchange food list)",
    "POST /meals/analyze with clinical_conditions kidney_disease (single-meal screen)",
    "POST /energy/requirements (general energy engine; not used for renal targets)",
    "GET /dri (calcium and other micronutrient reference)",
]


def reference_catalog(section, tables=None):
    if present(section):
        key = str(section).strip().lower()
        if key not in SECTIONS:
            raise InputError(f"unknown section '{str(section)[:40]}'. Use {', '.join(SECTIONS)}")
        return _plain({"source": SOURCE, "section": key, key: SECTIONS[key](tables),
                       "disclaimer": NOT_ADVICE})
    out = {"source": SOURCE, "sections": list(SECTIONS), "disclaimer": NOT_ADVICE}
    for key, build in SECTIONS.items():
        try:
            out[key] = build(tables)
        except TablesMissing:
            out[key] = None
    out["related_endpoints"] = RELATED
    return _plain(out)
