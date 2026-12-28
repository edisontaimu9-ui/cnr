"""Validated FHIR Observations from `observation` parts (old src/fhirAssessment.js).

measurements.json is the measurement registry: units map each accepted unit to its
factor into the first (canonical) one; min and max are data-entry limits in that unit,
not clinical reference ranges. Units are never guessed.
"""

import json
import math
import uuid
from pathlib import Path

from cnr_api.fhir.assessment import DOMAINS
from cnr_api.fhir.growth import LOINC, UCUM, number, plain, text_of
from cnr_api.fhir.intervention import parse_time
from cnr_api.fhir.screening import INTERPRETATION, OBS_CATEGORY, _system, _text

ITEMS = json.loads((Path(__file__).parent / "measurements.json").read_text())
DAR_SYSTEM = "http://terminology.hl7.org/CodeSystem/data-absent-reason"
DAR_CODES = ("unknown", "asked-unknown", "not-asked", "asked-declined", "not-performed",
             "not-applicable")
FLAGS = ("N", "L", "H", "LL", "HH", "A", "AA")
AREAS = {
    "anthropometry": ("AD", "exam"),
    "biochemical": ("BD", "laboratory"),
    "clinical": ("PD", "exam"),
    "dietary": ("FH", "survey"),
    "nfpe": ("PD", "exam"),
}
SYNONYMS = {
    "kg": "kg", "g": "g", "lb": "[lb_av]", "lbs": "[lb_av]", "[lb_av]": "[lb_av]",
    "cm": "cm", "m": "m", "mm": "mm", "in": "[in_i]", "[in_i]": "[in_i]",
    "g/dl": "g/dL", "g/l": "g/L", "mg/dl": "mg/dL", "mg/l": "mg/L", "mmol/l": "mmol/L",
    "umol/l": "umol/L", "µmol/l": "umol/L", "ng/ml": "ng/mL", "ug/l": "ug/L",
    "µg/l": "ug/L", "pg/ml": "pg/mL", "pmol/l": "pmol/L", "nmol/l": "nmol/L",
    "meq/l": "meq/L", "u/l": "U/L", "%": "%", "mmhg": "mm[Hg]", "mm[hg]": "mm[Hg]",
    "/min": "/min", "bpm": "/min", "beats/min": "/min", "cel": "Cel", "°c": "Cel",
    "[degf]": "[degF]", "°f": "[degF]", "kcal/d": "kcal/d", "kcal/day": "kcal/d",
    "g/d": "g/d", "g/day": "g/d", "ml/d": "mL/d", "ml/day": "mL/d", "l/d": "L/d",
    "l/day": "L/d",
}
LABELS = {"[lb_av]": "lb", "[in_i]": "in", "mm[Hg]": "mmHg", "Cel": "°C", "[degF]": "°F"}
VALUES = ("valueQuantity", "valueCode", "valueString", "valueDecimal", "valueInteger",
          "valueBoolean", "valueDate", "valueDateTime", "valueCodeableConcept",
          "valueCoding", "valueReference", "resource")


class Parts(dict):
    """{name: every value sent}. A nested `part` list is itself a Parts."""

    def first(self, name):
        return self.get(name, [None])[0]

    def all(self, name):
        return self.get(name, [])


def read_all(items):
    out = Parts()
    for p in items if isinstance(items, list) else []:
        if not isinstance(p, dict) or not isinstance(p.get("name"), str):
            continue
        if isinstance(p.get("part"), list):
            out.setdefault(p["name"], []).append(read_all(p["part"]))
            continue
        field = next((f for f in VALUES if f in p), None)
        if field is None:
            continue
        value = p[field]
        if field == "valueReference" and isinstance(value, dict):
            value = value["reference"] if value.get("reference") is not None else value
        out.setdefault(p["name"], []).append(value)
    return out


def _label(unit):
    return LABELS.get(unit, unit)


def _quantity(value, unit):
    return {"value": plain(value), "unit": _label(unit), "system": UCUM, "code": unit}


def _unit_of(q):
    if not isinstance(q, dict) or (q.get("system") and q["system"] != UCUM):
        return None
    raw = q.get("code") or q.get("unit")
    return SYNONYMS.get(raw.strip().lower()) if isinstance(raw, str) else None


def _whole(value):
    return number(value) is not None and float(value).is_integer()


def _registry_value(base, key, spec, raw, error):
    """(value fields, unit, note) for a registry item, or None with the reason reported."""
    kind = spec["kind"]
    if kind == "quantity":
        accepted = ", ".join(map(_label, spec["units"]))
        if not isinstance(raw, dict) or number(raw.get("value")) is None:
            return error("required", f"{key} needs a Quantity with a numeric value and a unit "
                                     f"({accepted}); units are never guessed.")
        value, unit = raw["value"], _unit_of(raw)
        if unit is None:
            sent = raw.get("code") if raw.get("code") is not None else raw.get("unit")
            sent = "" if sent is None else text_of(sent)
            return error("value", f'{key} needs a recognised unit ({accepted}); got "{sent}".')
        if unit not in spec["units"]:
            return error("value", f"unit {_label(unit)} is not valid for {key} "
                                  f"(accepted: {accepted}).")
        canonical = next(iter(spec["units"]))
        if unit == "[degF]":
            converted = (value - 32) * 5 / 9
        else:
            converted = value * spec["units"][unit]
        if converted < spec["min"] or converted > spec["max"]:
            return error("value", f"{key} {text_of(value)} {_label(unit)} is outside the "
                                  f"plausible range ({text_of(spec['min'])}-"
                                  f"{text_of(spec['max'])} {_label(canonical)}); check the unit "
                                  "and the data entry.")
        if not spec.get("normalise"):
            return {"valueQuantity": _quantity(value, unit)}, unit, None
        rounded = plain(math.floor(converted * 1000 + 0.5) / 1000)
        note = None
        if unit != canonical:
            note = (f"Reported as {text_of(value)} {_label(unit)}; converted to "
                    f"{text_of(rounded)} {_label(canonical)}.")
        return {"valueQuantity": _quantity(rounded, canonical)}, canonical, note
    if kind == "integer":
        if not _whole(raw) or raw < spec["min"] or raw > spec["max"]:
            return error("value", f"{key} must be a whole number from {spec['min']} to "
                                  f"{spec['max']}.")
        return {"valueInteger": int(raw)}, None, None
    if kind == "boolean":
        if not isinstance(raw, bool):
            return error("value", f"{key} must be true (present) or false (absent).")
        return {"valueBoolean": raw}, None, None
    if kind == "coded":
        code = raw.strip() if isinstance(raw, str) else None
        if isinstance(raw, dict):
            code = raw.get("code")
            if not isinstance(code, str):
                coding = raw.get("coding")
                first = coding[0] if isinstance(coding, list) and coding else None
                code = first.get("code") if isinstance(first, dict) else None
            code = code.strip() if isinstance(code, str) else None
        option = next((o for o in spec["options"] if o["code"] == code), None)
        if not option:
            codes = ", ".join(o["code"] for o in spec["options"])
            return error("code-invalid", f"{key} must be one of: {codes}.")
        coding = {"system": _system(base, spec["codeSystem"]), "code": option["code"],
                  "display": option["display"]}
        return {"valueCodeableConcept": {"coding": [coding]}}, None, None
    text = _text(raw)
    if not text or len(text) > 1000:
        return error("value", f"{key} must be text of 1-1000 characters.")
    return {"valueString": text}, None, None


def _custom_value(label, raw, error):
    """The same for a caller-defined coding, which has no registry entry."""
    if isinstance(raw, dict) and number(raw.get("value")) is not None:
        code = raw.get("code") or raw.get("unit")
        if not isinstance(code, str) or not 1 <= len(code.strip()) <= 40 \
                or len(code.split()) != 1:
            return error("required", f"{label} needs a unit on its Quantity (a UCUM code); "
                                     "units are never guessed.")
        if raw.get("system") and raw["system"] != UCUM:
            return error("value", f"{label}: only UCUM units are accepted.")
        unit = raw["unit"] if raw.get("unit") is not None else code
        return {"valueQuantity": {"value": plain(raw["value"]), "unit": unit, "system": UCUM,
                                  "code": code.strip()}}, None, None
    if isinstance(raw, bool):
        return {"valueBoolean": raw}, None, None
    if _whole(raw):
        return {"valueInteger": int(raw)}, None, None
    if _text(raw) and len(_text(raw)) <= 1000:
        return {"valueString": _text(raw)}, None, None
    return error("value", f"{label} needs a value: a Quantity with unit, an integer, "
                          "true/false, or text.")


def _spec(part, report):
    """The fields of one `observation` part, or None with the reason reported."""
    if not isinstance(part, Parts):
        return report("invalid",
                      "observation must be a part with nested parts (code, value, ...).")
    code = _text(part.first("code"))
    if not code:
        return report("required", "observation.code is required.")
    if len(part.all("value")) > 1:
        return report("invalid", "observation has more than one 'value'.")
    spec = {"has_value": bool(part.all("value")), "raw": part.first("value"),
            "low": part.first("referenceLow"), "high": part.first("referenceHigh"),
            "flag": _text(part.first("interpretation")),
            "absent": _text(part.first("dataAbsentReason")),
            "note": _text(part.first("note")),
            "effective": _text(part.first("effectiveDateTime")),
            "area": _text(part.first("domain")), "key": code, "custom": None}
    if spec["area"] and spec["area"] not in AREAS:
        return report("code-invalid", f"observation.domain must be one of {', '.join(AREAS)}.")
    system = _text(part.first("system"))
    if system:
        display = _text(part.first("display"))
        if not display:
            return report("required", "observation.display is required with a custom "
                                      "system + code.")
        if not spec["area"]:
            return report("required", "observation.domain is required for a custom code "
                                      f"({', '.join(AREAS)}).")
        spec["custom"] = {"system": system, "code": code, "display": display}
    return spec


def _range(spec, label, definition, result, report):
    """(referenceRange, computed flag) from the lab's own limits."""
    if not definition or definition["kind"] != "quantity" or definition.get("normalise"):
        report("business-rule", f"{label}: referenceLow/referenceHigh apply only to "
                                "biochemical, clinical and dietary quantities (growth is "
                                "classified by $evaluate-growth).")
        return None, None
    if not result:
        return None, None
    fields, unit, _ = result
    bounds, ok = {}, True
    for side, name in (("low", "referenceLow"), ("high", "referenceHigh")):
        q = spec[side]
        if q is None:
            continue
        if not isinstance(q, dict) or number(q.get("value")) is None or _unit_of(q) != unit:
            report("value", f"{name} must be a Quantity in the same unit as the value "
                            f"({_label(unit)}); units are never converted for ranges.")
            ok = False
        else:
            bounds[side] = q["value"]
    if not ok:
        return None, None
    low, high = bounds.get("low"), bounds.get("high")
    if low is not None and high is not None and low > high:
        report("value", "referenceLow is above referenceHigh.")
        return None, None
    value = fields["valueQuantity"]["value"]
    computed = "N"
    if low is not None and value < low:
        computed = "L"
    elif high is not None and value > high:
        computed = "H"
    return [{side: _quantity(v, unit) for side, v in bounds.items()}], computed


def _canonical(definition, spec, result):
    """A registry quantity or integer in the canonical unit, for BMI and MUST."""
    if not result or not definition or definition["kind"] not in ("quantity", "integer"):
        return None
    if definition.get("normalise"):
        return result[0]["valueQuantity"]["value"]
    return spec["raw"]["value"] if definition["kind"] == "quantity" else spec["raw"]


class Builder:
    """The Observations of one request. Duplicates are checked across all of them."""

    def __init__(self, base, now, link, new_uuid=uuid.uuid4, issues=None):
        self.base, self.link, self.new_uuid = base, link, new_uuid
        self.now_ms = parse_time(now)[0]
        self.default = link.get("effective") or now
        self.issues = [] if issues is None else issues
        self.entries, self.measures, self.seen = [], [], set()

    def from_part(self, part, path):
        def report(code, message):
            self.issues.append(("error", code, message, path))

        spec = _spec(part, report)
        return self.build(spec, path) if spec else None

    def build(self, spec, path):
        """One measure from a spec, or None with the reasons reported."""
        base, link, issues = self.base, self.link, self.issues

        def error(code, message):
            issues.append(("error", code, message, path))

        before = len(issues)
        custom, key = spec["custom"], spec["key"]
        if custom:
            definition, area, label = None, spec["area"], custom["display"]
            code_key, coding = f"{custom['system']}|{custom['code']}", custom
        else:
            definition = ITEMS.get(key)
            if not definition:
                error("code-invalid", f'Unknown measurement "{key}". Registered codes: '
                                      f"{', '.join(ITEMS)}. For anything else pass "
                                      "system + code + display.")
                return None
            area, label, code_key = definition["area"], key, key
            if spec["area"] and spec["area"] != area:
                error("business-rule",
                      f'{key} belongs to the "{area}" area, not "{spec["area"]}".')
                return None
            coding = {"system": LOINC, "code": definition["loinc"],
                      "display": definition["display"]} if definition.get("loinc") else {
                "system": _system(base, "assessment-item"), "code": key,
                "display": definition["display"]}

        effective = spec["effective"] or self.default
        at = parse_time(effective)
        if not at:
            error("invalid", f'effectiveDateTime "{effective}" is not a valid FHIR date or '
                             "dateTime (a time of day needs a timezone, e.g. "
                             "2026-10-10T08:30:00+02:00).")
        elif at[0] > self.now_ms + (5 * 60000 if at[1] == "instant" else 86400000):
            error("value", f"effectiveDateTime {effective} is in the future.")
        if at and link.get("born") is not None and at[0] < link["born"]:
            error("value", f"effectiveDateTime {effective} is before the patient's birth date.")

        absent, result = spec["absent"], None
        if absent is not None:
            if absent not in DAR_CODES:
                error("code-invalid",
                      f"dataAbsentReason must be one of {', '.join(DAR_CODES)}.")
            if spec["has_value"]:
                error("business-rule",
                      f"{label}: give a value or a dataAbsentReason, not both.")
        elif not spec["has_value"]:
            error("required", f"{label} needs a value, or a dataAbsentReason "
                              f"({', '.join(DAR_CODES)}) if it was not obtained.")
        elif definition:
            result = _registry_value(base, key, definition, spec["raw"], error)
        else:
            result = _custom_value(label, spec["raw"], error)

        reference_range, flag = None, None
        sent = spec["flag"]
        if spec["low"] is not None or spec["high"] is not None:
            reference_range, computed = _range(spec, label, definition, result, error)
            if computed and sent is None:
                flag = computed
            elif computed and ((sent in ("L", "LL") and computed != "L")
                               or (sent in ("H", "HH") and computed != "H")
                               or (sent == "N" and computed != "N")):
                message = (f"{label}: interpretation {sent} disagrees with the value against "
                           f"the supplied reference range ({computed}); kept as supplied.")
                issues.append(("warning", "business-rule", message, path))
        if sent is not None:
            if sent in FLAGS:
                flag = sent
            else:
                error("code-invalid", f"interpretation must be one of {', '.join(FLAGS)}.")

        if at:
            if (code_key, at[0]) in self.seen:
                error("duplicate", f"{label} appears more than once for {effective}.")
            self.seen.add((code_key, at[0]))
        if any(issue[0] == "error" for issue in issues[before:]):
            return None

        domain, category = AREAS[area]
        fields, _, converted = result or ({}, None, None)
        notes = [{"text": t} for t in (spec["note"], converted) if t]
        resource = {
            "resourceType": "Observation",
            "status": spec.get("status", "final"),
            "category": [
                {"coding": [{"system": OBS_CATEGORY,
                             "code": (definition or {}).get("cat", category)}]},
                {"coding": [{"system": _system(base, "ncp-step"),
                             "code": "nutrition-assessment"}]},
                {"coding": [{"system": _system(base, "ncp-assessment-domain"), "code": domain,
                             "display": DOMAINS[domain]}]},
            ],
            "code": {"coding": [coding],
                     "text": definition["display"] if definition else label},
            **({"subject": {"reference": link["patient"]}} if link.get("patient") else {}),
            **({"encounter": {"reference": link["encounter"]}}
               if link.get("encounter") else {}),
            "effectiveDateTime": effective,
            **({"performer": [link["performer"]]} if link.get("performer") else {}),
            **fields,
            **({"dataAbsentReason": {"coding": [{"system": DAR_SYSTEM, "code": absent}]}}
               if absent is not None else {}),
            **({"interpretation": [{"coding": [{"system": INTERPRETATION, "code": flag}]}]}
               if flag else {}),
            **({"referenceRange": reference_range} if reference_range else {}),
            **({"derivedFrom": [{"reference": spec["derived"]}]} if spec.get("derived") else {}),
            **({"note": notes} if notes else {}),
        }
        entry = {"fullUrl": f"urn:uuid:{self.new_uuid()}", "resource": resource}
        measure = {**entry, "key": key if not custom else code_key, "label": label,
                   "area": area, "canon": _canonical(definition, spec, result),
                   "at": at, "effective": effective}
        self.entries.append(entry)
        self.measures.append(measure)
        return measure


def build_observations(base, now, link, readers, new_uuid=uuid.uuid4):
    """link: patient, encounter, performer, effective. readers: (part, path) pairs.

    Returns (entries, issues); issues are (severity, code, message, path).
    """
    builder = Builder(base, now, link, new_uuid)
    for part, path in readers:
        builder.from_part(part, path)
    return builder.entries, builder.issues
