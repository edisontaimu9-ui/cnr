"""POST /fhir/Observation/$screen, ported from the old API. MUST and NRS-2002 so far. Pure: no I/O.

tests/fixtures/fhir_screen*.json hold the old API's answers.
"""

import math
import uuid

from cnr_api.fhir.growth import (
    LOINC,
    UCUM,
    Refused,
    centimetres,
    instant,
    kilograms,
    number,
    plain,
    text_of,
)

OBS_CATEGORY = "http://terminology.hl7.org/CodeSystem/observation-category"
INTERPRETATION = "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation"
NOTE = (
    "Screening/assessment aid only, not a diagnosis. A registered dietitian or clinician "
    "confirms findings."
)
NOT_PORTED = ("mna", "sga", "pg-sga", "nacs")
# The order in which a parameter's value[x] fields are preferred.
VALUE_FIELDS = (
    "valueQuantity", "valueCode", "valueString", "valueDecimal", "valueInteger", "valueBoolean",
    "valueDate", "valueDateTime", "valueCodeableConcept", "valueCoding", "valueReference",
    "resource",
)


def _read(parameter):
    """(found, value) for one Parameters entry."""
    if isinstance(parameter.get("part"), list):
        return True, read_parameters(parameter["part"])
    for field in VALUE_FIELDS:
        if field not in parameter:
            continue
        value = parameter[field]
        if field == "valueReference" and isinstance(value, dict):
            value = value.get("reference") if value.get("reference") is not None else value
        return True, value
    return False, None


def read_parameters(items):
    """{name: first value}. Nested `part` lists become nested dicts."""
    out = {}
    for parameter in items if isinstance(items, list) else []:
        if not isinstance(parameter, dict) or not isinstance(parameter.get("name"), str):
            continue
        found, value = _read(parameter)
        if found:
            out.setdefault(parameter["name"], value)
    return out


def _text(value):
    return value.strip() if isinstance(value, str) and value.strip() else None


def _round1(value):
    return plain(math.floor(value * 10 + 0.5) / 10)


def _bmi(p):
    bmi = number(p.get("bmi"))
    if bmi is None:
        kg = kilograms(p.get("weight"))
        cm = centimetres(p.get("height"))
        if kg is None or cm is None:
            raise Refused(
                "Provide 'bmi' (decimal), or both 'weight' (kg/g) and 'height' (cm/m) Quantities."
            )
        square = (cm / 100) ** 2
        bmi = kg / square if square else math.inf
    if not math.isfinite(bmi) or bmi <= 0 or bmi > 100:
        raise Refused("Computed/provided BMI is not plausible.")
    return bmi


def _age_years(p, now):
    age = number(p.get("ageYears"))
    if age is not None:
        return age
    born = _text(p.get("birthDate"))
    if not born:
        return None
    birth = instant(born)
    at = instant(_text(p.get("effectiveDateTime")) or now)
    if birth is None or at is None:
        return None
    return at.year - birth.year - ((at.month, at.day) < (birth.month, birth.day))


def _system(base, name):
    return f"{base}/fhir/CodeSystem/{name}"


def _observation(p, base, now, tool, display, text):
    """The head every screening Observation shares."""
    return {
        "resourceType": "Observation",
        "status": "final",
        "category": [
            {"coding": [{"system": _system(base, "ncp-step"), "code": "nutrition-screening"}]},
            {"coding": [{"system": OBS_CATEGORY, "code": "survey"}]},
        ],
        "code": {
            "coding": [{"system": _system(base, "screening-tool"), "code": tool,
                        "display": display}],
            "text": text,
        },
        "effectiveDateTime": _text(p.get("effectiveDateTime")) or now,
    }


def _add_subject(observation, p):
    subject = _text(p.get("subject"))
    if subject and len(subject) <= 200:
        observation["subject"] = {"reference": subject}


def _bmi_component(bmi):
    return {
        "code": {"coding": [{"system": LOINC, "code": "39156-5",
                             "display": "Body mass index (BMI)"}]},
        "valueQuantity": {"value": _round1(bmi), "unit": "kg/m2", "system": UCUM,
                          "code": "kg/m2"},
    }


def _must(p, base, now):
    bmi = _bmi(p)
    kg = kilograms(p.get("weight"))

    loss = number(p.get("weightLossPercent3to6Months"))
    if loss is None and p.get("usualWeight"):
        usual = kilograms(p["usualWeight"])
        if usual is None or kg is None:
            raise Refused("'usualWeight' needs a recognised unit (kg/g) and a current 'weight'.")
        # The old API divided by zero here and scored the result.
        if usual <= 0:
            raise Refused("'usualWeight' must be greater than zero.")
        loss = (usual - kg) / usual * 100
    if loss is None:
        raise Refused(
            "Provide 'weightLossPercent3to6Months' (decimal, unplanned loss; 0 if none) or "
            "'usualWeight' + 'weight'."
        )
    acute = p.get("acuteDiseaseNoIntake")
    if not isinstance(acute, bool):
        raise Refused(
            "'acuteDiseaseNoIntake' (boolean) is required: acutely ill AND no nutritional "
            "intake, or likely none, for more than 5 days."
        )

    bmi_score = 0 if bmi > 20 else 1 if bmi >= 18.5 else 2
    loss_score = 0 if loss < 5 else 1 if loss <= 10 else 2
    acute_score = 2 if acute else 0
    total = bmi_score + loss_score + acute_score
    risk, code, management = (
        ("low", "N", "Routine clinical care; repeat screening per local policy.") if total == 0
        else ("medium", "A",
              "Observe: document dietary intake for 3 days; escalate if inadequate.")
        if total == 1
        else ("high", "AA", "Treat: refer to a dietitian / nutrition support team.")
    )

    observation = {
        **_observation(p, base, now, "must", "MUST score (adult)",
                       "MUST nutrition screening score"),
        "valueInteger": total,
        "interpretation": [{"coding": [{"system": INTERPRETATION, "code": code}]}],
        "component": [
            {"code": {"text": "BMI score"}, "valueInteger": bmi_score},
            {"code": {"text": "Unplanned weight loss score"}, "valueInteger": loss_score},
            {"code": {"text": "Acute disease effect score"}, "valueInteger": acute_score},
            {"code": {"coding": [{"system": _system(base, "ncp-indicator"),
                                  "code": "must-risk-category"}]},
             "valueCodeableConcept": {
                 "coding": [{"system": _system(base, "must-risk"), "code": risk}]}},
            _bmi_component(bmi),
        ],
        "note": [{"text": f"{management} {NOTE}"}],
    }
    _add_subject(observation, p)
    return observation


def _nrs_loss_score(percent, months):
    if months is None or not (percent > 5 and months <= 3):
        return 0
    if months <= 1 or percent > 15:
        return 3
    return 2 if months <= 2 else 1


def _nrs_intake_score(percent):
    """(score, whether the appendix's bands overlap at this figure)."""
    bands = ((3, 0, 25), (2, 20, 60), (1, 50, 75))
    hits = [score for score, low, high in bands if low <= percent <= high]
    return max(hits, default=0), len(hits) > 1


def _nrs(p, base, now):
    """NRS-2002 as printed: four initial questions, then the final score if any is yes."""
    age = _age_years(p, now)
    if age is None:
        raise Refused("NRS-2002 needs 'ageYears' or 'birthDate' (age 70 or over adds 1 point).")
    if age < 18:
        raise Refused("NRS-2002 here is for adults (18+).", 422)
    bmi = _bmi(p)
    loss = number(p.get("weightLossPercent"))
    if loss is None or loss < 0 or loss > 100:
        raise Refused("'weightLossPercent' (decimal 0-100, 0 if none) is required.")
    months = number(p.get("weightLossPeriodMonths"))
    if loss > 0 and (months is None or months <= 0):
        raise Refused(
            "'weightLossPeriodMonths' (decimal > 0) is required when weightLossPercent > 0."
        )
    intake = number(p.get("intakePercentOfRequirement"))
    if intake is None or intake < 0 or intake > 150:
        raise Refused(
            "'intakePercentOfRequirement' (0-150, intake over the preceding week as % of "
            "normal requirement) is required."
        )
    impaired = p.get("impairedGeneralCondition")
    if bmi <= 20.5 and not isinstance(impaired, bool):
        raise Refused(
            "'impairedGeneralCondition' (boolean) is required when BMI is 20.5 or below: the BMI "
            "criteria only count together with an impaired general condition."
        )
    severity = number(p.get("diseaseSeverityScore"))
    if "diseaseSeverityScore" in p and severity not in (0, 1, 2, 3):
        raise Refused(
            "'diseaseSeverityScore' must be an integer 0-3 (0 absent, 1 mild, 2 moderate, "
            "3 severe)."
        )

    reduced, ill = p.get("reducedIntakeLastWeek"), p.get("severelyIll")
    questions = {
        "BMI < 20.5": bmi < 20.5,
        "weight loss within the last 3 months": loss > 0 and months <= 3,
        "reduced dietary intake in the last week":
            reduced if isinstance(reduced, bool) else intake < 100,
        "severely ill (e.g. intensive therapy)":
            ill if isinstance(ill, bool) else severity == 3,
    }
    yes = [question for question, answered in questions.items() if answered]

    observation = _observation(p, base, now, "nrs-2002", "NRS-2002 (adult)",
                               "NRS-2002 nutritional risk screening")
    _add_subject(observation, p)

    def indicator(code, **value):
        coding = {"system": _system(base, "ncp-indicator"), "code": code}
        return {"code": {"coding": [coding]}, **value}

    def risk(code):
        coding = {"system": _system(base, "nrs-risk"), "code": code}
        return indicator("nrs-risk-category", valueCodeableConcept={"coding": [coding]})

    def interpretation(code):
        return [{"coding": [{"system": INTERPRETATION, "code": code}]}]

    if not yes:
        observation["component"] = [
            indicator("nrs-initial-screening-positive", valueBoolean=False),
            risk("final-screening-not-required"),
        ]
        observation["interpretation"] = interpretation("N")
        observation["note"] = [{"text":
            "Initial screening negative on all four questions: final screening is not "
            "performed. Re-screen at weekly intervals; consider a preventative nutritional care "
            "plan if a major operation is planned. " + NOTE}]
        return observation

    if "diseaseSeverityScore" not in p:
        raise Refused(
            f"Initial screening is positive ({'; '.join(yes)}), so final screening is needed: "
            "'diseaseSeverityScore' (integer 0-3) is required."
        )
    severity = int(severity)
    loss_score = _nrs_loss_score(loss, months)
    bmi_score = (3 if bmi < 18.5 else 2) if bmi <= 20.5 and impaired else 0
    intake_score, overlap = _nrs_intake_score(intake)
    nutrition = max(loss_score, bmi_score, intake_score)
    age_points = 1 if age >= 70 else 0
    total = nutrition + severity + age_points
    at_risk = total >= 3

    observation["valueInteger"] = total
    observation["interpretation"] = interpretation("A" if at_risk else "N")
    observation["component"] = [
        indicator("nrs-initial-screening-positive", valueBoolean=True),
        indicator("nrs-nutritional-status-score", valueInteger=nutrition),
        indicator("nrs-disease-severity-score", valueInteger=severity),
        indicator("nrs-age-adjustment", valueInteger=age_points),
        risk("at-risk" if at_risk else "not-at-risk"),
        _bmi_component(bmi),
    ]
    drivers = []
    if loss_score:
        drivers.append(
            f"weight loss {text_of(loss)}% in {text_of(months)} month(s) = {loss_score}")
    if bmi_score:
        drivers.append(
            f"BMI {text_of(_round1(bmi))} with impaired general condition = {bmi_score}")
    if intake_score:
        stated = (" (the appendix's intake bands overlap here; the highest applicable score is "
                  "used)" if overlap else "")
        drivers.append(f"intake {text_of(intake)}% of requirement = {intake_score}{stated}")
    management = (
        "Score 3 or more: nutritionally at risk — initiate a nutritional care plan." if at_risk
        else "Score below 3: re-screen weekly; consider a preventative nutritional care plan if "
        "a major operation is planned."
    )
    shown = f" ({'; '.join(drivers)})" if drivers else ""
    observation["note"] = [{"text":
        f"Initial screening YES: {'; '.join(yes)}. Nutritional status score {nutrition}{shown}. "
        f"{management} {NOTE}"}]
    return observation


def screen(body, base, now, new_uuid=uuid.uuid4):
    if not isinstance(body, dict) or body.get("resourceType") != "Parameters":
        raise Refused('Body must be a FHIR Parameters resource (resourceType: "Parameters").')
    p = read_parameters(body.get("parameter"))
    tool = _text(p.get("tool")) or "must"
    if tool in NOT_PORTED:
        raise Refused(f"'tool' {tool} is not available on this server yet.", 501, "not-supported")
    if tool not in ("must", "nrs-2002"):
        raise Refused("'tool' must be must (default), nrs-2002, mna, sga, pg-sga or nacs.")
    observation = (_nrs if tool == "nrs-2002" else _must)(p, base, now)
    entry = {"fullUrl": f"urn:uuid:{new_uuid()}", "resource": observation}
    return {"resourceType": "Bundle", "type": "collection", "entry": [entry]}
