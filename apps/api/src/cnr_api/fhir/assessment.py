"""POST /fhir/Observation/$assess-nutrition, ported from the old API (src/fhirNcp.js). Pure.

NCP step 1 for adults: BMI, weight change, Mifflin-St Jeor energy, protein, intake adequacy,
GLIM criteria and generic indicators.
Unlike the old API, a weight, height or usual weight of zero or less is refused.
tests/fixtures/fhir_assess.json holds the old API's answers.
"""

import math
import uuid

from cnr_api.careplan.classify import adult_bmi_class, weight_loss_significance
from cnr_api.fhir.growth import LOINC, UCUM, Refused, centimetres, kilograms, number, plain, text_of
from cnr_api.fhir.screening import (
    INTERPRETATION,
    NOTE,
    OBS_CATEGORY,
    _age_years,
    _all,
    _system,
    _text,
    read_parameters,
)

DOMAINS = {
    "FH": "Food/nutrition-related history",
    "AD": "Anthropometric measurements",
    "BD": "Biochemical data, medical tests and procedures",
    "PD": "Nutrition-focused physical findings",
    "CH": "Client history",
}
MUSCLE = ("none", "mild-moderate", "severe")
INFLAMMATION = ("none", "acute-disease-or-injury", "chronic-disease")


def _round(value, places=0):
    factor = 10**places
    return plain(math.floor(value * factor + 0.5) / factor)


def _sent(p, name):
    """As the old API read it: null, false, 0 and "" count as not sent."""
    return p.get(name) not in (None, False, 0, "")


def _quantity(value, unit=None):
    if unit is None:
        return {"value": plain(value)}
    return {"value": plain(value), "unit": unit, "system": UCUM, "code": unit}


def _subject(p):
    subject = _text(p.get("subject"))
    return {"reference": subject} if subject and len(subject) <= 200 else None


def _category(base, domain=None):
    out = [{"coding": [{"system": _system(base, "ncp-step"), "code": "nutrition-assessment"}]}]
    if domain:
        out.append({"coding": [{"system": _system(base, "ncp-assessment-domain"), "code": domain,
                                "display": DOMAINS[domain]}]})
    return out


def evaluate_glim(*, bmi, age, bmi_set, loss, loss_days, muscle, inflammation, intake,
                  intake_days, malabsorption):
    """Cederholm 2019: at least one phenotypic and one etiologic criterion."""
    not_assessed, phenotypic, grades, etiologic = [], [], [], []

    if loss is not None and loss_days is not None:
        within = loss_days <= 183
        if loss > (5 if within else 10):
            phenotypic.append("weight-loss")
            grades.append(2 if loss > (10 if within else 20) else 1)
    else:
        not_assessed.append("weight-loss")

    if bmi is not None and age is not None:
        older = age >= 70
        if bmi_set == "asian":
            moderate, severe = (20, 17.8) if older else (18.5, 17)
        else:
            moderate, severe = (22, 20) if older else (20, 18.5)
        if bmi < moderate:
            phenotypic.append("low-bmi")
            grades.append(2 if bmi < severe else 1)
    else:
        not_assessed.append("low-bmi")

    if muscle in ("mild-moderate", "severe"):
        phenotypic.append("reduced-muscle-mass")
        grades.append(2 if muscle == "severe" else 1)
    elif muscle != "none":
        not_assessed.append("reduced-muscle-mass")

    if intake is not None and intake_days is not None:
        if (intake <= 50 and intake_days > 7) or (intake < 100 and intake_days > 14):
            etiologic.append("reduced-intake")
    else:
        not_assessed.append("reduced-intake")
    if malabsorption is True:
        etiologic.append("reduced-assimilation")
    if inflammation in INFLAMMATION[1:]:
        etiologic.append("inflammation")
    elif inflammation != "none":
        not_assessed.append("inflammation")

    diagnosed = bool(phenotypic and etiologic)
    severity = ("severe" if max(grades) == 2 else "moderate") if diagnosed else None
    return {"diagnosed": diagnosed, "severity": severity, "phenotypic": phenotypic,
            "etiologic": etiologic, "not_assessed": not_assessed}


def _indicator(part, base, default_time, subject):
    """One free-form FH/AD/BD/PD/CH finding."""
    part = part if isinstance(part, dict) else {}
    domain = (_text(part.get("domain")) or "").upper()
    if domain not in DOMAINS:
        got = text_of(part["domain"]) if "domain" in part else "undefined"
        raise Refused(f"indicator.domain must be one of {', '.join(DOMAINS)} (got \"{got}\").")
    display, code = _text(part.get("display")), _text(part.get("code"))
    if not display and not code:
        raise Refused("Each 'indicator' needs a 'display' and/or 'code'.")
    name = display or code
    if "value" not in part:
        raise Refused(f"indicator \"{name}\" needs a 'value' (Quantity, string, boolean, "
                      "decimal, integer or code).")
    value = part["value"]
    if isinstance(value, bool):
        field = {"valueBoolean": value}
    elif isinstance(value, str):
        field = {"valueString": value}
    elif number(value) is not None:
        field = {"valueQuantity": {"value": value}}
    elif isinstance(value, dict) and number(value.get("value")) is not None:
        unit = value.get("unit") if value.get("unit") is not None else value.get("code")
        quantity = {"value": value["value"]}
        if unit:
            quantity["unit"] = unit
        if value.get("code") or value.get("unit"):
            quantity["system"] = value.get("system") if value.get("system") is not None else UCUM
            quantity["code"] = (value["code"] if value.get("code") is not None
                                else value.get("unit"))
        field = {"valueQuantity": quantity}
    else:
        raise Refused(f"indicator \"{name}\" has an unsupported 'value' type.")

    category = _category(base, domain)
    if domain == "BD":
        category.append({"coding": [{"system": OBS_CATEGORY, "code": "laboratory"}]})
    observation = {
        "resourceType": "Observation", "status": "final", "category": category,
        "code": {"text": name},
        "effectiveDateTime": _text(part.get("effectiveDateTime")) or default_time,
        **field,
    }
    if code:
        coding = {"system": _text(part.get("system")) or _system(base, "ncp-indicator"),
                  "code": code}
        if display:
            coding["display"] = display
        observation["code"]["coding"] = [coding]
    if subject:
        observation["subject"] = subject
    return observation


class _Assessment:
    def __init__(self, p, base, now):
        self.p, self.base = p, base
        self.effective = _text(p.get("effectiveDateTime")) or now
        self.subject = _subject(p)
        self.observations = []

    def add(self, domain, code, **rest):
        observation = {
            "resourceType": "Observation", "status": "final",
            "category": _category(self.base, domain), "code": code,
            "effectiveDateTime": self.effective, **rest,
        }
        if self.subject:
            observation["subject"] = self.subject
        self.observations.append(observation)

    def ncp(self, code, display=None):
        coding = {"system": _system(self.base, "ncp-indicator"), "code": code}
        if display:
            coding["display"] = display
        return {"coding": [coding]}

    def concept(self, system, code):
        return {"coding": [{"system": _system(self.base, system), "code": code}]}


def _positive(p, name, needs):
    value = kilograms(p[name]) if needs == "kg or g" else centimetres(p[name])
    if value is None:
        raise Refused(f"'{name}' needs a recognised unit ({needs}).")
    if not value > 0:
        raise Refused(f"'{name}' must be greater than zero.")
    return value


def _anthropometry(a, kg, cm):
    if kg is not None:
        a.add("AD", {"coding": [{"system": LOINC, "code": "29463-7", "display": "Body weight"}]},
              valueQuantity=_quantity(kg, "kg"))
    if cm is not None:
        a.add("AD", {"coding": [{"system": LOINC, "code": "8302-2", "display": "Body height"}]},
              valueQuantity=_quantity(cm, "cm"))
    if kg is None or cm is None:
        return None
    square = (cm / 100) ** 2
    bmi = kg / square if square else math.inf
    if not math.isfinite(bmi) or bmi <= 0 or bmi > 100:
        raise Refused("Computed BMI is not plausible.")
    found = adult_bmi_class(bmi)
    a.add(
        "AD",
        {"coding": [{"system": LOINC, "code": "39156-5", "display": "Body mass index (BMI)"}]},
        valueQuantity=_quantity(_round(bmi, 1), "kg/m2"),
        interpretation=[{"coding": [{"system": INTERPRETATION, "code": found["interp"]}]}],
        component=[{
            "code": {"coding": [{"system": _system(a.base, "growth-metric"), "code": "status",
                                 "display": "WHO adult BMI class"}]},
            "valueCodeableConcept": a.concept("who-adult-bmi-class", found["code"]),
        }],
        note=[{"text": "WHO adult BMI classification (>= 18 years). " + NOTE}],
    )
    return bmi


def _weight_change(a, kg):
    """(% loss or None, period in days or None)."""
    days = number(a.p.get("usualWeightPeriodDays"))
    if not _sent(a.p, "usualWeight"):
        return None, days
    usual = _positive(a.p, "usualWeight", "kg or g")
    if kg is None:
        raise Refused("'usualWeight' requires a current 'weight'.")
    loss = (usual - kg) / usual * 100
    graded = weight_loss_significance(loss, days) if days is not None else None
    components = [{"code": a.ncp("usual-weight"), "valueQuantity": _quantity(usual, "kg")}]
    if graded:
        concept = a.concept("weight-loss-significance", graded["level"])
        if graded["interval"] is not None:
            concept["text"] = graded["interval"]
        components.append({"code": {"text": "Significance (Blackburn standard interval)"},
                           "valueCodeableConcept": concept})
    extra = {}
    if days is not None:
        url = f"{a.base}/fhir/StructureDefinition/period-days"
        extra["extension"] = [{"url": url, "valueInteger": plain(days)}]
    unsure = "" if graded else "Significance not graded (no usual-weight period, or no loss. "
    a.add("AD", a.ncp("weight-change-percent", "Weight change (positive = loss)"),
          valueQuantity=_quantity(_round(loss, 1), "%"), component=components, **extra,
          note=[{"text": "Positive value = weight LOSS from usual weight. " + unsure + NOTE}])
    return loss, days


def _requirements(a, kg, cm, age):
    """Mifflin-St Jeor. Returns (energy requirement, protein requirement), each may be None."""
    p = a.p
    weight = _positive(p, "requirementWeight", "kg or g") if _sent(p, "requirementWeight") else kg

    def factor(name, high, message):
        if name not in p:
            return None
        value = number(p[name])
        if value is None or not 0 < value <= high:
            raise Refused(f"'{name}' must be a number in (0, {high}]{message}.")
        return value

    energy_factor = factor("energyFactor", 3, "")
    per_kg = factor("proteinGPerKg", 4, " g/kg/day")
    sex = (_text(p.get("sex")) or "").lower()
    energy = protein = None

    if weight is not None and cm is not None and age is not None and sex in ("male", "female"):
        resting = 10 * weight + 6.25 * cm - 5 * age + (5 if sex == "male" else -161)
        if not resting > 0:
            raise Refused("Computed energy requirement is not plausible.")
        energy = resting * energy_factor if energy_factor is not None else None

        def kcal(label, value):
            return {"code": {"text": label},
                    "valueQuantity": _quantity(_round(value), "kcal/d")}

        components = [kcal("Basal energy expenditure (Mifflin-St Jeor)", resting)]
        if energy is not None:
            components.append(kcal("Estimated energy requirement (BEE x factor)", energy))
            components.append({"code": {"text": "Energy factor (activity/stress), "
                                                "clinician-supplied"},
                               "valueQuantity": _quantity(energy_factor)})
        text = ("Value is BEE only (no 'energyFactor' supplied)." if energy is None
                else "BEE x clinician-supplied factor.")
        a.add("AD", a.ncp("energy-requirement", "Energy requirement"),
              valueQuantity=_quantity(_round(resting if energy is None else energy), "kcal/d"),
              component=components, note=[{"text": text}])
    elif energy_factor is not None:
        raise Refused("Energy requirement needs weight (or requirementWeight), height, age "
                      "(ageYears or birthDate) and sex (male|female).")

    if per_kg is not None:
        if weight is None:
            raise Refused("'proteinGPerKg' needs a weight (or requirementWeight) to compute "
                          "protein requirement.")
        protein = per_kg * weight
        a.add("AD", a.ncp("protein-requirement", "Protein requirement"),
              valueQuantity=_quantity(_round(protein, 1), "g/d"),
              component=[{"code": {"text": "Protein target, clinician-supplied"},
                          "valueQuantity": _quantity(per_kg, "g/kg/d")}])
    return energy, protein


def _intake(a, energy, protein):
    """Adds the intake observations; returns intake as % of requirement, or None."""
    percent = number(a.p.get("intakePercentOfRequirement"))
    eaten = number(a.p.get("energyIntakeKcalPerDay"))
    if eaten is not None:
        if energy is not None:
            share = eaten / energy * 100
            if percent is None:
                percent = share
            a.add("FH", a.ncp("energy-intake-adequacy", "Energy intake vs requirement"),
                  valueQuantity=_quantity(_round(share), "%"),
                  component=[{"code": {"text": "Energy intake"},
                              "valueQuantity": _quantity(eaten, "kcal/d")}])
        else:
            a.add("FH", a.ncp("energy-intake", "Energy intake"),
                  valueQuantity=_quantity(eaten, "kcal/d"),
                  note=[{"text": "Adequacy not computed: supply 'energyFactor' with "
                                 "weight/height/age/sex to derive a requirement."}])
    grams = number(a.p.get("proteinIntakeGPerDay"))
    if grams is not None:
        if protein is None:
            a.add("FH", a.ncp("protein-intake", "Protein intake"),
                  valueQuantity=_quantity(grams, "g/d"))
        else:
            a.add("FH", a.ncp("protein-intake-adequacy", "Protein intake vs requirement"),
                  valueQuantity=_quantity(_round(grams / protein * 100), "%"),
                  component=[{"code": {"text": "Protein intake"},
                              "valueQuantity": _quantity(grams, "g/d")}])
    return percent


def _glim(a, *, bmi, age, loss, loss_days, intake):
    p = a.p
    screened = p.get("screeningPositive")
    if screened is False:
        return
    muscle, inflammation = _text(p.get("muscleMass")), _text(p.get("inflammation"))
    if muscle is not None and muscle not in MUSCLE:
        raise Refused("'muscleMass' must be none, mild-moderate or severe.")
    if inflammation is not None and inflammation not in INFLAMMATION:
        raise Refused("'inflammation' must be none, acute-disease-or-injury or chronic-disease.")
    bmi_set = _text(p.get("glimBmiCutoffSet")) or "default"
    if bmi_set not in ("default", "asian"):
        raise Refused("'glimBmiCutoffSet' must be default or asian.")
    given = (muscle, inflammation, p.get("malabsorption"), intake, p.get("intakeReductionDays"))
    if all(x is None for x in given) and screened is not True:
        return
    found = evaluate_glim(
        bmi=bmi, age=age, bmi_set=bmi_set, loss=loss, loss_days=loss_days, muscle=muscle,
        inflammation=inflammation, intake=intake,
        intake_days=number(p.get("intakeReductionDays")), malabsorption=p.get("malabsorption"),
    )

    def glim(code, **value):
        return {"code": a.concept("glim", code), **value}

    components = [
        glim("phenotypic-criteria-met", valueString=", ".join(found["phenotypic"]) or "none"),
        glim("etiologic-criteria-met", valueString=", ".join(found["etiologic"]) or "none"),
        glim("malnutrition-criteria-met", valueBoolean=found["diagnosed"]),
    ]
    if found["severity"]:
        components.append(glim("severity",
                               valueCodeableConcept=a.concept("glim", found["severity"])))
    notes = []
    if "screeningPositive" not in p:
        notes.append("GLIM applies only after a positive validated screen; 'screeningPositive' "
                     "was not supplied.")
    if found["not_assessed"]:
        notes.append(f"Not assessed (input missing): {', '.join(found['not_assessed'])}.")
    notes.append("GLIM criteria evaluation (Cederholm 2019). Confirm with clinical assessment.")
    a.add("AD",
          {**a.ncp("glim-malnutrition", "GLIM malnutrition criteria"),
           "text": "GLIM malnutrition assessment"},
          valueBoolean=found["diagnosed"], component=components,
          note=[{"text": " ".join(notes)}])


def assess(body, base, now, new_uuid=uuid.uuid4):
    if not isinstance(body, dict) or body.get("resourceType") != "Parameters":
        raise Refused('Body must be a FHIR Parameters resource (resourceType: "Parameters").')
    p = read_parameters(body.get("parameter"))
    a = _Assessment(p, base, now)
    age = _age_years(p, now)

    kg = _positive(p, "weight", "kg or g") if _sent(p, "weight") else None
    cm = _positive(p, "height", "cm or m") if _sent(p, "height") else None
    if age is not None and age < 18:
        raise Refused("This operation is for adults (18+). For children/adolescents use POST "
                      "/fhir/Observation/$evaluate-growth.", 422)

    bmi = _anthropometry(a, kg, cm)
    loss, loss_days = _weight_change(a, kg)
    energy, protein = _requirements(a, kg, cm, age)
    intake = _intake(a, energy, protein)
    _glim(a, bmi=bmi, age=age, loss=loss, loss_days=loss_days, intake=intake)
    a.observations += [_indicator(part, base, a.effective, a.subject)
                       for part in _all(body, "indicator")]
    if not a.observations:
        raise Refused("Nothing to assess: supply anthropometry (weight/height), usualWeight, "
                      "requirements/intake inputs, GLIM inputs, or 'indicator' parts.")
    entries = [{"fullUrl": f"urn:uuid:{new_uuid()}", "resource": o} for o in a.observations]
    return {"resourceType": "Bundle", "type": "collection", "entry": entries}
