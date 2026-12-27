"""The care plan as a Markdown ADIME note, ported from renderNote (src/carePlan.js)."""

from cnr_api.careplan.prescription import first_sentence
from cnr_api.careplan.request import _plain


def _s(value):
    """A value written the way JavaScript writes it inside text."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(_plain(value))


def _words(text):
    return text.replace("_", " ")


def _or_unknown(value):
    return "?" if value is None else _s(value)


def _assessment(plan, lines):
    a = plan["adime"]["assessment"]
    an = a["anthropometric"]
    text = f"- **Anthropometry:** {_s(an['weight_kg'])} kg"
    if an["height_cm"]:
        text += f", {_s(an['height_cm'])} cm"
    if an["bmi"] is not None:
        text += f", BMI {_s(an['bmi'])}"
        if an.get("bmi_class"):
            text += f" ({an['bmi_class'].replace('-', ' ')})"
    if an.get("muac_mm"):
        text += f", MUAC {_s(an['muac_mm'])} mm"
    if an.get("bilateral_pitting_oedema"):
        text += ", bilateral pitting oedema"
    lines.append(text + ".")

    attention = (an.get("growth") or {}).get("attention")
    if attention:
        found = "; ".join(
            f"{_words(x['indicator'])} {x['status']}"
            + (f" (z {_s(x['z_score'])})" if "z_score" in x else "")
            for x in attention
        )
        lines.append(f"- **Growth (WHO):** {found}.")
    history = a["weight_history"]
    if history:
        over = f" over {history['interval']}" if history["interval"] else ""
        lines.append(
            f"- **Weight history:** {_s(history['loss_percent'])}% loss{over} "
            f"({history['significance'].replace('-', ' ')})."
        )
    if a["biochemical"]:
        outside = ", ".join(
            f"{f['analyte']} {f['status']}" for f in a["biochemical"]["outside_range"]
        )
        lines.append(f"- **Biochemistry:** {outside or 'no results outside range'}.")
    aspen = (a["clinical"] or {}).get("aspen")
    if aspen:
        lines.append(f"- **NFPE / malnutrition criteria:** {_s(aspen.get('summary'))}")
    history = a["client_history"]
    if history["conditions"] or history["symptoms"] or history["appetite"]:
        bits = [
            ", ".join(history["conditions"]),
            f"symptoms: {', '.join(history['symptoms'])}" if history["symptoms"] else "",
            f"appetite {history['appetite']}" if history["appetite"] else "",
        ]
        lines.append(f"- **Clinical:** {'; '.join(b for b in bits if b)}.")

    diet = a["dietary"]
    if diet is not None:
        bits = [diet.get("headline")]
        energy = diet.get("energy") or {}
        if energy.get("average_intake_kcal"):
            percent = energy.get("percent_of_target")
            of_target = f" ({_s(percent)}% of target)" if percent else ""
            bits.append(f"Energy {_s(energy['average_intake_kcal'])} kcal{of_target}.")
        sent = diet.get("reported_intake")
        if sent:
            percent = diet.get("energy_percent_of_estimated_needs")
            of_needs = f" (energy {_s(percent)}% of estimated needs)" if percent else ""
            bits.append(
                f"Reported {_or_unknown(sent.get('energy_kcal'))} kcal, "
                f"{_or_unknown(sent.get('protein_g'))} g protein{of_needs}."
            )
        lines.append(f"- **Diet:** {' '.join(str(b) for b in bits if b)}")


def _requirements(plan, lines):
    a = plan["adime"]["assessment"]
    p = plan["adime"]["intervention"]["prescription"]
    energy = a["requirements"]["energy"]
    resting = (energy or {}).get("resting_energy_expenditure") or {}
    if resting.get("kcal"):
        lines.append(
            f"- **Resting energy (REE):** {_s(resting['kcal'])} kcal/day "
            f"({_words(resting.get('method') or '')}). Resting only, not the total requirement."
        )
    ncst = a["anthropometric"].get("ncst")
    if ncst:
        lines.append(
            f"- **NCST classification:** {_words(ncst['classification'])} "
            f"({'; '.join(ncst['reasons'])})."
        )
    total = energy["total_energy_estimate"] if energy else None
    if p.get("energy_status") == "by_ncst_ration":
        lines.append(f"- **Energy:** {p['energy_basis']}")
    elif total:
        kind = (
            ", PROVISIONAL weight-based figure: confirm with a measured REE or the clinician's "
            "equation before using it as a prescription"
            if total["provisional"] else ", equation-based"
        )
        lines.append(
            f"- **Total energy requirement (estimate):** {_s(total['kcal'])} kcal/day{kind}."
        )
    elif p.get("energy_status") == "by_protocol":
        lines.append(
            "- **Energy:** set by the malnutrition treatment protocol, not by a kcal figure."
        )

    refeeding = p.get("refeeding")
    kcal = p.get("energy_kcal")
    if refeeding:
        initial = refeeding["initial"] or {}
        span = initial.get("energy_kcal_range")
        target = (
            f"{_s(span[0])} to {_s(span[1])} kcal/day, {initial.get('window')}" if span
            else "not set here, use POST /refeeding/initiation"
        )
        lines.append(f"- **Initial feeding target (refeeding risk):** {target}.")
        if p.get("energy_status") != "by_ncst_ration":
            provisional = " (provisional)" if p.get("energy_is_provisional") else ""
            advance = refeeding["advancement"]
            then = f". {first_sentence(advance)}" if advance else ""
            lines.append(
                f"- **Eventual goal:** {_s(kcal)} kcal/day{provisional}, reached stepwise{then}"
            )
    elif kcal and kcal != (total or {}).get("kcal"):
        lines.append(
            f"- **Energy prescription:** {_s(kcal)} kcal/day (total estimate adjusted for the "
            "goal)."
        )
    elif kcal and (total or {}).get("provisional"):
        lines.append("- **Energy prescription:** none set yet: the total above is provisional.")
    if p.get("protein_g"):
        lines.append(
            f"- **Protein:** {_s(p['protein_g'])} g/day ({_s(p['protein_g_per_kg'])} g/kg)."
        )

    risk, screen = a["refeeding_risk"], a["refeeding_screen"]
    if risk:
        level = f" ({risk['level']})" if risk.get("level") else " possible"
        lines.append(f"- **Refeeding risk{level}:** {'; '.join(risk['reasons'])}.")
    elif (screen or {}).get("status") == "cannot_exclude":
        lines.append(f"- **Refeeding risk not excluded:** {screen['note']}")
    for m in (screen or {}).get("missing_information") or []:
        lines.append(f"- **Missing for the refeeding screen:** {m['message']}")


def render_note(plan):
    subject = plan["subject"]
    who = [subject["name"], f"ID {subject['id']}" if subject["id"] else None]
    who = ", ".join(w for w in who if w) or "Patient"
    age = (
        f"{_s(subject['age_months'])} months" if subject["age_years"] < 2
        else f"{_s(subject['age_years'])} years"
    )
    lines = [
        "# Nutrition care note (ADIME)",
        f"**{who}** | {subject['sex']}, {age} | {subject['setting']}",
        f"Date: {plan['generated_at'][:10]} | Status: DRAFT for clinician review",
        "",
        "## A. Assessment",
    ]
    _assessment(plan, lines)
    _requirements(plan, lines)

    diagnosis = plan["adime"]["diagnosis"]
    statements = diagnosis["statements"]
    lines += ["", "## D. Nutrition diagnosis"]
    if diagnosis["none_identified"]:
        lines.append("No nutrition diagnosis identified from the data supplied.")
    elif not statements:
        lines.append(f"No diagnosis could be generated: {diagnosis['note']}")
    for number, d in enumerate(statements, 1):
        severity = f" ({d['severity']})" if d.get("severity") else ""
        lines.append(f"{number}. **{d['code']}** {d['pes']}{severity}")
    if statements and diagnosis["context_conditions"]:
        lines.append(
            f"_Medical condition(s) supplied ({'; '.join(diagnosis['context_conditions'])}) are "
            "context. They are not used as the cause unless the clinician links one._"
        )

    iv = plan["adime"]["intervention"]
    lines += ["", "## I. Intervention"]
    lines += [
        f"- **Goal, {g['indicator']}:** {g['target']} ({g['timeframe']})." for g in iv["goals"]
    ]
    lines += [f"- {x['text']}" for x in iv["strategies"]]
    lines += [f"- {x['text']}" for x in [*iv["education"], *iv["coordination"]]]
    meals = (iv.get("meal_plan") or {}).get("plan")
    if meals:
        lines.append(
            f"- A {len(meals)}-day Malawian meal plan is attached in the response "
            "(adime.intervention.meal_plan)."
        )

    monitoring = plan["adime"]["monitoring_evaluation"]
    lines += ["", "## M&E. Monitoring and evaluation"]
    lines.append(
        f"Risk tier: {monitoring['risk']['label']}. Next review: {monitoring['next_review']}."
    )
    for m in monitoring["indicators"]:
        baseline = f" (baseline {_s(m['baseline'])})" if m.get("baseline") else ""
        needed = ""
        if m.get("target_status") == "clinician_to_set":
            needs = ", ".join(m.get("needs") or []) or "a target"
            needed = f" [clinician to set: needs {needs}]"
        escalate = f" If: {m['escalate_if']}" if m.get("escalate_if") else ""
        lines.append(
            f"- **{m['indicator']}**{baseline}: target {m['target']}{needed}. Measure "
            f"{m['frequency']}. Review {m['review_timeframe']}.{escalate}"
        )

    urgent = [
        x for x in plan["clinical_warnings"] or [] if x["severity"] in ("critical", "high")
    ]
    if urgent:
        lines += ["", "## Clinical warnings"]
        lines += [
            f"- **{x['severity'].upper()}:** {x['message']} {x['action']}" for x in urgent
        ]
    gaps = [x for x in plan["missing_information"] or [] if x["importance"] != "useful"]
    if gaps:
        lines += ["", "## Missing information (not assumed)"]
        for x in gaps:
            send = f" (send as {x['supply_as']})" if x.get("supply_as") else ""
            lines.append(f"- **{x['importance']}:** {x['item']}{send}")
    if plan["assumptions"] or plan["warnings"]:
        lines += ["", "## Notes for the reviewer"]
        lines += [f"- {x}" for x in [*plan["assumptions"], *plan["warnings"]]]
    lines += ["", f"_{plan['disclaimer']}_"]
    return "\n".join(lines)
