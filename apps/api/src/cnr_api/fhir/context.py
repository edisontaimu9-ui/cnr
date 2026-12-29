"""POST /fhir/Bundle/$care-context, ported from src/fhirContext.js. Pure.

NCP step 6: the facility, clinicians, roles and care team behind a note, as linked FHIR
resources. It looks nobody up and verifies no registration number.
Unlike the old API, a part sent without nested parts is refused (it crashed there).
tests/fixtures/fhir_context.json holds the old API's answers.
"""

import re
import uuid

from cnr_api.fhir.document import REFERENCE_LIKE, _is_date
from cnr_api.fhir.growth import Refused
from cnr_api.fhir.intervention import RefusedAll
from cnr_api.fhir.observations import Parts, read_all
from cnr_api.fhir.r4 import milliseconds
from cnr_api.fhir.screening import _system, _text

LOCAL_ID = re.compile(r"[A-Za-z0-9_.-]{1,40}")
EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
ORG_TYPE_SYSTEM = "http://terminology.hl7.org/CodeSystem/organization-type"
ORG_TYPES = {
    "prov": "Healthcare Provider", "dept": "Hospital Department",
    "team": "Organizational team", "govt": "Government", "ins": "Insurance Company",
    "pay": "Payer", "edu": "Educational Institute", "reli": "Religious Institution",
    "crs": "Clinical Research Sponsor", "cg": "Community Group",
    "bus": "Non-Healthcare Business or Corporation", "other": "Other",
}
TEAM_STATUS = ("proposed", "active", "suspended", "inactive", "entered-in-error")
CARE_ROLES = {
    "dietitian": "Dietitian", "nutritionist": "Nutritionist",
    "nutrition-assistant": "Nutrition assistant", "physician": "Physician",
    "clinical-officer": "Clinical officer", "nurse": "Nurse", "pharmacist": "Pharmacist",
    "speech-language-therapist": "Speech and language therapist",
    "physiotherapist": "Physiotherapist", "occupational-therapist": "Occupational therapist",
    "psychologist": "Psychologist", "social-worker": "Social worker",
    "diabetes-educator": "Diabetes educator",
    "community-health-worker": "Community health worker", "other": "Other team role",
}
KINDS = {"organization": "Organization", "practitioner": "Practitioner",
         "role": "PractitionerRole"}


class _Context:
    def __init__(self, base, new_uuid):
        self.base, self.new_uuid = base, new_uuid
        self.errors, self.notes, self.entries = [], [], []
        self.local = {kind: {} for kind in KINDS}

    def bad(self, message):
        self.errors.append(message)

    def urn(self):
        return f"urn:uuid:{self.new_uuid()}"

    def add(self, url, resource):
        self.entries.append({"fullUrl": url, "resource": resource})

    def register(self, kind, parts):
        """(part, fullUrl, label) for each, remembering the local ids."""
        out = []
        for i, part in enumerate(parts):
            local = _text(part.first("id"))
            url = self.urn()
            if local:
                if not LOCAL_ID.fullmatch(local):
                    self.bad(f'{kind}[{i}]: id "{local}" must be 1-40 letters, digits, "_", '
                             '"." or "-".')
                elif local in self.local[kind]:
                    self.bad(f'{kind}: id "{local}" is used twice.')
                else:
                    self.local[kind][local] = url
            out.append((part, url, f'{kind} "{local}"' if local else f"{kind}[{i}]"))
        return out

    def link(self, kind, value, where):
        """A local id or an outside reference."""
        value = _text(value)
        if not value:
            return None
        if value in self.local[kind]:
            return {"reference": self.local[kind][value]}
        if REFERENCE_LIKE.fullmatch(value):
            return {"reference": value}
        self.bad(f'{where}: "{value}" is neither a {kind} id in this request nor a reference '
                 f'such as "{KINDS[kind]}/123".')
        return None

    def identifier(self, part, where):
        value = _text(part.first("identifier"))
        system = _text(part.first("identifierSystem"))
        if system and not value:
            self.bad(f"{where}: identifierSystem needs an identifier.")
        if not value:
            return None
        return [{**({"system": system} if system else {}), "value": value}]

    def telecom(self, part, where):
        out = []
        phone, email = _text(part.first("phone")), _text(part.first("email"))
        if phone:
            out.append({"system": "phone", "value": phone[:40]})
        if email:
            if EMAIL.fullmatch(email):
                out.append({"system": "email", "value": email})
            else:
                self.bad(f'{where}: email "{email}" is not a valid address.')
        return out

    def period(self, part, where):
        start, end = _text(part.first("periodStart")), _text(part.first("periodEnd"))
        for name, value in (("periodStart", start), ("periodEnd", end)):
            if value and not _is_date(value):
                self.bad(f'{where}: {name} "{value}" is not a valid FHIR date or dateTime.')
        if (start and end and _is_date(start) and _is_date(end)
                and milliseconds(end) < milliseconds(start)):
            self.bad(f"{where}: periodEnd is before periodStart.")
        return {**({"start": start} if start else {}), **({"end": end} if end else {})}

    def role_coding(self, value):
        value = _text(value)
        if not value:
            return None
        key = value.lower()
        if key not in CARE_ROLES:
            return {"text": value[:100]}
        return {"coding": [{"system": _system(self.base, "ncp-care-role"), "code": key,
                            "display": CARE_ROLES[key]}], "text": CARE_ROLES[key]}

    def organization(self, part, url, where):
        name = _text(part.first("name"))
        identifier = self.identifier(part, where)
        if not name and not identifier:
            self.bad(f"{where}: a name or an identifier is required.")
        kind = _text(part.first("type"))
        org = {"resourceType": "Organization", "active": True}
        if identifier:
            org["identifier"] = identifier
        if kind:
            key = kind.lower()
            org["type"] = [
                {"coding": [{"system": ORG_TYPE_SYSTEM, "code": key, "display": ORG_TYPES[key]}],
                 "text": ORG_TYPES[key]} if key in ORG_TYPES else {"text": kind[:100]}]
        if name:
            org["name"] = name[:200]
        telecom = self.telecom(part, where)
        if telecom:
            org["telecom"] = telecom
        address = {"text": _text(part.first("address")), "city": _text(part.first("city")),
                   "district": _text(part.first("district")),
                   "country": _text(part.first("country"))}
        if any(address.values()):
            org["address"] = [{k: v for k, v in address.items() if v}]
        parent = _text(part.first("partOf"))
        if parent:
            if part.first("id") and parent == part.first("id"):
                self.bad(f"{where}: an organization cannot be part of itself.")
            link = self.link("organization", parent, f"{where} partOf")
            if link:
                org["partOf"] = link
        self.add(url, org)

    def loops(self):
        """Organizations must not be part of each other."""
        orgs = {e["fullUrl"]: e["resource"] for e in self.entries}

        def parent(url):
            return orgs[url].get("partOf", {}).get("reference")

        for url in orgs:
            seen, current = {url}, parent(url)
            while current in orgs:
                if current in seen:
                    self.bad("Organizations are part of each other in a loop (partOf).")
                    break
                seen.add(current)
                current = parent(current)

    def practitioner(self, part, url, where):
        name, family = _text(part.first("name")), _text(part.first("family"))
        given = [g for g in map(_text, part.all("given")) if g]
        identifier = self.identifier(part, where)
        if not name and not family and not identifier:
            self.bad(f"{where}: a name (or family name) or an identifier is required.")
        r = {"resourceType": "Practitioner", "active": True}
        if identifier:
            r["identifier"] = identifier
        if family:
            r["name"] = [{"family": family, **({"given": given} if given else {}),
                          "text": name or " ".join([*given, family])}]
        elif name:
            words = name.split()
            r["name"] = [{"family": words[-1], "given": words[:-1], "text": name}
                         if len(words) >= 2 else {"text": name}]
        telecom = self.telecom(part, where)
        if telecom:
            r["telecom"] = telecom
        qualifications = []
        for i, q in enumerate(_nested(part.all("qualification"), f"{where} qualification")):
            here = f"{where} qualification[{i}]"
            code = _text(q.first("code"))
            if not code:
                self.bad(f"{here}: 'code' is required (e.g. \"Registered Dietitian\").")
                continue
            own = self.identifier(q, here)
            sent = _text(q.first("issuer"))
            issuer = None
            if sent:
                known = sent in self.local["organization"] or REFERENCE_LIKE.fullmatch(sent)
                issuer = (self.link("organization", sent, f"{here} issuer") if known
                          else {"display": sent[:200]})
            period = self.period(q, here)
            qualifications.append({
                **({"identifier": own} if own else {}), "code": {"text": code[:100]},
                **({"period": period} if period else {}),
                **({"issuer": issuer} if issuer else {})})
        if qualifications:
            r["qualification"] = qualifications
        self.add(url, r)

    def role(self, part, url, where):
        person = self.link("practitioner", part.first("practitioner"), f"{where} practitioner")
        if not person and not _text(part.first("practitioner")):
            self.bad(f"{where}: 'practitioner' is required (a practitioner id or "
                     '"Practitioner/123").')
        org = self.link("organization", part.first("organization"), f"{where} organization")
        if not org and not _text(part.first("organization")):
            self.notes.append(f"{where}: no organization, so the facility cannot be shown for "
                              "this role.")
        code = self.role_coding(part.first("role"))
        if not code:
            self.bad(f"{where}: 'role' is required (e.g. \"dietitian\").")
        r = {"resourceType": "PractitionerRole", "active": True}
        identifier = self.identifier(part, where)
        if identifier:
            r["identifier"] = identifier
        period = self.period(part, where)
        for name, value in (("period", period), ("practitioner", person), ("organization", org),
                            ("code", code and [code])):
            if value:
                r[name] = value
        specialty = _text(part.first("specialty"))
        if specialty:
            r["specialty"] = [{"text": specialty[:100]}]
        location = _text(part.first("location"))
        if location:
            r["location"] = [{"display": location[:200]}]
        telecom = self.telecom(part, where)
        if telecom:
            r["telecom"] = telecom
        self.add(url, r)
        return url, code

    def team(self, part, where, subject, encounter, role_codes, disciplines):
        status = _text(part.first("status")) or "active"
        if status not in TEAM_STATUS:
            self.bad(f"{where}: status must be one of {', '.join(TEAM_STATUS)}.")
        team = {"resourceType": "CareTeam", "meta": {"profile": [
            f"{self.base}/fhir/StructureDefinition/ncp-care-team"]},
            "status": status, "category": [{"text": "Nutrition care team"}]}
        name = _text(part.first("name"))
        if name:
            team["name"] = name[:200]
        if subject:
            team["subject"] = {"reference": subject}
        if encounter:
            team["encounter"] = {"reference": encounter}
        period = self.period(part, where)
        if period:
            team["period"] = period
        reason = _text(part.first("reason"))
        if reason:
            team["reasonCode"] = [{"text": reason[:200]}]
        manager = self.link("organization", part.first("managingOrganization"),
                            f"{where} managingOrganization")
        if manager:
            team["managingOrganization"] = [manager]
        members = _nested(part.all("member"), f"{where} member")
        if not members:
            self.bad(f"{where}: at least one 'member' is required.")
        if len(members) > 50:
            self.bad(f"{where}: at most 50 members.")
        seen, participants = set(), []
        for i, member in enumerate(members):
            here = f"{where} member[{i}]"
            role = _text(member.first("role"))
            person = _text(member.first("practitioner"))
            if bool(role) == bool(person):
                self.bad(f"{here}: give exactly one of 'role' (a PractitionerRole) or "
                         "'practitioner'.")
                continue
            link = (self.link("role", role, f"{here} role") if role
                    else self.link("practitioner", person, f"{here} practitioner"))
            if not link:
                continue
            if link["reference"] in seen:
                self.bad(f"{here}: the same member is listed twice.")
            seen.add(link["reference"])
            code = None
            if role:
                code = role_codes.get(link["reference"])
            elif _text(member.first("memberRole")):
                code = self.role_coding(member.first("memberRole"))
            else:
                self.notes.append(f"{here}: a practitioner without 'memberRole' has no role in "
                                  "the team.")
            coding = (code or {}).get("coding")
            disciplines.append(coding[0]["code"] if coding
                               else (code or {}).get("text", "unknown"))
            behalf = self.link("organization", member.first("onBehalfOf"), f"{here} onBehalfOf")
            during = self.period(member, here)
            participants.append({
                **({"role": [code]} if code else {}), "member": link,
                **({"onBehalfOf": behalf} if behalf else {}),
                **({"period": during} if during else {})})
        team["participant"] = participants
        self.add(self.urn(), team)


def _nested(parts, name):
    for i, part in enumerate(parts):
        if not isinstance(part, Parts):
            raise Refused(f"{name}[{i}] must be a part with nested parts.")
    return parts


def care_context(body, base, now, new_uuid=uuid.uuid4):
    if not isinstance(body, dict) or body.get("resourceType") != "Parameters":
        raise Refused('Body must be a FHIR Parameters resource (resourceType: "Parameters").')
    p = read_all(body.get("parameter"))
    orgs, people, roles, teams = (p.all(n) for n in
                                  ("organization", "practitioner", "role", "careTeam"))
    if not (orgs or people or roles or teams):
        message = ("Nothing to build. Supply at least one 'organization', 'practitioner', "
                   "'role' or 'careTeam' part.")
        raise RefusedAll([message])
    ctx = _Context(base, new_uuid)
    for parts, limit, name in ((orgs, 20, "organization"), (people, 50, "practitioner"),
                               (roles, 100, "role"), (teams, 5, "careTeam")):
        if len(parts) > limit:
            ctx.bad(f"At most {limit} {name} parts.")
        _nested(parts, name)

    subject, encounter = _text(p.first("subject")), _text(p.first("encounter"))
    if subject and not REFERENCE_LIKE.fullmatch(subject):
        ctx.bad("'subject' must be a reference such as \"Patient/123\".")
    if encounter and not REFERENCE_LIKE.fullmatch(encounter):
        ctx.bad("'encounter' must be a reference such as \"Encounter/456\".")
    if teams and not subject:
        ctx.bad("'subject' (the patient, e.g. \"Patient/123\") is required with a careTeam.")

    orgs = ctx.register("organization", orgs)
    people = ctx.register("practitioner", people)
    roles = ctx.register("role", roles)
    for part in orgs:
        ctx.organization(*part)
    ctx.loops()
    for part in people:
        ctx.practitioner(*part)
    role_codes = dict(ctx.role(*part) for part in roles)
    disciplines = []
    for i, part in enumerate(teams):
        ctx.team(part, f"careTeam[{i}]", subject, encounter, role_codes, disciplines)
    if teams and len(set(disciplines) - {"unknown"}) < 2:
        ctx.notes.append("The care team lists members of fewer than two disciplines; a "
                         "multidisciplinary team normally has at least two.")
    if ctx.errors:
        raise RefusedAll(ctx.errors)
    if ctx.notes:
        ctx.add(ctx.urn(), {"resourceType": "OperationOutcome", "issue": [
            {"severity": "information", "code": "informational", "diagnostics": n}
            for n in ctx.notes]})
    return {"resourceType": "Bundle", "type": "collection", "timestamp": now,
            "entry": ctx.entries}
