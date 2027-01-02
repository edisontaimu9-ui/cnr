"""One-call care plan: joins the ported stages, as buildCarePlan did (src/carePlan.js).

Pure: no I/O. The caller runs the other engines and passes their results as `parts`.
tests/fixtures/careplan_build.json holds the answers the JavaScript gives.
"""

from datetime import UTC, datetime

from cnr_api.careplan import gaps
from cnr_api.careplan.assessment import build_assessment
from cnr_api.careplan.coding import add_codes
from cnr_api.careplan.diagnosis import build_diagnoses
from cnr_api.careplan.intervention import build_intervention
from cnr_api.careplan.monitoring import build_monitoring
from cnr_api.careplan.note import render_note
from cnr_api.careplan.prescription import build_prescription
from cnr_api.clinical.energy import round_to

SOURCE = (
    "Composed from the API's own engines: WHO growth references, IOM/Mifflin-St Jeor energy "
    "(Krause 16th ed. ch. 2), biochemistry and NFPE references (clinical_reference_values), DRI "
    "dietary assessment, Academy/ASPEN malnutrition characteristics, NCP terminology (2020 "
    "edition)"
)
DISCLAIMER = (
    "A draft generated from the data supplied. It does not replace a dietitian's or clinician's "
    "assessment. Check every figure, diagnosis and plan against the patient and local protocols "
    "before it goes in the record."
)


def _energy(a, parts):
    recommended = a["recommended"]
    if not recommended:
        return None
    engine = parts.get("energy") or {}
    ree, resting = a["ree_kcal"], engine.get("ree")
    return {
        "recommended": recommended,
        "ree": resting,
        "estimates": engine.get("estimates") or [],
        "stress": engine.get("stress"),
        "resting_energy_expenditure": {
            "kcal": None if ree is None else round_to(ree),
            "method": (resting or {}).get("method"),
            "note": "REE could not be calculated (needs height for an adult, or a measured "
                    "value)." if ree is None
            else "Energy at rest only. It is not the total energy requirement.",
        },
        "total_energy_estimate": {
            "kcal": recommended["kcal"],
            "kind": a["energy_kind"],
            "provisional": a["energy_kind"] == "provisional_weight_based",
            "basis": recommended["id"],
            "includes": a["energy_includes"],
            "ratio_to_ree": round_to(recommended["kcal"] / ree, 2) if ree else None,
        },
    }


def build_care_plan(req, parts=None, terminology=None, now=None):
    """`req` is parse_care_plan_request()["data"]."""
    parts = parts or {}
    patient, clinical = req["patient"], req["clinical"]
    a = build_assessment(req, parts)
    req = {**req, "severeAcute": a["severe_acute"]}
    rx = build_prescription(req, a, parts)
    prescription, screen, risk = (
        rx["prescription"], rx["refeeding_screen"], rx["refeeding_risk"]
    )
    ncst, goal, dietary = rx["ncst"], rx["goal"], rx["dietary"]
    warnings = rx["warnings"]

    found = build_diagnoses({
        **a, "req": req, "parts": parts, "protein_pct": rx["protein_pct"],
        "terminology": terminology,
    })
    diagnosis = found["diagnosis"]
    diagnoses = diagnosis["statements"]
    warnings += found["warnings"]
    meal_plan = parts.get("mealPlan")
    if meal_plan is not None and a["energy_kind"] == "provisional_weight_based":
        warnings.append(
            "The meal plan is sized to a provisional energy estimate. Resize it once total "
            "energy needs are confirmed."
        )

    intervention = build_intervention({
        "req": req, "diagnoses": diagnoses, "prescription": prescription, "goal": goal,
        "refeedingRisk": risk, "childAcute": a["child_acute"],
        "malnourished": a["malnourished"], "mealPlan": meal_plan,
        "gaps": found["micronutrient_gaps"], "screen": screen, "ncst": ncst,
    })
    if a["specialist"]:
        intervention["specialist_modules"] = a["specialist"]

    monitoring = build_monitoring({
        "req": req, "diagnoses": diagnoses, "prescription": prescription,
        "childAcute": a["child_acute"], "refeedingRisk": risk, "flags": a["flags"],
        "screen": screen, "init": parts.get("refeedingInit"),
        "malnourished": a["malnourished"], "goal": goal,
        "weightHistory": a["weight_history"], "clinicalAssessment": a["clinical_assessment"],
        "dietary": dietary, "parts": parts, "ncst": ncst,
    })
    for warning in monitoring.pop("warnings"):
        if warning not in warnings:
            warnings.append(warning)

    days = (parts.get("diet") or {}).get("days_assessed") or 0
    wanted = req.get("mealPlan")
    avoid = (wanted or {}).get("avoid")
    context = {
        "bmi": a["bmi"], "lossPct": a["loss_pct"], "weightHistory": a["weight_history"],
        "malnourished": a["malnourished"], "childAcute": a["child_acute"], "acute": a["acute"],
        "screen": screen, "refeedingRisk": risk, "flags": a["flags"],
        "specialist": a["specialist"], "energyKind": a["energy_kind"],
        "energyPct": a["energy_pct"], "proteinPct": rx["protein_pct"], "diagnoses": diagnoses,
        "parts": parts, "dietDays": days, "hasDietDays": days > 0,
        "hasLabs": bool((parts.get("biochem") or {}).get("results")),
        "mealPlanRequested": wanted is not None,
        "mealPlanAvoid": bool(len(avoid) if isinstance(avoid, list) else avoid),
        "termValidated": diagnosis["terminology"]["validated"],
    }
    missing = gaps.find_missing_information(req, context)
    clinical_warnings = gaps.build_clinical_warnings(
        req,
        {**context, "missing": missing, "inputWarnings": req.get("inputWarnings") or []},
    )

    anthropometric = a["anthropometric"]
    if ncst:
        anthropometric["ncst"] = ncst
    protein = rx["protein"]
    if now is None:
        now = datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")

    plan = {
        "subject": {
            "name": patient["name"], "id": patient["id"], "sex": patient["sex"],
            "age_years": round_to(patient["ageYears"], 2), "age_months": patient["ageMonths"],
            "setting": patient["setting"],
            "group": "child_or_adolescent" if patient["child"] else "adult",
        },
        "generated_at": now,
        "status": "draft_for_clinician_review",
        "adime": {
            "assessment": {
                "anthropometric": anthropometric,
                "weight_history": a["weight_history"],
                "biochemical": a["biochemical"],
                "clinical": a["clinical_assessment"],
                "client_history": {
                    "conditions": clinical["conditions"],
                    "symptoms": clinical["symptoms"],
                    "appetite": clinical["appetite"],
                },
                "dietary": dietary,
                "requirements": {
                    "energy": _energy(a, parts),
                    "protein": {
                        "g_per_kg": protein["perKg"],
                        "range_g_per_kg": protein.get("range"),
                        "basis": protein["basis"],
                    },
                    "prescription_goal": goal,
                },
                "refeeding_risk": risk,
                "refeeding_screen": screen,
            },
            "diagnosis": diagnosis,
            "intervention": intervention,
            "monitoring_evaluation": monitoring,
        },
        "assumptions": a["assumptions"],
        "warnings": warnings,
        "sections_unavailable": a["unavailable"],
        "missing_information": missing,
        "clinical_warnings": clinical_warnings,
        "data_completeness": gaps.data_completeness(missing),
        "sources": [SOURCE],
        "disclaimer": DISCLAIMER,
    }
    plan["note"] = {"format": "markdown", "text": render_note(plan)}
    other = (terminology or {}).get("other")
    if other:
        add_codes(plan, other, found["micronutrient_gaps"] or [])
    elif "other_error" in (terminology or {}):
        plan["adime"]["ncp_coding"] = {
            "edition": "2020", "status": "not_available", "reason": terminology["other_error"]}
    return plan
