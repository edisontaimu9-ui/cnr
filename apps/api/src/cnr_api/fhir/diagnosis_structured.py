"""The live $diagnose (old src/fhirDiagnosis.js): the base operation plus structure. Pure.

Adds the pes-statement extension, evidence Observations, extra coding, encounter,
recorder, asserter and Provenance. Extra codes are carried as given, not checked.
tests/fixtures/fhir_diagnose_structured.json holds the old API's answers.
"""

import re
import uuid

from cnr_api.careplan.pes import DEFAULT_EDITION
from cnr_api.fhir.diagnosis import HL7, diagnose
from cnr_api.fhir.growth import text_of
from cnr_api.fhir.intervention import RefusedAll, parse_time
from cnr_api.fhir.observations import Parts, build_observations, read_all
from cnr_api.fhir.screening import _text

_REF = r"(https?://\S+/)?{}/[A-Za-z0-9\-.]{{1,64}}"
_URN = r"urn:uuid:[0-9a-fA-F-]{36}"
REF_ENCOUNTER = re.compile(f"{_REF.format('Encounter')}|{_URN}")
REF_OBSERVATION = re.compile(f"{_REF.format('Observation')}|{_URN}")
REF_ANY = re.compile(f"{_REF.format('[A-Za-z]+')}|{_URN}")
SYSTEM_URI = re.compile(r"(https?://|urn:)\S{1,200}")
OWN_PARTS = ("etiologyItem", "signItem", "additionalCoding")


def _party(value):
    text = _text(value)
    if not text:
        return None
    return {"reference": text} if REF_ANY.fullmatch(text) else {"display": text[:200]}


def _coding(part, label):
    """(coding or None, error or None) from `system` + `code` (+ `display`)."""
    system, code, display = (_text(part.first(n)) for n in ("system", "code", "display"))
    if not system and not code:
        return None, None
    if not system or not code:
        return None, f"{label}: a coding needs both 'system' and 'code'."
    if not SYSTEM_URI.fullmatch(system):
        return None, f'{label}: system "{system[:80]}" must be a URI (http(s):// or urn:).'
    if len(code) > 64:
        return None, f"{label}: code is longer than 64 characters."
    return {"system": system, "code": code, **({"display": display} if display else {})}, None


def _describe(observation):
    """Short text for a sign that was given only as a measurement."""
    code = observation["code"]
    first = code["coding"][0]
    name = code.get("text") or first.get("display") or first.get("code")
    if "valueQuantity" in observation:
        q = observation["valueQuantity"]
        return f"{name}: {text_of(q['value'])} {q.get('unit', '')}".strip()
    if "valueInteger" in observation:
        return f"{name}: {observation['valueInteger']}"
    if "valueBoolean" in observation:
        return f"{name}: {'present' if observation['valueBoolean'] else 'absent'}"
    if "valueCodeableConcept" in observation:
        coded = observation["valueCodeableConcept"]["coding"][0]
        return f"{name}: {coded.get('display') or coded.get('code')}"
    if "valueString" in observation:
        return f"{name}: {observation['valueString']}"
    return name


def _concept(item):
    coding = {"coding": [item["coding"]]} if item.get("coding") else {}
    return {"text": item["text"], **coding}


def _plan(part, label, context, errors, new_uuid):
    """Everything one diagnosis carries beyond what the base operation reads."""
    base, now, link = context
    d = read_all(part)
    plan = {"etiology": [], "signs": [], "coding": [], "observations": [],
            "evidence": [t for t in map(_text, d.all("evidence")) if t]}

    recorded = _text(d.first("recordedDate"))
    if recorded is not None:
        at = parse_time(recorded)
        if not at:
            errors.append(f'{label}.recordedDate "{recorded}" is not a valid FHIR date or '
                          "dateTime (a time of day needs a timezone).")
        elif at[0] > parse_time(now)[0] + (5 * 60000 if at[1] == "instant" else 86400000):
            errors.append(f"{label}.recordedDate {recorded} is in the future.")

    plan["etiology"] = [{"text": t} for t in map(_text, d.all("etiology")) if t]
    plan["signs"] = [{"text": t} for t in map(_text, d.all("signsSymptoms")) if t]
    plan["plain_etiology"], plan["plain_signs"] = len(plan["etiology"]), len(plan["signs"])

    for j, item in enumerate(d.all("etiologyItem")):
        where = f"{label}.etiologyItem[{j}]"
        if not isinstance(item, Parts):
            errors.append(f"{where} must be a part with nested parts (text, ...).")
            continue
        text = _text(item.first("text"))
        if not text:
            errors.append(f"{where}.text is required.")
            continue
        coding, problem = _coding(item, where)
        if problem:
            errors.append(problem)
            continue
        plan["etiology"].append({"text": text, "coding": coding})

    readers = []
    for j, item in enumerate(d.all("signItem")):
        where = f"{label}.signItem[{j}]"
        if not isinstance(item, Parts):
            errors.append(f"{where} must be a part with nested parts "
                          "(text, observation, evidence, ...).")
            continue
        coding, problem = _coding(item, where)
        if problem:
            errors.append(problem)
            continue
        observations = item.all("observation")
        references = [t for t in map(_text, item.all("evidence")) if t]
        if len(observations) > 1:
            errors.append(f"{where} has more than one 'observation'; add another signItem "
                          "for each measurement.")
            continue
        wrong = next((r for r in references if not REF_OBSERVATION.fullmatch(r)), None)
        if wrong:
            errors.append(f'{where}.evidence "{wrong[:80]}" must be an Observation reference '
                          '("Observation/123" or a urn:uuid).')
            continue
        text = _text(item.first("text"))
        if not text and not observations:
            errors.append(f"{where} needs 'text' or an inline 'observation' (text is required "
                          "when pointing at an existing Observation).")
            continue
        plan["signs"].append({"text": text, "coding": coding, "refs": references,
                              "observation": len(readers) if observations else None})
        if observations:
            readers.append((observations[0], f"{where}.observation"))

    if readers:
        entries, issues = build_observations(base, now, link, readers, new_uuid)
        failed = [f"{path}: {message}" for severity, _, message, path in issues
                  if severity == "error"]
        if failed:
            errors.extend(failed)
        else:
            plan["observations"] = entries
            for sign in plan["signs"]:
                if sign.get("observation") is not None:
                    entry = entries[sign["observation"]]
                    sign["refs"] = [entry["fullUrl"], *sign["refs"]]
                    sign["text"] = sign["text"] or _describe(entry["resource"])

    for j, item in enumerate(d.all("additionalCoding")):
        where = f"{label}.additionalCoding[{j}]"
        if not isinstance(item, Parts):
            errors.append(f"{where} must be a part with nested parts (system, code, display).")
            continue
        coding, problem = _coding(item, where)
        if problem:
            errors.append(problem)
        elif not coding:
            errors.append(f"{where} needs 'system' and 'code'.")
        else:
            plan["coding"].append(coding)
    return plan


def _enrich(entry, plan, base, shared):
    condition = entry["resource"]
    statement = condition["note"][0]["text"]
    condition.update(shared)
    if plan["coding"]:
        code = condition["code"]
        condition["code"] = {**code, "coding": [*code.get("coding", []), *plan["coding"]]}
    # Base evidence is in the same order as the signs: plain ones first, then items.
    for evidence, sign in zip(condition["evidence"], plan["signs"], strict=False):
        if sign.get("coding"):
            evidence["code"] = [{**evidence["code"][0], "coding": [sign["coding"]]}]
        if sign.get("refs"):
            evidence["detail"] = [{"reference": r} for r in sign["refs"]]
    components = [
        {"url": "statement", "valueString": statement},
        {"url": "problem", "valueCodeableConcept": condition["code"]},
        *({"url": "etiology", "valueCodeableConcept": _concept(x)} for x in plan["etiology"]),
        *({"url": "signSymptom", "extension": [
            {"url": "description", "valueCodeableConcept": _concept(x)},
            *({"url": "evidence", "valueReference": {"reference": r}}
              for r in x.get("refs", [])),
        ]} for x in plan["signs"]),
    ]
    condition["extension"].append(
        {"url": f"{base}/fhir/StructureDefinition/pes-statement", "extension": components})


def _provenance(entry, plan, author, sources, now, new_uuid):
    built = [o["fullUrl"] for o in plan["observations"]]
    referenced = [*plan["evidence"], *(r for s in plan["signs"] for r in s.get("refs", [])
                                       if r not in built)]
    entity = [
        *({"role": "source", "what": {"reference": r}} for r in dict.fromkeys(referenced)),
        *({"role": "source", "what": {"display": s}} for s in sources),
    ]
    return {"fullUrl": f"urn:uuid:{new_uuid()}", "resource": {
        "resourceType": "Provenance",
        "target": [{"reference": r} for r in (entry["fullUrl"], *built)],
        "recorded": now,
        "activity": {"coding": [{"system": f"{HL7}/v3-DataOperation", "code": "CREATE",
                                 "display": "create"}]},
        "agent": [{"type": {"coding": [{"system": f"{HL7}/provenance-participant-type",
                                        "code": "author", "display": "Author"}]},
                   "who": author}],
        **({"entity": entity} if entity else {}),
    }}


def diagnose_structured(body, base, now, terms=None, terms_error=None,
                        edition=DEFAULT_EDITION, new_uuid=uuid.uuid4):
    def plain_diagnose(request):
        return diagnose(request, base, now, terms, terms_error, edition, new_uuid)

    if not isinstance(body, dict) or body.get("resourceType") != "Parameters":
        return plain_diagnose(body)
    parameters = body.get("parameter")
    parameters = parameters if isinstance(parameters, list) else []
    p = read_all(parameters)
    subject = _text(p.first("subject"))
    raw = [x for x in parameters if isinstance(x, dict) and x.get("name") == "diagnosis"]
    # Anything the base operation rejects for these reasons keeps its own message.
    if not subject or not 1 <= len(raw) <= 20 \
            or any(not isinstance(x.get("part"), list) for x in raw):
        return plain_diagnose(body)

    errors = []
    encounter = _text(p.first("encounter"))
    if encounter and not REF_ENCOUNTER.fullmatch(encounter):
        errors.append("'encounter' must be an Encounter reference such as \"Encounter/456\" "
                      f'(got "{encounter[:80]}").')
    author = _party(p.first("author"))
    sources = [t for t in map(_text, p.all("source")) if t]
    if sources and not author:
        errors.append("'source' needs an 'author': provenance records who recorded the "
                      "diagnosis from which sources.")
    asserter = _party(p.first("asserter"))
    effective = _text(p.first("effectiveDateTime"))
    if effective and not parse_time(effective):
        errors.append(f'effectiveDateTime "{effective}" is not a valid FHIR date or dateTime.')

    link = {"patient": subject, "encounter": encounter, "performer": author,
            "effective": effective}
    plans, rewritten = [], []
    for parameter in parameters:
        if not isinstance(parameter, dict) or parameter.get("name") != "diagnosis":
            rewritten.append(parameter)
            continue
        plan = _plan(parameter["part"], f"diagnosis[{len(plans)}]", (base, now, link), errors,
                     new_uuid)
        plans.append(plan)
        # What the base operation sees: the plain parts plus one string per structured item.
        rewritten.append({**parameter, "part": [
            *(x for x in parameter["part"]
              if not isinstance(x, dict) or x.get("name") not in OWN_PARTS),
            *({"name": "etiology", "valueString": x["text"]}
              for x in plan["etiology"][plan["plain_etiology"]:]),
            *({"name": "signsSymptoms", "valueString": x["text"]}
              for x in plan["signs"][plan["plain_signs"]:] if x["text"]),
        ]})
    if errors:
        raise RefusedAll(errors)

    bundle = plain_diagnose({**body, "parameter": rewritten})
    shared = {key: value for key, value in (
        ("encounter", {"reference": encounter} if encounter else None),
        ("recorder", author), ("asserter", asserter)) if value}
    extra = []
    for entry, plan in zip(bundle["entry"], plans, strict=True):
        _enrich(entry, plan, base, shared)
        extra.extend(plan["observations"])
        if author:
            extra.append(_provenance(entry, plan, author, sources, now, new_uuid))
    bundle["entry"].extend(extra)
    return bundle
