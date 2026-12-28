"""POST /fhir/Observation/$screen, ported from the old API. Only MUST so far. Pure: no I/O.

tests/fixtures/fhir_screen.json holds the old API's answers.
"""

import math
import uuid

from cnr_api.fhir.growth import LOINC, UCUM, Refused, centimetres, kilograms, number, plain

OBS_CATEGORY = "http://terminology.hl7.org/CodeSystem/observation-category"
INTERPRETATION = "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation"
NOTE = (
    "Screening/assessment aid only, not a diagnosis. A registered dietitian or clinician "
    "confirms findings."
)
NOT_PORTED = ("nrs-2002", "mna", "sga", "pg-sga", "nacs")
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


def _must(p, base, now):
    bmi = number(p.get("bmi"))
    kg = kilograms(p.get("weight"))
    cm = centimetres(p.get("height"))
    if bmi is None:
        if kg is None or cm is None:
            raise Refused(
                "Provide 'bmi' (decimal), or both 'weight' (kg/g) and 'height' (cm/m) Quantities."
            )
        square = (cm / 100) ** 2
        bmi = kg / square if square else math.inf
    if not math.isfinite(bmi) or bmi <= 0 or bmi > 100:
        raise Refused("Computed/provided BMI is not plausible.")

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

    def system(name):
        return f"{base}/fhir/CodeSystem/{name}"

    observation = {
        "resourceType": "Observation",
        "status": "final",
        "category": [
            {"coding": [{"system": system("ncp-step"), "code": "nutrition-screening"}]},
            {"coding": [{"system": OBS_CATEGORY, "code": "survey"}]},
        ],
        "code": {
            "coding": [{"system": system("screening-tool"), "code": "must",
                        "display": "MUST score (adult)"}],
            "text": "MUST nutrition screening score",
        },
        "effectiveDateTime": _text(p.get("effectiveDateTime")) or now,
        "valueInteger": total,
        "interpretation": [{"coding": [{"system": INTERPRETATION, "code": code}]}],
        "component": [
            {"code": {"text": "BMI score"}, "valueInteger": bmi_score},
            {"code": {"text": "Unplanned weight loss score"}, "valueInteger": loss_score},
            {"code": {"text": "Acute disease effect score"}, "valueInteger": acute_score},
            {"code": {"coding": [{"system": system("ncp-indicator"),
                                  "code": "must-risk-category"}]},
             "valueCodeableConcept": {
                 "coding": [{"system": system("must-risk"), "code": risk}]}},
            {"code": {"coding": [{"system": LOINC, "code": "39156-5",
                                  "display": "Body mass index (BMI)"}]},
             "valueQuantity": {"value": _round1(bmi), "unit": "kg/m2", "system": UCUM,
                               "code": "kg/m2"}},
        ],
        "note": [{"text": f"{management} {NOTE}"}],
    }
    subject = _text(p.get("subject"))
    if subject and len(subject) <= 200:
        observation["subject"] = {"reference": subject}
    return observation


def screen(body, base, now, new_uuid=uuid.uuid4):
    if not isinstance(body, dict) or body.get("resourceType") != "Parameters":
        raise Refused('Body must be a FHIR Parameters resource (resourceType: "Parameters").')
    p = read_parameters(body.get("parameter"))
    tool = _text(p.get("tool")) or "must"
    if tool in NOT_PORTED:
        raise Refused(f"'tool' {tool} is not available on this server yet.", 501, "not-supported")
    if tool != "must":
        raise Refused("'tool' must be must (default), nrs-2002, mna, sga, pg-sga or nacs.")
    observation = _must(p, base, now)
    entry = {"fullUrl": f"urn:uuid:{new_uuid()}", "resource": observation}
    return {"resourceType": "Bundle", "type": "collection", "entry": [entry]}
