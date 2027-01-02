"""Provisional nutrition diagnoses, ported from the diagnosis stage of buildCarePlan (src/carePlan.js).

Pure: no I/O. The rules that judge each sign live in pes.py.
tests/fixtures/careplan_diagnosis.json holds the answers the JavaScript gives.
"""

import re

from cnr_api.careplan import pes
from cnr_api.clinical.energy import js, round_to

# Malnutrition by its cause, which the Academy/ASPEN criteria take from clinical.context. The last
# number of a code is how severe it is: for adults 1 moderate and 2 severe, for children 2 and 3
MALNUTRITION = {
    False: {"social": ("NC-4.1.1", "starvation related malnutrition"),
            "chronic": ("NC-4.1.2", "chronic disease or condition related malnutrition"),
            "acute": ("NC-4.1.3", "acute disease or injury related malnutrition")},
    True: {"social": ("NC-4.1.4", "non illness related pediatric malnutrition"),
           "chronic": ("NC-4.1.5", "illness related pediatric malnutrition"),
           "acute": ("NC-4.1.5", "illness related pediatric malnutrition")},
}
ORDER = (
    *(f"{code}.{n + child}" for child, causes in MALNUTRITION.items()
      for code in dict.fromkeys(code for code, _ in causes.values()) for n in (1, 2)),
    "NC-4.1", "NC-3.2", "NC-3.1", "NC-3.3", "NI-1.2",
    "NI-5.6.1", "NC-2.2", "NI-5.10.1", "NI-5.9.1", "NI-5.8.5",
)
MINERAL = re.compile(
    r"iron|zinc|calcium|magnes|potass|phosph|selen|copper|mangan|iodin|sodium|fluor|chrom|molyb",
    re.IGNORECASE,
)
MACRO = re.compile(r"^(energy|protein|fat|carb)", re.IGNORECASE)
FIBRE = re.compile(r"fib", re.IGNORECASE)
GROWTH_INDICATOR = re.compile(r"weight_for_age|weight_for_length|bmi_for_age|muac")
GROWTH_LOW = re.compile(r"under|thin|wast|low", re.IGNORECASE)


def _show(value):
    return "null" if value is None else js(value)


def _label(gap):
    return gap.get("label") if gap.get("label") is not None else gap["nutrient"]


def _severity(severe, moderate, other="moderate"):
    return "severe" if severe else "moderate" if moderate else other


def malnutrition(child, context, severe):
    """(code, term). A disease that is only listed is not its cause, so that gives the plain term."""
    found = MALNUTRITION[bool(child)].get(context)
    if not found:
        return "NC-4.1", "Malnutrition (undernutrition)"
    code, term = found
    return f"{code}.{1 + bool(child) + bool(severe)}", f"{'Severe' if severe else 'Moderate'} {term}"


def _public(sign):
    out = {"finding": sign["text"], "source": sign["source"], "basis": sign["basis"]}
    if sign.get("provisional_reason"):
        out["assumption"] = sign["provisional_reason"]
    return out


def build_diagnoses(ctx):
    """ctx uses snake_case names for the values buildCarePlan had at this point.

    Returns the ADIME diagnosis section, the warnings this stage adds and the
    micronutrient gaps the intervention stage needs.
    """
    req = ctx["req"]
    patient, anthro, clinical = req["patient"], req["anthro"], req["clinical"]
    parts = ctx.get("parts") or {}
    bmi, history = ctx.get("bmi"), ctx.get("weight_history")
    acute, child_acute = ctx.get("acute"), ctx.get("child_acute")
    energy_pct, protein_pct = ctx.get("energy_pct"), ctx.get("protein_pct")
    aspen, assessed = ctx.get("aspen"), ctx.get("clinical_assessment")
    terminology = ctx.get("terminology") or {}
    terms, terms_error = terminology.get("terms"), terminology.get("error")
    edition = terminology.get("edition")
    edition = pes.DEFAULT_EDITION if edition is None else edition

    diet = parts.get("diet") or {}
    days = diet.get("days_assessed") or 0
    if days >= 3:
        intake_limited = None
    elif days > 0:
        intake_limited = f"only {js(days)} day(s) of intake were assessed"
    else:
        intake_limited = "intake is a single reported value, not a multi-day dietary assessment"
    energy_estimated = (
        "intake is compared with a provisional weight-based energy estimate, "
        "not an equation-based need"
        if ctx.get("energy_kind") == "provisional_weight_based"
        else None
    )

    candidates, not_supported = [], []

    def add(code, term, signs, **extra):
        candidates.append(
            {"code": code, "term": term, "signs": [s for s in signs if s], **extra}
        )

    bmi_sign = None
    if bmi is not None and ctx.get("bmi_class"):
        text = f"BMI {js(round_to(bmi, 1))} kg/m2 ({ctx['bmi_class']['code'].replace('-', ' ')})"
        bmi_sign = pes.sign(
            text, "bmi", "anthropometry", "calculated from the supplied weight and height"
        )

    if child_acute:
        signs = [
            pes.sign(reason, f"growth:{reason}", "WHO growth indicators", "measured")
            for reason in (acute or {}).get("reasons") or []
        ]
        if anthro["oedema"]:
            signs.append(
                pes.sign("bilateral pitting oedema", "oedema", "anthropometry", "observed")
            )
        severe = anthro["oedema"] or (acute or {}).get("level") == "severe"
        add(*malnutrition(patient["child"], clinical.get("context"), severe), signs,
            severity=_severity(severe, True))
    elif ctx.get("aspen_malnutrition"):
        source = "nutrition-focused physical exam"
        sites = (assessed or {}).get("sites_flagged")
        severe = aspen["status"] == "severe_malnutrition_criteria_met"
        add(
            *malnutrition(patient["child"], clinical.get("context"), severe),
            [
                pes.sign(aspen["summary"], "nfpe:aspen", source,
                         "classified from the supplied findings"),
                pes.sign(f"{js(sites)} NFPE site(s) with fat or muscle loss", "nfpe:sites",
                         source, "observed") if sites else None,
            ],
            severity=_severity(severe, True),
        )

    if patient["child"] and not child_acute:
        under = [
            x for x in (parts.get("growth") or {}).get("attention") or []
            if GROWTH_INDICATOR.search(x["indicator"]) and GROWTH_LOW.search(x["status"])
        ]
        if under:
            signs = []
            for x in under:
                z = f" (z {_show(x['z_score'])})" if "z_score" in x else ""
                signs.append(pes.sign(
                    f"{x['indicator'].replace('_', ' ')}: {x['status']}{z}",
                    f"growth:{x['indicator']}", "WHO growth indicators", "measured",
                ))
            severe = any(x.get("severity") == "severe" for x in under)
            add("NC-3.1", "Underweight", signs, severity=_severity(severe, True))

    if ctx.get("underweight_adult"):
        add("NC-3.1", "Underweight", [bmi_sign],
            severity=_severity(bmi < 16, bmi < 17, "mild"))

    if ctx.get("significant_loss") and not anthro["intentional"]:
        signs = [pes.sign(
            f"{js(history['loss_percent'])}% weight loss over {_show(history['interval'])}",
            "weight-loss", "weight history",
            "calculated from the supplied weights and period",
        )]
        if anthro["usualKg"]:
            signs.append(pes.sign(
                f"usual {js(anthro['usualKg'])} kg, now {js(anthro['weightKg'])} kg",
                "weight-loss", "weight history", "supplied weights",
            ))
        add("NC-3.2", "Unintended weight loss", signs,
            severity=_severity(history["significance"] == "severe", True))

    if not patient["child"] and bmi is not None and bmi >= 25:
        cut = 102 if patient["sex"] == "male" else 88
        waist = anthro["waistCm"]
        add(
            "NC-3.3", "Overweight/obesity",
            [
                bmi_sign,
                pes.sign(f"waist {js(waist)} cm above the {cut} cm cut-off", "waist",
                         "anthropometry", "measured") if waist and waist > cut else None,
            ],
            severity=_severity(bmi >= 35, bmi >= 30, "mild"),
        )

    if energy_pct is not None and energy_pct < 75:
        add(
            "NI-1.2", "Inadequate energy intake",
            [
                pes.sign(
                    f"reported intake about {js(energy_pct)}% of estimated energy needs",
                    "intake-energy", "dietary intake", "reported intake against an estimated need",
                    energy_estimated if energy_estimated is not None else intake_limited,
                ),
                pes.sign(
                    "poor appetite", "appetite", "clinical history", "reported, not measured",
                    "appetite is the patient's or carer's report, not a measurement",
                ) if clinical["appetite"] == "poor" else None,
            ],
            severity=_severity(energy_pct < 50, True),
        )

    if protein_pct is not None and protein_pct < 75:
        add(
            "NI-5.6.1", "Inadequate protein intake",
            [pes.sign(
                f"reported protein about {js(protein_pct)}% of target", "intake-protein",
                "dietary intake", "reported intake against a reference target", intake_limited,
            )],
            severity=_severity(protein_pct < 50, True),
        )

    seen, usable = set(), []
    for flag in ctx.get("flags") or []:
        if flag.get("value") is None:
            not_supported.append({
                "code": "NC-2.2",
                "reason": f"{flag['analyte']} is flagged {flag['status']} "
                          "but no value was supplied",
            })
            continue
        key = str(flag["analyte"]).lower()
        if key not in seen:
            seen.add(key)
            usable.append(flag)
    if usable:
        signs = []
        for f in usable:
            unit = f" {f['unit']}" if f.get("unit") else ""
            signs.append(pes.sign(
                f"{f['analyte']} {f['status']} ({js(f['value'])}{unit})",
                f"lab:{str(f['analyte']).lower()}", "biochemistry", "measured result",
            ))
        add("NC-2.2", "Altered nutrition related laboratory values", signs,
            specify=", ".join(str(f["analyte"]) for f in usable))

    gaps = [
        g for g in (diet.get("summary") or {}).get("priority_gaps") or []
        if g.get("gap_level") == "likely_inadequate"
        and g.get("confidence") != "low"
        and not MACRO.search(g["nutrient"])
    ]
    fibre = [g for g in gaps if FIBRE.search(g["nutrient"])]
    others = [g for g in gaps if not FIBRE.search(g["nutrient"])]
    minerals = [g for g in others if MINERAL.search(g["nutrient"])]
    vitamins = [g for g in others if not MINERAL.search(g["nutrient"])]

    def gap_signs(items):
        short = f"only {js(days)} day(s) of intake were assessed" if days < 3 else None
        out = []
        for g in items:
            percent = g.get("percent_of_target")
            percent = "?" if percent is None else js(percent)
            out.append(pes.sign(
                f"{_label(g)} {percent}% of target", f"diet:{g['nutrient']}",
                "dietary assessment", "assessed intake against the DRI", short,
            ))
        return out

    for code, term, items in (
        ("NI-5.10.1", "Inadequate mineral intake", minerals),
        ("NI-5.9.1", "Inadequate vitamin intake", vitamins),
    ):
        if items:
            add(code, term, gap_signs(items), severity="mild",
                specify=", ".join(_label(g) for g in items))
    if fibre:
        add("NI-5.8.5", "Inadequate fiber intake", gap_signs(fibre), severity="mild")

    merged = pes.consolidate(candidates, ORDER)
    issues, built = [], []
    for c in merged["kept"]:
        check = pes.check_term(c["code"], c.get("specify"), terms, terms_error, edition)
        if not check["ok"]:
            issues.append(check["issue"])
            continue
        row = check.get("row") or {}
        term = row.get("term") if row.get("term") is not None else c["term"]
        problem = f"{term} ({c['specify']})" if c.get("specify") else term
        etiology = pes.resolve_etiology(
            c["code"], clinical["etiologies"], clinical["symptoms"], clinical["conditions"]
        )
        confirmed = [s for s in c["signs"] if s["confirmed"]]
        provisional = [s for s in c["signs"] if not s["confirmed"]]
        text = etiology.pop("text")
        domain = row.get("domain")
        statement = {
            "code": c["code"],
            "term": term,
            "problem": problem,
            "domain": domain if domain is not None else pes.domain_of_code(c["code"]),
            "status": "provisional",
            "evidence_status": "supported" if confirmed else "provisional_only",
            "signs": [s["text"] for s in c["signs"]],
            "evidence": {
                "confirmed": [_public(s) for s in confirmed],
                "provisional": [_public(s) for s in provisional],
            },
            "etiology": text,
            "etiology_detail": etiology,
            "terminology": {"edition": edition, "validated": check["validated"]},
            "pes": pes.pes_text(problem, text, c["signs"]),
        }
        if c.get("severity"):
            statement["severity"] = c["severity"]
        if c.get("specify"):
            statement["specify"] = c["specify"]
        if row.get("use_with_caution"):
            statement["terminology"]["use_with_caution"] = True
        built.append(statement)

    statements = built[:6]
    warnings = []
    if len(built) > 6:
        warnings.append(
            f"{len(built) - 6} lower-priority diagnoses were left out (top 6 kept)."
        )
    warnings += [i["message"] for i in issues]
    if terms_error and statements:
        warnings.append(
            f"The NCP terminology could not be read ({terms_error}), so the diagnosis codes "
            f"and term names were not validated against edition {edition}."
        )
    elif terms is None and statements:
        warnings.append(
            "No NCP terminology was supplied, so the diagnosis codes were not validated "
            f"against edition {edition}."
        )
    if any(d["evidence_status"] == "provisional_only" for d in statements):
        warnings.append(
            "Some diagnoses rest only on provisional findings (an estimated need, a single "
            "reported intake or a self-reported symptom). Confirm the evidence before they go "
            "in the record."
        )

    none = not statements
    if not none:
        note = (
            "Provisional, from rules over the supplied findings. Each sign is marked confirmed "
            "or provisional (evidence). The 'related to' part is never taken from the medical "
            "condition: it is what the clinician supplied under clinical.etiologies, a reported "
            "symptom that limits intake (provisional), or 'not stated'."
        )
    elif issues:
        note = (
            "Candidate diagnoses were found but could not be coded against the configured NCP "
            "terminology (see terminology.issues)."
        )
    else:
        note = (
            "The data supplied do not support a nutrition diagnosis. Reassess if the picture "
            "changes."
        )

    info = {
        "configured_edition": edition,
        "validated": terms is not None and not terms_error,
        "issues": issues,
    }
    if terms_error:
        info["error"] = terms_error
    return {
        "diagnosis": {
            "statements": statements,
            "none_identified": none and not issues,
            "context_conditions": clinical["conditions"],
            "terminology": info,
            "suppressed": merged["suppressed"],
            "merged_codes": merged["merged"],
            "not_supported": merged["unsupported"] + not_supported,
            "note": note,
        },
        "warnings": warnings,
        "micronutrient_gaps": minerals + vitamins,
    }
