"""POST /fhir/Observation/$screen, ported from the old API. MUST, NRS-2002, MNA and SGA so far. Pure: no I/O.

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
NOT_PORTED = ("pg-sga", "nacs")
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


BUILDERS = {"must": _must, "nrs-2002": _nrs, "mna": _mna, "sga": _sga}


def screen(body, base, now, new_uuid=uuid.uuid4):
    if not isinstance(body, dict) or body.get("resourceType") != "Parameters":
        raise Refused('Body must be a FHIR Parameters resource (resourceType: "Parameters").')
    p = read_parameters(body.get("parameter"))
    tool = _text(p.get("tool")) or "must"
    if tool in NOT_PORTED:
        raise Refused(f"'tool' {tool} is not available on this server yet.", 501, "not-supported")
    if tool not in BUILDERS:
        raise Refused("'tool' must be must (default), nrs-2002, mna, sga, pg-sga or nacs.")
    observation = BUILDERS[tool](p, base, now)
    entry = {"fullUrl": f"urn:uuid:{new_uuid()}", "resource": observation}
    return {"resourceType": "Bundle", "type": "collection", "entry": [entry]}
