"""Care plan assessment, ported from the first stage of buildCarePlan (src/carePlan.js).

Pure: no I/O. `parts` holds the results of the other engines (growth, energy, biochem,
nfpe, diet) and `parts["errors"]` says why any of them failed.
tests/fixtures/careplan_assessment.json holds the answers the JavaScript gives.
"""

import re

from cnr_api.careplan.classify import adult_bmi_class, weight_loss_significance_bracketed
from cnr_api.clinical.energy import round_to

SPECIALIST_MODULES = (
    (r"ckd|renal|kidney|dialys", "kidney disease", "POST /renal-nutrition/plan",
     "protein, potassium, phosphorus and fluid targets differ from the general figures here"),
    (r"diabet|gdm", "diabetes", "POST /diabetes/plan",
     "carbohydrate distribution and glucose targets"),
    (r"critical|icu|ventilat|sepsis", "critical illness",
     "POST /critical-care/protein-by-stress",
     "protein and energy are set by metabolic stress, and a measured REE is preferred"),
    (r"burn", "burns", "POST /burn-nutrition/*", "burn-specific energy and protein"),
)


def _dict(value):
    return value if isinstance(value, dict) else {}


def _set(value):
    """JavaScript truthiness: an empty list or dict counts as supplied."""
    return value not in (None, False, 0, "")


def _pick(source, *keys):
    return {key: source[key] for key in keys if key in source}


def specialist_modules(conditions):
    return [
        {"condition": name, "use": use, "why": why}
        for pattern, name, use, why in SPECIALIST_MODULES
        if any(re.search(pattern, c, re.IGNORECASE) for c in conditions)
    ]


def lab_flags(biochem):
    """The results that are outside their reference range."""
    flags = []
    for row in _dict(biochem).get("results") or []:
        if row.get("status") not in ("low", "high"):
            continue
        sent = _dict(row.get("input"))

        def first(key, default=None, row=row, sent=sent):
            value = row.get(key)
            if value is None:
                value = sent.get(key)
            return default if value is None else value

        flags.append({
            "analyte": first("analyte", "result"),
            "status": row["status"],
            "value": first("value"),
            "unit": first("unit"),
            "range": _dict(row.get("range")).get("display"),
        })
    return flags


def protein_target(req, illness, malnourished):
    """Protein reference in g/kg/day: DRI RDA by age, with an illness range for adults."""
    patient = req["patient"]
    age = patient["ageYears"]
    if patient["child"]:
        if age < 1:
            return {"perKg": None, "basis": "Infants: breast milk or formula meets protein needs "
                    "(DRI AI 1.52 g/kg to 6 months, RDA 1.2 g/kg 7 to 12 months). No separate "
                    "protein target set."}
        grams = 1.05 if age < 4 else 0.95 if age < 14 else 0.85
        more = (". Catch-up growth needs more: follow the IMPOW/inpatient protocol"
                if malnourished else "")
        return {"perKg": grams, "basis": f"DRI RDA {grams} g/kg/day for this age{more}"}
    if patient["pregnancy"] is not None:
        return {"perKg": 1.1,
                "basis": "DRI RDA 1.1 g/kg/day (pregnancy, second and third trimester)"}
    if patient["lactation"] is not None:
        return {"perKg": 1.3, "basis": "DRI RDA 1.3 g/kg/day (lactation)"}
    if illness or malnourished:
        return {"perKg": 1.25, "range": [1.0, 1.5], "basis": "Illness or malnutrition: usual "
                "clinical range 1.0 to 1.5 g/kg/day, midpoint used. Adjust to the condition and "
                "to renal and hepatic function"}
    if age >= 65:
        return {"perKg": 1.0, "range": [1.0, 1.2], "basis": "Older adult: 1.0 to 1.2 g/kg/day is "
                "commonly advised; 1.0 used (DRI RDA for adults is 0.8)"}
    return {"perKg": 0.8, "basis": "DRI RDA 0.8 g/kg/day for healthy adults"}


def build_assessment(req, parts=None):
    parts = parts or {}
    patient, anthro, clinical = req["patient"], req["anthro"], req["clinical"]
    errors = parts.get("errors") or {}
    adult = not patient["child"]
    warnings, assumptions = [], []
    unavailable = [{"section": s, "reason": r} for s, r in errors.items()]

    def missing(section, reason):
        unavailable.append({"section": section, "reason": reason})

    height = anthro["heightCm"] / 100 if anthro["heightCm"] else None
    weight = anthro["weightKg"]
    bmi = weight / (height * height) if height else None
    anthropometric = {
        "weight_kg": weight,
        "height_cm": anthro["heightCm"],
        "bmi": None if bmi is None else round_to(bmi, 1),
    }
    bmi_class = None
    if adult and bmi is not None:
        bmi_class = adult_bmi_class(bmi)
        anthropometric["bmi_class"] = bmi_class["code"]
        if anthro["waistCm"]:
            anthropometric["waist_cm"] = anthro["waistCm"]
    if adult and bmi is None:
        missing("anthropometric.bmi", "height_cm was not supplied")
    if anthro["muacMm"]:
        anthropometric["muac_mm"] = anthro["muacMm"]
    if anthro["oedema"]:
        anthropometric["bilateral_pitting_oedema"] = True
    growth = parts.get("growth")
    if patient["child"]:
        if growth is not None:
            anthropometric["growth"] = _pick(
                growth, "attention", "acute_malnutrition_signals", "indicators", "not_assessed"
            )
        elif not errors.get("growth"):
            missing("anthropometric.growth", "WHO growth indicators were not available")

    loss, usual, days = anthro["lossPct"], anthro["usualKg"], anthro["lossDays"]
    if loss is None and usual and usual > weight:
        loss = round_to((usual - weight) / usual * 100, 1)
    history = None
    if loss is not None and loss > 0:
        significance = weight_loss_significance_bracketed(loss, days) if days else None
        significance = significance or {}
        history = {
            "usual_weight_kg": usual,
            "loss_percent": loss,
            "period_days": days,
            "significance": significance.get("level", "period_not_given"),
            "interval": significance.get("interval"),
            "intentional": anthro["intentional"],
        }
        if not days:
            warnings.append("Weight loss was given without weight_loss_days, so its clinical "
                            "significance could not be graded.")

    biochem = parts.get("biochem")
    flags = lab_flags(biochem)
    biochemical = None
    if biochem is not None:
        summary = _dict(biochem.get("summary"))
        biochemical = {**_pick(summary, "headline"), "outside_range": flags}

    nfpe = parts.get("nfpe")
    aspen, examined = None, None
    if nfpe is not None:
        aspen = nfpe.get("aspen")
        findings = _dict(nfpe.get("findings"))
        examined = {
            "aspen": _pick(aspen, "context", "status", "summary") if aspen else None,
            "sites_flagged": _dict(nfpe.get("sites")).get("flagged"),
            "possible_nutrition_etiologies":
                (findings.get("possible_nutrition_etiologies") or [])[:3],
            "nonnutritional_causes_to_exclude":
                findings.get("nonnutritional_causes_to_exclude") or [],
        }

    engine = parts.get("energy") or {}
    recommended = engine.get("recommended")
    kind = "equation_based" if recommended else None
    if not recommended and adult and patient["ageYears"] >= 18:
        recommended = {
            "id": "weight_based_30_kcal_per_kg",
            "kcal": round_to(30 * weight),
            "reason": "Provisional weight-based estimate of 30 kcal/kg/day (the usual clinical "
                      "range is 25 to 35), used because no equation-based total energy estimate "
                      "applied",
        }
        kind = "provisional_weight_based"
        warnings.append(
            "The total energy figure is a provisional weight-based estimate, not a prescription: "
            "no IOM or REE-based total applied to this patient. Confirm it with a measured REE or "
            "an equation chosen by the clinician."
        )
    ree = _dict(engine.get("ree")).get("kcal")
    includes = None
    if recommended:
        if kind == "provisional_weight_based":
            includes = ("A whole-day estimate from body weight. It is not built from REE, so it "
                        "carries no activity or stress factor.")
        elif recommended["id"].startswith("ree_"):
            includes = ("Resting energy expenditure multiplied by the stress and activity factors "
                        "supplied.")
        else:
            includes = ("An IOM equation for total energy: it already includes physical activity "
                        "at the PAL used (and any pregnancy or lactation add-on). It is not REE.")
    else:
        missing("requirements.energy", errors.get("energy") or "energy could not be calculated "
                "(adults need height_cm; children need height_cm and activity)")
    supplied = ("pal_category", "pal", "activities", "activity_factor")
    if (_set(engine.get("activity")) and patient["ageMonths"] >= 36
            and not any(_set(req["activity"].get(k)) for k in supplied)):
        assumptions.append("No activity level supplied, so a sedentary PAL was assumed for the "
                           "energy estimate.")
    for warning in engine.get("warnings") or []:
        if warning not in warnings:
            warnings.append(warning)

    acute = _dict(growth).get("acute_malnutrition_signals")
    level = _dict(acute).get("level")
    child_acute = bool(
        patient["child"] and ((level and level != "none") or anthro["oedema"])
    )
    severe_acute = level == "severe" or bool(anthro["oedema"])
    status = _dict(aspen).get("status") or ""
    aspen_malnutrition = "criteria_met" in status
    underweight_adult = bool(adult and bmi is not None and bmi < 18.5)
    significant_loss = bool(history and history["significance"] in ("significant", "severe"))
    malnourished = bool(
        child_acute or aspen_malnutrition or underweight_adult or significant_loss
    )
    illness = bool(clinical["conditions"] or clinical["stress"])

    energy_pct = _dict(_dict(parts.get("diet")).get("energy")).get("percent_of_target")
    intake = _dict(req.get("intake")).get("energy_kcal")
    if energy_pct is None and intake is not None and recommended:
        energy_pct = round_to(intake / recommended["kcal"] * 100)

    return {
        "anthropometric": anthropometric,
        "bmi": bmi,
        "bmi_class": bmi_class,
        "loss_pct": loss,
        "weight_history": history,
        "flags": flags,
        "biochemical": biochemical,
        "aspen": aspen,
        "clinical_assessment": examined,
        "recommended": recommended,
        "energy_kind": kind,
        "ree_kcal": ree,
        "energy_includes": includes,
        "acute": acute,
        "child_acute": child_acute,
        "severe_acute": severe_acute,
        "aspen_malnutrition": aspen_malnutrition,
        "underweight_adult": underweight_adult,
        "significant_loss": significant_loss,
        "malnourished": malnourished,
        "illness": illness,
        "energy_pct": energy_pct,
        "protein": protein_target(req, illness, malnourished),
        "specialist": specialist_modules(clinical["conditions"]),
        "warnings": warnings,
        "assumptions": assumptions,
        "unavailable": unavailable,
    }
