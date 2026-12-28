"""POST /fhir/Bundle/$nutrition-assessment and QuestionnaireResponse/$validate. Pure.

Ported from the old API (src/fhirAssessment.js). It validates what was typed and shapes
it into FHIR; it computes only units, BMI, its WHO adult class and MUST.
tests/fixtures/fhir_nutrition_assessment.json holds the old API's answers.
"""

import datetime
import math
import re
import uuid

from cnr_api.careplan.classify import adult_bmi_class
from cnr_api.fhir import nfpe_interpretation, questionnaire, screening
from cnr_api.fhir.assessment import DOMAINS
from cnr_api.fhir.growth import LOINC, UCUM, Refused, plain, text_of
from cnr_api.fhir.intervention import parse_time
from cnr_api.fhir.observations import AREAS, Builder, _whole, read_all
from cnr_api.fhir.screening import INTERPRETATION, NOTE, OBS_CATEGORY, _system, _text

ACT_CODE = "http://terminology.hl7.org/CodeSystem/v3-ActCode"
_REF = r"(https?://\S+/)?{}/[A-Za-z0-9\-.]{{1,64}}|urn:uuid:[0-9a-fA-F-]{{36}}"
REF_PATIENT = re.compile(_REF.format("Patient"))
REF_ENCOUNTER = re.compile(_REF.format("Encounter"))
FHIR_ID = re.compile(r"[A-Za-z0-9\-.]{1,64}")
AUTHOR_REF = re.compile(r"[A-Za-z]+/[A-Za-z0-9\-.]{1,64}")
GENDERS = ("male", "female", "other", "unknown")
DROPPED = ("telecom", "address", "contact", "photo", "maritalStatus", "communication",
           "generalPractitioner", "managingOrganization", "link", "deceasedBoolean",
           "deceasedDateTime", "multipleBirthBoolean", "multipleBirthInteger", "extension",
           "modifierExtension")
ENCOUNTER_STATUS = ("planned", "arrived", "triaged", "in-progress", "onleave", "finished",
                    "cancelled", "entered-in-error", "unknown")
ENCOUNTER_CLASS = ("AMB", "IMP", "EMER", "HH", "VR", "FLD", "OBSENC", "ACUTE", "NONAC",
                   "PRENC", "SS")
KEEP = ("identifier", "type", "serviceType", "priority", "reasonCode", "participant",
        "location", "serviceProvider")
DAY = 86400000


class Failed(Refused):
    def __init__(self, issues):
        super().__init__("assessment refused")
        self.outcome = _outcome(issues)


def _outcome(issues):
    return {"resourceType": "OperationOutcome", "issue": [
        {"severity": severity, "code": code, "diagnostics": message,
         **({"expression": [path]} if path else {})}
        for severity, code, message, path in issues]}


def _has_errors(issues):
    return any(issue[0] == "error" for issue in issues)


def _reporter(issues, severity):
    def report(code, message, path):
        issues.append((severity, code, message, path))

    return report


def _sent_type(holder, key):
    return text_of(holder[key]) if key in holder else "undefined"


def _resource_id(res, out, noun, path, error):
    if "id" not in res:
        return
    if isinstance(res["id"], str) and FHIR_ID.fullmatch(res["id"]):
        out["id"] = res["id"]
    else:
        error("invalid", f"{noun}.id must be 1-64 characters from A-Z a-z 0-9 - .",
              f"{path}.id")


def _list(value):
    return value if isinstance(value, list) else []


def _patient(res, builder):
    """The minimal copy carried, or None. Sets the birth facts on builder.link."""
    issues = builder.issues
    error = _reporter(issues, "error")
    path = "Parameters.parameter[patient]"
    if res.get("resourceType") != "Patient":
        error("invalid", "'patient' must be a Patient resource (got resourceType "
                         f'"{_sent_type(res, "resourceType")}").', path)
        return None
    out = {"resourceType": "Patient"}
    _resource_id(res, out, "Patient", path, error)
    identifiers = []
    for i, sent in enumerate(_list(res.get("identifier"))):
        if not isinstance(sent, dict) or not _text(sent.get("value")):
            error("required", f"Patient.identifier[{i}] needs a non-empty 'value'.",
                  f"{path}.identifier[{i}]")
            continue
        system, use, kind = _text(sent.get("system")), sent.get("use"), sent.get("type")
        identifiers.append({
            **({"system": system} if system else {}),
            "value": _text(sent["value"]),
            **({"use": use} if use in ("usual", "official", "temp", "secondary", "old")
               else {}),
            **({"type": kind} if isinstance(kind, dict) else {}),
        })
    if identifiers:
        out["identifier"] = identifiers
    if "active" in res:
        if isinstance(res["active"], bool):
            out["active"] = res["active"]
        else:
            error("invalid", "Patient.active must be a boolean.", f"{path}.active")
    names = []
    for i, sent in enumerate(_list(res.get("name"))):
        if not isinstance(sent, dict):
            error("invalid", f"Patient.name[{i}] must be a HumanName object.",
                  f"{path}.name[{i}]")
            continue
        given = [t for t in map(_text, _list(sent.get("given"))) if t]
        name = {k: _text(sent.get(k)) for k in ("text", "family") if _text(sent.get(k))}
        if given:
            name["given"] = given
        if name:
            names.append(name)
        else:
            error("required", f"Patient.name[{i}] needs text, family or given.",
                  f"{path}.name[{i}]")
    if names:
        out["name"] = names
    if not identifiers and not names:
        error("required", "Patient needs at least one identifier (with a value) or a name, so "
                          "the EHR can match the patient.", path)
    if "gender" in res:
        if res["gender"] in GENDERS:
            out["gender"] = res["gender"]
        else:
            error("code-invalid", f"Patient.gender must be one of {', '.join(GENDERS)} "
                                  "(administrative gender).", f"{path}.gender")
    if "birthDate" in res:
        born = res["birthDate"]
        at = parse_time(born)
        where = f"{path}.birthDate"
        if not at or at[1] == "instant":
            error("invalid", "Patient.birthDate must be a FHIR date: YYYY, YYYY-MM or "
                             "YYYY-MM-DD.", where)
        elif at[0] > builder.now_ms + DAY:
            error("value", f"Patient.birthDate {born} is in the future.", where)
        else:
            out["birthDate"] = born
            builder.link["born"] = at[0]
            if at[1] == "day":
                builder.link["birth_day"] = datetime.date.fromisoformat(born)
            else:
                issues.append((
                    "warning", "business-rule",
                    ("Patient.birthDate has year or month precision only, so age cannot be "
                    "calculated; pass 'ageYears' if age-based classification is needed."),
                    where))
    dropped = [k for k in DROPPED if k in res]
    if dropped:
        issues.append(("information", "informational",
                       ("Patient elements not carried (data minimisation, not needed for "
                       f"assessment): {', '.join(dropped)}."), path))
    return out


def _encounter(res, builder):
    issues, link = builder.issues, builder.link
    error, warn = _reporter(issues, "error"), _reporter(issues, "warning")
    path = "Parameters.parameter[encounter]"
    if res.get("resourceType") != "Encounter":
        error("invalid", "'encounter' must be an Encounter resource or a reference string "
                         f'(got resourceType "{_sent_type(res, "resourceType")}").', path)
        return None
    out = {"resourceType": "Encounter"}
    _resource_id(res, out, "Encounter", path, error)
    status = res.get("status")
    if status not in ENCOUNTER_STATUS:
        error("required", f"Encounter.status is required: {' | '.join(ENCOUNTER_STATUS)}.",
              f"{path}.status")
    elif status in ("cancelled", "entered-in-error"):
        error("business-rule", f'Encounter.status "{status}": an assessment cannot be '
                               "recorded against it.", f"{path}.status")
    else:
        out["status"] = status

    cls = res.get("class")
    if not isinstance(cls, dict) or not _text(cls.get("code")):
        error("required", f'Encounter.class is required: a Coding such as {{system: '
                          f'"{ACT_CODE}", code: "AMB"}}.', f"{path}.class")
    else:
        system, code = cls.get("system"), cls["code"]
        if (not system or system == ACT_CODE) and code not in ENCOUNTER_CLASS:
            error("code-invalid", f'Encounter.class code "{code}" is not in v3-ActCode for '
                                  f"encounters ({', '.join(ENCOUNTER_CLASS)}).",
                  f"{path}.class")
        elif system and system != ACT_CODE:
            warn("business-rule", f"Encounter.class uses system {system}; not checked.",
                 f"{path}.class")
        out["class"] = {"system": ACT_CODE if system is None else system, "code": code,
                        **({"display": cls["display"]} if _text(cls.get("display")) else {})}

    if "period" in res:
        sent = res["period"] if isinstance(res["period"], dict) else {}
        period, times = {}, {}
        for side in ("start", "end"):
            if side not in sent:
                continue
            at = parse_time(sent[side])
            where = f"{path}.period.{side}"
            if not at:
                error("invalid", f'Encounter.period.{side} "{text_of(sent[side])}" is not a '
                                 "valid FHIR dateTime (a time of day needs a timezone, e.g. "
                                 "2026-10-10T08:30:00+02:00).", where)
            elif side == "start" and status != "planned" and at[0] > builder.now_ms + (
                    5 * 60000 if at[1] == "instant" else DAY):
                error("value", "Encounter.period.start is in the future for a non-planned "
                               "encounter.", where)
            else:
                period[side], times[side] = sent[side], at
        if len(times) == 2 and times["end"][0] < times["start"][0]:
            error("value", "Encounter.period.end is before period.start.", f"{path}.period")
        if period:
            out["period"] = period
        link["window"] = times
    if status == "finished" and not out.get("period", {}).get("end"):
        warn("business-rule", "Encounter.status is finished but period.end is missing.",
             f"{path}.period")
    out.update({k: res[k] for k in KEEP if k in res})
    known = ("resourceType", "id", "status", "class", "period", "subject", *KEEP)
    dropped = [k for k in res if k not in known]
    if dropped:
        issues.append(("information", "informational",
                       f"Encounter elements not carried: {', '.join(dropped)}.", path))
    subject = res.get("subject")
    if isinstance(subject, dict) and "reference" in subject and link.get("patient") \
            and not questionnaire.refers_to(subject["reference"], link, "patient"):
        error("business-rule", f'Encounter.subject "{text_of(subject["reference"])}" is not '
                               "the assessment patient.", f"{path}.subject")
    return out


def _identify(p, builder):
    """(patient entry, encounter entry), either None when only referenced."""
    link, error = builder.link, _reporter(builder.issues, "error")
    patient = p.first("patient")
    subject = _text(p.first("subject")) or _text(patient)
    if "patient" in p and not isinstance(patient, str) and subject:
        error("business-rule", "Give either 'patient' (a Patient resource) or 'subject' (a "
                               "reference), not both.", "Parameters")
    patient_entry = None
    if isinstance(patient, dict):
        carried = _patient(patient, builder)
        if carried:
            patient_entry = {"fullUrl": f"urn:uuid:{builder.new_uuid()}",
                             "resource": carried}
            link["patient"] = patient_entry["fullUrl"]
            link["patient_id"] = carried.get("id")
    elif subject:
        if not REF_PATIENT.fullmatch(subject):
            error("invalid", "'subject' must be a Patient reference such as \"Patient/123\" "
                             f'(got "{subject[:80]}").', "Parameters.parameter[subject]")
        else:
            found = re.search(r"Patient/([^/]+)$", subject)
            link["patient"] = subject
            link["patient_id"] = found.group(1) if found else None
    else:
        error("required", "A patient is required: 'patient' (a Patient resource) or "
                          "'subject' (e.g. \"Patient/123\").", "Parameters")

    encounter, encounter_entry = p.first("encounter"), None
    path = "Parameters.parameter[encounter]"
    if isinstance(encounter, dict):
        carried = _encounter(encounter, builder)
        if carried:
            link["encounter"] = f"urn:uuid:{builder.new_uuid()}"
            link["encounter_id"] = carried.get("id")
            encounter_entry = {"fullUrl": link["encounter"], "resource": carried}
    elif _text(encounter):
        reference = _text(encounter)
        if not REF_ENCOUNTER.fullmatch(reference):
            error("invalid", "'encounter' must be an Encounter reference such as "
                             f'"Encounter/456" (got "{reference[:80]}").', path)
        else:
            found = re.search(r"Encounter/([^/]+)$", reference)
            link["encounter"] = reference
            link["encounter_id"] = found.group(1) if found else None
    else:
        error("required", "'encounter' is required: an Encounter resource, or a reference "
                          'such as "Encounter/456".', path)
    if encounter_entry and link.get("patient"):
        encounter_entry["resource"]["subject"] = {"reference": link["patient"]}
    return patient_entry, encounter_entry


def _context(p, builder, encounter_entry):
    """Default time, author and age."""
    link, error = builder.link, _reporter(builder.issues, "error")
    if "effectiveDateTime" in p:
        sent = p.first("effectiveDateTime")
        if not parse_time(sent):
            error("invalid", f'effectiveDateTime "{text_of(sent)}" is not a valid FHIR date '
                             "or dateTime.", "Parameters.parameter[effectiveDateTime]")
        else:
            builder.default = sent
    elif encounter_entry and encounter_entry["resource"].get("period", {}).get("start"):
        builder.default = encounter_entry["resource"]["period"]["start"]
    author = _text(p.first("author"))
    if author:
        known = AUTHOR_REF.fullmatch(author) or author.startswith("urn:uuid:")
        link["performer"] = {"reference": author} if known else {"display": author[:200]}
    if "ageYears" in p:
        age = p.first("ageYears")
        if not _whole(age) or not 0 <= age <= 130:
            error("value", "ageYears must be a whole number from 0 to 130.",
                  "Parameters.parameter[ageYears]")
        else:
            link["age"] = int(age)
    elif link.get("birth_day"):
        at = parse_time(builder.default)
        if at:
            born = link["birth_day"]
            on = datetime.datetime.fromtimestamp(at[0] / 1000, datetime.UTC)
            link["age"] = on.year - born.year - ((on.month, on.day) < (born.month, born.day))


def _must(builder, result, own_url, now, new_uuid):
    """MUST from a submitted nutrition-screening form, or None with the reason."""
    link, answers = builder.link, result["answers"]

    def skipped(reason):
        builder.issues.append(("warning", "business-rule",
                               f"MUST score not computed: {reason}", "QuestionnaireResponse"))

    found = {m["key"]: m for m in reversed(result["measures"])}
    weight, height = found.get("weight"), found.get("height")
    missing = [name for name, absent in (
        ("weight", not weight), ("height", not height),
        ("weightLossPercent3to6Months", "weightLossPercent3to6Months" not in answers),
        ("acuteDiseaseNoIntake", "acuteDiseaseNoIntake" not in answers)) if absent]
    if missing:
        return skipped(f"missing {', '.join(missing)}.")
    if link.get("age") is not None and link["age"] < 18:
        return skipped("the screening form is for adults (18+).")

    def quantity(value, unit):
        return {"value": value, "unit": unit, "system": UCUM, "code": unit}

    parameters = [
        {"name": "tool", "valueCode": "must"},
        {"name": "weight", "valueQuantity": quantity(weight["canon"], "kg")},
        {"name": "height", "valueQuantity": quantity(height["canon"], "cm")},
        {"name": "weightLossPercent3to6Months",
         "valueDecimal": answers["weightLossPercent3to6Months"]},
        {"name": "acuteDiseaseNoIntake", "valueBoolean": answers["acuteDiseaseNoIntake"]},
        {"name": "effectiveDateTime", "valueDateTime": result["authored"]},
        *([{"name": "subject", "valueString": link["patient"]}]
          if link.get("patient") else []),
    ]
    try:
        bundle = screening.screen({"resourceType": "Parameters", "parameter": parameters},
                                  builder.base, now, new_uuid)
    except Refused as error:
        return skipped(error.message)
    observation = bundle["entry"][0]["resource"]
    observation["status"] = result["status"]
    if link.get("encounter"):
        observation["encounter"] = {"reference": link["encounter"]}
    if link.get("performer"):
        observation["performer"] = [link["performer"]]
    observation["derivedFrom"] = [{"reference": r} for r in
                                  (own_url, weight["fullUrl"], height["fullUrl"])]
    return {"fullUrl": f"urn:uuid:{new_uuid()}", "resource": observation}


def _bmi(builder, measures):
    link, issues = builder.link, builder.issues
    weights = [m for m in measures if m["key"] == "weight" and m["canon"] is not None]
    heights = [m for m in measures if m["key"] == "height" and m["canon"] is not None]
    if len(weights) != 1 or len(heights) != 1:
        if len(weights) + len(heights) == 1:
            absent = "body height" if weights else "body weight"
            issues.append(("warning", "incomplete", f"BMI not computed: {absent} is missing.",
                           "Parameters"))
        elif len(weights) > 1 or len(heights) > 1:
            issues.append(("warning", "business-rule", ("BMI not computed: it needs exactly "
                           "one weight and one height in this request."), "Parameters"))
        return None
    weight, height = weights[0], heights[0]
    bmi = weight["canon"] / (height["canon"] / 100) ** 2
    rounded = plain(math.floor(bmi * 10 + 0.5) / 10)
    if bmi <= 0 or bmi > 100:
        issues.append(("error", "value", (f"Computed BMI {text_of(rounded)} is not plausible; "
                       "check weight and height."), "Parameters"))
        raise Failed(issues)
    later = weight if weight["at"][0] >= height["at"][0] else height
    if abs(weight["at"][0] - height["at"][0]) > 30 * DAY:
        issues.append(("warning", "business-rule", ("BMI was computed from a weight and a "
                       "height measured more than 30 days apart."), "Parameters"))
    age = link.get("age")
    found = adult_bmi_class(bmi) if age is not None and age >= 18 else None
    if age is None:
        issues.append(("information", "informational", ("BMI recorded without a WHO adult "
                       "class: age is unknown (pass 'ageYears' or a full Patient.birthDate)."),
                       "Parameters"))
    elif not found:
        issues.append(("information", "informational", ("BMI recorded without a WHO adult "
                       "class: the patient is under 18; classify growth with POST "
                       "/fhir/Observation/$evaluate-growth."), "Parameters"))
    classified = {}
    if found:
        concept = {"coding": [{"system": _system(builder.base, "who-adult-bmi-class"),
                               "code": found["code"]}]}
        classified = {
            "interpretation": [{"coding": [{"system": INTERPRETATION,
                                            "code": found["interp"]}]}],
            "component": [{"code": {"coding": [{
                "system": _system(builder.base, "growth-metric"), "code": "status",
                "display": "WHO adult BMI class"}]}, "valueCodeableConcept": concept}],
        }
    suffix = f" WHO adult BMI classification (>= 18 years). {NOTE}" if found else ""
    return {"fullUrl": f"urn:uuid:{builder.new_uuid()}", "resource": {
        "resourceType": "Observation",
        "status": "final",
        "category": [
            {"coding": [{"system": OBS_CATEGORY, "code": "vital-signs"}]},
            {"coding": [{"system": _system(builder.base, "ncp-step"),
                         "code": "nutrition-assessment"}]},
            {"coding": [{"system": _system(builder.base, "ncp-assessment-domain"),
                         "code": "AD", "display": DOMAINS["AD"]}]},
        ],
        "code": {"coding": [{"system": LOINC, "code": "39156-5",
                             "display": "Body mass index (BMI)"}]},
        "subject": {"reference": link["patient"]},
        "encounter": {"reference": link["encounter"]},
        "effectiveDateTime": later["effective"],
        **({"performer": [link["performer"]]} if link.get("performer") else {}),
        "valueQuantity": {"value": rounded, "unit": "kg/m2", "system": UCUM,
                          "code": "kg/m2"},
        **classified,
        "derivedFrom": [{"reference": weight["fullUrl"]}, {"reference": height["fullUrl"]}],
        "note": [{"text": f"Calculated from body weight and body height.{suffix}"}],
    }}


def _outside_window(measures, window, now_ms):
    """Labels of measures dated outside the encounter."""
    if "start" not in window:
        return []
    start, _start_precision = window["start"]
    outside = []
    for m in measures:
        at, precision = m["at"]
        low = start if precision == "instant" else start // DAY * DAY
        if "end" in window:
            end, end_precision = window["end"]
            high = end + (0 if end_precision == "instant" else DAY)
        else:
            high = now_ms + DAY
        if at < low or at > high:
            outside.append(m["label"])
    return outside


def _parameters(body):
    if not isinstance(body, dict) or body.get("resourceType") != "Parameters":
        raise Refused('Body must be a FHIR Parameters resource (resourceType: "Parameters").')
    return read_all(body.get("parameter"))


def assess(body, base, now, nfpe_ref=None, nfpe_error=None, new_uuid=uuid.uuid4):
    p = _parameters(body)
    builder = Builder(base, now, {}, new_uuid)
    issues, link = builder.issues, builder.link
    patient_entry, encounter_entry = _identify(p, builder)
    _context(p, builder, encounter_entry)

    parts = p.all("observation")
    if len(parts) > 100:
        issues.append(("error", "too-long", "At most 100 observation parts per request.",
                       "Parameters"))
    else:
        for i, part in enumerate(parts):
            builder.from_part(part, f"Parameters.parameter[observation:{i}]")
    measures = builder.measures[:]

    responses = p.all("questionnaireResponse")
    response_entries, derived = [], []
    if len(responses) > 10:
        issues.append(("error", "too-long",
                       "At most 10 questionnaireResponse parts per request.", "Parameters"))
    else:
        for i, response in enumerate(responses):
            own_url = f"urn:uuid:{new_uuid()}"
            result = questionnaire.process(builder, response, i, own_url)
            if not result:
                continue
            response_entries.append({"fullUrl": own_url, "resource": result["resource"]})
            measures.extend(result["measures"])
            if result["form"] == "nutrition-screening":
                must = _must(builder, result, own_url, now, new_uuid)
                if must:
                    derived.append(must)
    if _has_errors(issues):
        raise Failed(issues)

    nfpe_entry = None
    if p.first("interpretNfpe") is True:
        nfpe_entry = nfpe_interpretation.interpretation(builder, measures, p, nfpe_ref,
                                                        nfpe_error)
    elif "interpretNfpe" in p and p.first("interpretNfpe") is not False:
        issues.append(("error", "value", "interpretNfpe must be true or false.",
                       "Parameters.parameter[interpretNfpe]"))
        raise Failed(issues)

    bmi_entry = _bmi(builder, measures)

    def info(message):
        issues.append(("information", "informational", message, "Parameters"))

    covered = {m["area"] for m in builder.measures}
    for area in AREAS:
        if area not in covered:
            info(f"No {area} data supplied.")
    outside = _outside_window(builder.measures, link.get("window", {}), builder.now_ms)
    if outside:
        issues.append(("warning", "business-rule",
                       (f"{len(outside)} observation(s) have effective times outside the "
                       f"encounter period ({', '.join(dict.fromkeys(outside))}). Results "
                       "obtained earlier are fine; check the timestamps."), "Parameters"))
    if not measures and not derived and not response_entries:
        issues.append(("warning", "incomplete", ("No observations or questionnaire responses "
                       "were supplied: the Bundle holds only the patient and encounter."),
                       "Parameters"))

    entries = [e for e in (patient_entry, encounter_entry) if e]
    entries += response_entries
    entries += [{"fullUrl": m["fullUrl"], "resource": m["resource"]} for m in measures]
    entries += [e for e in (bmi_entry,) if e] + derived + [e for e in (nfpe_entry,) if e]
    if issues:
        entries.append({"fullUrl": f"urn:uuid:{new_uuid()}", "resource": _outcome(issues)})
    return {"resourceType": "Bundle", "type": "collection", "timestamp": now,
            "entry": entries}


def validate_response(body, base, now):
    response = _parameters(body).first("resource")
    if not isinstance(response, dict):
        raise Failed([("error", "required",
                       "Parameter 'resource' (a QuestionnaireResponse) is required.", None)])
    builder = Builder(base, now, {})
    questionnaire.process(builder, response, 0, "urn:uuid:validate")
    issues = builder.issues
    if not issues:
        issues.append(("information", "informational", "No issues found.", None))
    elif not _has_errors(issues):
        issues.insert(0, ("information", "informational", "No errors found.", None))
    return _outcome(issues)
