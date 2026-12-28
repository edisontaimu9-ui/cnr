"""R4 structural checker and POST /fhir/$validate, ported from src/fhirGovernance.js. Pure.

r4_types.json lists each checked type's elements. This is a structural check, not the
HL7 FHIR Validator.
"""

import datetime
import json
import re
from pathlib import Path

from cnr_api.fhir.growth import Refused, text_of
from cnr_api.fhir.observations import Parts, read_all

_TABLE = json.loads((Path(__file__).parent / "r4_types.json").read_text())
COMMON, TYPES = _TABLE["common"], _TABLE["types"]

_DAY = r"\d{4}(-\d{2}(-\d{2}(T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2}))?)?)?"
_ID = r"[A-Za-z0-9\-.]{1,64}"
INSTANT = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})", re.ASCII)
DATETIME = re.compile(_DAY, re.ASCII)
DATE = re.compile(r"\d{4}(-\d{2}(-\d{2})?)?", re.ASCII)
CODE = re.compile(r"\S+(\s\S+)*")
REFERENCE = re.compile(
    rf"#{_ID}|urn:uuid:[0-9a-fA-F-]{{36}}|urn:oid:[0-9.]+|"
    rf"(https?://\S+/)?[A-Za-z]+/{_ID}(/_history/{_ID})?|https?://\S+")
INSTANT_KEYS = {"timestamp", "recorded", "issued", "lastUpdated"}
DATETIME_KEYS = {"date", "authoredOn", "authored", "recordedDate", "created", "dateTime",
                 "start", "end", "lastModified"}
DATE_KEYS = {"birthDate", "dueDate", "statusDate", "startDate", "effectiveDate"}
URI_KEYS = {"url", "system", "fullUrl", "implicitRules", "questionnaire"}
CHOICE = re.compile(r"(value|effective|onset|abatement|start|occurrence|asNeeded|quantity|"
                    r"deceased|multipleBirth|occurred)[A-Z]")
PLACEHOLDER = "urn:uuid:00000000-0000-4000-8000-000000000000"

# meta.profile name: (type, required paths below the type)
PROFILES = {
    "adime-document-bundle": ("Bundle", (
        "identifier", "type", "timestamp", "entry", "entry.fullUrl")),
    "adime-composition": ("Composition", (
        "identifier", "subject", "author", ("section", 4), "section.code")),
    "ncp-document-provenance": ("Provenance", ("target", "recorded", "agent", "agent.who")),
    "ncp-care-team": ("CareTeam", ("subject", "participant", "participant.member")),
    "ncp-audit-event": ("AuditEvent", (
        "recorded", "agent", "agent.requestor", "source.observer", "outcome")),
}


def truthy(value):
    """False for a missing, false, zero or empty-text value. Empty lists and objects count."""
    return value is not None and value != "" and value != 0


def as_dict(value):
    return value if isinstance(value, dict) else {}


def as_list(value):
    return value if isinstance(value, list) else []


def shown(value):
    """A value as the old API wrote it inside a message."""
    if isinstance(value, dict):
        return "[object Object]"
    if isinstance(value, list):
        return ",".join(shown(v) for v in value)
    return text_of(value)


def milliseconds(text):
    """A matched date or dateTime as the old API read it (31 February rolls over), or None."""
    parts = re.fullmatch(r"(\d{4})(?:-(\d\d)(?:-(\d\d)(?:T(\d\d):(\d\d)(?::(\d\d)(\.\d+)?)?"
                         r"(Z|[+-]\d\d:\d\d))?)?)?", text, re.ASCII)
    if not parts:
        return None
    year, month, day, hour, minute, second = (
        int(v or d) for v, d in zip(parts.groups()[:6], (0, 1, 1, 0, 0, 0), strict=True))
    zone = parts[8]
    offset = 0 if not zone or zone == "Z" else (
        (-1 if zone[0] == "-" else 1) * (int(zone[1:3]) * 60 + int(zone[4:])))
    if not (year and 1 <= month <= 12 and 1 <= day <= 31 and hour <= 24 and minute < 60
            and second < 60):
        return None
    days = datetime.date(year, month, 1).toordinal() + day - 1
    seconds = days * 86400 + hour * 3600 + (minute - offset) * 60 + second
    return (seconds + float(parts[7] or 0)) * 1000


def _check_string(value, path, key, err):
    if value == "":
        err("empty strings are not allowed.", path)
    elif key in INSTANT_KEYS and not INSTANT.fullmatch(value):
        err(f'"{value}" is not a valid instant (needs seconds and a timezone).', path)
    elif ((key not in INSTANT_KEYS and (key in DATETIME_KEYS or key.endswith("DateTime")))
          and not DATETIME.fullmatch(value)):
        err(f'"{value}" is not a valid dateTime (a time needs seconds and a timezone).', path)
    elif key in DATE_KEYS and not DATE.fullmatch(value):
        err(f'"{value}" is not a valid date.', path)
    elif key in URI_KEYS and re.search(r"\s", value):
        err(f'"{value}" is not a valid uri (contains whitespace).', path)
    elif key in ("code", "valueCode") and not CODE.fullmatch(value):
        err(f'"{value}" is not a valid code (leading/trailing/double whitespace).', path)


def _check_node(node, path, key, issues):
    def err(message, at=path):
        issues.append(("error", at, message))

    if node is None:
        return err("null is not allowed in FHIR JSON.")
    if isinstance(node, list):
        if not node:
            return err("empty arrays are not allowed in FHIR JSON.")
        for i, item in enumerate(node):
            _check_node(item, f"{path}[{i}]", key, issues)
        return None
    if isinstance(node, str):
        return _check_string(node, path, key, err)
    if not isinstance(node, dict):
        return None
    if not node:
        return err("empty objects are not allowed in FHIR JSON.")

    reference = node.get("reference")
    if isinstance(reference, str) and not REFERENCE.fullmatch(reference):
        err(f'"{reference}" is not a valid reference.', f"{path}.reference")
    if key in ("extension", "modifierExtension"):
        if not isinstance(node.get("url"), str):
            err("extension without a url.")
        values = [k for k in node if re.match(r"value[A-Z]", k)]
        nested = truthy(node.get("extension"))
        if len(values) > 1:
            err(f"extension has more than one value[x]: {', '.join(values)}.")
        if len(values) == 1 and nested:
            err("extension has both a value[x] and nested extensions.")
        if not values and not nested:
            err("extension has neither a value[x] nor nested extensions.")
    if key == "text" and "div" in node:
        if node.get("status") not in ("generated", "extensions", "additional", "empty"):
            err("Narrative.status is missing or invalid.", f"{path}.status")
        div = node["div"]
        if not isinstance(div, str) or not div.startswith(
                '<div xmlns="http://www.w3.org/1999/xhtml"'):
            err('Narrative.div must be an XHTML <div xmlns="http://www.w3.org/1999/xhtml">.',
                f"{path}.div")
    value = node.get("value")
    if (key.endswith("Quantity")
            and (isinstance(value, bool) or not isinstance(value, (int, float)))):
        err("Quantity.value must be a number.", f"{path}.value")
    if key == "coding":
        if "system" in node and not isinstance(node["system"], str):
            err("Coding.system must be a uri.", f"{path}.system")
        if "code" in node and not isinstance(node["code"], str):
            err("Coding.code must be a string.", f"{path}.code")
    if key in ("period", "executionPeriod"):
        start, end = node.get("start"), node.get("end")
        if (isinstance(start, str) and isinstance(end, str) and DATETIME.fullmatch(start)
                and DATETIME.fullmatch(end)):
            first, last = milliseconds(start), milliseconds(end)
            if first is not None and last is not None and last < first:
                err("Period.end is before Period.start.")
    for name, child in node.items():
        _check_node(child, f"{path}.{name}" if path else name, name, issues)
    return None


def _type_rules(r, issues):
    kind = r["resourceType"]
    spec = TYPES[kind]

    def err(message, path=kind):
        issues.append(("error", path, message))

    def warn(message, path=kind):
        issues.append(("warning", path, message))

    def allowed(name):
        return any(re.fullmatch(rf"{e[:-3]}[A-Z]\w*", name, re.ASCII) if e.endswith("[x]")
                   else e == name for e in spec["elements"])

    for name in r:
        if name != "resourceType" and name not in COMMON and not allowed(name):
            warn(f'"{name}" is not an element of {kind} in R4.', f"{kind}.{name}")
    for name in spec["required"]:
        if name not in r:
            err(f"{kind}.{name} is required (min 1).", f"{kind}.{name}")
    for name in spec["arrays"]:
        if name in r and not isinstance(r[name], list):
            err(f"{kind}.{name} must be an array.", f"{kind}.{name}")
    for name, codes in spec["codes"].items():
        if name in r and r[name] not in codes:
            err(f'{kind}.{name} "{shown(r[name])}" is not one of: {", ".join(codes)}.',
                f"{kind}.{name}")
    if "id" in r and not re.fullmatch(_ID, shown(r["id"])):
        err(f'id "{shown(r["id"])}" does not match [A-Za-z0-9\\-.]{{1,64}}.', f"{kind}.id")
    for name in r:
        choice = CHOICE.match(name)
        if choice:
            stem = choice[1]
            same = [k for k in r if k.startswith(stem) and re.match(r"[A-Z]", k[len(stem):])]
            if len(same) > 1:
                err(f"{kind} has more than one {stem}[x]: {', '.join(same)}.", f"{kind}.{stem}[x]")

    def rows(name):
        return [(i, x) for i, x in enumerate(as_list(r.get(name))) if isinstance(x, dict)]

    if kind == "Bundle":
        seen = []
        for i, entry in enumerate(as_list(r.get("entry"))):
            e = as_dict(entry)
            if not isinstance(e.get("resource"), dict) and not (
                    truthy(e.get("request")) or truthy(e.get("response"))):
                err("entry needs a resource, request or response.", f"Bundle.entry[{i}]")
            url = e.get("fullUrl")
            if truthy(url):
                if url in seen:
                    err(f'fullUrl "{shown(url)}" appears twice (bdl-7).',
                        f"Bundle.entry[{i}].fullUrl")
                seen.append(url)
            elif r.get("type") in ("document", "collection", "searchset"):
                warn("entry has no fullUrl.", f"Bundle.entry[{i}]")
        if r.get("type") == "document":
            if not truthy(r.get("identifier")):
                err("a document Bundle needs an identifier (bdl-9).", "Bundle.identifier")
            if not truthy(r.get("timestamp")):
                err("a document Bundle needs a timestamp (bdl-10).", "Bundle.timestamp")
            first = as_list(r.get("entry"))[:1]
            resource = as_dict(as_dict(first[0] if first else None).get("resource"))
            if resource.get("resourceType") != "Composition":
                err("the first entry of a document Bundle must be a Composition (bdl-11).",
                    "Bundle.entry[0]")
    elif kind == "Composition":
        for i, s in rows("section"):
            path = f"Composition.section[{i}]"
            entries = s.get("entry")
            if not truthy(s.get("text")) and not entries and not s.get("section"):
                err("a section needs text, entries or sub-sections (cmp-1).", path)
            if truthy(s.get("emptyReason")) and entries:
                err("a section with entries must not have an emptyReason (cmp-2).", path)
            if "mode" in s and s["mode"] not in ("working", "snapshot", "changes"):
                err(f'section.mode "{shown(s["mode"])}" is invalid.', f"{path}.mode")
    elif kind == "Observation":
        if truthy(r.get("dataAbsentReason")) and any(re.match(r"value[A-Z]", k) for k in r):
            err("dataAbsentReason must not be present with a value (obs-6).",
                "Observation.dataAbsentReason")
        for i, c in rows("component"):
            if not truthy(c.get("code")):
                err("component.code is required.", f"Observation.component[{i}].code")
    elif kind == "Goal":
        for i, g in rows("target"):
            if any(re.match(r"detail[A-Z]", k) for k in g) and not truthy(g.get("measure")):
                err("target.measure is required when a detail[x] is present (gol-1).",
                    f"Goal.target[{i}].measure")
        description = r.get("description")
        if truthy(description):
            d = as_dict(description)
            if not truthy(d.get("text")) and not d.get("coding"):
                warn("description should have text or a coding.", "Goal.description")
    elif kind == "CarePlan":
        for i, a in rows("activity"):
            if truthy(a.get("reference")) and truthy(a.get("detail")):
                err("activity has both reference and detail (cpl-3).", f"CarePlan.activity[{i}]")
    elif kind == "Condition":
        for i, e in rows("evidence"):
            if not truthy(e.get("code")) and not truthy(e.get("detail")):
                err("evidence needs code or detail (con-?).", f"Condition.evidence[{i}]")
    elif kind == "Provenance":
        for i, a in rows("agent"):
            if not truthy(a.get("who")):
                err("agent.who is required.", f"Provenance.agent[{i}].who")
        for i, e in rows("entity"):
            if e.get("role") not in ("derivation", "revision", "quotation", "source", "removal"):
                err(f'entity.role "{shown(e["role"]) if "role" in e else "undefined"}" '
                    "is invalid.", f"Provenance.entity[{i}].role")
            if not truthy(e.get("what")):
                err("entity.what is required.", f"Provenance.entity[{i}].what")
    elif kind == "AuditEvent":
        for i, a in rows("agent"):
            if not isinstance(a.get("requestor"), bool):
                err("agent.requestor (boolean) is required.", f"AuditEvent.agent[{i}].requestor")
        if truthy(r.get("source")) and not truthy(as_dict(r["source"]).get("observer")):
            err("source.observer is required.", "AuditEvent.source.observer")
    elif kind == "CareTeam":
        for i, p in rows("participant"):
            if not truthy(p.get("member")):
                warn("participant has no member.", f"CareTeam.participant[{i}]")
    elif kind == "Organization":
        if not (r.get("identifier") or truthy(r.get("name")) or r.get("telecom")
                or r.get("address")):
            err("an Organization needs an identifier, name, telecom or address (org-1).",
                "Organization")
    elif kind == "OperationOutcome":
        for i, issue in rows("issue"):
            if issue.get("severity") not in ("fatal", "error", "warning", "information"):
                sent = shown(issue["severity"]) if "severity" in issue else "undefined"
                err(f'issue.severity "{sent}" is invalid.',
                    f"OperationOutcome.issue[{i}].severity")
            if not truthy(issue.get("code")):
                err("issue.code is required.", f"OperationOutcome.issue[{i}].code")


def _values_at(node, parts):
    if not parts:
        return node if isinstance(node, list) else [node]
    out = []
    for child in node if isinstance(node, list) else [node]:
        if isinstance(child, dict) and parts[0] in child:
            out += _values_at(child[parts[0]], parts[1:])
    return out


def _profiles(base, resource, issues):
    """Min-cardinality findings for every profile the resource claims."""
    for url in as_list(as_dict(resource.get("meta")).get("profile")):
        name = next((n for n in PROFILES if f"{base}/fhir/StructureDefinition/{n}" == url), None)
        if not name:
            continue
        kind, paths = PROFILES[name]
        if kind != resource["resourceType"]:
            issues.append(("error", resource["resourceType"],
                           f"claims profile {name}, which is for {kind}."))
            continue
        for rule in paths:
            path, least = rule if isinstance(rule, tuple) else (rule, 1)
            parts = path.split(".")
            leaf = parts[-1]
            full = f"{kind}.{path}"
            for parent in _values_at(resource, parts[:-1]) if len(parts) > 1 else [resource]:
                found = as_dict(parent).get(leaf)
                count = (0 if leaf not in as_dict(parent)
                         else len(found) if isinstance(found, list) else 1)
                if count < least:
                    message = f"profile {name}: {full} needs at least {least}, found {count}."
                    issues.append(("error", full, message))
                    break
            if (name == "adime-document-bundle" and path == "type" and "type" in resource
                    and resource["type"] != "document"):
                issues.append(("error", full, f'profile {name}: {full} must be "document".'))


def check(resource, base):
    """(errors, warnings) of (path, message), for a resource and any Bundle entries."""
    issues = []

    def walk(r, prefix):
        if not isinstance(r, dict) or not isinstance(r.get("resourceType"), str):
            issues.append(("error", prefix, "not a FHIR resource (no resourceType)."))
            return
        kind = r["resourceType"]
        if kind not in TYPES:
            issues.append(("warning", prefix,
                           f"{kind} is not checked by this facade's checker."))
            return
        local = []
        _type_rules(r, local)
        for name, value in r.items():
            if name == "resourceType":
                continue
            if kind == "Bundle" and name == "entry" and isinstance(value, list) and value:
                # Entry resources are checked once, by walk() below.
                value = [{k: v for k, v in as_dict(e).items() if k != "resource"}
                         or {"fullUrl": PLACEHOLDER} for e in value]
            _check_node(value, name, name, local)
        _profiles(base, r, local)
        issues.extend((s, f"{prefix}.{p}" if prefix else p, m) for s, p, m in local)
        if kind == "Bundle":
            for i, entry in enumerate(as_list(r.get("entry"))):
                child = as_dict(entry).get("resource")
                if isinstance(child, dict):
                    walk(child, f"{prefix + '.' if prefix else ''}Bundle.entry[{i}].resource")

    walk(resource, "")
    return ([(p, m) for s, p, m in issues if s == "error"],
            [(p, m) for s, p, m in issues if s == "warning"])


def one_resource(body, what):
    """The single `resource` parameter of a Parameters body."""
    if not isinstance(body, dict) or body.get("resourceType") != "Parameters":
        raise Refused('Body must be a FHIR Parameters resource (resourceType: "Parameters").')
    found = [r for r in read_all(body.get("parameter")).all("resource")
             if isinstance(r, dict) and not isinstance(r, Parts)]
    if len(found) != 1:
        raise Refused(f"Supply exactly one 'resource' parameter: {what}.")
    return found[0]


def validate(body, base):
    errors, warnings = check(one_resource(body, "the resource to check"), base)
    issues = [{"severity": "error", "code": "structure", "diagnostics": m, "expression": [p]}
              for p, m in errors]
    issues += [{"severity": "warning", "code": "informational", "diagnostics": m,
                "expression": [p]} for p, m in warnings]
    if not errors:
        count = f" ({len(warnings)} warning(s))" if warnings else ""
        issues.append({"severity": "information", "code": "informational",
                       "diagnostics": f"No R4 structural errors found{count}. This is a "
                                      "structural check, not the HL7 FHIR Validator."})
    return {"resourceType": "OperationOutcome", "issue": issues}
