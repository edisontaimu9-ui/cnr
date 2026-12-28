"""POST /fhir/Bundle/$ncp-document and $validate-document, ported from the old API. Pure.

NCP step 5: assembles what the earlier operations produced into one ADIME document and
checks it. It writes no clinical content and does not sign the note.
Ported from src/fhirDocument.js and the assembly in src/fhirNcp.js.
tests/fixtures/fhir_document.json holds the old API's answers.
"""

import re
import uuid

from cnr_api.fhir import r4
from cnr_api.fhir.growth import Refused
from cnr_api.fhir.intervention import RefusedAll
from cnr_api.fhir.observations import read_all
from cnr_api.fhir.r4 import as_dict, as_list, shown, truthy
from cnr_api.fhir.screening import _system, _text

HL7 = "http://terminology.hl7.org/CodeSystem"
XHTML = '<div xmlns="http://www.w3.org/1999/xhtml">'
STATUSES = ("preliminary", "final", "amended")
CONFIDENTIALITY = {"U": "unrestricted", "L": "low", "M": "moderate", "N": "normal",
                   "R": "restricted", "V": "very restricted"}
SECTIONS = (
    ("nutrition-screening", "Nutrition screening"),
    ("nutrition-assessment", "Nutrition assessment"),
    ("nutrition-diagnosis", "Nutrition diagnosis (PES)"),
    ("nutrition-intervention", "Nutrition intervention"),
    ("nutrition-monitoring", "Nutrition monitoring and evaluation"),
)
REQUIRED = tuple(code for code, _ in SECTIONS[1:])
CONTEXT_TYPES = ("Practitioner", "PractitionerRole", "Organization", "CareTeam")
SUPPORTING = ("Patient", "Encounter", "QuestionnaireResponse", "Provenance")
CONTENT = ("Observation", "Condition", "Goal", "NutritionOrder", "ServiceRequest",
           "CarePlan", "Task")
SECTION_FOR = {"Condition": "nutrition-diagnosis", "NutritionOrder": "nutrition-intervention",
               "ServiceRequest": "nutrition-intervention", "CarePlan": "nutrition-intervention",
               "Task": "nutrition-intervention"}
PARTY = re.compile(r"[A-Za-z]+/[A-Za-z0-9\-.]{1,64}")
REFERENCE_LIKE = re.compile(
    r"(https?://\S+/)?[A-Za-z]+/[A-Za-z0-9\-.]{1,64}|urn:uuid:[0-9a-fA-F-]{36}")
DATE = re.compile(r"\d{4}(-\d{2}(-\d{2}(T\d{2}:\d{2}(:\d{2}(\.\d+)?)?"
                  r"(Z|[+-]\d{2}:\d{2}))?)?)?", re.ASCII)


def _field(holder, name):
    """A field for a message: "undefined" when it was not sent."""
    return shown(holder[name]) if name in holder else "undefined"


def _first(value):
    return as_dict(value[0]) if isinstance(value, list) and value else {}


def _or(*values):
    """The first value that is present."""
    return next((v for v in values if v is not None), None)


def _reference(resource, field="subject"):
    value = as_dict(resource.get(field)).get("reference")
    return value if isinstance(value, str) and value else None


def _references(values):
    return [as_dict(v).get("reference") for v in as_list(values)]


def _key(entry):
    url = entry.get("fullUrl")
    if url is not None:
        return url if isinstance(url, (str, int, float)) else None
    resource = as_dict(entry.get("resource"))
    if truthy(resource.get("id")):
        return f"{shown(resource.get('resourceType'))}/{shown(resource['id'])}"
    return None


def _links(node, path=""):
    """(reference, path) for every reference inside a resource."""
    if isinstance(node, list):
        for i, item in enumerate(node):
            yield from _links(item, f"{path}[{i}]")
    elif isinstance(node, dict):
        if isinstance(node.get("reference"), str):
            yield node["reference"], f"{path}.reference"
        for name, value in node.items():
            if name not in ("reference", "text"):
                yield from _links(value, f"{path}.{name}" if path else name)


def _section_code(section):
    for coding in as_list(as_dict(section.get("code")).get("coding")):
        system = as_dict(coding).get("system")
        if isinstance(system, str) and system.endswith("/CodeSystem/ncp-step"):
            return coding.get("code")
    return None


# ── checking ─────────────────────────────────────────────────────────────────


class _Check:
    def __init__(self, bundle):
        self.bundle, self.errors, self.warnings = bundle, [], []
        self.entries = as_list(bundle.get("entry"))
        self.by_key = {}
        self.present = {}

    def err(self, message):
        self.errors.append(message)

    def warn(self, message):
        self.warnings.append(message)

    def find(self, reference):
        return self.by_key.get(reference) if isinstance(reference, str) else None

    def resolves(self, reference):
        short = re.sub(r"^https?://[^/]+/(?:fhir/)?", "", reference)
        return reference in self.by_key or short in self.by_key

    def resources(self):
        return [(_key(e), e["resource"]) for e in map(as_dict, self.entries)
                if isinstance(e.get("resource"), dict)]

    def run(self):
        bundle = self.bundle
        if bundle.get("resourceType") != "Bundle":
            self.err("The document must be a FHIR Bundle.")
            self.entries = []
            return
        if bundle.get("type") != "document":
            sent = shown(bundle["type"]) if "type" in bundle else "undefined"
            self.err(f'Bundle.type must be "document", not "{sent}".')
        if not self.entries:
            self.err("The Bundle has no entries.")
            return
        if not truthy(as_dict(bundle.get("identifier")).get("value")):
            self.warn("Bundle.identifier is missing; a document Bundle should carry a "
                      "persistent identifier.")
        if not _is_date(bundle.get("timestamp")):
            self.warn("Bundle.timestamp is missing or not a valid dateTime.")
        self.index()
        first = as_dict(self.entries[0])
        composition = as_dict(first.get("resource"))
        if composition.get("resourceType") != "Composition":
            self.err("The first entry must be the Composition.")
            return
        self.composition(composition)
        self.sections(composition)
        self.references(composition)
        self.adime_links()
        self.care_context(composition)
        self.reachable(first)

    def index(self):
        for i, entry in enumerate(self.entries):
            entry = as_dict(entry)
            resource = entry.get("resource")
            if not isinstance(resource, dict) or not isinstance(
                    resource.get("resourceType"), str):
                self.err(f"entry[{i}] has no resource.")
                continue
            key = _key(entry)
            if not truthy(entry.get("fullUrl")):
                self.warn(f"entry[{i}] ({resource['resourceType']}) has no fullUrl; other "
                          "resources cannot link to it.")
            if key:
                if key in self.by_key:
                    self.err(f'Duplicate entry "{key}".')
                self.by_key[key] = entry
                if truthy(resource.get("id")):
                    self.by_key[f"{resource['resourceType']}/{shown(resource['id'])}"] = entry

    def composition(self, comp):
        if any(as_dict(as_dict(e).get("resource")).get("resourceType") == "Composition"
               for e in self.entries[1:]):
            self.err("A document has exactly one Composition.")
        if comp.get("status") not in STATUSES:
            self.err(f"Composition.status must be one of {', '.join(STATUSES)}.")
        if not as_dict(comp.get("type")).get("coding"):
            self.err("Composition.type is required.")
        if not _text(comp.get("title")):
            self.err("Composition.title is required.")
        if not _is_date(comp.get("date")):
            self.err("Composition.date is required and must be a valid dateTime.")
        if not _reference(comp):
            self.err("Composition.subject (the patient) is required.")
        authors = as_list(comp.get("author"))
        if not authors or not all(
                truthy(as_dict(a).get("reference")) or truthy(as_dict(a).get("display"))
                for a in authors):
            self.err("Composition.author is required.")
        if not truthy(as_dict(comp.get("identifier")).get("value")):
            self.warn("Composition.identifier is missing.")

    def sections(self, comp):
        sections = as_list(comp.get("section"))
        if not sections:
            self.err("Composition.section is empty.")
        for section in map(as_dict, sections):
            title = section.get("title")
            code = _section_code(section)
            if not isinstance(code, (str, int, float)) or not truthy(code):
                self.err(f'Section "{"?" if title is None else shown(title)}" has no '
                         "ncp-step code.")
                continue
            code = shown(code)
            if code in self.present:
                self.err(f'Section "{code}" appears more than once.')
            self.present[code] = section
            name = code if title is None else shown(title)
            entries, empty = as_list(section.get("entry")), truthy(section.get("emptyReason"))
            if truthy(section.get("entry")) and not isinstance(section["entry"], list):
                self.err(f'Section "{name}" entry must be a list.')
            text = section.get("text")
            div = as_dict(text).get("div")
            if not entries and not empty:
                self.err(f'Section "{name}" has neither entries nor an emptyReason.')
            if entries and empty:
                self.err(f'Section "{name}" has entries and an emptyReason.')
            if entries and not truthy(div):
                self.err(f'Section "{name}" has entries but no narrative (section.text).')
            if truthy(text) and not (isinstance(div, str) and div.startswith(XHTML[:-1])):
                self.err(f'Section "{name}" narrative is not an XHTML div.')
        for code in REQUIRED:
            if code not in self.present:
                self.err(f'The ADIME section "{code}" is missing.')
        for code, section in self.present.items():
            for reference in _references(section.get("entry")):
                self.section_entry(code, reference)

    def section_entry(self, code, reference):
        target = self.find(reference)
        sent = "undefined" if reference is None else shown(reference)
        if not target:
            self.err(f'Section "{code}" refers to "{sent}", which is not an entry of the '
                     "Bundle.")
            return
        resource = target["resource"]
        kind = resource["resourceType"]
        expected = SECTION_FOR.get(kind)
        if not expected and kind == "Goal":
            step = "monitoring" if truthy(resource.get("achievementStatus")) else "intervention"
            expected = f"nutrition-{step}"
        if expected and code != expected:
            self.err(f'{kind} "{sent}" is in section "{code}" but belongs in "{expected}".')
        if kind in ("Patient", "Encounter", "Composition", *CONTEXT_TYPES):
            self.err(f'{kind} "{sent}" is context, not section content.')

    def references(self, comp):
        for entry in self.entries:
            resource = as_dict(entry).get("resource")
            if not isinstance(resource, dict):
                continue
            for reference, path in _links(resource):
                if not reference.startswith("urn:uuid:") or self.resolves(reference):
                    continue
                soft = bool(re.search("extension|entity", path))
                extra = " (supporting detail; include the Bundle that holds it)" if soft else ""
                (self.warn if soft else self.err)(
                    f"{_field(resource, 'resourceType')} {path} refers to {reference}, "
                    f"which is not in the document{extra}.")

        subject = _reference(comp)
        for entry in map(as_dict, self.entries[1:]):
            resource = entry.get("resource")
            if not isinstance(resource, dict) or resource.get("resourceType") in SUPPORTING:
                continue
            named = _or(*(as_dict(resource.get(f)).get("reference")
                          for f in ("subject", "patient", "for")))
            if truthy(named) and subject and named != subject:
                self.err(f'{_field(resource, "resourceType")} {shown(_key(entry)) if _key(entry) is not None else "undefined"} is for '
                         f'"{shown(named)}", not the document subject "{subject}".')
        patient = next((e for e in map(as_dict, self.entries)
                        if as_dict(e.get("resource")).get("resourceType") == "Patient"), None)
        if patient and subject and _key(patient) != subject and (
                f"Patient/{shown(patient['resource'].get('id'))}" != subject):
            self.err(f'The Patient entry is not the Composition subject "{subject}".')
        encounter = _reference(comp, "encounter")
        if encounter and not self.resolves(encounter) and encounter.startswith("urn:uuid:"):
            self.err(f"Composition.encounter refers to {encounter}, which is not in the "
                     "document.")

    def of_type(self, kind):
        return [(k, r) for k, r in self.resources() if r.get("resourceType") == kind]

    def adime_links(self):
        """Diagnosis, plan, goals and follow-up should be linked. Warnings only."""
        plans, conditions = self.of_type("CarePlan"), self.of_type("Condition")
        goals = self.of_type("Goal")
        listed = [r for _, p in plans for r in _references(p.get("goal"))]
        addressed = [r for _, p in plans for r in _references(p.get("addresses"))]

        def entries(code):
            return self.present.get(code, {}).get("entry")

        if plans and not conditions:
            self.warn("The document has a care plan but no nutrition diagnosis (PES "
                      "statement).")
        if conditions and not plans and not entries("nutrition-intervention"):
            self.warn("A diagnosis is documented but no intervention is.")
        for key, _ in conditions:
            if plans and key not in addressed:
                self.warn(f"Diagnosis {key} is not addressed by any care plan in the "
                          "document.")
        for key, goal in goals:
            evaluated = truthy(goal.get("achievementStatus"))
            if plans and key not in listed and not evaluated:
                self.warn(f"Goal {key} is not listed in any care plan's goals.")
            if not goal.get("target") and not evaluated:
                self.warn(f"Goal {key} has no target.")
        monitoring = entries("nutrition-monitoring")
        if monitoring and not goals:
            self.warn("Monitoring results are present but the document has no goals to "
                      "evaluate them against.")
        if monitoring and not plans:
            self.warn("Monitoring results are present but the document has no care plan.")
        if not entries("nutrition-assessment"):
            self.warn("No assessment findings are in the document.")

    def care_context(self, comp):
        for kind in ("Practitioner", "Organization"):
            for key, r in self.of_type(kind):
                if not (r.get("name") if kind == "Practitioner" else truthy(r.get("name"))) \
                        and not r.get("identifier"):
                    self.err(f"{kind} {key} has neither a name nor an identifier.")
        for key, role in self.of_type("PractitionerRole"):
            if not _reference(role, "practitioner"):
                self.err(f"PractitionerRole {key} has no practitioner.")
            if not role.get("code"):
                self.warn(f"PractitionerRole {key} has no role code.")
        plans = self.of_type("CarePlan")
        for key, team in self.of_type("CareTeam"):
            members = list(map(as_dict, as_list(team.get("participant"))))
            if not _reference(team):
                self.err(f"CareTeam {key} has no subject (patient).")
            if not members:
                self.err(f"CareTeam {key} has no participants.")
            for member in members:
                if not _reference(member, "member"):
                    self.err(f"CareTeam {key} has a participant without a member.")
            roles = [_first(m.get("role")) for m in members]
            kinds = {shown(k) for k in (
                _or(_first(r.get("coding")).get("code"), r.get("text")) for r in roles)
                if truthy(k)}
            if len(kinds) < 2:
                self.warn(f"CareTeam {key} lists fewer than two disciplines (multidisciplinary "
                          "team expected).")
            if plans and not any(key in _references(p.get("careTeam")) for _, p in plans):
                self.warn(f"CareTeam {key} is not linked from any care plan.")
        self.author(comp)
        custodian = _reference(comp, "custodian")
        held = self.find(custodian)
        if not custodian:
            self.warn("Composition.custodian (the facility that holds the note) is not set.")
        elif custodian.startswith("urn:uuid:") and not self.resolves(custodian):
            self.err(f"Composition.custodian refers to {custodian}, which is not in the "
                     "document.")
        elif held and held["resource"]["resourceType"] != "Organization":
            self.err("Composition.custodian must be an Organization.")

    def author(self, comp):
        reference = _reference({"author": _first(comp.get("author"))}, "author")
        target = self.find(reference)
        if not reference:
            self.warn("Composition.author is a name only; add a Practitioner or "
                      "PractitionerRole so the author can be identified.")
        if not target:
            return
        resource = target["resource"]
        kind = resource["resourceType"]
        if kind not in ("Practitioner", "PractitionerRole"):
            self.err(f"Composition.author {reference} is a {kind}, not a Practitioner or "
                     "PractitionerRole.")
        if kind == "PractitionerRole" and not truthy(resource.get("organization")):
            self.warn("The author's PractitionerRole has no organization.")
        person = resource if kind == "Practitioner" else as_dict(
            self.find(_reference(resource, "practitioner"))).get("resource")
        if person and not person.get("qualification"):
            self.warn("No professional qualification is recorded for the author.")

    def reachable(self, first):
        """Every entry should hang off the Composition."""
        reached, queue = [_key(first)], [first["resource"]]
        while queue:
            for reference, _ in _links(queue.pop()):
                target = self.find(reference)
                if target and _key(target) not in reached:
                    reached.append(_key(target))
                    queue.append(target["resource"])
        # A Provenance points at what it covers, so it is reached through its targets.
        for entry in map(as_dict, self.entries):
            resource = as_dict(entry.get("resource"))
            if (resource.get("resourceType") == "Provenance"
                    and any(r in reached for r in _references(resource.get("target")))):
                reached.append(_key(entry))
        for entry in map(as_dict, self.entries[1:]):
            resource = as_dict(entry.get("resource"))
            key, kind = _key(entry), resource.get("resourceType")
            if truthy(key) and key not in reached and kind not in SUPPORTING:
                self.warn(f"{_field(resource, 'resourceType')} {shown(key)} is in the Bundle but nothing in the "
                          "Composition links to it.")


def _is_date(value):
    return (isinstance(value, str) and bool(DATE.fullmatch(value))
            and r4.milliseconds(value) is not None)


def check_document(bundle):
    found = _Check(bundle)
    found.run()
    return found


def validate_document(body, base):
    document = r4.one_resource(body, "the document Bundle to check")
    found = check_document(document)
    errors, warnings = found.errors, found.warnings
    if document.get("resourceType") == "Bundle":
        r4_errors, r4_warnings = r4.check(document, base)
        errors += [f"R4: {m} ({p})" for p, m in r4_errors]
        warnings += [f"R4: {m} ({p})" for p, m in r4_warnings]
    issues = [{"severity": "error", "code": "invalid", "diagnostics": m} for m in errors]
    issues += [{"severity": "warning", "code": "informational", "diagnostics": m}
               for m in warnings]
    if not errors:
        count = f", {len(warnings)} warning(s)" if warnings else ""
        issues.append({"severity": "information", "code": "informational",
                       "diagnostics": "Document structure and references are valid "
                                      f"({len(found.entries)} entries{count})."})
    return {"resourceType": "OperationOutcome", "issue": issues}


# ── assembly ─────────────────────────────────────────────────────────────────


def _concept_text(concept):
    concept = as_dict(concept)
    coding = _first(concept.get("coding"))
    return shown(_or(concept.get("text"), coding.get("display"), coding.get("code"), ""))


def _summary(r):
    kind = r["resourceType"]
    if kind == "Observation":
        q = r.get("valueQuantity")
        if truthy(q):
            q = as_dict(q)
            unit = f" {shown(q['unit'])}" if truthy(q.get("unit")) else ""
            value = (shown(q["value"]) if "value" in q else "undefined") + unit
        else:
            value = _or(r.get("valueInteger"), r.get("valueString"), r.get("valueBoolean"), "")
            value = shown(value)
        name = _concept_text(r.get("code")) or "Observation"
        return f"{name}: {value}" if value != "" else name
    if kind == "Condition":
        return shown(_or(_first(r.get("note")).get("text"), _concept_text(r.get("code"))))
    if kind == "Goal":
        text = shown(_or(as_dict(r.get("description")).get("text"), ""))
        status = r.get("achievementStatus")
        if truthy(status):
            code = _first(as_dict(status).get("coding")).get("code")
            text += f" ({'undefined' if code is None else shown(code)})"
        return f"Goal: {text}"
    if kind == "NutritionOrder":
        order = next((label for field, label in (
            ("oralDiet", "oral diet"), ("supplement", "supplement"),
            ("enteralFormula", "enteral formula")) if truthy(r.get(field))), "order")
        diet = _first(as_dict(r.get("oralDiet")).get("type")).get("text")
        return f"Nutrition order ({order}){f': {shown(diet)}' if truthy(diet) else ''}"
    if kind == "ServiceRequest":
        categories = as_list(r.get("category"))
        category = _concept_text(categories[1]) if len(categories) > 1 else ""
        return f"{category or 'Service'}: {_concept_text(r.get('code'))}"
    if kind == "CarePlan":
        return f"Care plan: {shown(_or(r.get('title'), ''))}"
    return kind


def _escape(text):
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def _step_of(r):
    kind = r["resourceType"]
    if kind == "Condition":
        return "nutrition-diagnosis"
    if kind == "Goal":
        done = truthy(r.get("achievementStatus"))
        return "nutrition-monitoring" if done else "nutrition-intervention"
    if kind != "Observation":
        return "nutrition-intervention"
    codes = []
    for category in as_list(r.get("category")):
        for coding in as_list(as_dict(category).get("coding")):
            system = as_dict(coding).get("system")
            if isinstance(system, str) and system.endswith("/CodeSystem/ncp-step"):
                codes.append(coding.get("code"))
    for step in ("nutrition-screening", "nutrition-monitoring"):
        if step in codes:
            return step
    return "nutrition-assessment"


class _Assembly:
    def __init__(self, base, now, new_uuid):
        self.base, self.now, self.new_uuid = base, now, new_uuid

    def urn(self):
        return f"urn:uuid:{self.new_uuid()}"

    def entry(self, resource, url=None):
        return {"fullUrl": self.urn() if url is None else url, "resource": resource}

    def build(self, parameters):
        """The Composition and section content, from `resource` parameters."""
        p = read_all(parameters)
        resources = p.all("resource")

        def entry_url(kind):
            for r in resources:
                if as_dict(r).get("resourceType") != "Bundle":
                    continue
                for e in map(as_dict, as_list(r.get("entry"))):
                    if (as_dict(e.get("resource")).get("resourceType") == kind
                            and isinstance(e.get("fullUrl"), str)):
                        return e["fullUrl"]
            return None

        sent = _text(_or(p.first("subject"), entry_url("Patient")))
        if not sent or len(sent) > 200:
            raise Refused("Parameter 'subject' is required (e.g. valueString "
                          '"Patient/123"), unless a Bundle with a Patient entry is supplied.')
        encounter = _text(p.first("encounter")) or entry_url("Encounter")
        author = _text(p.first("author"))
        if not author:
            raise Refused("Parameter 'author' is required: a reference "
                          "(\"Practitioner/123\") or the dietitian's name.")
        author = ({"reference": author}
                  if PARTY.fullmatch(author) or author.startswith("urn:uuid:")
                  else {"display": author})
        subject = {"reference": sent}
        grouped, context = self.group(self.collect(resources), sent, subject)

        sections = []
        for code, title in SECTIONS:
            items = grouped[code]
            head = {"title": title, "code": {"coding": [
                {"system": _system(self.base, "ncp-step"), "code": code}]}}
            if items:
                lines = "".join(f"<li>{_escape(_summary(e['resource']))}</li>" for e in items)
                sections.append({**head, "text": {
                    "status": "generated", "div": f"{XHTML}<ul>{lines}</ul></div>"},
                    "entry": [{"reference": e["fullUrl"]} for e in items]})
            elif code != "nutrition-screening":
                sections.append({**head, "text": {
                    "status": "generated",
                    "div": f"{XHTML}<p>Nothing recorded for this step.</p></div>"},
                    "emptyReason": {"coding": [
                        {"system": f"{HL7}/list-empty-reason", "code": "notstarted"}]}})

        title = _text(p.first("title")) or "Nutrition Care Process note (ADIME)"
        composition = {
            "resourceType": "Composition", "status": "final",
            "type": {"coding": [{
                "system": _system(self.base, "ncp-document-type"), "code": "adime-note",
                "display": "Nutrition Care Process (ADIME) note"}]},
            "subject": subject, "date": _text(p.first("date")) or self.now,
            "author": [author], "title": title,
            **({"encounter": {"reference": encounter}} if encounter else {}),
            "section": sections}
        content = [e for code, _ in SECTIONS for e in grouped[code]]
        return {"resourceType": "Bundle", "type": "document", "timestamp": self.now,
                "entry": [self.entry(composition), *content, *context]}

    def collect(self, resources):
        """(fullUrl, resource) pairs. A later copy of a fullUrl replaces the earlier one."""
        collected = []
        for r in resources:
            if as_dict(r).get("resourceType") == "Bundle":
                collected += [(e.get("fullUrl"), e["resource"])
                              for e in map(as_dict, as_list(r.get("entry")))
                              if isinstance(e.get("resource"), dict)]
            elif isinstance(r, dict) and truthy(r.get("resourceType")):
                collected.append((None, r))
        if not collected:
            raise Refused("Supply one or more 'resource' parameters (resources or Bundles "
                          "returned by the other NCP operations).")
        out, at = [], {}
        for url, resource in collected:
            url = url if isinstance(url, str) and url else None
            if url in at:
                out[at[url]] = (url, resource)
                continue
            if url:
                at[url] = len(out)
            out.append((url, resource))
        if len(out) > 300:
            raise Refused("At most 300 resources per document.")
        return out

    def group(self, collected, sent, subject):
        grouped, context = {code: [] for code, _ in SECTIONS}, []
        for url, resource in collected:
            kind = resource.get("resourceType")
            if kind == "OperationOutcome":
                continue
            own = f"Patient/{shown(resource['id'])}" if truthy(resource.get("id")) else None
            if kind in SUPPORTING:
                if kind == "Patient":
                    named = _or(url, own)
                    if not (named == sent or (own and sent == own)):
                        raise Refused(f'Patient is not the document subject "{sent}". One '
                                      "NCP document covers one patient.")
                else:
                    named = as_dict(resource.get("subject")).get("reference")
                    if truthy(named) and named != sent:
                        raise Refused(f'{kind} has subject "{shown(named)}", not the document '
                                      f'subject "{sent}". One NCP document covers one '
                                      "patient.")
                context.append(self.entry(resource, url))
                continue
            if kind not in CONTENT:
                raise Refused(
                    f'Resource type "{"undefined" if kind is None else shown(kind)}" is not '
                    "supported in an NCP document (use Observation, Condition, Goal, "
                    "NutritionOrder, ServiceRequest, Task or CarePlan; Patient, Encounter, "
                    "QuestionnaireResponse and Provenance are carried as supporting entries).")
            named = _or(*(as_dict(resource.get(f)).get("reference")
                          for f in ("subject", "patient", "for")))
            if truthy(named) and named != sent:
                raise Refused(f'{kind} has subject "{shown(named)}" but the document subject '
                              f'is "{sent}". One NCP document covers one patient.')
            copy = dict(resource)
            field = "patient" if kind == "NutritionOrder" else "subject"
            if copy.get(field) is None:
                copy[field] = subject
            grouped[_step_of(copy)].append(self.entry(copy, url))
        return grouped, context

    def split_context(self, parameters):
        """Take the professionals and facilities out of the `resource` parameters."""
        context, kept = [], []
        for parameter in as_list(parameters):
            item = as_dict(parameter)
            resource = item.get("resource")
            if item.get("name") != "resource" or not isinstance(resource, dict):
                kept.append(parameter)
            elif resource.get("resourceType") in CONTEXT_TYPES:
                context.append((None, resource))
            elif resource.get("resourceType") == "Bundle":
                rest = []
                for e in as_list(resource.get("entry")):
                    inner = as_dict(as_dict(e).get("resource"))
                    if inner.get("resourceType") in CONTEXT_TYPES:
                        context.append((e.get("fullUrl"), inner))
                    else:
                        rest.append(e)
                kept.append({**item, "resource": {**resource, "entry": rest}})
            else:
                kept.append(parameter)
        merged, at = [], {}
        for url, resource in context:
            url = url if isinstance(url, str) and url else None
            if url in at:
                merged[at[url]] = (url, resource)
                continue
            if url:
                at[url] = len(merged)
            merged.append((url, resource))
        return kept, merged


def _keys(entry):
    resource = entry["resource"]
    own = (f"{resource.get('resourceType')}/{shown(resource['id'])}"
           if truthy(resource.get("id")) else None)
    return [k for k in (entry["fullUrl"], own) if k]


def _name_of(practitioner):
    name = _first(practitioner.get("name"))
    text = name.get("text")
    if text is None:
        parts = [*as_list(name.get("given")), name.get("family")]
        text = " ".join(shown(x) for x in parts if truthy(x))
    text = _text(text)
    return text.lower() if text else None


def _link_context(composition, bundle, context, custodian):
    """Author to PractitionerRole, custodian to facility, care plans to care team."""
    if not context and not custodian:
        return

    def find(reference):
        return next((e for e in context if reference and reference in _keys(e)), None)

    def of_type(kind):
        return [e for e in context if e["resource"].get("resourceType") == kind]

    def role_of(person):
        return next((r for r in of_type("PractitionerRole")
                     if _reference(r["resource"], "practitioner") in _keys(person)), None)

    author, role = composition["author"][0], None
    if "display" in author and "reference" not in author:
        wanted = author["display"].strip().lower()
        hits = [p for p in of_type("Practitioner") if _name_of(p["resource"]) == wanted]
        if len(hits) == 1:
            role = role_of(hits[0])
            composition["author"] = [{"reference": (role or hits[0])["fullUrl"],
                                      "display": author["display"]}]
    else:
        target = find(author["reference"])
        kind = target and target["resource"].get("resourceType")
        role = (target if kind == "PractitionerRole"
                else role_of(target) if kind == "Practitioner" else None)

    def root(entry):
        seen, current = [entry["fullUrl"]], entry
        while True:
            up = find(_reference(current["resource"], "partOf"))
            if not up or up["fullUrl"] in seen:
                return current
            seen.append(up["fullUrl"])
            current = up

    if custodian:
        composition["custodian"] = ({"reference": custodian}
                                    if REFERENCE_LIKE.fullmatch(custodian)
                                    else {"display": custodian[:200]})
    else:
        own = role and find(_reference(role["resource"], "organization"))
        top = [o for o in of_type("Organization") if not truthy(o["resource"].get("partOf"))]
        pick = root(own) if own else top[0] if len(top) == 1 else None
        if pick:
            composition["custodian"] = {"reference": pick["fullUrl"]}

    teams = of_type("CareTeam")
    if teams:
        for entry in bundle["entry"]:
            resource = entry["resource"]
            if resource.get("resourceType") == "CarePlan" and not resource.get("careTeam"):
                resource["careTeam"] = [{"reference": t["fullUrl"]} for t in teams]


def _provenance(composition, bundle, assembly):
    def agent(code, display, who):
        return {"type": {"coding": [{"system": f"{HL7}/provenance-participant-type",
                                     "code": code, "display": display}]}, "who": who}

    author = composition["author"][0]
    agents = [
        agent("author", "Author", dict(author)),
        agent("assembler", "Assembler",
              {"display": "Chakudya Nutrition Registry (CNR) FHIR facade"}),
    ]
    if composition.get("custodian"):
        agents.append(agent("custodian", "Custodian", dict(composition["custodian"])))
    entity = [{"role": "source", "what": {"reference": e["fullUrl"]}} for e in bundle["entry"]
              if e["resource"].get("resourceType") == "Provenance" and e.get("fullUrl")]
    return assembly.entry({
        "resourceType": "Provenance",
        "meta": {"profile": [
            f"{assembly.base}/fhir/StructureDefinition/ncp-document-provenance"]},
        "target": [{"reference": bundle["entry"][0]["fullUrl"]}],
        "recorded": assembly.now,
        "activity": {"coding": [{"system": f"{HL7}/v3-DataOperation", "code": "CREATE",
                                 "display": "create"}]},
        "agent": agents,
        **({"entity": entity} if entity else {})})


def _refused(messages):
    error = RefusedAll(messages)
    error.status = 422
    return error


def document(body, base, now, new_uuid=uuid.uuid4):
    if not isinstance(body, dict) or body.get("resourceType") != "Parameters":
        raise Refused('Body must be a FHIR Parameters resource (resourceType: "Parameters").')
    p = read_all(body.get("parameter"))
    status = _text(p.first("status")) or "final"
    if status not in STATUSES:
        raise RefusedAll([f"Parameter 'status' must be one of {', '.join(STATUSES)}."])

    assembly = _Assembly(base, now, new_uuid)
    parameters, context = assembly.split_context(body.get("parameter"))
    bundle = assembly.build(parameters)
    composition = bundle["entry"][0]["resource"]
    context = [assembly.entry(resource, url) for url, resource in context]
    for entry in context:
        entry["resource"] = dict(entry["resource"])
    bundle["entry"] += context
    _link_context(composition, bundle, context, _text(p.first("custodian")))

    identifier = {"system": "urn:ietf:rfc:3986", "value": assembly.urn()}
    bundle["identifier"] = identifier
    composition["identifier"] = dict(identifier)
    composition["status"] = status
    who = _or(composition["subject"].get("display"), composition["subject"]["reference"])
    authors = ", ".join(a.get("display", a.get("reference")) for a in composition["author"])
    titles = "; ".join(_escape(s["title"]) for s in composition["section"])
    composition["text"] = {"status": "generated", "div": (
        f"{XHTML}<p><b>{_escape(composition['title'])}</b></p>"
        f"<p>Patient: {_escape(who)}. Author: {_escape(authors)}. "
        f"Date: {_escape(composition['date'])}. Status: {status}.</p>"
        f"<p>Sections: {titles}. {len(bundle['entry']) - 1} supporting entries.</p></div>")}

    level = _text(p.first("confidentiality")) or "N"
    if level not in CONFIDENTIALITY:
        allowed = ", ".join(CONFIDENTIALITY)
        raise RefusedAll([f"Parameter 'confidentiality' must be one of {allowed}."])
    security = [{"system": f"{HL7}/v3-Confidentiality", "code": level,
                 "display": CONFIDENTIALITY[level]}]
    composition["confidentiality"] = level
    for resource, profile in ((composition, "adime-composition"),
                              (bundle, "adime-document-bundle")):
        resource["meta"] = {"profile": [f"{base}/fhir/StructureDefinition/{profile}"],
                            "security": security}
    bundle["entry"].append(_provenance(composition, bundle, assembly))

    found = check_document(bundle)
    if found.errors:
        raise _refused(found.errors)
    errors, _ = r4.check(bundle, base)
    if errors:
        raise _refused([f"R4: {message} ({path})" for path, message in errors])
    return bundle
