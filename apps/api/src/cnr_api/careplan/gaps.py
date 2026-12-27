"""Missing information, clinical warnings and completeness for a care plan.

Ported from chakudya-api src/carePlanGaps.js (the input checks are in request.py). Pure: no I/O.
Wording and thresholds must stay as they are: tests/fixtures/careplan_gaps.json holds the
JavaScript's answers. `req` and `ctx` use the same key names as the old code.
"""

import re

from cnr_api.careplan.request import _plain, _present, _round1

RANK = {"essential": 0, "important": 1, "useful": 2}
SEVERITY = {"critical": 0, "high": 1, "moderate": 2, "info": 3}
LAB_DATE_KEYS = ("date", "collected", "collected_at", "sample_date", "taken_at")


def _re(pattern):
    return re.compile(pattern, re.IGNORECASE | re.ASCII)


NEURO = _re(
    r"stroke|cva|parkinson|dementia|motor neuron|cerebral palsy|head and neck|oesophag|"
    r"esophag|myasthenia"
)
DIABETES = _re(r"diabet|gdm")
KIDNEY = _re(r"ckd|renal|kidney|dialys")
GLUCOSE_LAB = _re(r"glucose|hba1c|a1c|glycated")
SWALLOW = _re(r"swallow|dysphag|chok|aspirat")


def _match(items, pattern):
    return any(pattern.search(x) for x in items)


def _known(*items):
    return [x for x in items if x]


def _show(value):
    return "" if value is None else _plain(value)


def _result_text(flag, with_status=True):
    text = f"{flag['analyte']} {_show(flag.get('value'))} {_show(flag.get('unit'))}"
    if with_status:
        text += f" ({flag['status']})"
    return re.sub(r"\s+", " ", text).strip()


def find_missing_information(req, ctx=None):
    """Essential items first. The refeeding screen's own gaps are folded in once."""
    ctx = ctx or {}
    patient, anthro, clinical = req["patient"], req["anthro"], req["clinical"]
    sent = req.get("provided") or {}
    loss = ctx.get("lossPct")
    malnourished, child_acute = ctx.get("malnourished"), ctx.get("childAcute")
    screen = ctx.get("screen")
    parts = ctx.get("parts") or {}
    diet_days = ctx.get("dietDays") or 0
    screen_gaps = (screen or {}).get("missing_information") or []
    conditions, age = clinical["conditions"], patient["ageYears"]
    child, months = patient["child"], patient["ageMonths"]
    hospital = patient["setting"] == "hospital"
    losing = loss is not None and loss > 0
    needs_depth = bool(
        hospital or malnourished or child_acute or clinical["appetite"] == "poor" or losing
    )
    out = []

    def rank(essential):
        if essential:
            return "essential"
        return "important" if needs_depth else "useful"

    def add(key, domain, importance, item, why, supply_as, **extra):
        if not any(x["id"] == key for x in out):
            out.append({"id": key, "domain": domain, "importance": importance, "item": item,
                        "why": why, "supply_as": supply_as, "status": "not_provided", **extra})

    # Anthropometry
    if anthro["heightCm"] is None:
        add(
            "height", "anthropometric", "essential", "Height or length",
            "WHO growth indicators (length/height-for-age, weight-for-height) and BMI-for-age "
            "cannot be classified without it." if child else
            "BMI cannot be calculated and the energy equations cannot run without it.",
            "anthropometry.height_cm",
        )
    if not child and loss is None and not sent.get("usual") and not sent.get("lossPct"):
        add(
            "weight_history", "anthropometric", "important" if hospital else "useful",
            "Weight history: usual weight and the period it changed over",
            "Weight loss is a malnutrition criterion and a refeeding-risk criterion. Without a "
            "usual weight, loss is neither shown nor ruled out.",
            "anthropometry.usual_weight_kg and anthropometry.weight_loss_days",
        )
    if losing and not anthro["lossDays"]:
        add(
            "weight_loss_days", "anthropometric", "essential",
            "Time over which the weight was lost",
            "ASPEN and the Academy grade loss by timeframe (for example 5% in 1 month versus 5% "
            "in 6 months), so the loss cannot be graded without it.",
            "anthropometry.weight_loss_days",
        )
    if losing and not sent.get("intentional"):
        add(
            "weight_loss_intent", "anthropometric", "important",
            "Whether the weight loss was intentional",
            "Intentional loss is interpreted differently from unintentional loss, and "
            "unintentional loss drives the diagnosis.",
            "anthropometry.weight_loss_intentional",
        )
    if child and months < 60 and not sent.get("oedema"):
        add(
            "oedema_assessed", "nfpe", "important", "Whether bilateral pitting oedema was checked",
            "Oedema marks severe acute malnutrition in a child even when weight looks adequate. "
            "'Not reported' is not the same as 'absent'.",
            "anthropometry.oedema (true or false)",
        )
    if child and 6 <= months < 60 and anthro["muacMm"] is None:
        add(
            "muac", "anthropometric", "important", "Mid-upper arm circumference (MUAC)",
            "MUAC is the community screening measure for acute malnutrition at 6 to 59 months "
            "(IMPOW cut-offs).",
            "anthropometry.muac_mm (millimetres)",
        )

    # Dietary intake
    if not sent.get("diet"):
        add(
            "dietary_intake", "dietary_intake",
            rank(malnourished or child_acute or (loss or 0) > 0),
            "Usual dietary intake (24-hour recall or a food diary)",
            "Without intake, an inadequate-intake diagnosis cannot be made or ruled out, and "
            "energy and protein targets cannot be compared with what the person eats.",
            "diet (days of foods, or energy_kcal and protein_g)",
        )
    elif diet_days < 3:
        add(
            "dietary_intake_days", "dietary_intake", "useful",
            "Intake over more than one day (three or more days, including a weekend day)",
            f"Only {_plain(diet_days)} day(s) were assessed, so usual intake is uncertain."
            if diet_days > 0 else
            "Intake was given as a single reported value, so it is treated as provisional.",
            "diet.days",
        )
    if (
        not sent.get("intakeHistory")
        and not any(m["item"] == "intake_duration" for m in screen_gaps)
        and (clinical["appetite"] == "poor" or (loss or 0) > 0 or malnourished)
        and age >= 18
    ):
        add(
            "intake_duration", "dietary_intake", "important", "How long intake has been poor",
            "Duration of reduced intake grades malnutrition and refeeding risk.",
            "clinical.intake {days_negligible, days_below_75pct, days_below_50pct}",
        )
    if ctx.get("mealPlanRequested") and not ctx.get("mealPlanAvoid"):
        add(
            "food_allergy_restrictions", "dietary_intake", "important",
            "Food allergies, intolerances and religious or cultural restrictions",
            "A meal plan was requested. It is built without knowing what the person cannot eat, "
            "so it could include a food that is unsafe or unacceptable for them.",
            "meal_plan.avoid (and meal_plan.diet)",
        )

    # Symptoms
    if not sent.get("symptoms"):
        add(
            "symptoms", "symptoms", rank(False),
            "Symptoms that affect eating or absorption: nausea, vomiting, diarrhoea, "
            "constipation, difficulty chewing or swallowing, early fullness, pain on eating",
            "These explain a low intake and point to the 'related to' part of a diagnosis. Their "
            "absence from the request is not read as 'none'.",
            "clinical.symptoms (send an empty list if none are present, so it is recorded as "
            "none reported)",
        )
    if not sent.get("appetite"):
        add(
            "appetite", "symptoms", rank(False), "Appetite (good, fair or poor)",
            "Appetite is a sign for inadequate intake and feeds the refeeding screen.",
            "clinical.appetite",
        )
    if not sent.get("symptoms") and (age >= 65 or _match(conditions, NEURO)):
        add(
            "swallowing", "symptoms", "important", "Chewing and swallowing ability",
            "Age 65 or over, or a neurological or head and neck condition, raises the chance of "
            "dysphagia, which changes which foods and textures are safe.",
            "clinical.symptoms",
        )

    # Biochemical results
    labs = (parts.get("biochem") or {}).get("results")
    names = []
    for row in labs or []:
        name = row.get("analyte")
        if name is None:
            name = (row.get("input") or {}).get("analyte")
        if name is not None and str(name):
            names.append(str(name))
    if not sent.get("biochem"):
        suggested = [
            "haemoglobin / full blood count", "sodium, potassium, urea and creatinine", "glucose"
        ]
        if hospital or malnourished:
            suggested.append("magnesium and phosphate")
        if _match(conditions, DIABETES):
            suggested.append("HbA1c")
        add(
            "biochemistry", "biochemical", rank(False), "Recent biochemical results",
            "No laboratory data were supplied, so no biochemical sign can be used for diagnosis, "
            "and anaemia, electrolyte, renal and glucose problems cannot be seen. They are not "
            "assumed normal.",
            "biochemistry", suggested_analytes=suggested,
        )
    elif labs is not None:
        if _match(conditions, DIABETES) and not _match(names, GLUCOSE_LAB):
            add(
                "lab_glucose_control", "biochemical", "important", "Glucose or HbA1c",
                "Diabetes was listed, but no glucose or HbA1c result was supplied, so glycaemic "
                "control is unknown.",
                "biochemistry",
            )
        if _match(conditions, KIDNEY) and not (
            _match(names, _re("creatinine|egfr")) and _match(names, _re("potassium"))
        ):
            add(
                "lab_kidney", "biochemical", "important", "Creatinine or eGFR, and potassium",
                "Kidney disease was listed, but renal function and potassium were not both "
                "supplied. Protein, potassium and phosphate targets depend on them.",
                "biochemistry",
            )
        dated = any(
            _present(r.get(k) if r.get(k) is not None else (r.get("input") or {}).get(k))
            for r in labs
            for k in LAB_DATE_KEYS
        )
        if not dated:
            add(
                "lab_dates", "biochemical", "useful", "When the results were collected",
                "Results have no collection date, so it is unknown how current they are.",
                "biochemistry[].date",
            )
    for missing in screen_gaps:
        item = missing["item"]
        if item in ("bmi", "weight_history", "weight_loss_timeframe"):
            continue
        lab = item.startswith("baseline_")
        extra = {"source": "refeeding_screen"}
        if "action" in missing:
            extra["action"] = missing["action"]
        add(
            item, "biochemical" if lab else "dietary_intake", "essential",
            f"Baseline {item.replace('baseline_', '', 1)}" if lab
            else "How long intake has been poor",
            missing.get("message"), "biochemistry" if lab else "clinical.intake", **extra,
        )

    # Medical history
    if not sent.get("conditions"):
        add(
            "conditions", "medical_history", "essential" if hospital else "important",
            "Medical diagnoses and comorbidities (for example HIV or TB, diabetes, kidney, liver "
            "or gut disease, cancer, recent surgery)",
            "Conditions decide which condition-specific targets apply and what can cause a poor "
            "intake. No condition is assumed when none is supplied.",
            "clinical.conditions (send an empty list if none)",
        )
    if hospital or conditions or age >= 65:
        add(
            "medications", "medical_history", "important", "Current medications and supplements",
            "Drugs change appetite, absorption and laboratory results, and some interact with "
            "nutrients. This endpoint has no field for them.",
            None, note="Record them in the clinical note. They are not read by this endpoint.",
        )
    if not sent.get("context") and (hospital or malnourished):
        add(
            "illness_context", "medical_history", "important",
            "Illness context for the malnutrition criteria (acute illness or injury, chronic "
            "illness, or social/environmental)",
            "The Academy/ASPEN thresholds differ by context, so the criteria cannot be applied "
            "to the right column without it.",
            "clinical.context",
        )
    if patient["sex"] == "female" and 10 <= age <= 49 and not sent.get("pregnancyField"):
        add(
            "pregnancy_status", "medical_history", "important" if hospital else "useful",
            "Pregnancy or lactation status",
            "Both change energy, protein and micronutrient needs. Not stated is not read as not "
            "pregnant.",
            "patient.pregnancy {trimester} or patient.lactation",
        )
    pregnancy = patient.get("pregnancy")
    if pregnancy is not None and not _present(pregnancy.get("trimester")):
        add(
            "trimester", "medical_history", "important", "Trimester of pregnancy",
            "Energy and protein add-ons differ by trimester.", "patient.pregnancy.trimester",
        )

    # Nutrition-focused physical findings
    aspen = (parts.get("nfpe") or {}).get("aspen")
    if not sent.get("nfpe"):
        add(
            "nfpe", "nfpe", rank(malnourished or child_acute),
            "Nutrition-focused physical examination: muscle wasting, subcutaneous fat loss, "
            "fluid accumulation and grip strength",
            "Malnutrition is diagnosed from at least two of six characteristics, and the physical "
            "ones (fat loss, muscle loss, fluid, grip strength) can only come from an "
            "examination. Without it malnutrition cannot be confirmed or excluded.",
            "nfpe",
        )
    elif aspen is not None:
        not_assessed = aspen.get("not_assessed") or []
        insufficient = aspen.get("status") == "insufficient_data"
        if insufficient:
            add(
                "nfpe_insufficient", "nfpe", "essential", "More Academy/ASPEN characteristics",
                f"Only {len(aspen.get('characteristics') or [])} of the 6 characteristics were "
                "supplied and at least 2 are needed to apply the criteria.",
                "nfpe.aspen", not_assessed=not_assessed,
            )
        physical = [
            k for k in not_assessed
            if k in ("body_fat", "muscle_mass", "fluid_accumulation", "grip_strength")
        ]
        if physical and not insufficient:
            labels = ", ".join(k.replace("_", " ") for k in physical)
            add(
                "nfpe_not_assessed", "nfpe", "important",
                f"Physical characteristics not assessed: {labels}",
                "These were not part of the examination data, so they could neither support nor "
                "rule out malnutrition. They are not assumed normal.",
                "nfpe.aspen", not_assessed=physical,
            )
    return sorted(out, key=lambda g: RANK.get(g["importance"], 3))


def build_clinical_warnings(req, ctx=None):
    """Most severe first."""
    ctx = ctx or {}
    patient, anthro, clinical = req["patient"], req["anthro"], req["clinical"]
    bmi, history = ctx.get("bmi"), ctx.get("weightHistory")
    child_acute, acute = ctx.get("childAcute"), ctx.get("acute") or {}
    screen, refeeding = ctx.get("screen"), ctx.get("refeedingRisk")
    flags, specialist = ctx.get("flags") or [], ctx.get("specialist") or []
    energy_pct, protein_pct = ctx.get("energyPct"), ctx.get("proteinPct")
    provisional_energy = ctx.get("energyKind") == "provisional_weight_based"
    diagnoses, missing = ctx.get("diagnoses") or [], ctx.get("missing") or []
    out = []

    def warn(key, severity, domain, message, basis, action):
        out.append({"id": key, "severity": severity, "domain": domain, "message": message,
                    "basis": basis, "action": action})

    if child_acute:
        severe = anthro["oedema"] or acute.get("level") == "severe"
        level = acute.get("level")
        warn(
            "child_acute_malnutrition", "critical" if severe else "high", "anthropometric",
            f"Signs of {'severe ' if severe else ''}acute malnutrition in a child"
            f"{', including bilateral pitting oedema' if anthro['oedema'] else ''}.",
            _known(
                "oedema reported" if anthro["oedema"] else None,
                f"WHO/MUAC acute signal: {level}" if level and level != "none" else None,
            ),
            "Assess and manage under the Malawi IMPOW or inpatient SAM protocol, and refer if "
            "there are danger signs or complications. No adult-style kcal target is set.",
        )
    status = (screen or {}).get("status")
    if status == "at_risk" or (screen is None and refeeding is not None):
        level = (screen or {}).get("level")
        reasons = (screen or {}).get("reasons")
        if reasons is None:
            reasons = (refeeding or {}).get("reasons") or []
        warn(
            "refeeding_risk", "high", "biochemical",
            f"Refeeding risk{f' ({level})' if level else ' possible'}.",
            reasons[:6],
            "Feed by the Malawi IMPOW protocol for the child's classification and watch for "
            "refeeding problems. IMPOW lists urea and electrolytes for acutely unwell children "
            "and those referred for inpatient care." if child_acute else
            "Check potassium, phosphate and magnesium before feeding, start at the initial "
            "target in the prescription and advance stepwise, with thiamine and electrolyte "
            "monitoring.",
        )
    elif status == "cannot_exclude":
        warn(
            "refeeding_not_excluded", "high", "biochemical",
            "Refeeding risk was not found but could not be excluded, because some criteria "
            "could not be graded.",
            [m.get("message") for m in screen.get("missing_information") or []][:5],
            "Obtain the missing items before nutrition support starts. Do not read this as low "
            "risk.",
        )
    if history is not None:
        significance = history.get("significance")
        percent = _plain(history.get("loss_percent"))
        interval = history.get("interval")
        interval = "the stated period" if interval is None else interval
        days = history.get("period_days")
        over = f"over {_plain(days)} days" if days else None
        if significance == "severe":
            warn(
                "weight_loss_severe", "high", "anthropometric",
                f"Severe weight loss: {percent}% over {interval}.",
                _known(f"loss {percent}%", over,
                       "reported as intentional" if history.get("intentional") else None),
                "Look for the cause, confirm intake and examine for muscle and fat loss.",
            )
        elif significance == "significant":
            warn(
                "weight_loss_significant", "moderate", "anthropometric",
                f"Significant weight loss: {percent}% over {interval}.",
                _known(f"loss {percent}%", over), "Confirm intake and look for the cause.",
            )
        elif significance == "period_not_given":
            warn(
                "weight_loss_ungraded", "moderate", "anthropometric",
                f"Weight loss of {percent}% was recorded without a timeframe, so its "
                "significance is unknown. A large loss over a short time is serious.",
                [f"loss {percent}%", "no weight_loss_days"], "Add anthropometry.weight_loss_days.",
            )
    low_bmi = bmi is not None and bmi < 18.5
    shown = None if bmi is None else _plain(_round1(bmi))
    if not patient["child"] and bmi is not None:
        if bmi < 16:
            warn(
                "bmi_severe_thinness", "high", "anthropometric",
                f"BMI {shown} kg/m2 is in the severe thinness range.", [f"BMI {shown}"],
                "Assess for malnutrition and refeeding risk, and consider medical review.",
            )
        elif low_bmi:
            warn(
                "bmi_underweight", "moderate", "anthropometric",
                f"BMI {shown} kg/m2 is underweight.", [f"BMI {shown}"],
                "Check intake and weight trend.",
            )
        elif bmi >= 40:
            warn(
                "bmi_class_3", "moderate", "anthropometric",
                f"BMI {shown} kg/m2 is in obesity class III.", [f"BMI {shown}"],
                "Screen for weight-related conditions. Energy and protein were set on actual "
                "weight.",
            )
    if energy_pct is not None and energy_pct < 75:
        estimate = ("an estimate that is itself provisional" if provisional_energy
                    else "an estimated need")
        very = energy_pct < 50
        warn(
            "intake_very_low" if very else "intake_low", "high" if very else "moderate",
            "dietary_intake",
            f"Reported energy intake is about {_plain(energy_pct)}% of {estimate}.",
            _known(
                f"intake {_plain(energy_pct)}% of target",
                None if ctx.get("hasDietDays")
                else "single reported value, not a multi-day assessment",
            ),
            "Confirm the intake history and its duration, and review the cause.",
        )
    if protein_pct is not None and protein_pct < 50:
        warn(
            "protein_intake_low", "moderate", "dietary_intake",
            f"Reported protein intake is about {_plain(protein_pct)}% of the protein target.",
            [f"protein {_plain(protein_pct)}% of target"],
            "Confirm the intake history and consider protein-rich food or a supplement.",
        )
    symptoms = clinical["symptoms"]
    swallow = [s for s in symptoms if SWALLOW.search(s)]
    if swallow:
        extra = (" The attached meal plan is not texture-modified."
                 if ctx.get("mealPlanRequested") else "")
        warn(
            "swallowing_difficulty", "high", "symptoms", "Difficulty swallowing was reported.",
            swallow,
            "Arrange a swallowing assessment before changing food texture or starting an oral "
            f"plan.{extra}",
        )
    bleeding = _re("blood|melaena|melena|black stool|haematemesis|hematemesis")
    bleed = [s for s in symptoms if bleeding.search(s)]
    if bleed:
        warn(
            "possible_gi_bleeding", "high", "symptoms",
            "A symptom that may mean gastrointestinal bleeding was reported.", bleed,
            "This needs medical review. It is outside what a nutrition plan can address.",
        )
    ongoing = _re(
        r"(persistent|ongoing|severe|uncontrolled|profuse|daily|for (days|weeks))"
    )
    losses = [s for s in symptoms if _re("vomit|diarrh").search(s) and ongoing.search(s)]
    if losses:
        warn(
            "fluid_electrolyte_loss", "moderate", "symptoms",
            "Ongoing vomiting or diarrhoea can cause dehydration and electrolyte loss.", losses,
            "Review sodium, potassium and magnesium against the results supplied."
            if ctx.get("hasLabs") else
            "Check hydration and electrolytes. No laboratory results were supplied.",
        )
    electrolyte = _re("potass|phosph|magnes|sodium")
    low = [f for f in flags if f["status"] == "low" and electrolyte.search(f["analyte"])]
    if low:
        warn(
            "low_electrolytes", "high", "biochemical",
            f"Low {', '.join(f['analyte'] for f in low)}.", [_result_text(f) for f in low],
            "Correct and monitor under medical direction, especially before and during the "
            "start of feeding.",
        )
    high = [f for f in flags if f["status"] == "high"]
    potassium = [f for f in high if _re("potass").search(f["analyte"])]
    if potassium:
        values = ", ".join(
            f"{_show(f.get('value'))} {_show(f.get('unit'))}".strip() for f in potassium
        )
        warn(
            "hyperkalaemia", "high", "biochemical",
            f"High potassium (hyperkalaemia): {values}.", [_result_text(f) for f in potassium],
            "Needs prompt medical review. Do not add potassium-rich foods or supplements, and "
            "check the diet and medicines for sources, until it is reviewed.",
        )
    glucose = [f for f in high if _re("gluc|hba1c|a1c").search(f["analyte"])]
    if glucose:
        values = "; ".join(_result_text(f, with_status=False) for f in glucose)
        warn(
            "hyperglycaemia", "moderate", "biochemical",
            f"Glucose control is outside the reference range: {values}.",
            [_result_text(f) for f in glucose],
            "Review glycaemic management with the treating clinician and use the diabetes "
            "module for carbohydrate and energy targets.",
        )
    others = [f for f in flags if f not in low]
    if others:
        listed = [f"{f['analyte']} {f['status']}" for f in others]
        warn(
            "results_outside_range", "info", "biochemical",
            f"{len(others)} result(s) outside the reference range: {', '.join(listed)}.", listed,
            "Interpret against the clinical picture and the laboratory's own range.",
        )
    pregnant = patient.get("pregnancy") is not None
    lactating = patient.get("lactation") is not None
    significant = (history or {}).get("significance") in ("significant", "severe")
    if (pregnant or lactating) and (low_bmi or significant):
        warn(
            "pregnancy_low_weight", "high", "medical_history",
            f"{'Pregnancy' if pregnant else 'Lactation'} with a low BMI or significant weight "
            "loss.",
            _known(
                f"BMI {shown}" if low_bmi else None,
                f"weight loss {_plain(history.get('loss_percent'))}%"
                if history is not None else None,
            ),
            "Needs obstetric or clinical review alongside nutrition care.",
        )
    if specialist:
        warn(
            "condition_specific_targets", "moderate", "medical_history",
            "The energy and protein figures are general and do not replace condition-specific "
            "targets.",
            [f"{s['condition']}: {s['use']}" for s in specialist],
            "Use the named module to set final targets.",
        )
    if provisional_energy:
        warn(
            "energy_provisional", "info", "dietary_intake",
            "Total energy is a provisional weight-based estimate (30 kcal/kg/day), not a "
            "prescription.",
            ["no equation-based total applied"],
            "Confirm with a measured REE or an equation chosen by the clinician.",
        )
    only = [d for d in diagnoses if d.get("evidence_status") == "provisional_only"]
    if only:
        basis = []
        for d in only:
            found = (d.get("evidence") or {}).get("provisional") or [{}]
            assumption = found[0].get("assumption")
            basis.append(
                f"{d['code']}: {'provisional evidence' if assumption is None else assumption}"
            )
        warn(
            "diagnosis_provisional_only", "moderate", "diagnosis",
            f"{len(only)} diagnosis(es) rest only on provisional findings: "
            f"{', '.join(d['code'] for d in only)}.",
            basis, "Confirm the evidence before it goes in the record.",
        )
    if ctx.get("termValidated") is False and diagnoses:
        warn(
            "terminology_not_validated", "info", "diagnosis",
            "Diagnosis codes were not validated against the NCP terminology edition.",
            ["terminology unavailable for this request"],
            "Check each code and term name against the edition your service uses.",
        )
    essential = [m for m in missing if m["importance"] == "essential"]
    if essential:
        warn(
            "essential_information_missing", "moderate", "completeness",
            f"{len(essential)} essential item(s) are missing, so the diagnoses and targets here "
            "are provisional.",
            [m["item"] for m in essential],
            "Supply them and run the plan again. See missing_information.",
        )
    out.extend(ctx.get("inputWarnings") or [])

    unique = {}
    for item in out:
        unique.setdefault(item["id"], item)
    return sorted(unique.values(), key=lambda x: SEVERITY.get(x["severity"], 9))


def data_completeness(missing):
    count = dict.fromkeys(RANK, 0)
    for item in missing:
        count[item["importance"]] += 1
    if count["essential"]:
        status = "essential_information_missing"
    elif count["important"]:
        status = "important_information_missing"
    elif count["useful"]:
        status = "minor_gaps_only"
    else:
        status = "no_gaps_found_in_checked_areas"
    return {
        "essential_missing": count["essential"],
        "important_missing": count["important"],
        "useful_missing": count["useful"],
        "status": status,
        "note": "Counts cover only the areas this endpoint checks. A clean result is not proof "
        "that the assessment is complete.",
    }
