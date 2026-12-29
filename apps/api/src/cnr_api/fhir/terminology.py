"""ConceptMaps and POST /fhir/ConceptMap/$translate, ported from src/fhirGovernance.js. Pure.

tests/fixtures/fhir_translate.json holds the old API's answers.
"""

import re

from cnr_api.fhir.growth import LOINC, LOINC_CODES, Refused
from cnr_api.fhir.observations import ITEMS, read_all
from cnr_api.fhir.screening import _system, _text

HL7 = "http://terminology.hl7.org/CodeSystem"
NO_ROLE = "HL7 practitioner-role has no equivalent code; kept as the Chakudya code."
RELATED = ("Best-effort; the Chakudya status in the Observation component is the "
           "fidelity-preserving value.")


def _match(code, display, target_code, target_display):
    return {"code": code, "display": display, "target": [
        {"code": target_code, "display": target_display, "equivalence": "equivalent"}]}


def _items(base):
    mapped = [_match(key, d["display"], d["loinc"], d["display"])
              for key, d in ITEMS.items() if d.get("loinc")]
    unmatched = [{"code": key, "display": d["display"], "target": [{
        "equivalence": "unmatched", "comment": "No LOINC code is claimed for this item."}]}
        for key, d in ITEMS.items() if not d.get("loinc")]
    description = ("Registered assessment items (anthropometry, laboratory, clinical, dietary) "
                   "to LOINC. Items without a LOINC code are listed as unmatched rather than "
                   "guessed.")
    return (_system(base, "assessment-item"), LOINC, "Chakudya assessment items to LOINC",
            description, mapped + unmatched)


def _growth(base):
    description = ("Fenton preterm growth metrics to LOINC, as used on the Observation.code "
                   "of the growth operations.")
    return (_system(base, "growth-metric"), LOINC, "Chakudya growth metrics to LOINC",
            description,
            [_match(key, v["display"], v["code"], v["display"])
             for key, v in LOINC_CODES.items()])


def _roles(base):
    same = [("physician", "Physician", "doctor", "Doctor"), ("nurse", "Nurse", "nurse", "Nurse"),
            ("pharmacist", "Pharmacist", "pharmacist", "Pharmacist")]
    none = [("dietitian", "Dietitian"), ("nutritionist", "Nutritionist"),
            ("nutrition-assistant", "Nutrition assistant"),
            ("clinical-officer", "Clinical officer"),
            ("speech-language-therapist", "Speech and language therapist"),
            ("physiotherapist", "Physiotherapist"),
            ("occupational-therapist", "Occupational therapist"),
            ("psychologist", "Psychologist"), ("social-worker", "Social worker"),
            ("diabetes-educator", "Diabetes educator"),
            ("community-health-worker", "Community health worker"), ("other", "Other team role")]
    elements = [_match(*row) for row in same]
    elements += [{"code": code, "display": display,
                  "target": [{"equivalence": "unmatched", "comment": NO_ROLE}]}
                 for code, display in none]
    description = ("Care team roles to the small HL7 practitioner-role code system. Only true "
                   "equivalents are mapped.")
    return (_system(base, "ncp-care-role"), f"{HL7}/practitioner-role",
            "Chakudya care roles to HL7 practitioner-role", description, elements)


def _interpretation(base):
    pairs = (("small", "L", "Low"), ("appropriate", "N", "Normal"), ("large", "H", "High"),
             ("normal", "N", "Normal"), ("severe thinness", "LL", "Critical low"),
             ("thinness", "L", "Low"), ("overweight", "H", "High"),
             ("obesity", "HH", "Critical high"))
    elements = [{"code": code, "target": [{"code": target, "display": display,
                 "equivalence": "relatedto", "comment": RELATED}]}
                for code, target, display in pairs]
    description = ("Growth status to the v3 ObservationInterpretation code that the growth "
                   "Observations carry in Observation.interpretation. The mapping is "
                   "related-to, not equivalent.")
    return (_system(base, "growth-status"), f"{HL7}/v3-ObservationInterpretation",
            "Chakudya growth status to v3 ObservationInterpretation", description, elements)


MAPS = {
    "assessment-item-to-loinc": _items,
    "growth-metric-to-loinc": _growth,
    "ncp-care-role-to-practitioner-role": _roles,
    "growth-status-to-interpretation": _interpretation,
}


def concept_map(base, name):
    """One ConceptMap resource, or None."""
    if name not in MAPS:
        return None
    source, target, title, description, elements = MAPS[name](base)
    return {
        "resourceType": "ConceptMap", "id": name, "url": f"{base}/fhir/ConceptMap/{name}",
        "version": "1",
        "name": re.sub(r"(^|-)([a-z0-9])", lambda m: m[2].upper(), name), "title": title,
        "status": "active", "date": "2026-10-11", "publisher": "Chakudya Nutrition Registry",
        "description": description, "sourceUri": source, "targetUri": target,
        "group": [{"source": source, "target": target, "element": elements}]}


def translate(body, base):
    if not isinstance(body, dict) or body.get("resourceType") != "Parameters":
        raise Refused('Body must be a FHIR Parameters resource (resourceType: "Parameters").')
    p = read_all(body.get("parameter"))
    code, system = _text(p.first("code")), _text(p.first("system"))
    wanted = p.first("targetSystem")
    wanted = _text(p.first("targetsystem") if wanted is None else wanted)
    url = _text(p.first("url"))
    name = url.split("/")[-1] if url else _text(p.first("map"))
    if not code or not system:
        raise Refused("'code' and 'system' are required.")
    if name and name not in MAPS:
        raise Refused(f'Unknown ConceptMap "{name}". Known: {", ".join(MAPS)}.', 404,
                      "not-found")
    matches = []
    for one in [name] if name else MAPS:
        found = concept_map(base, one)
        group = found["group"][0]
        if group["source"] != system or (wanted and group["target"] != wanted):
            continue
        element = next((e for e in group["element"] if e["code"] == code), None)
        for t in element["target"] if element else []:
            if t["equivalence"] == "unmatched":
                continue
            coding = {"system": group["target"], "code": t["code"],
                      **({"display": t["display"]} if t.get("display") else {})}
            matches.append({"name": "match", "part": [
                {"name": "equivalence", "valueCode": t["equivalence"]},
                {"name": "concept", "valueCoding": coding},
                {"name": "source", "valueUri": found["url"]}]})
    message = (f"{len(matches)} mapping(s) found." if matches
               else "No mapping found; nothing was guessed.")
    return {"resourceType": "Parameters", "parameter": [
        {"name": "result", "valueBoolean": bool(matches)},
        {"name": "message", "valueString": message}, *matches]}
