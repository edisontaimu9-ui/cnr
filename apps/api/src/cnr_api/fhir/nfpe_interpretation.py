"""interpretNfpe: the examiner's own grades matched to the reference (old src/fhirNfpe.js).

Unlike the old API as first written, a "normal" site ranks lowest. There, a "normal"
graded first hid every worse site after it from the Academy/ASPEN criteria.
"""

from cnr_api.clinical import nfpe
from cnr_api.fhir.assessment import DOMAINS
from cnr_api.fhir.growth import number
from cnr_api.fhir.screening import OBS_CATEGORY, _system

SITES = {
    "temple-muscle": "temporalis_muscle", "clavicle-muscle": "clavicle_bone",
    "shoulder-muscle": "clavicle_acromion", "scapula-muscle": "scapular_bone",
    "interosseous-muscle": "interosseous_muscle",
    "thigh-muscle": "anterior_thigh_muscle", "calf-muscle": "posterior_calf_muscle",
    "orbital-fat": "orbital_fat", "triceps-fat": "upper_arm_fat",
    "rib-fat": "thoracic_lumbar_fat",
}
FINDINGS = {
    "ascites": "abdomen.protruding_everted_umbilicus_tight_glistening_ap",
    "pallor": "skin.pallor",
    "angular-stomatitis": "lips_mouth.angular_stomatitis",
    "glossitis": "tongue.magenta_inflammation_of_the_tongue",
    "bitot-spots": "eyes.dry_grayish_yellow_or_white_foamy_spots_on_white",
    "goitre": "neck.enlarged_thyroid",
}
OEDEMA = ("none", "mild", "moderate", "severe")
RANK = {"none": 0, "normal": 0, "mild": 1, "moderate": 2, "severe": 3}
FAT = ("orbital-fat", "triceps-fat", "rib-fat")
NUMBERS = (("energy_intake_pct", "energyIntakePercent"),
           ("energy_intake_days", "energyIntakeDays"),
           ("weight_loss_pct", "weightLossPercent"), ("weight_loss_days", "weightLossDays"))


def _value(resource):
    if "valueCodeableConcept" in resource:
        return resource["valueCodeableConcept"]["coding"][0]["code"]
    return resource.get("valueBoolean", resource.get("valueInteger"))


def _worst(current, new):
    if current is None:
        return new
    return new if RANK[new] > RANK[current] else current


def interpretation(builder, measures, p, ref, ref_error):
    """The derived Observation, or None with the reason in builder.issues."""
    issues, link = builder.issues, builder.link

    def note(severity, code, message, name="interpretNfpe"):
        issues.append((severity, code, message, f"Parameters.parameter[{name}]"))

    def skipped(code, reason):
        note("warning", code, f"NFPE interpretation not produced: {reason}.")

    if not ref:
        return skipped("business-rule", ref_error or
                       "the NFPE reference rows are not loaded (run sql/048 in Supabase)")
    found = [m for m in measures
             if m["key"] in SITES or m["key"] in FINDINGS or m["key"] == "oedema"]
    if not found:
        return skipped("incomplete",
                       "no NFPE site or sign Observation was supplied in this request")

    sites, findings, used, worst = [], [], [], {}

    def rank(domain, grade):
        worst[domain] = _worst(worst.get(domain), grade)

    for m in found:
        key, value = m["key"], _value(m["resource"])
        if value is None:
            continue
        used.append(m)
        if key in SITES:
            sites.append({"site": SITES[key], "grade": value})
            rank("body_fat" if key in FAT else "muscle_mass", value)
        elif key == "oedema":
            sites.append({"site": "edema", "grade": OEDEMA[value]})
            rank("fluid_accumulation", OEDEMA[value])
        elif value is True:
            findings.append({"key": FINDINGS[key]})

    context = p.first("nfpeContext")
    context = context.strip().lower() if isinstance(context, str) else None
    aspen = dict(worst)
    for field, name in NUMBERS:
        if number(p.first(name)) is not None:
            aspen[field] = p.first(name)
    if isinstance(p.first("gripStrengthReduced"), bool):
        aspen["grip_strength_reduced"] = p.first("gripStrengthReduced")
    if not context:
        note("information", "informational",
             "nfpeContext (acute, chronic or social) was not given, so the Academy/ASPEN "
             "criteria were not applied.", "nfpeContext")

    body = {**({"sites": sites} if sites else {}),
            **({"findings": findings} if findings else {}),
            **({"context": context, "aspen": aspen} if context else {})}
    if not body:
        return skipped("incomplete", "every NFPE Observation lacked a value")
    result = nfpe.interpret(body, ref)
    if not result["ok"]:
        return skipped("business-rule", result["error"])
    data = result["data"]

    component, parts = [], []

    def add(text, **value):
        component.append({"code": {"text": text}, **value})

    if data.get("sites"):
        flagged = [x for x in data["sites"]["results"] if x.get("malnutrition_indicator")]
        add("NFPE sites graded", valueInteger=data["sites"]["assessed"])
        add("NFPE sites flagged (mild-moderate or severe)", valueInteger=len(flagged))
        if flagged:
            add("Flagged sites", valueString="; ".join(
                f"{x['label']}: {x['grade'].replace('_', '-', 1)}" for x in flagged))
        parts.append(f"{len(flagged)} of {data['sites']['assessed']} graded NFPE sites flagged")
    if data.get("aspen"):
        add("Academy/ASPEN context", valueString=data["aspen"]["context"])
        add("Academy/ASPEN status", valueString=data["aspen"]["status"])
        add("Academy/ASPEN characteristics positive (minimum 2)",
            valueInteger=data["aspen"]["characteristics_positive"])
        parts.append(data["aspen"]["summary"])
    matched = data.get("findings") or {}
    if matched.get("matched"):
        top = matched["possible_nutrition_etiologies"]
        add("Possible nutrition etiologies", valueString="; ".join(
            f"{e['etiology']} ({e['supporting_findings']})" for e in top))
        if matched["nonnutritional_causes_to_exclude"]:
            add("Nonnutritional causes to exclude",
                valueString="; ".join(matched["nonnutritional_causes_to_exclude"]))
        parts.append("possible etiologies: " + ", ".join(e["etiology"] for e in top[:3]))

    times = sorted(m["effective"] for m in used if m["effective"])
    resource = {
        "resourceType": "Observation",
        "status": "preliminary",
        "category": [
            {"coding": [{"system": OBS_CATEGORY, "code": "exam"}]},
            {"coding": [{"system": _system(builder.base, "ncp-step"),
                         "code": "nutrition-assessment"}]},
            {"coding": [{"system": _system(builder.base, "ncp-assessment-domain"),
                         "code": "PD", "display": DOMAINS["PD"]}]},
        ],
        "code": {"text": "NFPE interpretation (Krause Appendix 11 / Academy-ASPEN)"},
        "subject": {"reference": link["patient"]},
        "encounter": {"reference": link["encounter"]},
        "effectiveDateTime": times[-1] if times else builder.default,
        **({"performer": [link["performer"]]} if link.get("performer") else {}),
        "valueString": ". ".join(parts)[:1000],
        "component": component,
        "derivedFrom": [{"reference": m["fullUrl"]} for m in used],
        "note": [{"text": f"{data['disclaimer']} Derived only from the grades and signs "
                          "entered in this request; Chakudya does not grade findings. "
                          f"{data['next_step']}"}],
    }
    return {"fullUrl": f"urn:uuid:{builder.new_uuid()}", "resource": resource}
