"""POST /fhir/Observation/$screen, ported from the old API. MUST, NRS-2002, MNA, SGA, PG-SGA and NACS. Pure: no I/O.

tests/fixtures/fhir_screen*.json hold the old API's answers.
"""

import math
import uuid

from cnr_api.clinical.energy import round_to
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


ZERO_TO_TWO = (0, 1, 2)


def _choice(key, name, rule, allowed=ZERO_TO_TWO):
    listed = ", ".join(text_of(option) for option in allowed)
    return (key, name, f"must be one of {listed} ({rule})",
            lambda v: not isinstance(v, bool) and v in allowed, lambda v: v)


def _flag(key, name, rule, score):
    return (key, name, f"must be a boolean ({rule})", lambda v: isinstance(v, bool), score)


def _measure(key, name, low, high, rule, score):
    return (key, name, f"must be a number between {low} and {high} ({rule})",
            lambda v: number(v) is not None and low <= v <= high, score)


MNA_SCREENING = (
    _choice("A", "foodIntakeDeclineScore", "food intake over the past 3 months: 0 severe "
            "decrease, 1 moderate decrease, 2 no decrease"),
    _choice("C", "mobilityScore", "0 bed or chair bound, 1 gets out of bed/chair but does not go "
            "out, 2 goes out"),
    _flag("D", "psychologicalStressOrAcuteDisease", "psychological stress or acute disease in the "
          "past 3 months: true scores 0, false scores 2", lambda v: 0 if v else 2),
    _choice("E", "neuropsychologicalScore", "0 severe dementia or depression, 1 mild dementia, "
            "2 no psychological problems"),
)
MNA_ASSESSMENT = (
    _flag("G", "livesIndependently", "not in a nursing home or hospital: true scores 1, false 0",
          lambda v: 1 if v else 0),
    _flag("H", "moreThan3PrescriptionDrugs", "more than 3 prescription drugs per day: true scores "
          "0, false 1", lambda v: 0 if v else 1),
    _flag("I", "pressureSoresOrUlcers", "pressure sores or skin ulcers: true scores 0, false 1",
          lambda v: 0 if v else 1),
    _measure("J", "fullMealsPerDay", 0, 10, "full meals eaten daily: 1 or fewer scores 0, 2 scores "
             "1, 3 or more scores 2", lambda v: 2 if v >= 3 else 1 if v >= 2 else 0),
    _flag("K1", "dairyDaily", "at least one serving of dairy products per day", lambda v: 0),
    _flag("K2", "legumesOrEggsTwiceWeekly", "two or more servings of legumes or eggs per week",
          lambda v: 0),
    _flag("K3", "meatFishPoultryDaily", "meat, fish or poultry every day", lambda v: 0),
    _flag("L", "fruitOrVegetablesTwoPlusServings", "two or more servings of fruit or vegetables "
          "per day: true scores 1, false 0", lambda v: 1 if v else 0),
    _measure("M", "fluidCupsPerDay", 0, 40, "cups of fluid per day: under 3 scores 0, 3 to 5 "
             "scores 0.5, over 5 scores 1", lambda v: 1 if v > 5 else 0.5 if v >= 3 else 0),
    _choice("N", "modeOfFeedingScore", "0 unable to eat without assistance, 1 self-fed with some "
            "difficulty, 2 self-fed without any problem"),
    _choice("O", "selfViewNutritionScore", "0 views self as malnourished, 1 uncertain, 2 sees no "
            "nutritional problem"),
    _choice("P", "selfViewHealthScore", "health compared with others of the same age: 0 not as "
            "good, 0.5 does not know, 1 as good, 2 better", (0, 0.5, 1, 2)),
    _measure("Q", "midArmCircumferenceCm", 5, 60, "MAC in cm: under 21 scores 0, 21 to 22 scores "
             "0.5, over 22 scores 1", lambda v: 1 if v > 22 else 0.5 if v >= 21 else 0),
    _measure("R", "calfCircumferenceCm", 10, 80, "CC in cm: under 31 scores 0, 31 or more scores "
             "1", lambda v: 1 if v >= 31 else 0),
)


def _mna_read(p, items):
    """(values by name, names not sent). A value that breaks its rule is refused."""
    values, missing = {}, []
    for _, name, rule, valid, _ in items:
        if name not in p:
            missing.append(name)
        elif not valid(p[name]):
            raise Refused(f"'{name}' {rule}.")
        else:
            values[name] = p[name]
    return values, missing


def _mna(p, base, now):
    """Screening A to F; assessment G to R only when the screening score is 11 or less."""
    age = _age_years(p, now)
    if age is not None and age < 18:
        raise Refused("MNA here is for adults (18+); it was developed for older adults.", 422)

    values, missing = _mna_read(p, MNA_SCREENING)
    unknown = p.get("weightLossUnknown")
    if "weightLossUnknown" in p and not isinstance(unknown, bool):
        raise Refused(
            "'weightLossUnknown' must be a boolean (true when the patient does not know whether "
            "weight was lost: scores 1)."
        )
    lost = number(p.get("weightLossKg3Months"))
    if "weightLossKg3Months" in p and (lost is None or not -100 <= lost <= 100):
        raise Refused(
            "'weightLossKg3Months' must be a number in kg (weight lost over the last 3 months; "
            "0 or negative if none)."
        )
    if unknown is not True and lost is None:
        missing.append("weightLossKg3Months (or weightLossUnknown = true)")
    bmi = number(p.get("bmi"))
    if bmi is None:
        kg = kilograms(p.get("weight"))
        cm = centimetres(p.get("height"))
        if kg is None or cm is None:
            missing.append("bmi (or weight + height)")
        else:
            square = (cm / 100) ** 2
            bmi = kg / square if square else math.inf
    if missing:
        raise Refused(f"MNA screening needs: {', '.join(missing)}.")
    if not math.isfinite(bmi) or bmi <= 0 or bmi > 100:
        raise Refused("Computed/provided BMI is not plausible.")

    scores = {key: score(values[name]) for key, name, _, _, score in MNA_SCREENING}
    scores["B"] = 1 if unknown is True else 0 if lost > 3 else 2 if lost >= 1 else 3
    scores["F"] = 0 if bmi < 19 else 1 if bmi < 21 else 2 if bmi < 23 else 3
    screening = plain(sum(scores[key] for key in "ABCDEF"))
    notes = []
    if unknown is not True and 0 < lost < 1:
        notes.append("the form has no band for a weight loss under 1 kg: scored as no weight "
                     "loss (3)")
    if age is not None and age < 65:
        notes.append(f"the MNA was developed for older adults and this patient is "
                     f"{text_of(age)}: interpret with care")
    extra = f" Note: {'; '.join(notes)}." if notes else ""

    observation = _observation(p, base, now, "mna", "MNA (older adults)",
                               "Mini Nutritional Assessment (MNA)")
    _add_subject(observation, p)

    def indicator(code, **value):
        coding = {"system": _system(base, "ncp-indicator"), "code": code}
        return {"code": {"coding": [coding]}, **value}

    def score_quantity(value):
        return {"value": value, "unit": "score", "system": UCUM, "code": "{score}"}

    def category(code):
        coding = {"system": _system(base, "mna-risk"), "code": code}
        return indicator("mna-risk-category", valueCodeableConcept={"coding": [coding]})

    def interpretation(name):
        code = {"normal": "N", "at-risk": "A", "malnourished": "AA"}[name]
        return [{"coding": [{"system": INTERPRETATION, "code": code}]}]

    def listed(keys):
        return ", ".join(f"{key} {text_of(scores[key])}" for key in keys)

    if screening >= 12:
        observation["interpretation"] = interpretation("normal")
        observation["component"] = [
            indicator("mna-screening-score", valueInteger=screening),
            category("normal"),
            _bmi_component(bmi),
        ]
        observation["note"] = [{"text":
            f"MNA screening score {screening} of 14 ({listed('ABCDEF')}): normal nutritional "
            "status (12-14). The form continues to the assessment only when the screening score "
            f"is 11 or less.{extra} {NOTE}"}]
        return observation

    answers, absent = _mna_read(p, MNA_ASSESSMENT)
    if absent:
        raise Refused(
            f"MNA screening score is {screening} (11 or less), so the assessment items are needed "
            f"too: {', '.join(absent)}."
        )
    for key, name, _, _, score in MNA_ASSESSMENT:
        if not key.startswith("K"):
            scores[key] = score(answers[name])
    protein = sum(answers[name] for name in
                  ("dairyDaily", "legumesOrEggsTwiceWeekly", "meatFishPoultryDaily"))
    scores["K"] = 1 if protein == 3 else 0.5 if protein == 2 else 0
    assessment = plain(sum(scores[key] for key in "GHIJKLMNOPQR"))
    total = plain(screening + assessment)

    def band(value, normal, at_risk):
        return "normal" if value >= normal else "at-risk" if value >= at_risk else "malnourished"

    result = band(total, 24, 17)
    label = {
        "normal": "normal nutritional status (24-30)",
        "at-risk": "at risk of malnutrition (17-23.5)",
        "malnourished": "malnourished (below 17)",
    }[result]
    observation["interpretation"] = interpretation(result)
    observation["valueQuantity"] = score_quantity(total)
    observation["component"] = [
        indicator("mna-screening-score", valueInteger=screening),
        indicator("mna-assessment-score", valueQuantity=score_quantity(assessment)),
        category(result),
        _bmi_component(bmi),
    ]
    alone = band(screening, 12, 8).replace("-", " ")
    observation["note"] = [{"text":
        f"MNA total {text_of(total)} of 30: {label}. Screening {screening} of 14 "
        f"({listed('ABCDEF')}; screening alone read {alone}), assessment {text_of(assessment)} of "
        f"16 ({listed('GHIJKLMNOPQR')}).{extra} {NOTE}"}]
    return observation


SGA_GRADES = ("A", "B", "C")
ENDS_ONLY = ("A", "C")
# name: (label, {descriptor: the columns the form prints it in})
SGA_DESCRIPTORS = {
    "weightChange2Weeks": ("weight change past 2 weeks", {
        "no-change-normal-weight": "A", "increase-within-5-percent": "A",
        "increase-1-level-above": "AB", "no-change-below-usual-weight": "B",
        "increase-within-5-10-percent": "B", "decrease": "C",
    }),
    "dietaryIntake": ("dietary intake", {
        "no-change-adequate": "A", "no-change-inadequate": "B", "suboptimal-diet": "B",
        "full-liquid": "B", "hypocaloric-liquid": "C", "starvation": "C",
        "borderline-increasing": "A", "borderline-decreasing": "B", "poor-no-change": "BC",
        "poor-increasing": "B", "poor-decreasing": "C",
    }),
    "functionalCapacity": ("functional capacity", {
        "no-dysfunction": "A", "difficulty-with-activities": "B", "bed-chair-ridden": "C",
    }),
    "functionalChange2Weeks": ("functional capacity change past 2 weeks", {
        "improved": "A", "no-change": "B", "regressed": "C",
    }),
}
SGA_SYMPTOMS = ("nauseaDailyOver2Weeks", "vomitingDailyOver2Weeks",
                "diarrhoeaDailyOver2Weeks", "anorexiaDailyOver2Weeks")
SGA_EXAM = (
    ("underEyesFat", "Subcutaneous fat: under the eyes", ENDS_ONLY),
    ("tricepsFat", "Subcutaneous fat: triceps", ENDS_ONLY),
    ("bicepsFat", "Subcutaneous fat: biceps", ENDS_ONLY),
    ("temple", "Muscle wasting: temple", SGA_GRADES),
    ("clavicle", "Muscle wasting: clavicle", SGA_GRADES),
    ("shoulder", "Muscle wasting: shoulder", SGA_GRADES),
    ("scapulaRibs", "Muscle wasting: scapula/ribs", SGA_GRADES),
    ("quadriceps", "Muscle wasting: quadriceps", SGA_GRADES),
    ("calf", "Muscle wasting: calf", ENDS_ONLY),
    ("knee", "Muscle wasting: knee", ENDS_ONLY),
    ("interosseousMuscle",
     "Muscle wasting: interosseous muscle between thumb and forefinger", ENDS_ONLY),
    ("oedema", "Oedema (related to malnutrition)", SGA_GRADES),
    ("ascites", "Ascites (related to malnutrition)", SGA_GRADES),
)


def _grade_of(value):
    return value.strip().upper() if isinstance(value, str) else value


def _sga_descriptor(p, name):
    """The printed column for one history answer, or None when it was not sent."""
    label, columns = SGA_DESCRIPTORS[name]
    code = _text(p.get(name))
    if code is None:
        return None
    grades = columns.get(code)
    if not grades:
        raise Refused(f"'{name}' ({label}) must be one of: {', '.join(columns)}.")
    chosen = _grade_of(p.get(f"{name}Grade"))
    if len(grades) == 1:
        if f"{name}Grade" in p and chosen != grades:
            raise Refused(f"'{name}Grade' must be {grades} for '{code}' (the form lists it only "
                          f"in column {grades}).")
        return grades
    if chosen not in tuple(grades):
        both = " and ".join(grades)
        either = " or ".join(grades)
        raise Refused(f"'{code}' sits in columns {both} on the form: send '{name}Grade' as "
                      f"{either}.")
    return chosen


def _sga(p, base, now):
    """The overall rating is the assessor's: it is never computed here."""
    age = _age_years(p, now)
    if age is not None and age < 18:
        raise Refused("SGA here is for adults (18+).", 422)
    missing = []

    loss = number(p.get("weightLossPercent6Months"))
    if loss is not None and not -100 <= loss <= 100:
        raise Refused("'weightLossPercent6Months' must be a percent between -100 and 100 "
                      "(negative = weight gain).")
    if loss is None:
        usual = kilograms(p.get("usualWeight"))
        current = kilograms(p.get("weight"))
        if usual is None or current is None:
            missing.append("weightLossPercent6Months (or usualWeight + weight)")
        elif not (usual > 0 and current > 0):
            raise Refused("'usualWeight' and 'weight' must be positive.")
        else:
            loss = (usual - current) / usual * 100

    history = {}
    for name in SGA_DESCRIPTORS:
        history[name] = _sga_descriptor(p, name)
        if history[name] is None:
            missing.append(name)
    symptoms = []
    for name in SGA_SYMPTOMS:
        if name not in p:
            missing.append(name)
        elif not isinstance(p[name], bool):
            raise Refused(f"'{name}' must be a boolean (true when the symptom has been present "
                          "daily for more than 2 weeks).")
        else:
            symptoms.append(p[name])
    overall = _grade_of(p.get("overallRating"))
    if "overallRating" not in p:
        missing.append("overallRating (A, B or C: the assessor's global judgement)")
    elif overall not in SGA_GRADES:
        raise Refused("'overallRating' must be A, B or C.")

    exam = []
    for name, label, grades in SGA_EXAM:
        if name not in p:
            continue
        grade = _grade_of(p[name])
        if grade not in grades:
            allowed = ("A or C: the form has no column B descriptor for this site"
                       if len(grades) == 2 else "A, B or C")
            raise Refused(f"'{name}' ({label}) must be {allowed}.")
        exam.append((label, grade))
    if missing:
        raise Refused(f"SGA needs: {', '.join(missing)}.")

    loss_grade = "A" if loss < 5 else "B" if loss <= 10 else "C"
    daily = sum(symptoms)
    symptom_grade = "A" if daily == 0 else "C" if daily == len(symptoms) else "B"

    observation = _observation(p, base, now, "sga", "SGA (adult)",
                               "Subjective Global Assessment (SGA)")
    observation["valueCodeableConcept"] = {
        "coding": [{"system": _system(base, "sga-rating"), "code": overall}]}
    observation["interpretation"] = [{"coding": [
        {"system": INTERPRETATION, "code": {"A": "N", "B": "A", "C": "AA"}[overall]}]}]
    _add_subject(observation, p)

    def indicator(code):
        return {"coding": [{"system": _system(base, "ncp-indicator"), "code": code}]}

    def graded(grade):
        return {"coding": [{"system": _system(base, "sga-grade"), "code": grade}]}

    grade_rows = (
        ("sga-weight-change-6-months-grade", loss_grade),
        ("sga-weight-change-2-weeks-grade", history["weightChange2Weeks"]),
        ("sga-dietary-intake-grade", history["dietaryIntake"]),
        ("sga-gi-symptoms-grade", symptom_grade),
        ("sga-functional-capacity-grade", history["functionalCapacity"]),
        ("sga-functional-change-2-weeks-grade", history["functionalChange2Weeks"]),
    )
    observation["component"] = [
        {"code": indicator("sga-weight-loss-percent-6-months"),
         "valueQuantity": {"value": _round1(loss), "unit": "%", "system": UCUM, "code": "%"}},
        *({"code": indicator(code), "valueCodeableConcept": graded(grade)}
          for code, grade in grade_rows),
        *({"code": {**indicator("sga-physical-exam-finding"), "text": label},
           "valueCodeableConcept": graded(grade)} for label, grade in exam),
    ]
    counts = ", ".join(f"{sum(g == column for _, g in exam)} {column}" for column in SGA_GRADES)
    rating = {
        "A": "A (well nourished)",
        "B": "B (moderately malnourished or suspected malnutrition)",
        "C": "C (severely malnourished)",
    }[overall]
    observation["note"] = [{"text":
        f"Overall SGA rating {rating}, as entered by the assessor: the form has no rule for "
        "combining the items, so none is computed. "
        f"History grades: weight change 6 months {loss_grade} ({text_of(_round1(loss))}% loss), "
        f"weight change 2 weeks {history['weightChange2Weeks']}, dietary intake "
        f"{history['dietaryIntake']}, GI symptoms {symptom_grade} ({daily} of {len(symptoms)} "
        f"daily for over 2 weeks), functional capacity {history['functionalCapacity']}, "
        f"functional change 2 weeks {history['functionalChange2Weeks']}. "
        f"Physical examination: {len(exam)} of {len(SGA_EXAM)} sites graded ({counts}). {NOTE}"}]
    return observation


PGSGA_WEIGHT_2W = {"decreased": 1, "not-changed": 0, "increased": 0}
PGSGA_INTAKE_VS_USUAL = {"unchanged": 0, "more-than-usual": 0, "less-than-usual": 1}
PGSGA_CURRENT_INTAKE = {
    "normal-food-less-than-normal-amount": 1, "little-solid-food": 2, "only-liquids": 3,
    "only-nutritional-supplements": 3, "very-little-of-anything": 4,
    "only-tube-feeding-or-parenteral": 0,
}
PGSGA_SYMPTOMS = {
    "no-problems-eating": (0, "no problems eating"),
    "no-appetite": (3, "no appetite, just did not feel like eating"),
    "nausea": (1, "nausea"), "vomiting": (3, "vomiting"), "constipation": (1, "constipation"),
    "diarrhoea": (3, "diarrhoea"), "dry-mouth": (1, "dry mouth"),
    "mouth-sores": (2, "mouth sores"), "smells-bother-me": (1, "smells bother me"),
    "taste-changes": (1, "things taste funny or have no taste"),
    "feel-full-quickly": (1, "feel full quickly"),
    "problems-swallowing": (2, "problems swallowing"), "fatigue": (1, "fatigue"),
    "pain": (3, "pain"), "other": (1, "other (for example depression, money or dental problems)"),
}
PGSGA_ACTIVITY = {
    "normal": 0, "fairly-normal-activities": 1, "in-bed-or-chair-less-than-half-day": 2,
    "little-activity-most-of-day-in-bed-or-chair": 3, "bed-ridden": 3,
}
PGSGA_DISEASE = (
    ("cancer", "cancer"), ("aids", "AIDS"),
    ("pulmonaryOrCardiacCachexia", "pulmonary or cardiac cachexia"),
    ("chronicRenalInsufficiency", "chronic renal insufficiency"),
    ("decubitusOpenWoundOrFistula", "presence of decubitus, open wound or fistula"),
    ("trauma", "presence of trauma"),
)
PGSGA_DEFICIT = {"none": 0, "mild": 1, "moderate": 2, "severe": 3}
PGSGA_RATINGS = (
    ("muscleStatusRating", "Global muscle status rating"),
    ("fatStoresRating", "Global fat deficit rating"),
    ("fluidStatusRating", "Global fluid status rating"),
)
# Total score ceiling: (triage code, what the form says).
PGSGA_TRIAGE = (
    (1, "no-intervention",
     "no intervention required at this time; re-assess routinely during treatment"),
    (3, "education-and-symptom-management",
     ("patient and family education by dietitian, nurse or other clinician, with pharmacologic "
     "intervention as indicated by the symptom survey (Box 3) and lab values as appropriate")),
    (8, "dietitian-intervention",
     ("requires intervention by a dietitian, in conjunction with nurse or physician as indicated "
     "by symptoms (Box 3)")),
    (math.inf, "critical-need",
     ("indicates a critical need for improved symptom management and/or nutrient intervention "
     "options")),
)


def _all(body, name):
    """Every value sent under a repeatable parameter name."""
    out = []
    for parameter in body.get("parameter") or []:
        if isinstance(parameter, dict) and parameter.get("name") == name:
            found, value = _read(parameter)
            if found:
                out.append(value)
    return out


def _pgsga_loss(p, percent_name, then_name, now_kg):
    """% loss over one period, stated or derived from an earlier weight. None if not sent."""
    if percent_name in p:
        percent = number(p[percent_name])
        if percent is None or not -100 <= percent <= 100:
            raise Refused(f"'{percent_name}' must be a percent between -100 and 100 "
                          "(negative = weight gain).")
        return percent
    if then_name not in p:
        return None
    then = kilograms(p[then_name])
    if then is None:
        raise Refused(f"'{then_name}' needs a recognised unit (kg or g).")
    if not then > 0:
        raise Refused(f"'{then_name}' must be positive.")
    if now_kg is None:
        raise Refused(f"'{then_name}' needs a current 'weight' in kg or g.")
    return (then - now_kg) / then * 100


def _pgsga_pick(p, name, table, what):
    """(code, points), or None when not sent."""
    code = _text(p.get(name))
    if code is None:
        return None
    if code not in table:
        raise Refused(f"'{name}' ({what}) must be one of: {', '.join(table)}.")
    return code, table[code]


def _pgsga_loss_points(percent, months):
    bands = ((10, 4), (5, 3), (3, 2), (2, 1)) if months == 1 else (
        (20, 4), (10, 3), (6, 2), (2, 1))
    return next((points for low, points in bands if percent >= low), 0)


def _pgsga_metabolic(p):
    """(fever on, intensity, duration, fever score, steroid score)."""
    def sent(name, low, high, message):
        if name not in p:
            return None
        value = number(p[name])
        if value is None or not low <= value <= high:
            raise Refused(f"'{name}' must be {message}.")
        return value

    temperature = sent("feverTemperatureC", 30, 45,
                       "the highest temperature in degrees Celsius (30 to 45)")
    hours = sent("feverDurationHours", 0, 1000, "a number of hours (0 to 1000)")
    dose = sent("corticosteroidPrednisoneEquivalentMgPerDay", 0, 1000,
                "mg of prednisone equivalents per day (0 if none)")
    on = temperature is not None and temperature > 37.2
    if hours is not None and temperature is None:
        raise Refused("'feverDurationHours' needs 'feverTemperatureC'.")
    if on and hours is None:
        raise Refused("'feverDurationHours' is required when 'feverTemperatureC' is above 37.2 "
                      "(the form scores intensity or duration, whichever is greater).")
    intensity = duration = 0
    if on:
        intensity = 3 if temperature >= 38.8 else 2 if temperature >= 38.3 else 1
        duration = 3 if hours > 72 else 2 if hours == 72 else 1
    steroid = 0
    if dose is not None and dose > 0:
        steroid = 3 if dose >= 30 else 2 if dose >= 10 else 1
    return on, intensity, duration, max(intensity, duration), steroid


def _pg_sga(p, base, now, symptoms_sent):
    """Scored as printed on the form (FD Ottery, v3.22.15, metric).

    The physical exam score D and the Stage A/B/C category are the clinician's, never computed.
    """
    missing = []
    age = _age_years(p, now)
    if age is None:
        missing.append("ageYears or birthDate")
    elif age < 18:
        raise Refused("PG-SGA here is for adults (18+).", 422)

    now_kg = None
    if "weight" in p:
        now_kg = kilograms(p["weight"])
        if now_kg is None or not now_kg > 0:
            raise Refused("'weight' must be a positive Quantity in kg or g.")
    one = _pgsga_loss(p, "weightLossPercent1Month", "weightOneMonthAgo", now_kg)
    six = _pgsga_loss(p, "weightLossPercent6Months", "weightSixMonthsAgo", now_kg)
    period, loss = (1, one) if one is not None else (6, six)
    if loss is None:
        missing.append("weightLossPercent1Month (or weightOneMonthAgo + weight), or the 6-month "
                       "equivalent")

    def pick(name, table, what, asked=None):
        picked = _pgsga_pick(p, name, table, what)
        if picked is None:
            missing.append(asked or name)
        return picked

    fortnight = pick("pgsgaWeightChange2Weeks", PGSGA_WEIGHT_2W,
                     "weight change over the past two weeks")
    usual = pick("pgsgaIntakeVsUsual", PGSGA_INTAKE_VS_USUAL,
                 "food intake over the past month compared with normal")
    current = None
    if "pgsgaCurrentIntake" in p:
        current = _pgsga_pick(p, "pgsgaCurrentIntake", PGSGA_CURRENT_INTAKE,
                              "what the patient is now taking")

    chosen = list(dict.fromkeys(t for t in map(_text, symptoms_sent) if t))
    if any(code not in PGSGA_SYMPTOMS for code in chosen):
        raise Refused(f"'pgsgaSymptom' must be one of: {', '.join(PGSGA_SYMPTOMS)}.")
    if not chosen:
        missing.append("pgsgaSymptom (repeatable; send no-problems-eating if none)")
    elif "no-problems-eating" in chosen and len(chosen) > 1:
        raise Refused("'pgsgaSymptom' no-problems-eating cannot be combined with other symptoms.")
    activity = pick("pgsgaActivity", PGSGA_ACTIVITY, "activity over the past month")

    disease = []
    for name, label in PGSGA_DISEASE:
        if name not in p:
            continue
        if not isinstance(p[name], bool):
            raise Refused(f"'{name}' must be a boolean ({label}).")
        if p[name]:
            disease.append(label)
    if age is not None and age > 65:
        disease.append("age greater than 65")

    fever_on, intensity, duration, fever, steroid = _pgsga_metabolic(p)
    deficit = pick("physicalExamDeficit", PGSGA_DEFICIT, "overall rating of total body deficit",
                   "physicalExamDeficit (none, mild, moderate or severe: the clinician's "
                   "overall rating)")
    ratings = []
    for name, label in PGSGA_RATINGS:
        if name not in p:
            continue
        value = number(p[name])
        if value not in (0, 1, 2, 3):
            raise Refused(f"'{name}' must be an integer 0-3 (0 no abnormality, 1 mild, "
                          "2 moderate, 3 severe).")
        ratings.append((label, int(value)))
    category = None
    if "pgsgaGlobalCategory" in p:
        category = _grade_of(p["pgsgaGlobalCategory"])
        if category not in SGA_GRADES:
            raise Refused("'pgsgaGlobalCategory' must be A, B or C.")
    if missing:
        raise Refused(f"PG-SGA needs: {', '.join(missing)}.")

    percent = _round1(loss)
    loss_points = _pgsga_loss_points(percent, period)
    box1 = loss_points + fortnight[1]
    current_points = current[1] if current else 0
    box2 = max(usual[1], current_points)
    symptoms = [(code, *PGSGA_SYMPTOMS[code]) for code in chosen]
    box3 = sum(points for _, points, _ in symptoms)
    box4 = activity[1]
    a = box1 + box2 + box3 + box4
    b = len(disease)
    c = fever + steroid
    d = deficit[1]
    total = a + b + c + d
    triage, advice = next((code, text) for high, code, text in PGSGA_TRIAGE if total <= high)

    observation = _observation(p, base, now, "pg-sga", "PG-SGA (adult)",
                               "Scored Patient-Generated Subjective Global Assessment (PG-SGA)")
    observation["valueInteger"] = total
    reading = "N" if total <= 1 else "A" if total <= 8 else "AA"
    observation["interpretation"] = [{"coding": [{"system": INTERPRETATION, "code": reading}]}]
    _add_subject(observation, p)

    def indicator(code, text=None, **value):
        concept = {"coding": [{"system": _system(base, "ncp-indicator"), "code": code}]}
        if text:
            concept["text"] = text
        return {"code": concept, **value}

    def score(code, value):
        return indicator(code, valueInteger=value)

    def concept(system, code):
        return {"coding": [{"system": _system(base, system), "code": code}]}

    over = "1 month" if period == 1 else "6 months"
    observation["component"] = [
        indicator("pgsga-weight-loss-percent", f"Weight loss over {over} (positive = loss)",
                  valueQuantity={"value": percent, "unit": "%", "system": UCUM, "code": "%"}),
        score("pgsga-box1-weight-score", box1),
        score("pgsga-box2-food-intake-score", box2),
        score("pgsga-box3-symptoms-score", box3),
        score("pgsga-box4-activity-score", box4),
        score("pgsga-short-form-score", a),
        score("pgsga-disease-score", b),
        score("pgsga-metabolic-score", c),
        score("pgsga-physical-exam-score", d),
        indicator("pgsga-triage-category",
                  valueCodeableConcept=concept("pgsga-triage", triage)),
        *([indicator("pgsga-global-category",
                     valueCodeableConcept=concept("pgsga-category", category))]
          if category else []),
        *(indicator("pgsga-nutrition-impact-symptom", label, valueInteger=points)
          for code, points, label in symptoms if code != "no-problems-eating"),
        *(indicator("pgsga-body-composition-rating", label, valueInteger=value)
          for label, value in ratings),
    ]

    notes = []
    if one is not None and six is not None:
        notes.append("both 1-month and 6-month weight data were sent: the form says to use "
                     "1-month data when available, so 6-month was not scored")
    if period == 6:
        notes.append("no 1-month weight data, so the 6-month table was used")
    if current and usual[1] != current_points:
        notes.append("Box 2 takes the higher of the two answers (the supplied pages do not say "
                     "how they combine)")
    notes.append("Box 3 symptoms are added (check all that apply)")
    if fever_on:
        notes.append(f"fever scored by the greater of intensity ({intensity}) and duration "
                     f"({duration})")
    staged = (f" Global PG-SGA category entered by the assessor: Stage {category} (not computed "
              "here)." if category else "")
    flagged = (", ".join(disease) if disease
               else "none flagged: conditions not sent are taken as absent")
    observation["note"] = [{"text":
        f"PG-SGA total {total}: {advice}. "
        f"A (boxes 1-4, the short form) {a} = weight {box1} (loss {text_of(percent)}% over "
        f"{over} scores {loss_points}, past 2 weeks {fortnight[0]} scores {fortnight[1]}) + food "
        f"intake {box2} + symptoms {box3} + activity {box4}. "
        f"B disease {b} ({flagged}). C metabolic demand {c} (fever {fever}, corticosteroids "
        f"{steroid}; not sent is taken as none). "
        f"D physical exam {d}, as rated by the clinician ({deficit[0]} total body deficit)."
        f"{staged} Notes: {'; '.join(notes)}. {NOTE}"}]
    return observation


NACS_STATUS = {
    "sam": "severe acute malnutrition (SAM)", "mam": "moderate acute malnutrition (MAM)",
    "severe-malnutrition": "severe malnutrition",
    "moderate-malnutrition": "moderate malnutrition", "mild-malnutrition": "mild malnutrition",
    "normal": "normal nutritional status", "overweight": "overweight", "obesity": "obesity",
}
# (from months, to months (exclusive), label, SAM below mm, MAM below mm)
NACS_CHILD_MUAC = (
    (6, 60, "6-59 months", 115, 125),
    (60, 120, "5-9 years", 135, 145),
    (120, 180, "10-14 years", 160, 185),
)
# pregnant or postpartum: (label, SAM below mm, moderate below mm)
NACS_ADULT_MUAC = {
    False: ("adults (not pregnant or postpartum)", 185, 220),
    True: ("adults (pregnant or up to 6 months postpartum)", 190, 230),
}
EDEMA_SIGNS = ("", "+", "++", "+++")


def _nacs_age_months(p, now):
    """Whole months, or None when no age was sent."""
    if "ageMonths" in p:
        months = number(p["ageMonths"])
        if months is None or months != int(months) or not 0 <= months <= 1500:
            raise Refused("'ageMonths' must be a whole number of months (0 to 1500).")
        return int(months)
    born = _text(p.get("birthDate"))
    if born:
        birth = instant(born)
        at = instant(_text(p.get("effectiveDateTime")) or now)
        if birth is None or at is None:
            raise Refused("'birthDate' and 'effectiveDateTime' must be valid dates.")
        months = (at.year - birth.year) * 12 + at.month - birth.month - (at.day < birth.day)
        if months < 0:
            raise Refused("'birthDate' is after the assessment date.")
        return months
    if "ageYears" in p:
        years = number(p["ageYears"])
        if years is None or not 0 <= years <= 120:
            raise Refused("'ageYears' must be between 0 and 120.")
        if years < 5:
            raise Refused("Under 5 years the classification depends on the month: send "
                          "'ageMonths' or 'birthDate'.")
        return math.floor(years) * 12
    return None


def _nacs_muac(mm, months, pregnant):
    """(status, the cutoffs used)."""
    if months is None:
        raise Refused("MUAC classification needs 'ageMonths', 'ageYears' (5 or over) or "
                      "'birthDate'.")
    if months < 6:
        raise Refused("The guide says MUAC is not currently recommended for infants under 6 "
                      "months.", 422)
    if months < 216:
        if pregnant:
            raise Refused("The guide prints pregnant/postpartum MUAC cutoffs for adults only; "
                          "none for under 18.", 422)
        row = next((r for r in NACS_CHILD_MUAC if r[0] <= months < r[1]), None)
        if not row:
            raise Refused("The guide prints MUAC cutoffs for children 6 months to 14 years; "
                          "none for 15 to 17 years.", 422)
        _, _, label, sam, mam = row
        status = "sam" if mm < sam else "mam" if mm < mam else "normal"
        return status, (f"children {label}: SAM under {sam} mm, MAM {sam} to under {mam} mm, "
                        f"normal {mam} mm or more")
    label, sam, moderate = NACS_ADULT_MUAC[pregnant]
    status = "sam" if mm < sam else "moderate-malnutrition" if mm < moderate else "normal"
    return status, (f"{label}: SAM under {sam} mm, moderate malnutrition {sam} to under "
                    f"{moderate} mm, normal {moderate} mm or more")


def _nacs_adult_bmi(bmi):
    bands = ((16, "severe-malnutrition"), (17, "moderate-malnutrition"),
             (18.5, "mild-malnutrition"), (25, "normal"), (30, "overweight"))
    return next((status for high, status in bands if bmi < high), "obesity")


def _nacs_bmi_for_age(z):
    if z < -3:
        return "severe-malnutrition"
    if z < -2:
        return "moderate-malnutrition"
    return "normal" if z <= 1 else "overweight" if z <= 2 else "obesity"


def _quantity_of(value, unit, code=None):
    return {"value": value, "unit": unit, "system": UCUM, "code": code or unit}


def _nacs_edema(p, grade, observation, indicator, concept):
    """Bilateral pitting edema is severe malnutrition on its own."""
    if grade == 3:
        disposition = "inpatient-sam-management"
    else:
        appetite = p.get("hasAppetite")
        complications = p.get("hasMedicalComplications")
        if not isinstance(appetite, bool) or not isinstance(complications, bool):
            raise Refused("'hasAppetite' and 'hasMedicalComplications' (booleans) are required "
                          "for edema grade 1 or 2: the guide's outpatient route is for grades + "
                          "and ++ with appetite and no medical complications.")
        disposition = ("outpatient-sam-treatment" if appetite and not complications
                       else "not-stated-by-guide")
    sign = EDEMA_SIGNS[grade]
    observation["valueCodeableConcept"] = concept("nacs-status", "sam")
    observation["component"] = [
        indicator("nacs-edema-grade", sign, valueInteger=grade),
        indicator("nacs-edema-disposition",
                  valueCodeableConcept=concept("nacs-disposition", disposition)),
    ]
    if disposition == "inpatient-sam-management":
        said = ("grade +++ is admitted for inpatient management of severe acute malnutrition, "
                "even with appetite and no medical complications")
    elif disposition == "outpatient-sam-treatment":
        said = (f"grade {sign} with appetite and no medical complications is treated for severe "
                "acute malnutrition on an outpatient basis")
    else:
        said = ("the guide states the outpatient route only for grades + and ++ with appetite "
                "and no medical complications; for this case it says nothing, so the clinician "
                "decides")
    observation["note"] = [{"text":
        f"Bilateral pitting edema grade {sign}: severe acute malnutrition on its own, "
        "regardless of anthropometric results, so no anthropometric indicator was classified. "
        "In adults edema often has non-nutritional causes (for example heart, lymphatic or "
        f"kidney disease), which the clinician rules out. Management per the guide: {said}. "
        f"{NOTE}"}]
    return observation


def _nacs(p, base, now):
    """FANTA NACS User's Guide, Module 2 (May 2016). Each indicator is reported on its own."""
    def indicator(code, text=None, **value):
        concept_ = {"coding": [{"system": _system(base, "ncp-indicator"), "code": code}]}
        if text:
            concept_["text"] = text
        return {"code": concept_, **value}

    def concept(system, code):
        return {"coding": [{"system": _system(base, system), "code": code}]}

    def status_of(code, status):
        return indicator(code, valueCodeableConcept=concept("nacs-status", status))

    grade = None
    if "edemaGrade" in p:
        grade = number(p["edemaGrade"])
        if grade not in (0, 1, 2, 3):
            raise Refused("'edemaGrade' must be an integer 0-3 (0 none, 1 grade +, 2 grade ++, "
                          "3 grade +++).")
        grade = int(grade)
    pregnant = p.get("pregnantOrPostpartum")
    if "pregnantOrPostpartum" in p and not isinstance(pregnant, bool):
        raise Refused("'pregnantOrPostpartum' must be a boolean (pregnant or up to 6 months "
                      "postpartum).")
    pregnant = pregnant is True
    observation = _observation(
        p, base, now, "nacs", "NACS classification",
        "NACS nutritional status classification (MUAC, BMI, BMI-for-age, bilateral pitting edema)")
    _add_subject(observation, p)

    edema_note = ""
    if grade:
        both = p.get("edemaBothFeetOrLegs")
        if not isinstance(both, bool):
            raise Refused("'edemaBothFeetOrLegs' (boolean) is required when edemaGrade is above "
                          "0: the guide counts edema as a sign of severe malnutrition ONLY if it "
                          "is in both feet or both legs.")
        if both:
            return _nacs_edema(p, grade, observation, indicator, concept)
        edema_note = (" Edema was reported but not in both feet or legs, so it was not counted "
                      "as a sign of severe malnutrition.")

    months = _nacs_age_months(p, now)
    results, components, cutoffs, notes = [], [], [], []

    if "muacMm" in p:
        muac = number(p["muacMm"])
        if muac is None or not 50 <= muac <= 500:
            raise Refused("'muacMm' must be the MUAC in millimetres (50 to 500).")
        status, used = _nacs_muac(muac, months, pregnant)
        results.append(("MUAC", status))
        components += [
            indicator("nacs-muac", valueQuantity=_quantity_of(plain(muac), "mm")),
            status_of("nacs-muac-status", status),
        ]
        cutoffs.append(f"MUAC {text_of(muac)} mm, {used}")
        if grade:
            notes.append("the guide says MUAC should not be used to assess nutritional status "
                         "in people with edema: interpret with care")

    has_bmi = "bmi" in p or ("weight" in p and "height" in p)
    if has_bmi and pregnant:
        raise Refused("The guide says BMI is not an accurate indicator of nutritional status in "
                      "pregnant women: use MUAC (and 'prePregnancyBmi' for the pre-pregnancy "
                      "category).", 422)
    z = None
    if "bmiForAgeZScore" in p:
        z = number(p["bmiForAgeZScore"])
        if z is None or not -10 <= z <= 10:
            raise Refused("'bmiForAgeZScore' must be a z-score between -10 and 10.")
        if months is None:
            raise Refused("BMI-for-age needs 'ageMonths', 'ageYears' (5 or over) or "
                          "'birthDate'.")
        if not 60 <= months < 216:
            raise Refused("The guide uses BMI-for-age for children and adolescents 5 to 17 "
                          "years; adults (18 and over) use BMI.", 422)
        status = _nacs_bmi_for_age(z)
        shown = plain(round_to(z, 2))
        results.append(("BMI-for-age", status))
        components += [
            indicator("nacs-bmi-for-age-z-score",
                      valueQuantity=_quantity_of(shown, "z-score", "{z-score}")),
            status_of("nacs-bmi-for-age-status", status),
        ]
        cutoffs.append(f"BMI-for-age z-score {text_of(shown)}: under -3 severe, -3 to under -2 "
                       "moderate, -2 to +1 normal, over +1 to +2 overweight, over +2 obesity")
    if has_bmi and z is None:
        if months is None:
            raise Refused("BMI classification needs 'ageMonths', 'ageYears' (5 or over) or "
                          "'birthDate'.")
        if months < 216:
            raise Refused("Under 18 the guide uses the BMI-for-age z-score, which needs age- and "
                          "sex-specific WHO reference tables: send 'bmiForAgeZScore' "
                          "(Observation/$evaluate-growth computes it from 5 to 19 years).")
        bmi = number(p.get("bmi"))
        if bmi is None:
            kg = kilograms(p.get("weight"))
            cm = centimetres(p.get("height"))
            if kg is None or cm is None:
                raise Refused("Provide 'bmi', or both 'weight' (kg/g) and 'height' (cm/m) "
                              "Quantities.")
            square = (cm / 100) ** 2
            bmi = kg / square if square else math.inf
        if not math.isfinite(bmi) or not 5 <= bmi <= 100:
            raise Refused("Computed/provided BMI is not plausible.")
        shown = plain(round_to(bmi, 1))
        status = _nacs_adult_bmi(shown)
        results.append(("BMI", status))
        components += [
            indicator("nacs-bmi", valueQuantity=_quantity_of(shown, "kg/m2")),
            status_of("nacs-bmi-status", status),
        ]
        cutoffs.append(f"BMI {text_of(shown)}: under 16 severe, 16 to under 17 moderate, 17 to "
                       "under 18.5 mild, 18.5 to under 25 normal, 25 to under 30 overweight, 30 "
                       "or more obesity")
        if grade:
            notes.append("the guide says BMI is not accurate in adults with edema and MUAC "
                         "should be used instead, but also says MUAC is not for people with "
                         "edema: the clinician decides")

    if "prePregnancyBmi" in p:
        before = number(p["prePregnancyBmi"])
        if before is None or not 5 <= before <= 100:
            raise Refused("'prePregnancyBmi' must be a plausible BMI in kg/m2.")
        shown = plain(round_to(before, 1))
        category = ("underweight" if shown < 18.5 else "normal-weight" if shown < 25
                    else "overweight" if shown < 30 else "obese")
        components += [
            indicator("nacs-pre-pregnancy-bmi", valueQuantity=_quantity_of(shown, "kg/m2")),
            indicator("nacs-pre-pregnancy-bmi-category",
                      valueCodeableConcept=concept("nacs-prepregnancy-bmi", category)),
        ]
        cutoffs.append(f"pre-pregnancy BMI {text_of(shown)}: {category.replace('-', ' ')} "
                       "(under 18.5 underweight, 18.5-24.9 normal weight, 25.0-29.9 overweight, "
                       "30 or more obese)")

    if not components:
        raise Refused("NACS needs something to classify: 'muacMm', 'bmi' (or 'weight' + "
                      "'height'; 'bmiForAgeZScore' under 18), 'prePregnancyBmi', or "
                      "'edemaGrade' above 0 with 'edemaBothFeetOrLegs' true.")
    if grade is not None:
        components.append(indicator("nacs-edema-grade", ("none", "+", "++", "+++")[grade],
                                    valueInteger=grade))
    observation["component"] = components
    said = [f"{kind}: {NACS_STATUS[status]}" for kind, status in results]
    if not results:
        summary = "No nutritional status indicator was classified."
    elif len(results) == 1:
        observation["valueCodeableConcept"] = concept("nacs-status", results[0][1])
        summary = f"{said[0]}."
    else:
        summary = (f"{'; '.join(said)}. The guide gives no rule for combining indicators, so "
                   "each is reported on its own and there is no single value.")
    extra = f" Note: {'; '.join(notes)}." if notes else ""
    observation["note"] = [{"text":
        f"{summary} Cutoffs used: {'; '.join(cutoffs)}.{extra}{edema_note} The cutoffs are the "
        f"NACS guide's recommended standards; countries may use different ones. {NOTE}"}]
    return observation


BUILDERS = {"must": _must, "nrs-2002": _nrs, "mna": _mna, "sga": _sga, "nacs": _nacs}


def screen(body, base, now, new_uuid=uuid.uuid4):
    if not isinstance(body, dict) or body.get("resourceType") != "Parameters":
        raise Refused('Body must be a FHIR Parameters resource (resourceType: "Parameters").')
    p = read_parameters(body.get("parameter"))
    tool = _text(p.get("tool")) or "must"
    if tool not in (*BUILDERS, "pg-sga"):
        raise Refused("'tool' must be must (default), nrs-2002, mna, sga, pg-sga or nacs.")
    if tool == "pg-sga":
        observation = _pg_sga(p, base, now, _all(body, "pgsgaSymptom"))
    else:
        observation = BUILDERS[tool](p, base, now)
    entry = {"fullUrl": f"urn:uuid:{new_uuid()}", "resource": observation}
    return {"resourceType": "Bundle", "type": "collection", "entry": [entry]}
