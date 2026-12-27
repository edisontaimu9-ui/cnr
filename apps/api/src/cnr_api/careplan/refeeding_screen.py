"""Adult refeeding risk screen used by the care plan (ASPEN 2020 adult Table 3).

Ported as it stands. Open question: BMI exactly 16 is graded significant here.
"""

import re

from cnr_api.clinical.energy import js, round_to

RANK = {"none": 0, "moderate": 1, "significant": 2}
METHOD = ("ASPEN 2020 consensus, adult Table 3 (da Silva et al., Nutr Clin Pract "
          "2020;35(2):178-195)")
RULE = ("Significant risk: at least 1 criterion at 'significant'. Moderate risk: at least 2 "
        "criteria at 'moderate' or higher. ASPEN has no 'mild' category for adults.")
NOT_SCORED_HERE = ["subcutaneous fat loss", "muscle mass loss", "comorbidity severity"]
ELECTROLYTES = (
    ("potassium", "potassium", re.compile("potassium", re.IGNORECASE)),
    ("phosphate", "phosphate (phosphorus)", re.compile("phosphate|phosphorus", re.IGNORECASE)),
    ("magnesium", "magnesium", re.compile("magnesium", re.IGNORECASE)),
)
LOSS_MAX_DAYS = 183
# (label, days, level, test)
LOSS_WINDOWS = (
    ("1 month", 31, "moderate", lambda p: p >= 5),
    ("3 months", 92, "significant", lambda p: p >= 7.5),
    ("6 months", 183, "significant", lambda p: p > 10),
)


def worst(a, b):
    return b if RANK[b] > RANK[a] else a


def bmi_level(bmi):
    if bmi <= 16:
        return "significant"
    return "moderate" if bmi <= 18.5 else "none"


def weight_loss_level(loss, days):
    level, windows = "none", []
    for label, limit, graded, hit in LOSS_WINDOWS:
        if days > limit:
            continue
        windows.append(label)
        if hit(loss):
            level = worst(level, graded)
    return level, windows


def intake_level(intake, context):
    level, basis, not_graded = "none", [], []
    negligible = intake.get("days_negligible")
    acute, chronic = context == "acute", context == "chronic"
    if negligible is not None:
        text = f"little or no intake for {js(negligible)} days"
        if negligible >= 7:
            level = worst(level, "significant")
            basis.append(f"{text} (7 or more days = significant)")
        elif negligible >= 5:
            level = worst(level, "moderate")
            basis.append(f"{text} (5 to 6 days = moderate)")
        else:
            basis.append(f"{text} (under 5 days: below the ASPEN threshold)")
    for field, percent, moderate_days, significant_days in (
        ("days_below_75pct", 75, 7 if acute else 30, None),
        ("days_below_50pct", 50, None, 5 if acute else 30),
    ):
        days = intake.get(field)
        if days is None:
            continue
        if not (acute or chronic):
            not_graded.append(
                f"{js(days)} days below {percent}% of requirement could not be graded: ASPEN uses "
                "different durations for acute illness or injury and for chronic circumstances, "
                "and clinical.context was not acute or chronic")
            continue
        span = "acute illness or injury" if acute else "chronic circumstances"
        text = f"{js(days)} days below {percent}% of requirement in {span}"
        if significant_days is not None:
            if days > significant_days:
                level = worst(level, "significant")
                basis.append(f"{text} (more than {significant_days} days = significant)")
            else:
                basis.append(f"{text} (not more than {significant_days} days)")
        elif days > moderate_days:
            level = worst(level, "moderate")
            basis.append(f"{text} (more than {moderate_days} days = moderate)")
        else:
            basis.append(f"{text} (not more than {moderate_days} days)")
    return level, basis, not_graded


def electrolyte_status(results, labs_error=None):
    rows = results if isinstance(results, list) else []
    out = []
    for key, label, pattern in ELECTROLYTES:
        entry = {"id": key, "label": label}
        hit = next((r for r in rows if isinstance(r, dict) and isinstance(r.get("analyte"), str)
                    and pattern.fullmatch(r["analyte"])), None)
        if hit is None:
            entry |= {"state": "not_supplied",
                      "reason": f"biochemistry could not be interpreted ({labs_error})"
                      if labs_error else "no result was sent"}
        elif hit.get("status") in ("low", "normal", "high"):
            raw = hit.get("input") or {}
            entry |= {"state": hit["status"]}
            for name in ("value", "unit"):
                entry[name] = hit[name] if hit.get(name) is not None else raw.get(name)
        else:
            status = hit.get("status")
            entry |= {"state": "not_usable", "reason": "the result could not be classified "
                      f"(status: {'unknown' if status is None else status})"}
        out.append(entry)
    return out


def missing_electrolyte(entry):
    return {
        "item": f"baseline_{entry['id']}",
        "message": f"Baseline {entry['label']} is not available ({entry['reason']}). It is not "
        "assumed to be normal.",
        "action": "Obtain it before nutrition starts. ASPEN advises checking potassium, magnesium "
        "and phosphorus first, and delaying the start or any increase in calories while any is "
        "severely low.",
    }


def screen_adult(context=None, appetite=None, intake=None, severely_low=False, bmi=None,
                 loss=None, loss_days=None, energy_percent=None, malnourished=False,
                 results=None, labs_error=None):
    criteria, not_graded, missing = [], [], []
    if bmi is None:
        missing.append({
            "item": "bmi",
            "message": "BMI could not be calculated (height_cm was not supplied), so the BMI "
            "criterion was not graded.",
            "action": "Add anthropometry.height_cm.",
        })
    else:
        shown = round_to(bmi, 1)
        criteria.append({"criterion": "bmi", "level": bmi_level(bmi), "value": shown,
                         "basis": f"BMI {js(shown)}: moderate 16 to 18.5, significant 16 or "
                         "below"})

    if loss is None or loss <= 0:
        missing.append({
            "item": "weight_history",
            "message": "No weight loss was recorded (no usual weight or weight_loss_pct), so the "
            "weight-loss criterion was not graded. It is not assumed that there was no loss.",
            "action": "Add anthropometry.usual_weight_kg (or weight_loss_pct) with "
            "weight_loss_days.",
        })
    elif loss_days is None:
        missing.append({
            "item": "weight_loss_timeframe",
            "message": f"Weight loss of {js(loss)}% was recorded without the time it took, so it "
            "could not be graded: ASPEN grades loss by timeframe (5% in 1 month, 7.5% in 3 "
            "months, more than 10% in 6 months).",
            "action": "Add anthropometry.weight_loss_days.",
        })
    elif loss_days > LOSS_MAX_DAYS:
        not_graded.append({
            "criterion": "weight_loss",
            "reason": f"{js(loss)}% over {js(loss_days)} days is longer than the 6-month window "
            "ASPEN grades, so it was not scored. Check for loss within the last 6 months.",
        })
    else:
        level, windows = weight_loss_level(loss, loss_days)
        criteria.append({
            "criterion": "weight_loss", "level": level, "value": loss,
            "basis": f"{js(loss)}% over {js(loss_days)} days (checked against "
            f"{', '.join(windows)}): moderate = 5% in 1 month, significant = 7.5% in 3 months or "
            "more than 10% in 6 months",
        })

    durations = [intake.get(k) for k in ("days_negligible", "days_below_75pct",
                                         "days_below_50pct")] if intake else []
    has_intake = any(d is not None for d in durations)
    if not has_intake:
        missing.append({
            "item": "intake_duration",
            "message": "How long intake has been little or none (or below 75% or 50% of "
            "requirement) was not supplied, so the intake criterion was not graded. Adequate "
            "intake is not assumed.",
            "action": "Add clinical.intake: {days_negligible?, days_below_75pct?, "
            "days_below_50pct?}.",
        })
        if energy_percent is not None and energy_percent < 50:
            not_graded.append({
                "criterion": "caloric_intake",
                "reason": f"Reported intake is about {js(energy_percent)}% of the energy target, "
                "but ASPEN needs the duration to grade it, so it was not scored.",
            })
    else:
        level, basis, reasons = intake_level(intake, context)
        criteria.append({"criterion": "caloric_intake", "level": level,
                         "basis": "; ".join(basis)
                         or "no intake duration over the ASPEN thresholds"})
        not_graded += [{"criterion": "caloric_intake", "reason": r} for r in reasons]

    lytes = electrolyte_status(results, labs_error)
    low = [e for e in lytes if e["state"] == "low"]
    unavailable = [e for e in lytes if e["state"] in ("not_supplied", "not_usable")]
    missing += [missing_electrolyte(e) for e in unavailable]
    lyte_level = "none"
    names = ", ".join(e["label"] for e in unavailable)
    if severely_low:
        lyte_level = "significant"
        lyte_basis = ("pre-feeding potassium, phosphate or magnesium reported as severely low "
                      "(clinical.prefeeding_electrolytes_severely_low)")
    elif low:
        lyte_level = "moderate"
        lyte_basis = (f"low {', '.join(e['label'] for e in low)}. The size of the deficit is not "
                      "graded here: a clinician should mark it severely low "
                      "(clinical.prefeeding_electrolytes_severely_low) if it is.")
    elif not unavailable:
        lyte_basis = "potassium, phosphate and magnesium were all supplied and none was low"
    else:
        lyte_basis = (f"no low result among those supplied; {names} not available, so this is not "
                      "a normal result")
    shown_results = []
    for e in lytes:
        item = {"analyte": e["id"], "state": e["state"]}
        if "value" in e:
            item |= {"value": e["value"], "unit": e["unit"]}
        shown_results.append(item)
    criteria.append({"criterion": "prefeeding_electrolytes", "level": lyte_level,
                     "basis": lyte_basis, "results": shown_results})

    significant = sum(c["level"] == "significant" for c in criteria)
    moderate = sum(RANK[c["level"]] >= RANK["moderate"] for c in criteria)
    level = "significant" if significant else "moderate" if moderate >= 2 else "none"
    intake_signal = has_intake and any(d is not None and d >= 1 for d in durations)
    signal = (level != "none" or malnourished or (bmi is not None and bmi < 18.5)
              or (loss is not None and loss >= 5) or appetite == "poor"
              or (energy_percent is not None and energy_percent < 75) or intake_signal)
    if not signal:
        return None
    if level != "none":
        status = "at_risk"
        extra = ("Some information is missing (see missing_information), so the risk may be "
                 "higher than shown." if missing else "")
        note = f"Refeeding risk: {level}. {extra}".strip()
    elif missing or not_graded:
        status = "cannot_exclude"
        note = ("Refeeding risk was not identified from what was supplied, but it cannot be "
                "excluded: some criteria could not be graded (see missing_information and "
                "not_graded). Do not read this as low risk.")
    else:
        status = "not_identified"
        note = (f"No refeeding risk identified by the criteria scored here. "
                f"{', '.join(NOT_SCORED_HERE)} are not scored: a clinician should consider them.")
    return {
        "method": METHOD,
        "rule": RULE,
        "status": status,
        "level": level,
        "criteria": criteria,
        "reasons": [f"{c['criterion'].replace('_', ' ')}: {c['basis']} ({c['level']})"
                    for c in criteria if c["level"] != "none"],
        "not_graded": not_graded,
        "missing_information": missing,
        "not_scored_here": NOT_SCORED_HERE,
        "electrolytes_severely_low_reported": severely_low,
        "note": note,
    }
