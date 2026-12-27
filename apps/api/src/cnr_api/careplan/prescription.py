"""Refeeding risk, energy and protein prescription and diet summary of a care plan.

Ported from the second stage of buildCarePlan (src/carePlan.js). Pure: no I/O.
`assessment` is what assessment.build_assessment returned.
tests/fixtures/careplan_prescription.json holds the answers the JavaScript gives.
"""

import re

from cnr_api.careplan import ncst as ncst_rules
from cnr_api.careplan.refeeding_screen import electrolyte_status, screen_adult
from cnr_api.clinical.energy import js, round_to

CHILD_ACUTE_FEEDING_ADVICE = (
    "No calculated starting target is set: the Malawi IMPOW protocol for the child's "
    "classification sets the feed. IMPOW lists urea and electrolytes for acutely unwell children "
    "and those referred for inpatient care."
)
CHILD_LYTE_ACTION = (
    "IMPOW lists urea and electrolytes for acutely unwell children and those referred for "
    "inpatient care."
)
LOW_LYTE = re.compile(r"potass|phosph|magnes", re.IGNORECASE)
HIV = re.compile(r"hiv|aids", re.IGNORECASE)


def _dict(value):
    return value if isinstance(value, dict) else {}


def _pick(source, names):
    """Copy {new_name: old_name}, leaving out what the source does not have."""
    return {new: source[old] for new, old in names.items() if old in source}


def _names(missing):
    return ", ".join(m["item"].replace("baseline_", "", 1) for m in missing)


def first_sentence(text):
    return re.split(r"(?<=\.)\s", text)[0] if isinstance(text, str) else None


def child_reasons(req, assessment, energy_pct, parts):
    """The paediatric refeeding rules. Adults are screened by screen_adult."""
    reasons = []
    loss = assessment["loss_pct"]
    if loss is not None and loss >= 15:
        reasons.append(f"weight loss {js(loss)}%")
    if energy_pct is not None and energy_pct < 50:
        reasons.append("very little recent intake")
    reasons += [
        f"low {f['analyte']}" for f in assessment["flags"]
        if f["status"] == "low" and LOW_LYTE.search(str(f["analyte"]))
    ]
    acute = _dict(_dict(parts.get("growth")).get("acute_malnutrition_signals"))
    if req["patient"]["child"] and (acute.get("level") == "severe" or req["anthro"]["oedema"]):
        reasons.append("severe acute malnutrition")
    return reasons or None


def refeeding_advice(init, missing, severely_low):
    """Every figure about the start comes from the stored ASPEN reference (`init`)."""
    lead = []
    if missing:
        verb = "are" if len(missing) > 1 else "is"
        lead.append(
            f"Baseline {_names(missing)} {verb} missing: check potassium, magnesium and "
            "phosphorus before nutrition starts (ASPEN). They are not assumed normal."
        )
    if severely_low:
        note = _dict(init).get("delayInitiationNote")
        lead.append(note if note is not None else (
            "Pre-feeding phosphorus, potassium or magnesium is severely low: delay starting or "
            "increasing calories until corrected (ASPEN)."
        ))
    if not init:
        return " ".join([*lead, (
            "Do not start at the goal. The refeeding reference could not be read here, so the "
            "starting target and advancement are not set: use POST /refeeding/initiation before "
            "feeding."
        )])
    calories = init.get("initialCalories")
    if calories:
        total = calories["rangeTotalKcalFirst24h"]
        per_kg = calories["rangeKcalPerKgPerDay"]
        sentence = first_sentence(init.get("advancement"))
        start = (
            f"Starting target {js(total[0])} to {js(total[1])} kcal/day for the first 24 hours "
            f"({js(per_kg[0])} to {js(per_kg[1])} kcal/kg). {sentence or ''}"
        )
    else:
        percent = init["initialNutrition"]["maxPercentOfGoal"]
        start = (
            f"Starting nutrition is limited to {js(percent[0])} to {js(percent[1])}% of the goal "
            "at first."
        )
    after = "Once the electrolytes are corrected: " if severely_low else ""
    text = " ".join([*lead, (
        f"Do not start at the goal. {after}{start} (ASPEN 2020 consensus, from the stored "
        "refeeding reference.)"
    )])
    return re.sub(r"\s+", " ", text).strip()


def _initial_target(init, kcal):
    init = _dict(init)
    if init.get("initialCalories"):
        source = init["initialCalories"]
        out = _pick(source, {"energy_kcal_range": "rangeTotalKcalFirst24h",
                             "kcal_per_kg_range": "rangeKcalPerKgPerDay"})
        out["window"] = "first 24 hours"
        return out | _pick(source, {
            "alternative_dextrose_g_first_24h": "alternativeAbsoluteDextroseGramsFirst24h",
            "note": "note",
        })
    if init.get("initialNutrition"):
        source = init["initialNutrition"]
        percent = source["maxPercentOfGoal"]
        span = [round_to(kcal * p / 100) for p in percent[:2]] if kcal else None
        return {
            "energy_kcal_range": span,
            "max_percent_of_goal": percent,
            "window": "at the start of feeding",
        } | _pick(source, {"glucose_infusion_rate_mg_kg_min": "glucoseInfusionRateMgKgMin",
                           "note": "note"})
    return None


def build_prescription(req, assessment, parts=None):
    parts = parts or {}
    patient, anthro, clinical = req["patient"], req["anthro"], req["clinical"]
    errors = parts.get("errors") or {}
    a = assessment
    bmi, loss, child_acute = a["bmi"], a["loss_pct"], a["child_acute"]
    energy_pct, recommended = a["energy_pct"], a["recommended"]
    weight = anthro["weightKg"]
    warnings = list(a["warnings"])
    labs_error = errors.get("biochem")
    results = _dict(parts.get("biochem")).get("results")
    severely_low = clinical["electrolytesSeverelyLow"]

    screen = None
    if patient["ageYears"] >= 18:
        screen = screen_adult(
            context=clinical["context"], appetite=clinical["appetite"],
            intake=clinical["intake"], severely_low=severely_low, bmi=bmi, loss=loss,
            loss_days=anthro["lossDays"], energy_percent=energy_pct,
            malnourished=a["malnourished"], results=results, labs_error=labs_error,
        )
    reasons_child = (
        child_reasons(req, a, energy_pct, parts) if patient["ageYears"] < 18 else None
    )
    if screen:
        reasons = screen["reasons"] if screen["status"] == "at_risk" else None
        missing = [
            m for m in screen["missing_information"] if m["item"].startswith("baseline_")
        ]
    else:
        reasons = reasons_child
        missing = [
            {
                "item": f"baseline_{e['id']}",
                "message": f"Baseline {e['label']} is not available ({e['reason']}). It is not "
                           "assumed to be normal.",
                "action": "Obtain it before nutrition starts (ASPEN).",
            }
            for e in electrolyte_status(results, labs_error)
            if e["state"] in ("not_supplied", "not_usable")
        ] if reasons_child else []
    if child_acute:
        for m in missing:
            m["action"] = CHILD_LYTE_ACTION

    init = parts.get("refeedingInit")
    risk = None
    if reasons is not None:
        risk = {"possible": True}
        if screen:
            risk |= {"level": screen["level"], "method": screen["method"]}
        risk |= {
            "reasons": reasons,
            "missing_information": screen["missing_information"] if screen else missing,
            "advice": CHILD_ACUTE_FEEDING_ADVICE if child_acute
            else refeeding_advice(init, missing, severely_low),
        }

    cannot_exclude = bool(screen) and screen["status"] == "cannot_exclude"
    if cannot_exclude:
        items = [
            re.sub("^baseline_", "baseline ", m["item"]).replace("_", " ")
            for m in screen["missing_information"]
        ] + [n["criterion"].replace("_", " ") for n in screen["not_graded"]]
        warnings.append(
            f"Refeeding risk could not be excluded: {', '.join(items)} not available or not "
            "gradable. Check potassium, phosphate and magnesium and the intake history before "
            "feeding starts."
        )
    elif risk and missing and not child_acute:
        many = len(missing) > 1
        warnings.append(
            f"Refeeding risk is flagged and baseline {_names(missing)} "
            f"{'are' if many else 'is'} missing. Obtain {'them' if many else 'it'} before "
            "nutrition starts; not assumed normal."
        )

    ncst = ncst_rules.assessment(req, bmi, loss)

    goal = clinical["goal"]
    if not goal:
        if a["malnourished"]:
            goal = "weight_gain"
        elif not patient["child"] and bmi is not None and bmi >= 30 and not a["illness"]:
            goal = "weight_loss"
        else:
            goal = "maintenance"

    prescription = dict.fromkeys(
        ("energy_kcal", "energy_basis", "protein_g", "protein_g_per_kg", "protein_basis")
    )
    if recommended:
        provisional = a["energy_kind"] == "provisional_weight_based"
        need = recommended["kcal"]
        kcal = need
        ree = a["ree_kcal"]
        compare = (
            f" For comparison, resting energy expenditure (REE) is {js(round_to(ree))} kcal/day; "
            "REE is not the total requirement." if ree else ""
        )
        basis = (
            f"Estimated total energy needs {js(need)} kcal/day ({recommended['id']}). "
            f"{recommended.get('reason')}.{compare}"
        )
        status = (
            "provisional_weight_based_estimate" if provisional else "equation_based_estimate"
        )
        if patient["child"]:
            if child_acute:
                kcal, status = None, "by_protocol"
                basis = (
                    f"Estimated maintenance {js(need)} kcal/day is not the target: acute "
                    "malnutrition is treated by protocol (RUTF/F-75/F-100 under the Malawi IMPOW "
                    "guidelines and WHO), not by an adult-style kcal figure."
                )
            elif goal == "weight_gain":
                basis += " Weight gain wanted: add a catch-up allowance set by the clinician."
        elif patient["pregnancy"] is not None or patient["lactation"] is not None:
            basis += " Pregnancy/lactation add-ons are included."
        elif risk:
            shown = (
                f" Resting energy expenditure (REE) is {js(round_to(ree))} kcal/day, shown for "
                "comparison." if ree else ""
            )
            basis = (
                f"Eventual goal: {js(need)} kcal/day, the estimated total energy need "
                f"({recommended['id']}). This is where feeding is advanced to, not where it "
                "starts: see refeeding for the starting target."
                f"{' The goal itself is provisional (weight-based).' if provisional else ''}"
                f"{shown} No repletion allowance is added here: the clinician sets that after the "
                "starting phase."
            )
        elif provisional:
            basis += " No weight-gain or weight-loss allowance was added to a provisional figure."
        elif goal == "weight_gain":
            kcal = need + 500
            basis += (
                " Plus 500 kcal/day for weight gain (starting allowance, about 0.45 kg a week)."
            )
        elif goal == "weight_loss":
            kcal = need - 500
            basis += (
                " Minus 500 kcal/day for weight loss (starting deficit, about 0.45 kg a week)."
            )
            floor = 1500 if patient["sex"] == "male" else 1200
            if kcal < floor:
                warnings.append(
                    f"The weight-loss energy target ({js(kcal)} kcal) is below the usual floor "
                    f"of {floor} kcal for unsupervised plans."
                )
        prescription |= {
            "energy_kcal": kcal, "energy_basis": basis,
            "estimated_needs_kcal": need, "energy_status": status,
        }
        if cannot_exclude and not patient["child"]:
            prescription["refeeding_check_before_feeding"] = True
            prescription["energy_basis"] += (
                " Refeeding risk could not be excluded (see assessment.refeeding_screen): "
                "confirm potassium, phosphate and magnesium and the intake history before "
                "feeding at this figure."
            )
        prescription["energy_is_provisional"] = provisional
        if risk and not child_acute:
            initial = _initial_target(init, kcal)
            source = _dict(init)
            refeeding = {
                "initial": initial,
                "goal": {"energy_kcal": kcal, "provisional": provisional},
                "advancement": source.get("advancement"),
                "thiamin": source.get("thiamin"),
                "electrolytes": source.get("electrolytes"),
                "monitoring": source.get("monitoring"),
                "fluid_sodium_protein_restriction": source.get("fluidSodiumProteinRestriction"),
                "missing_baseline_electrolytes":
                    [m["item"].replace("baseline_", "", 1) for m in missing],
                "delay_initiation_note": source.get("delayInitiationNote"),
                "reference": source.get("citation"),
            }
            if initial is None:
                refeeding["unavailable_reason"] = errors.get("refeedingInit") or (
                    "the refeeding reference could not be read; use POST /refeeding/initiation"
                )
            prescription["refeeding"] = refeeding
            prescription["initial_energy_kcal_range"] = _dict(initial).get("energy_kcal_range")

    if ncst_rules.on_rutf_ration(ncst):
        hiv = any(HIV.search(c) for c in clinical["conditions"])
        start = (
            " Feeding starts at the ASPEN refeeding target and builds up to the ration."
            if risk else ""
        )
        extra = (
            " For symptomatic HIV, NCST p.59 gives 20% above 2000 to 2580 kcal (about 2400 to "
            "3100 kcal)." if hiv else ""
        )
        prescription |= {
            "energy_kcal": None, "energy_status": "by_ncst_ration",
            "energy_is_provisional": False, "ration": ncst_rules.RATION,
            "energy_basis": "Severe undernutrition: the goal is the NCST ration "
                            f"({ncst_rules.RATION}), not a calculated figure.{start}{extra}",
        }
        if prescription.get("refeeding"):
            prescription["refeeding"]["goal"] = {
                "energy_kcal": None, "ration": ncst_rules.RATION, "provisional": False,
            }

    protein = {
        "perKg": None,
        "basis": "Acute malnutrition: protein comes from the feed given under the Malawi IMPOW "
                 "guidelines (therapeutic or supplementary). No separate protein target is set.",
    } if child_acute else a["protein"]
    if protein["perKg"] is not None:
        prescription["protein_g_per_kg"] = protein["perKg"]
        prescription["protein_g"] = round_to(protein["perKg"] * weight)
        if "range" in protein:
            prescription["protein_g_range"] = [round_to(g * weight) for g in protein["range"]]
        if bmi is not None and bmi >= 30 and not patient["child"]:
            warnings.append(
                "BMI is 30 or above: protein was set on actual weight. Many dietitians use an "
                "adjusted body weight here."
            )
    prescription["protein_basis"] = protein["basis"]
    if a["specialist"]:
        warnings.append(
            "The figures are general. A condition-specific module should set the final targets "
            "(see specialist_modules)."
        )

    dietary = None
    diet, intake = parts.get("diet"), req.get("intake")
    if diet is not None:
        summary = _dict(diet.get("summary"))
        dietary = {
            **_pick(diet, {"days_assessed": "days_assessed"}),
            "energy": diet.get("energy"),
            "gap_counts": summary.get("gap_counts"),
            "priority_gaps": (summary.get("priority_gaps") or [])[:5],
            "misreporting": _dict(diet.get("misreporting")).get("status"),
            **_pick(summary, {"headline": "headline"}),
        }
    elif intake is not None:
        dietary = {"reported_intake": intake}
        if prescription["energy_kcal"] or recommended:
            target = recommended["kcal"] if recommended else prescription["energy_kcal"]
            if intake["energy_kcal"] is not None and target:
                dietary["energy_percent_of_estimated_needs"] = round_to(
                    intake["energy_kcal"] / target * 100
                )
            if intake["protein_g"] is not None and prescription["protein_g"]:
                dietary["protein_percent_of_target"] = round_to(
                    intake["protein_g"] / prescription["protein_g"] * 100
                )

    return {
        "refeeding_risk": risk,
        "refeeding_screen": screen,
        "ncst": ncst,
        "goal": goal,
        "prescription": prescription,
        "protein": protein,
        "dietary": dietary,
        "protein_pct": _dict(dietary).get("protein_percent_of_target"),
        "warnings": warnings,
    }
