"""The built-in assessment forms and QuestionnaireResponse checks (old src/fhirAssessment.js)."""

import re

from cnr_api.fhir.growth import LOINC, UCUM, number, text_of
from cnr_api.fhir.intervention import parse_time
from cnr_api.fhir.observations import ITEMS, LABELS
from cnr_api.fhir.screening import _system, _text

_HL7 = "http://hl7.org/fhir/StructureDefinition"
UNIT_OPTION = f"{_HL7}/questionnaire-unitOption"
MINIMUM, MAXIMUM = f"{_HL7}/minValue", f"{_HL7}/maxValue"
STATUSES = ("in-progress", "completed", "amended", "entered-in-error", "stopped")
ANSWER_KEY = {"boolean": "valueBoolean", "decimal": "valueDecimal",
              "integer": "valueInteger", "string": "valueString",
              "quantity": "valueQuantity"}
_REQUIRED = {"key": None, "required": True}


def _group(link, text, *items):
    return {"group": link, "text": text, "items": items}


FORMS = {
    "nutrition-screening": (
        "Adult nutrition screening (MUST inputs)",
        ("The inputs of the Malnutrition Universal Screening Tool for adults. Submitting it to "
        "$nutrition-assessment records weight and height as Observations and computes the MUST "
        "score (the same calculation as POST /fhir/Observation/$screen)."),
        ({**_REQUIRED, "key": "weight"}, {**_REQUIRED, "key": "height"},
         {"linkId": "weightLossPercent3to6Months", "type": "decimal", "min": 0, "max": 100,
          "text": "Unplanned weight loss in the past 3-6 months (%; 0 if none)",
          "required": True},
         {"linkId": "acuteDiseaseNoIntake", "type": "boolean", "required": True,
          "text": "Acutely ill and there has been, or is likely to be, no nutritional intake "
                  "for more than 5 days"}),
    ),
    "nfpe": (
        "Nutrition-focused physical examination (NFPE)",
        ("Examination findings by site. Muscle and fat sites use normal / mild / moderate / "
        "severe as judged by the examiner; signs are present or absent. Chakudya records what "
        "the examiner enters and never grades a finding."),
        (_group("muscle", "Muscle", "temple-muscle", "clavicle-muscle", "shoulder-muscle",
                "scapula-muscle", "interosseous-muscle", "thigh-muscle", "calf-muscle"),
         _group("fat", "Fat", "orbital-fat", "triceps-fat", "rib-fat"),
         _group("fluid", "Fluid", "oedema", "ascites"),
         _group("micronutrient-signs", "Signs that may relate to micronutrient status",
                "pallor", "angular-stomatitis", "glossitis", "bitot-spots", "hair-changes",
                "skin-changes", "goitre")),
    ),
    "diet-history": (
        "Dietary intake summary",
        ("A summary of one 24-hour recall or a usual day: energy and nutrient intake, meals, "
        "appetite and food-group count. Quantities are per day."),
        ("energy-intake-kcal", "protein-intake-g", "fat-intake-g", "carbohydrate-intake-g",
         "fluid-intake", "meals-per-day", "food-group-count", "appetite", "dietary-notes"),
    ),
}


def _items(base, nodes):
    out = []
    for node in nodes:
        node = {"key": node} if isinstance(node, str) else node
        if "group" in node:
            out.append({"linkId": node["group"], "text": node["text"], "type": "group",
                        "item": _items(base, node["items"])})
            continue
        if "key" not in node:
            item = {"linkId": node["linkId"], "text": node["text"], "type": node["type"],
                    "required": node["required"]}
            if node["type"] == "decimal":
                item["extension"] = [{"url": MINIMUM, "valueDecimal": node["min"]},
                                     {"url": MAXIMUM, "valueDecimal": node["max"]}]
            out.append(item)
            continue
        key, spec = node["key"], ITEMS[node["key"]]
        coding = {"system": LOINC, "code": spec["loinc"], "display": spec["display"]} \
            if spec.get("loinc") else {"system": _system(base, "assessment-item"), "code": key,
                                       "display": spec["display"]}
        item = {"linkId": key, "code": [coding], "text": spec["display"],
                "required": node.get("required", False)}
        kind = spec["kind"]
        if kind == "quantity":
            item["type"] = "quantity"
            item["extension"] = [
                {"url": UNIT_OPTION, "valueCoding": {"system": UCUM, "code": unit,
                                                     "display": LABELS.get(unit, unit)}}
                for unit in spec["units"]]
        elif kind == "integer" and key == "oedema":
            item["type"] = "choice"
            item["answerOption"] = [{"valueInteger": v} for v in range(4)]
        elif kind == "integer":
            item["type"] = "integer"
            item["extension"] = [{"url": MINIMUM, "valueInteger": spec["min"]},
                                 {"url": MAXIMUM, "valueInteger": spec["max"]}]
        elif kind == "coded":
            item["type"] = "choice"
            item["answerOption"] = [
                {"valueCoding": {"system": _system(base, spec["codeSystem"]),
                                 "code": o["code"], "display": o["display"]}}
                for o in spec["options"]]
        else:
            item["type"] = kind
        out.append(item)
    return out


def resource(base, form):
    if form not in FORMS:
        return None
    title, description, nodes = FORMS[form]
    return {
        "resourceType": "Questionnaire",
        "id": form,
        "url": f"{base}/fhir/Questionnaire/{form}",
        "version": "1",
        "name": re.sub(r"(^|-)([a-z0-9])", lambda m: m.group(2).upper(), form),
        "title": title,
        "status": "active",
        "date": "2026-10-11",
        "publisher": "Chakudya Nutrition Registry",
        "description": description,
        "subjectType": ["Patient"],
        "item": _items(base, nodes),
    }


def search_bundle(base):
    return {"resourceType": "Bundle", "type": "searchset", "total": len(FORMS),
            "entry": [{"fullUrl": f"{base}/fhir/Questionnaire/{form}",
                       "resource": resource(base, form)} for form in FORMS]}


def _builtin(canonical, base):
    url = canonical.split("|")[0]
    return next((f for f in FORMS
                 if url in (f"{base}/fhir/Questionnaire/{f}", f"Questionnaire/{f}")), None)


def present(value):
    """What the old API treated as truthy: empty lists and objects count."""
    return value not in (None, False, 0, "")


def refers_to(reference, link, kind):
    if reference == link.get(kind):
        return True
    own = link.get(f"{kind}_id")
    return bool(own) and reference == f"{kind.title()}/{own}"


def _required_ids(items):
    for item in items:
        if item["type"] == "group":
            yield from _required_ids(item["item"])
        elif item.get("required"):
            yield item["linkId"]


def process(builder, response, index, own_url):
    """Check one QuestionnaireResponse and extract a built-in form's Observations.

    Returns None when it is unusable, with the reasons in builder.issues.
    """
    base, link, issues = builder.base, builder.link, builder.issues
    path = f"Parameters.parameter[questionnaireResponse:{index}]"

    def report(code, message, where=path, severity="error"):
        issues.append((severity, code, message, where))

    def failed_since(start):
        return any(issue[0] == "error" for issue in issues[start:])

    before = len(issues)
    if not isinstance(response, dict) \
            or response.get("resourceType") != "QuestionnaireResponse":
        report("invalid", "questionnaireResponse must be a QuestionnaireResponse resource.")
        return None
    status = response.get("status")
    if status not in STATUSES:
        report("required", f"QuestionnaireResponse.status is required: {' | '.join(STATUSES)}.",
               f"{path}.status")
    elif status == "entered-in-error":
        report("business-rule", "QuestionnaireResponse.status is entered-in-error; it cannot "
                                "be used for an assessment.", f"{path}.status")
    canonical = _text(response.get("questionnaire"))
    if not canonical:
        report("required", "QuestionnaireResponse.questionnaire (the form's canonical URL) is "
                           "required.", f"{path}.questionnaire")

    authored = builder.default
    if "authored" in response:
        sent = response["authored"]
        at = parse_time(sent)
        if not at or at[1] != "instant":
            report("invalid", f'QuestionnaireResponse.authored "{text_of(sent)}" must be a '
                              "full dateTime with timezone.", f"{path}.authored")
        elif at[0] > builder.now_ms + 5 * 60000:
            report("value", "QuestionnaireResponse.authored is in the future.",
                   f"{path}.authored")
        elif link.get("born") is not None and at[0] < link["born"]:
            report("value", "QuestionnaireResponse.authored is before the patient's birth "
                            "date.", f"{path}.authored")
        else:
            authored = sent
    for kind, noun in (("patient", "subject"), ("encounter", "encounter")):
        holder = response.get(noun)
        if isinstance(holder, dict) and "reference" in holder and link.get(kind) \
                and not refers_to(holder["reference"], link, kind):
            report("business-rule",
                   f'QuestionnaireResponse.{noun} "{text_of(holder["reference"])}" is not the '
                   f"assessment {kind}.", f"{path}.{noun}")

    form = _builtin(canonical, base) if canonical else None
    definition = resource(base, form) if form else None
    if canonical and not definition:
        report("business-rule",
               f"Questionnaire {response['questionnaire']} is not one of this API's forms "
               f"({', '.join(FORMS)}); answers are checked structurally only and no "
               "observations are extracted.", f"{path}.questionnaire", "warning")

    final = status in ("completed", "amended")
    observation_status = "final" if final else "preliminary"
    answers, measures = {}, []

    def walk(items, defined, where):
        if not isinstance(items, list):
            report("invalid", "item must be an array.", where)
            return
        seen = set()
        for i, item in enumerate(items):
            here = f"{where}.item[{i}]"
            name = item.get("linkId") if isinstance(item, dict) else None
            if not isinstance(name, str) or not name:
                report("required", "Every item needs a linkId.", here)
                continue
            if name in seen:
                report("duplicate", f'linkId "{name}" appears twice at this level (repeating '
                                    "items are not supported).", here)
                continue
            seen.add(name)
            wanted = None
            if defined is not None:
                wanted = next((x for x in defined if x["linkId"] == name), None)
                if not wanted:
                    report("invalid", f'linkId "{name}" is not defined in Questionnaire '
                                      f"{form} at this level.", here)
                    continue
            if wanted and wanted["type"] == "group":
                if "answer" in item:
                    report("invalid", f'"{name}" is a group and cannot have answers.', here)
                if "item" in item:
                    walk(item["item"], wanted["item"], here)
                continue
            if "item" in item:
                report("not-supported",
                       f'Items nested under an answer ("{name}") are not supported.', here)
                continue
            given = item.get("answer")
            given = [] if given is None else given
            if not isinstance(given, list):
                report("invalid", "answer must be an array.", here)
                continue
            if not given:
                continue
            if len(given) > 1:
                report("not-supported", f'"{name}" has {len(given)} answers; repeating '
                                        "answers are not supported.", here)
                continue
            answer, spot = given[0], f"{here}.answer[0]"
            keys = [k for k in answer if k.startswith("value")] \
                if isinstance(answer, dict) else []
            if len(keys) != 1:
                report("invalid", f'"{name}": each answer needs exactly one value[x].', spot)
                continue
            field, value = keys[0], answer[keys[0]]
            if wanted:
                kind = wanted["type"]
                fits = field in ("valueCoding", "valueInteger") if kind == "choice" \
                    else field == ANSWER_KEY.get(kind)
                if not fits:
                    report("value", f'"{name}" is a {kind} item; got {field}.', spot)
                    continue
                if kind in ("decimal", "integer"):
                    limits = {e["url"]: e.get("valueDecimal", e.get("valueInteger"))
                              for e in wanted.get("extension", [])}
                    low, high = limits.get(MINIMUM), limits.get(MAXIMUM)
                    if number(value) is None or (low is not None and value < low) \
                            or (high is not None and value > high):
                        report("value", f'"{name}" must be a number from {text_of(low)} to '
                                        f"{text_of(high)}.", spot)
                        continue
                if kind == "string" and (not _text(value) or len(value) > 1000):
                    report("value", f'"{name}" must be text of 1-1000 characters.', spot)
                    continue
            raw = answer.get("valueCoding", value)
            answers[name] = raw
            if wanted and name in ITEMS:
                measure = builder.build(
                    {"key": name, "custom": None, "area": None, "has_value": True,
                     "raw": raw, "low": None, "high": None, "flag": None, "absent": None,
                     "note": None, "effective": authored, "derived": own_url,
                     "status": observation_status}, spot)
                if measure:
                    measures.append(measure)

    if "item" in response:
        walk(response["item"], definition["item"] if definition else None, path)

    if definition:
        missing = [i for i in _required_ids(definition["item"]) if i not in answers]
        if missing:
            note = " (status is completed)" if final else ""
            report("required", f"Required items not answered: {', '.join(missing)}{note}.",
                   severity="error" if final else "warning")
        if final and not answers:
            report("business-rule",
                   "QuestionnaireResponse is completed but has no answers.",
                   severity="warning")

    if failed_since(before):
        return None
    author = response.get("author")
    author = author if present(author) else link.get("performer")
    out = {
        "resourceType": "QuestionnaireResponse",
        "questionnaire": response["questionnaire"],
        "status": status,
        **({"subject": {"reference": link["patient"]}} if link.get("patient") else {}),
        **({"encounter": {"reference": link["encounter"]}} if link.get("encounter") else {}),
        "authored": authored,
        **({"author": author} if author else {}),
        **({"item": response["item"]} if present(response.get("item")) else {}),
    }
    return {"resource": out, "form": form, "measures": measures, "answers": answers,
            "status": observation_status, "authored": authored}
