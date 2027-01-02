"""POST /fhir/Condition/$diagnose, ported from the old API (src/fhirNcp.js). Pure.

NCP step 2: the dietitian's PES statement, checked and shaped into FHIR Conditions.
Nothing here chooses a diagnosis.
Unlike the old API, the "malnutrition" shortcut is ICD-10 E46. The old API sent
SNOMED 44054006, which is type 2 diabetes mellitus.
tests/fixtures/fhir_diagnose.json holds the old API's answers.
"""

import uuid

from cnr_api.careplan.pes import DEFAULT_EDITION, TERM_CODE, renumbered, row_edition
from cnr_api.fhir.growth import Refused, text_of
from cnr_api.fhir.screening import _all, _system, _text, read_parameters

SNOMED = "http://snomed.info/sct"
ICD10 = "http://hl7.org/fhir/sid/icd-10"
HL7 = "http://terminology.hl7.org/CodeSystem"
DOMAINS = {
    "intake": "Nutrition intake",
    "clinical": "Nutrition clinical",
    "behavioral-environmental": "Nutrition behavioral/environmental",
}
SEVERITY = {
    "mild": ("255604002", "Mild"),
    "moderate": ("6736007", "Moderate"),
    "severe": ("24484000", "Severe"),
}
SHORTCUTS = {
    name: (system, code, display) for name, system, code, display in (
        ("malnutrition", ICD10, "E46", "Unspecified protein-energy malnutrition"),
        ("malnutrition-moderate", ICD10, "E44.0", "Moderate protein-energy malnutrition"),
        ("malnutrition-severe", ICD10, "E43", "Unspecified severe protein-energy malnutrition"),
        ("underweight", SNOMED, "248342006", "Underweight"),
        ("overweight", SNOMED, "238131007", "Overweight"),
        ("obesity", SNOMED, "414916001", "Obesity"),
    )
}


def _diagnoses(body):
    """Each `diagnosis` as its raw parts, because etiology and signs repeat."""
    out = []
    for parameter in body.get("parameter") or []:
        if isinstance(parameter, dict) and parameter.get("name") == "diagnosis":
            parts = parameter.get("part")
            out.append({"parameter": parts if isinstance(parts, list) else []})
    return out


def codes_requested(body):
    """NI/NC/NB codes with no problemSystem, to be looked up before diagnosing."""
    if not isinstance(body, dict) or not isinstance(body.get("parameter"), list):
        return []
    codes = []
    for diagnosis in _diagnoses(body):
        d = read_parameters(diagnosis["parameter"])
        code = _text(d.get("problemCode"))
        if not code or _text(d.get("problemSystem")) or not TERM_CODE.fullmatch(code):
            continue
        if code.upper() not in codes:
            codes.append(code.upper())
    return codes[:50]


def _squash(text):
    return " ".join(text.lower().split())


def _concept(system, code, **more):
    return {"coding": [{"system": system, "code": code, **more}]}


def _condition(base, now, subject, label, raw, terms, terms_error, edition):
    """One Condition, plus what makes it a duplicate and the name to report it by."""
    d = read_parameters(raw["parameter"])
    system = _text(d.get("problemSystem"))
    code = _text(d.get("problemCode"))

    term = None
    if code and not system and TERM_CODE.fullmatch(code):
        if terms_error:
            raise Refused(f"Nutrition diagnosis terminology lookup failed ({terms_error}).", 503)
        term = (terms or {}).get(code.upper())
        old = not term and renumbered(code.upper())
        if old:
            raise Refused(f"{label}.problemCode: {old}")
        if not term:
            raise Refused(f'{label}.problemCode "{code}" is not in the NCP diagnostic '
                          f"terminology ({edition} edition). "
                          "See GET /fhir/CodeSystem/ncp-diagnosis.")
        if row_edition(term) != edition:
            raise Refused(f'{label}.problemCode "{code}" is stored as NCP terminology edition '
                          f"{row_edition(term)}, but this service is configured for edition "
                          f"{edition}. It was not used.", 422)

    domain = _text(d.get("domain")) or (term or {}).get("domain")
    if domain not in DOMAINS:
        raise Refused(f"{label}.domain must be intake, clinical or behavioral-environmental.")
    if term and domain != term["domain"]:
        raise Refused(f'{label}: domain "{domain}" conflicts with {term["code"]}, '
                      f"which is a {text_of(term['domain'])} term.")

    specify = _text(d.get("problemSpecify"))
    if term and term.get("specify_required") and not specify:
        options = term.get("specify_options")
        hint = f" (e.g. {', '.join(options)})" if options else ""
        raise Refused(f'{label}: {term["code"]} "{term["term"]}" is a "(specify)" term — '
                      f"add 'problemSpecify'{hint}.")
    problem = _text(d.get("problem"))
    if not problem and term:
        problem = term["term"] + (f" ({specify})" if specify else "")
    if not problem:
        raise Refused(f"{label}.problem (the nutrition diagnosis label) is required unless "
                      "'problemCode' is an NI/NC/NB term.")

    etiology = [t for t in map(_text, _all(raw, "etiology")) if t]
    signs = [t for t in map(_text, _all(raw, "signsSymptoms")) if t]
    if not etiology:
        raise Refused(f"{label}: a PES statement needs at least one 'etiology' "
                      '(the "related to" part).')
    if not signs:
        raise Refused(f"{label}: a PES statement needs at least one 'signsSymptoms' "
                      '(the "as evidenced by" part).')
    severity = _text(d.get("severity"))
    if severity is not None and severity not in SEVERITY:
        raise Refused(f"{label}.severity must be mild, moderate or severe.")
    status = _text(d.get("verificationStatus")) or "provisional"
    if status not in ("provisional", "confirmed"):
        raise Refused(f"{label}.verificationStatus must be provisional or confirmed.")

    coding = []
    if term:
        coding.append({"system": _system(base, "ncp-diagnosis"), "version": row_edition(term),
                       "code": term["code"], "display": term["term"]})
    elif system and code:
        coding.append({"system": system, "code": code,
                       "display": _text(d.get("problemDisplay")) or problem})
    elif code in SHORTCUTS:
        found = SHORTCUTS[code]
        coding.append({"system": found[0], "code": found[1], "display": found[2]})
    elif code:
        raise Refused(f"{label}.problemCode \"{code}\" needs a 'problemSystem', or use an "
                      f"NI-/NC-/NB- code, or one of: {', '.join(SHORTCUTS)}.")

    if term:
        identity = term["code"]
    elif system and code:
        identity = f"{system}|{code}"
    else:
        identity = _squash(code or problem)

    references = [t for t in map(_text, _all(raw, "evidence")) if t]
    evidence = [{"code": [{"text": s}]} for s in signs]
    if references:
        evidence.append({"detail": [{"reference": r} for r in references]})
    notes = [{"text": f"{problem} related to {'; '.join(etiology)} "
                      f"as evidenced by {'; '.join(signs)}."}]
    if term and term.get("use_with_caution"):
        notes.append({"text": f'Terminology flags "{term["term"]}" as use with caution.'})
    extensions = [("pes-etiology", "; ".join(etiology)), ("pes-signs-symptoms", "; ".join(signs))]
    if specify:
        extensions.append(("pes-specify", specify))

    condition = {
        "resourceType": "Condition",
        "clinicalStatus": _concept(f"{HL7}/condition-clinical", "active"),
        "verificationStatus": _concept(f"{HL7}/condition-ver-status", status),
        "category": [
            _concept(f"{HL7}/condition-category", "problem-list-item"),
            _concept(_system(base, "ncp-step"), "nutrition-diagnosis"),
            _concept(_system(base, "ncp-diagnosis-domain"), domain, display=DOMAINS[domain]),
        ],
        "code": {**({"coding": coding} if coding else {}), "text": problem},
        "subject": subject,
        "recordedDate": _text(d.get("recordedDate")) or now,
        "evidence": evidence,
        "note": notes,
        "extension": [{"url": f"{base}/fhir/StructureDefinition/{name}", "valueString": value}
                      for name, value in extensions],
    }
    if severity:
        snomed, display = SEVERITY[severity]
        condition["severity"] = _concept(SNOMED, snomed, display=display)
    return condition, f"{identity}|{_squash(specify or '')}", problem


def diagnose(body, base, now, terms=None, terms_error=None, edition=DEFAULT_EDITION,
             new_uuid=uuid.uuid4):
    if not isinstance(body, dict) or body.get("resourceType") != "Parameters":
        raise Refused('Body must be a FHIR Parameters resource (resourceType: "Parameters").')
    items = body.get("parameter")
    body = {"parameter": items if isinstance(items, list) else []}
    subject = _text(read_parameters(body["parameter"]).get("subject"))
    if not subject or len(subject) > 200:
        raise Refused("Parameter 'subject' is required (e.g. valueString \"Patient/123\").")
    diagnoses = _diagnoses(body)
    if not diagnoses:
        raise Refused("At least one 'diagnosis' part is required.")
    if len(diagnoses) > 20:
        raise Refused("At most 20 diagnoses per request.")

    seen, entries = {}, []
    for index, raw in enumerate(diagnoses):
        label = f"diagnosis[{index}]"
        condition, key, problem = _condition(base, now, {"reference": subject}, label, raw,
                                             terms, terms_error, edition)
        if key in seen:
            raise Refused(f"{label} repeats diagnosis[{seen[key]}] ({problem}). Put the extra "
                          "etiology or sign on that diagnosis instead of sending the problem "
                          "twice.", 422)
        seen[key] = index
        entries.append({"fullUrl": f"urn:uuid:{new_uuid()}", "resource": condition})
    return {"resourceType": "Bundle", "type": "collection", "entry": entries}
