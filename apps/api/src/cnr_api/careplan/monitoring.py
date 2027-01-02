"""ADIME monitoring and evaluation for a care plan.

Ported from chakudya-api src/carePlanMonitoring.js. Pure: no I/O.
Wording and thresholds must stay as they are: tests/fixtures/careplan_monitoring.json holds the
JavaScript's answers. `ctx` uses the same key names as the old code.

Every indicator row has indicator, target, frequency and review_timeframe. A target that cannot
be worked out from the data is marked clinician_to_set, never guessed.
"""

import math
import re

from cnr_api.careplan.impow import NON_RESPONSE, rutf_ration
from cnr_api.careplan.ncst import RATION, on_rutf_ration
from cnr_api.careplan.ncst import review as ncst_review
from cnr_api.careplan.request import _plain, _present

SETTINGS = ("hospital", "outpatient", "community")
REQUIRED_ROW_FIELDS = ("indicator", "target", "frequency", "review_timeframe")

TIER_LABELS = {
    "refeeding_high": "Refeeding risk, high (ASPEN significant, or any child flagged at risk)",
    "refeeding_moderate": "Refeeding risk, moderate (ASPEN)",
    "refeeding_unresolved": "Refeeding risk not excluded",
    "high": "High nutrition risk",
    "routine": "Routine",
}


def _re(pattern):
    return re.compile(pattern, re.IGNORECASE | re.ASCII)


FAST_LAB = _re(r"sodium|potass|magnes|phosph|calcium|glucose|urea|\bbun\b|creatinine|bicarb|chlorid|lactate")
POTASSIUM, PHOSPHATE, MAGNESIUM = _re(r"potass"), _re(r"phosph"), _re(r"magnes")
ELECTROLYTES = _re(r"potass|phosph|magnes")
CANNOT_CORRECT = _re(r"decrease calories|difficult to correct")
WEIGHT = _re(r"weight")
INTAKE_OUTPUT = _re(r"intake and output")


def _show(value):
    """A value as the old API writes it inside a sentence."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(_plain(value))


def _round(x, digits=0):
    f = 10**digits
    return _plain(math.floor((x + 2.220446049250313e-16) * f + 0.5) / f)


def _kg(x):
    return f"{_show(_round(x, 1))} kg"


def _coalesce(*values):
    return next((v for v in values if v is not None), None)


def _line_of(lines, pattern):
    if not isinstance(lines, list):
        return None
    return next((x for x in lines if isinstance(x, str) and pattern.search(x)), None)


def _filled(value):
    return value.strip() != "" if isinstance(value, str) else _present(value)


def risk_tier(ctx):
    """Clinical risk tier that drives every frequency and review window."""
    child_acute, risk = ctx.get("childAcute"), ctx.get("refeedingRisk")
    screen = ctx.get("screen")
    other = []
    if child_acute:
        other.append("acute malnutrition in a child")
    elif ctx.get("malnourished"):
        other.append("malnutrition criteria met or significant weight loss")
    if any(d.get("severity") == "severe" for d in ctx["diagnoses"]):
        other.append("a severe nutrition diagnosis")

    def tier(name, reasons):
        return {"tier": name, "label": TIER_LABELS[name], "reasons": reasons}

    if child_acute:
        # IMPOW has its own cautious-feeding schedule, not the adult-style ASPEN one.
        if risk:
            other.append("refeeding risk flagged: cautious feeding per the IMPOW protocol")
        return tier("high", other)
    if risk:
        level = (screen or {}).get("level")
        high = not screen or level == "significant"
        note = f" ({level})" if level else ""
        first = f"refeeding risk{note}: {'; '.join(risk['reasons'])}"
        return tier("refeeding_high" if high else "refeeding_moderate", [first, *other])
    if (screen or {}).get("status") == "cannot_exclude":
        return tier("refeeding_unresolved", [
            ("potassium, phosphate, magnesium or intake history missing, so refeeding risk cannot "
            "be ruled out"), *other])
    if other:
        return tier("high", other)
    return tier("routine", ["no refeeding risk found and no high-risk nutrition finding"])


def _is_refeed(tier):
    return tier in ("refeeding_high", "refeeding_moderate")


def _by_risk(setting, tier, spec):
    return spec[setting][1 if tier == "routine" else 0]


def _lab_timing(analyte, setting, high):
    hospital = setting == "hospital"
    if FAST_LAB.search(analyte):
        if hospital:
            return ("every 2 days", "1 week") if high else ("weekly", "2 weeks")
        return (("repeat within 1 to 2 weeks", "4 weeks") if high
                else ("repeat within 4 weeks", "4 to 8 weeks"))
    if hospital:
        return ("every 2 weeks", "4 weeks") if high else ("every 4 weeks", "4 weeks")
    return (("every 4 weeks", "4 to 8 weeks") if high
            else ("every 8 to 12 weeks", "8 to 12 weeks"))


def _lab_baseline(biochem, pattern):
    for r in (biochem or {}).get("results") or []:
        given = r.get("input") or {}
        names = (r.get("analyte"), r.get("label"), given.get("analyte"))
        if pattern.search(" ".join("" if n is None else str(n) for n in names)):
            break
    else:
        return None
    value = _coalesce(r.get("value"), given.get("value"))
    if value is None:
        return None
    return {"value": value, "unit": _coalesce(r.get("unit"), given.get("unit"), ""),
            "status": r.get("status"), "range": (r.get("range") or {}).get("display")}


def _complete_row(row, tier, issues):
    """No row leaves with a missing field."""
    out = {"baseline": None, "target_status": "patient_specific", **row, "risk_tier": tier}
    if not _filled(out.get("indicator")):
        out["indicator"] = "Unnamed indicator"
        issues.append("an indicator had no name")
    name = out["indicator"]
    if not _filled(out.get("target")):
        out["target"] = "To be set by the clinician"
        out["target_status"] = "clinician_to_set"
        out["needs"] = [*(out.get("needs") or []), "a measurable target"]
        issues.append(f"{name}: no target could be built")
    if not _filled(out.get("frequency")):
        out["frequency"] = "at each review"
        issues.append(f"{name}: no frequency could be built")
    if not _filled(out.get("review_timeframe")):
        out["review_timeframe"] = "at the next scheduled review"
        issues.append(f"{name}: no review timeframe could be built")
    return out


def monitoring_is_complete(rows):
    return bool(rows) and all(_filled(r.get(k)) for r in rows for k in REQUIRED_ROW_FIELDS)


def _next_review(setting, tier):
    if _is_refeed(tier):
        if setting == "hospital":
            return ("daily during the first several days until stabilised, then per "
                    "institutional standards (ASPEN)")
        return ("daily while the ASPEN refeeding schedule applies (this needs a supervised or "
                "inpatient setting)")
    if tier == "refeeding_unresolved":
        return ("before nutrition starts, as soon as baseline potassium, phosphate and "
                "magnesium are back")
    high = tier == "high"
    if setting == "hospital":
        return "within 3 days, then at least weekly" if high else "within 7 days"
    if setting == "community":
        return "weekly" if high else "every 2 to 4 weeks"
    return "within 1 to 2 weeks, then monthly" if high else "within 4 weeks"


def _adult_weight_plan(goal, w, usual):
    if goal == "weight_gain":
        long_term = (f". Usual weight {_kg(usual)} is the long-term mark "
                     f"({_kg(usual - w)} to regain)") if usual and usual > w else ""
        return ((f"No loss below {_kg(w)}; then gain 0.25 to 0.5 kg a week: {_kg(w + 1)} to "
                f"{_kg(w + 2)} by week 4, {_kg(w + 2)} to {_kg(w + 4)} by week 8{long_term}"),
                "week 4 (trend checked at week 2); final judgement at week 8")
    if goal == "weight_loss":
        return ((f"Lose 0.25 to 0.5 kg a week: {_kg(w - 1)} to {_kg(w - 2)} by week 4. Over 6 "
                f"months, 5 to 10% of {_kg(w)} is {_kg(w * 0.05)} to {_kg(w * 0.1)} lost, a "
                f"weight of {_kg(w * 0.9)} to {_kg(w * 0.95)}"),
                "monthly progress check; target judged at 6 months")
    return ((f"Stable at {_kg(w)}. A 5% loss in a month (below {_kg(w * 0.95)}) is the "
            "moderate-loss threshold this plan uses"), "at each scheduled review")


def _z_target(a):
    z = a.get("z_score")
    base = f"baseline z {_show(z)}" if "z_score" in a else "baseline z-score not given"
    status = a.get("status") or ""
    baseline = f"z {'?' if z is None else _show(z)} ({a.get('status')})"
    if re.search(r"over|obes|high|tall", status, re.IGNORECASE):
        return baseline, f"z at or below +2 (WHO), and no rise above {base} at any visit"
    if re.search(r"under|thin|wast|low|stunt", status, re.IGNORECASE):
        return baseline, f"z at or above -2 (WHO), and no fall below {base} at any visit"
    return baseline, f"z within -2 to +2 (WHO), and no fall away from {base}"


def _row(domain, indicator, target, frequency, review, **extra):
    return {"domain": domain, "indicator": indicator, "target": target, "frequency": frequency,
            "review_timeframe": review, **extra}


ANTHRO = "Anthropometric"
INTAKE = "Food and nutrient intake"
BIOCHEM = "Biochemical"
PHYSICAL = "Nutrition-focused physical findings"
SAFETY = "Clinical (refeeding safety)"
EACH_IMPOW = "each weekly IMPOW review"
AT_IMPOW = "weekly, at each IMPOW visit"
Z_ALL = "Weight-for-age, length/height-for-age, BMI-for-age (z-scores)"


def build_monitoring(ctx):
    """Return next_review, risk, indicators, targets_to_set, warnings and note."""
    req, prescription = ctx["req"], ctx["prescription"]
    child_acute, flags = ctx.get("childAcute"), ctx.get("flags") or []
    init, parts, ncst = ctx.get("init"), ctx.get("parts") or {}, ctx.get("ncst")
    dietary, goal = ctx.get("dietary") or {}, ctx.get("goal")
    patient, anthro, clinical = req["patient"], req["anthro"], req["clinical"]
    setting = patient.get("setting") if patient.get("setting") in SETTINGS else "outpatient"
    hospital = setting == "hospital"
    risk = risk_tier(ctx)
    tier = risk["tier"]
    hi = tier != "routine"
    refeed = _is_refeed(tier)
    unresolved = tier == "refeeding_unresolved"
    child, months = patient.get("child"), patient.get("ageMonths")
    w = anthro["weightKg"]
    # IMPOW outpatient therapeutic care: severe acute malnutrition, 6 months to under 15 years.
    ots = bool(child_acute and req.get("severeAcute") and 6 <= months < 180 and not hospital)
    warnings, issues, rows = [], [], []

    def add(*args, **extra):
        rows.append(_complete_row(_row(*args, **extra), tier, issues))

    def init_line(key, pattern):
        return _line_of((init or {}).get(key), pattern)

    delay_note = (init or {}).get("delayInitiationNote")
    weight_line = init_line("monitoring", WEIGHT)
    io_line = init_line("monitoring", INTAKE_OUTPUT)
    refeed_review = _coalesce(
        init_line("monitoring", _re(r"evaluate")),
        "daily until stabilised (for example no electrolyte supplementation needed for 2 days), "
        "then per institutional standards (ASPEN)")
    if refeed and init is None:
        warnings.append(
            "Refeeding risk is flagged but the ASPEN refeeding reference could not be read, so "
            "the electrolyte, vital-sign and weight schedules are a conservative interim (at "
            "least daily), not the ASPEN schedule. Use POST /refeeding/initiation and confirm "
            "them.")
    if refeed and not hospital:
        warnings.append(
            f"Refeeding risk with the setting given as {setting}: the refeeding monitoring "
            "schedule (electrolytes, vital signs, daily weights, intake and output) cannot be "
            f"met on routine {setting} follow-up. Arrange a supervised or inpatient setting "
            "before feeding is increased.")

    attention = (parts.get("growth") or {}).get("attention") or []

    # Anthropometric
    if child and child_acute:
        add(ANTHRO, "Weight trend" if ots else "Weight gain (g/kg/day)",
            f"Gaining from {_kg(w)}. {NON_RESPONSE}" if ots else
            "Steady weight gain once oedema has gone; non-response judged by the IMPOW criteria",
            "daily weight" if hospital else AT_IMPOW,
            "each weekly IMPOW review; non-response judged by the IMPOW criteria "
            "(confirm at the site)",
            baseline=_kg(w), target_status="protocol")
        muac = anthro.get("muacMm")
        if muac:
            add(ANTHRO, "MUAC (mm)",
                "Rising at each visit; exit at 125 mm or more (IMPOW p.86)"
                if ots and months < 60 else
                f"Above {_show(muac)} mm and rising at each visit; exit by the IMPOW criteria",
                AT_IMPOW, EACH_IMPOW, baseline=f"{_show(muac)} mm", target_status="protocol")
        else:
            add(ANTHRO, "MUAC (mm)",
                "Rising at each visit toward the IMPOW discharge threshold", AT_IMPOW, EACH_IMPOW,
                target_status="clinician_to_set",
                needs=["baseline MUAC (anthropometry.muac_mm)"])
        wfh = next((a for a in attention if re.search(
            r"weight_for_length|weight_for_height", str(a.get("indicator")))), None)
        if wfh:
            z = wfh.get("z_score")
            exit_rule = "exit at -2 or above on two visits" if ots else "exit by the IMPOW criteria"
            add(ANTHRO, "Weight-for-length/height z-score",
                f"Rising from z {'baseline' if z is None else _show(z)} at each visit; "
                f"{exit_rule}",
                AT_IMPOW, EACH_IMPOW,
                baseline=f"z {'?' if z is None else _show(z)} ({wfh.get('status')})",
                target_status="protocol")
        if anthro.get("oedema"):
            add(ANTHRO, "Bilateral pitting oedema (grade)",
                "Absent, with the grade falling at each visit",
                "daily" if hospital else AT_IMPOW, EACH_IMPOW,
                baseline="present at baseline", target_status="protocol")
    elif child:
        under2 = months < 24
        often = "monthly" if under2 else "every 3 months"
        later = "3 months" if under2 else "6 months"
        if attention:
            for a in attention[:3]:
                baseline, target = _z_target(a)
                label = str(a.get("indicator")).replace("_", " ")
                add(ANTHRO, f"{label} (z-score)", target, "monthly",
                    "1 month" if a.get("severity") == "severe" else "3 months", baseline=baseline)
        elif parts.get("growth") is not None:
            add(ANTHRO, Z_ALL,
                "Every z-score stays within -2 to +2 (WHO) with no downward centile crossing",
                often, later, baseline="no indicator flagged at baseline")
        else:
            add(ANTHRO, Z_ALL,
                "Set against the child's own WHO z-scores once they are calculated", often, later,
                target_status="clinician_to_set",
                needs=["WHO growth indicators (not available in this response)"])
        if refeed or unresolved:
            add(ANTHRO, "Weight (kg)",
                f"Daily weight against {_kg(w)}, read with fluid balance" if refeed
                else f"Baseline {_kg(w)} before feeding",
                _coalesce(weight_line, "daily") if refeed else
                "baseline now, then daily from the first feed until the refeeding screen is "
                "completed",
                refeed_review if refeed else "when the baseline results return",
                baseline=_kg(w), target_status="clinician_to_set",
                needs=["acceptable daily weight change for this child (fluid status)"])

    if not child:
        if refeed:
            add(ANTHRO, "Daily weight (kg) read with fluid balance",
                f"Tracked daily against the starting weight of {_kg(w)}; early change is mainly "
                "fluid, not tissue",
                _coalesce(weight_line, "daily (same scale, same time of day)"), refeed_review,
                baseline=_kg(w), target_status="clinician_to_set",
                needs=["acceptable daily weight change for this patient (fluid status)"])
        usual = anthro.get("usualKg")
        target, review = _adult_weight_plan(goal, w, usual)
        if refeed:
            frequency = ("weekly, once the refeeding schedule ends (until then the daily weight "
                         "above is read for fluid, not tissue)")
        elif unresolved:
            frequency = ("baseline now, then daily from the first feed until the refeeding screen "
                         "is completed")
        else:
            frequency = _by_risk(setting, tier, {
                "hospital": ("3 times a week", "weekly"),
                "outpatient": ("every visit (visits every 1 to 2 weeks)", "every visit"),
                "community": ("weekly", "monthly")})
        add(ANTHRO, "Weight (kg), tissue gain" if refeed else "Weight (kg)", target, frequency,
            review, baseline=f"{_kg(w)}{f' (usual {_kg(usual)})' if usual else ''}")

    # Food and nutrient intake
    if refeed:
        intake_freq = _coalesce(io_line, "daily, every meal and feed charted")
    elif unresolved:
        intake_freq = "daily from the first feed until the refeeding screen is completed"
    else:
        intake_freq = _by_risk(setting, tier, {
            "hospital": ("daily intake chart",
                         "3-day intake record at baseline, then weekly"),
            "outpatient": (("24-hour recall or 3-day record at every visit (visits every 1 to 2 "
                           "weeks)"), "24-hour recall or 3-day record at each review"),
            "community": ("24-hour recall or 3-day record every week",
                          "24-hour recall or 3-day record every 2 to 4 weeks")})
    intake_review = refeed_review if refeed else "day 3 and day 7" if hi and hospital else "1 week"
    energy = dietary.get("energy") or {}
    reported = dietary.get("reported_intake") or {}
    reported_kcal = _coalesce(energy.get("average_intake_kcal"), reported.get("energy_kcal"))
    reported_prot = reported.get("protein_g")
    kcal = prescription.get("energy_kcal")
    provisional = prescription.get("energy_is_provisional")
    protein = prescription.get("protein_g")
    intake_base = None
    if reported_kcal is not None:
        pct = dietary.get("energy_percent_of_estimated_needs")
        share = f" ({_show(pct)}% of estimated needs)" if pct else ""
        intake_base = f"about {_show(_round(reported_kcal))} kcal/day{share}"
    prot_base = (None if reported_prot is None
                 else f"about {_show(_round(reported_prot))} g/day")
    refeeding = prescription.get("refeeding")
    ration = rutf_ration(w) if ots else None

    def intake(indicator, target, **extra):
        add(INTAKE, indicator, target, intake_freq, intake_review, **extra)

    if on_rutf_ration(ncst):
        initial = ((refeeding or {}).get("initial") or {}).get("energy_kcal_range")
        start = (f"{_show(initial[0])} to {_show(initial[1])} kcal/day at first, then build up "
                 "to: ") if initial else ""
        intake("Feed taken against the staged target", f"{start}{RATION}",
               baseline=intake_base, target_status="protocol")
        if protein:
            intake("Protein intake (g/day)",
                   f"At least {_show(protein)} g/day, reached as feeding is advanced",
                   baseline=prot_base)
    elif prescription.get("energy_status") == "by_protocol":
        add(INTAKE, "Therapeutic feed taken (RUTF, F-75 or F-100) as a share of the ration",
            f"{ration['per_day']} RUTF sachets a day ({ration['per_week']} a week) for {_kg(w)}; "
            "appetite test passed before outpatient care" if ration else
            f"The full IMPOW ration for {_kg(w)} taken each day (ration from the IMPOW chart); "
            "appetite test passed before outpatient care",
            "each feed charted" if hospital else
            "weekly, at each IMPOW visit (carer report and sachets returned)",
            EACH_IMPOW, baseline=None, target_status="protocol")
    elif refeed and refeeding is not None:
        initial = refeeding.get("initial") or {}
        band = initial.get("energy_kcal_range")
        if band:
            intake("Energy intake (kcal/day) against the staged target",
                   f"{_show(band[0])} to {_show(band[1])} kcal/day for the "
                   f"{initial.get('window')}; then advance stepwise toward {_show(kcal)} "
                   f"kcal/day{' (provisional goal)' if provisional else ''} as the ASPEN "
                   "advancement directs. Do not exceed the stage",
                   baseline=intake_base,
                   escalate_if=_coalesce(init_line("electrolytes", CANNOT_CORRECT), delay_note))
        else:
            intake("Energy intake (kcal/day) against the staged target",
                   f"Eventual goal {_show(kcal)} kcal/day"
                   f"{' (provisional)' if provisional else ''}; the starting target was not "
                   "available here",
                   baseline=intake_base, target_status="clinician_to_set",
                   needs=["starting energy target (POST /refeeding/initiation)"])
        if protein:
            intake("Protein intake (g/day)",
                   f"{_show(protein)} g/day, reached as energy is advanced, not started in full",
                   baseline=prot_base)
    else:
        if kcal:
            floor = _show(_round(kcal * 0.75))
            note = " (provisional estimate: confirm before relying on it)" if provisional else ""
            intake("Energy intake (kcal/day)",
                   f"{_show(kcal)} kcal/day{note}; at least {floor} kcal/day (75%)",
                   baseline=intake_base,
                   target_status="provisional_estimate" if provisional else "patient_specific",
                   escalate_if=f"Intake below {floor} kcal/day (75% of the target, where this "
                               "plan grades intake as inadequate): review the feeding strategy "
                               "at that visit")
        else:
            intake("Energy intake (kcal/day)",
                   "Meets the prescribed energy target once one is set", baseline=intake_base,
                   target_status="clinician_to_set",
                   needs=["total energy requirement (height_cm for an adult, or a measured REE)"])
        if protein:
            band = prescription.get("protein_g_range")
            spread = f" (range {_show(band[0])} to {_show(band[1])} g/day)" if band else ""
            intake("Protein intake (g/day)",
                   f"{_show(protein)} g/day{spread}; at least {_show(_round(protein * 0.75))} "
                   "g/day (75%)", baseline=prot_base)

    # Biochemical
    biochem = parts.get("biochem")
    if refeed or unresolved:
        named = (("Potassium", "K", POTASSIUM), ("Phosphate", "Phos", PHOSPHATE),
                 ("Magnesium", "Mg", MAGNESIUM))
        targets, baselines = [], []
        for label, short, pattern in named:
            b = _lab_baseline(biochem, pattern)
            span = _coalesce((b or {}).get("range"),
                             "within the reference range on the lab report")
            if b:
                status = _coalesce(b["status"], "result")
                targets.append(f"{label} {span} (baseline {_show(b['value'])} {b['unit']}, "
                               f"{status})")
                baselines.append(f"{short} {_show(b['value'])} {b['unit']}")
            else:
                targets.append(f"{label} {span} (baseline not available: obtain before feeding)")
        targets = "; ".join(targets)
        if refeed:
            check = init_line("electrolytes", _re(r"before initiation"))
            every = init_line("electrolytes", _re(r"monitor"))
            escalate = [init_line("electrolytes", CANNOT_CORRECT), delay_note]
            add(BIOCHEM, "Potassium, phosphate, magnesium",
                f"{targets}. Low values are repleted per standard of care (ASPEN)",
                " ".join(x for x in (check, every) if x) or
                "before feeding starts, then at least daily until the ASPEN schedule is confirmed "
                "(POST /refeeding/initiation could not be read here)",
                refeed_review,
                baseline=", ".join(baselines) or "not available: obtain before feeding",
                target_status="reference_range",
                escalate_if=" ".join(x for x in escalate if x) or
                "Severely low or falling values: tell the medical team before feeding is advanced")
        else:
            add(BIOCHEM, "Potassium, phosphate, magnesium",
                f"Baseline obtained before feeding starts: {targets}",
                "once now, before nutrition starts; if any is low or missing when feeding "
                "starts, follow the refeeding schedule (POST /refeeding/initiation)",
                "when the results return, before the first feed: re-run the refeeding screen",
                baseline="not yet measured", target_status="reference_range")
    seen = set()
    for f in flags:
        value = f.get("value")
        if value is None:
            continue
        analyte = str(f.get("analyte"))
        if analyte.lower() in seen:
            continue
        seen.add(analyte.lower())
        if (refeed or unresolved) and ELECTROLYTES.search(analyte):
            continue  # already covered by the electrolyte row
        frequency, review = _lab_timing(analyte, setting, hi)
        unit = f.get("unit")
        add(BIOCHEM, f"{analyte}{f' ({unit})' if unit else ''}",
            f"{'Rise' if f.get('status') == 'low' else 'Fall'} into "
            + _coalesce(f.get("range"),
                        "the reference range on this patient's lab report (age and sex specific)"),
            frequency, review,
            baseline=f"{_show(value)}{f' {unit}' if unit else ''} ({f.get('status')})",
            target_status="reference_range")

    # Physical findings, appetite and symptoms
    sites = (ctx.get("clinicalAssessment") or {}).get("sites_flagged")
    exam_freq = _by_risk(setting, tier, {
        "hospital": ("weekly", "every 2 weeks"),
        "outpatient": ("every visit", "every 4 weeks"),
        "community": ("every visit (weekly)", "every 4 weeks")})
    exam_review = "4 weeks (muscle and fat change slowly)"
    nfpe = "NFPE sites with fat or muscle loss (count)"
    if sites is not None:
        add(PHYSICAL, nfpe,
            f"No new site flagged; {_show(sites)} flagged sites or fewer, with the grade at each "
            "flagged site not worse" if sites > 0 else "No site flagged",
            exam_freq, exam_review, baseline=f"{_show(sites)} flagged")
    else:
        add(PHYSICAL, nfpe, "No new site flagged against the baseline exam", exam_freq,
            exam_review, target_status="clinician_to_set",
            needs=["a baseline nutrition-focused physical exam (nfpe)"])
    at_each = ("daily (nursing chart)" if hospital
               else "at each contact" if setting == "community" else "at each visit")
    appetite = clinical.get("appetite")
    goals = {"poor": ("Fair or better within 1 week, good within 4 weeks", "1 week, then 4 weeks"),
             "fair": ("Good within 2 weeks; no fall to poor", "2 weeks"),
             "good": ("Stays good", "at each scheduled review")}
    rating = "Appetite rating (good, fair, poor)"
    if appetite in goals:
        target, review = goals[appetite]
        add(INTAKE, rating, target, at_each, review, baseline=appetite)
    else:
        add(INTAKE, rating, "Improves or stays good against the baseline rating", at_each,
            "1 week", target_status="clinician_to_set",
            needs=["baseline appetite (clinical.appetite)"])
    if clinical["symptoms"]:
        add(PHYSICAL, f"Symptoms limiting intake: {', '.join(clinical['symptoms'])} "
            "(present or absent each day)",
            "Each symptom resolved, or no longer limiting a meal", at_each, "1 week",
            baseline="present at baseline")

    # Refeeding safety
    if refeed:
        vitals = " ".join(x for x in (init_line("monitoring", _re(r"vital signs")),
                                      init_line("monitoring", _re(r"cardiorespiratory"))) if x)
        add(SAFETY, "Vital signs: heart rate, blood pressure, respiratory rate, temperature",
            "Stable against the pre-feeding baseline; new arrhythmia, hypotension, tachypnoea or "
            "oedema reported to the medical team",
            vitals or "at every nursing observation round, at least every 4 hours in the first 24 "
            "hours (ASPEN reference could not be read here: confirm)",
            refeed_review, baseline="record before feeding starts",
            target_status="clinician_to_set",
            needs=["baseline vital signs and the limits the team accepts for this patient"])
        limits = (refeeding or {}).get("fluid_sodium_protein_restriction")
        known = isinstance(limits, str) and limits != ""
        add(SAFETY, "Fluid balance (intake minus output, mL/day) and oedema",
            limits if known else "Net balance within the limit the clinician sets",
            _coalesce(io_line, "daily, with the daily weight"), refeed_review,
            baseline="record before feeding starts",
            target_status="protocol" if known else "clinician_to_set",
            **({} if known else {"needs": ["fluid and sodium limits for this patient"]}))
        thiamin = (refeeding or {}).get("thiamin")
        dose = thiamin[0] if isinstance(thiamin, list) and thiamin else None
        add(SAFETY, "Thiamin given (dose charted: yes or no)",
            _coalesce(dose, "Thiamin given before feeding starts, as the clinician or ASPEN "
                            "directs"),
            "before the first feed, then each dose charted at the daily review", refeed_review,
            baseline="not yet given",
            target_status="protocol" if dose else "clinician_to_set",
            **({} if dose else {"needs": [("thiamin dose and duration "
                                          "(POST /refeeding/initiation)")]}))

    if issues:
        warnings.append("Monitoring rows had gaps that were filled with an explicit 'clinician "
                        f"to set' or a default: {'; '.join(issues)}.")
    to_set = [{"indicator": r["indicator"], "needs": _coalesce(r.get("needs"), [])}
              for r in rows if r["target_status"] == "clinician_to_set"]
    if ots and setting == "outpatient":
        next_review = ("weekly at the outpatient therapeutic site; length and z-score monthly "
                       "(IMPOW p.81)")
    elif not ncst:
        next_review = _next_review(setting, tier)
    elif refeed:
        next_review = f"{_next_review(setting, tier)}; after that {ncst_review(ncst)}"
    else:
        next_review = ncst_review(ncst)
    return {
        "next_review": next_review,
        "risk": {"tier": tier, "label": risk["label"], "reasons": risk["reasons"],
                 "drives": "frequency and review timeframe of every indicator below"},
        "indicators": rows,
        "targets_to_set": to_set,
        "warnings": warnings,
        "note": "Every indicator has a measurable target, a frequency and a review timeframe. "
                "Frequency and review follow the risk tier. Refeeding schedules come from the "
                "stored ASPEN reference; the other frequencies are suggestions: set them to local "
                "protocol. A target marked clinician_to_set could not be worked out from the "
                "data supplied (see needs): it is never guessed.",
    }
