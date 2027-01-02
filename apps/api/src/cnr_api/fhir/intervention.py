"""POST /fhir/CarePlan/$intervene, ported from the old API. Pure.

NCP step 3: the dietitian's plan, checked and shaped into a CarePlan with its Goals,
NutritionOrders, ServiceRequests, Tasks and Provenance. Nothing here decides the plan,
sends a referral or notifies anyone.
Ported from src/fhirIntervention.js and the part of src/fhirNcp.js it builds on.
Unlike the old API, a repeated part sent without nested parts is refused (it crashed
there), and a Provenance with nothing to list has no empty `entity`.
tests/fixtures/fhir_intervene.json holds the old API's answers.
"""

import datetime
import math
import re
import uuid

from cnr_api.fhir import ncp_codes
from cnr_api.fhir.growth import UCUM, Refused, number, plain, text_of
from cnr_api.fhir.screening import _read, _system, _text

SNOMED = "http://snomed.info/sct"
HL7 = "http://terminology.hl7.org/CodeSystem"
DAY = 86400000
NOTE = ("Intervention content is clinician-supplied; Chakudya only validates and shapes it "
        "into FHIR. Screening/assessment aid only, not a diagnosis. A registered dietitian "
        "or clinician confirms findings.")

_REF = r"(https?://\S+/)?{}/[A-Za-z0-9\-.]{{1,64}}"
_URN = r"urn:uuid:[0-9a-fA-F-]{36}"
REF_CONDITION = re.compile(f"{_REF.format('Condition')}|{_URN}")
REF_ENCOUNTER = re.compile(f"{_REF.format('Encounter')}|{_URN}")
REF_ANY = re.compile(f"{_REF.format('[A-Za-z]+')}|{_URN}")
REF_ALLERGY = re.compile(_REF.format("AllergyIntolerance"))
REF_ORDERER = re.compile(_REF.format("(Practitioner|PractitionerRole)"))
FHIR_TIME = re.compile(
    r"(\d{4})(?:-(\d{2})(?:-(\d{2})"
    r"(?:T(\d{2}):(\d{2}):(\d{2})(?:\.\d{1,9})?(Z|[+-]\d{2}:\d{2}))?)?)?",
    re.ASCII,
)

PRIORITIES = ("routine", "urgent", "asap", "stat")
RATE_UNITS = {"ml/h", "ml/hr", "ml/hour"}
VOLUME_UNITS = {"ml": 1, "l": 1000}
NUTRIENT_UNITS = (
    "g", "mg", "ug", "µg", "mcg", "kcal", "kj", "mmol", "meq", "g/d", "mg/d", "ug/d",
    "µg/d", "kcal/d", "kj/d", "mmol/d", "meq/d",
)
ACTIVITY = {
    "education": ("Nutrition education", "topic"),
    "counseling": ("Nutrition counseling", "topic"),
    "coordination": ("Coordination of nutrition care", "reason"),
}
ORDER_KINDS = ("oral-diet", "supplement", "enteral-formula")


class RefusedAll(Refused):
    """Every problem found, one issue each."""

    def __init__(self, messages):
        super().__init__(messages[0])
        self.outcome = {"resourceType": "OperationOutcome", "issue": [
            {"severity": "error", "code": "invalid", "diagnostics": m} for m in messages]}


class Parts:
    """A Parameters list by name. Names repeat, and nested `part` lists are Parts."""

    def __init__(self, items):
        self.values = {}
        for p in items if isinstance(items, list) else []:
            if not isinstance(p, dict) or not isinstance(p.get("name"), str):
                continue
            if isinstance(p.get("part"), list):
                found, value = True, Parts(p["part"])
            else:
                found, value = _read(p)
            if found:
                self.values.setdefault(p["name"], []).append(value)

    def has(self, name):
        return name in self.values

    def get(self, name):
        return self.values.get(name, [None])[0]

    def all(self, name):
        return self.values.get(name, [])

    def text(self, name):
        return _text(self.get(name))

    def texts(self, name):
        return [t for t in map(_text, self.all(name)) if t]


def parse_time(text):
    """(milliseconds, precision) for a FHIR date or dateTime, else None."""
    match = FHIR_TIME.fullmatch(text) if isinstance(text, str) else None
    if not match:
        return None
    year, month, day, hour, minute, second, zone = match.groups()
    if int(year) < 1800:
        return None
    offset = datetime.timedelta()
    if zone and zone != "Z":
        hours, minutes = int(zone[1:3]), int(zone[4:6])
        if hours > 14 or minutes > 59:
            return None
        offset = datetime.timedelta(hours=hours, minutes=minutes) * (-1 if zone[0] == "-" else 1)
    try:
        at = datetime.datetime(int(year), int(month or 1), int(day or 1), int(hour or 0),
                               int(minute or 0), int(second or 0), tzinfo=datetime.UTC)
        at -= offset
    except (ValueError, OverflowError):
        return None
    precision = "instant" if hour else "day" if day else "month" if month else "year"
    return int(at.timestamp() * 1000), precision


def _midnight(ms):
    return math.floor(ms / DAY) * DAY


def _refs(values):
    return [{"reference": v} for v in values]


def _concept(system, code, **more):
    return {"coding": [{"system": system, "code": code, **more}]}


def _party(value):
    text = _text(value)
    if not text:
        return None
    return {"reference": text} if REF_ANY.fullmatch(text) else {"display": text[:200]}


def _quantity(q):
    if not isinstance(q, dict) or number(q.get("value")) is None:
        return None
    unit = q["unit"] if q.get("unit") is not None else q.get("code")
    out = {"value": plain(q["value"])}
    if unit:
        out["unit"] = unit
    if q.get("code") or q.get("unit"):
        out["system"] = q["system"] if q.get("system") is not None else UCUM
        out["code"] = q["code"] if q.get("code") is not None else q.get("unit")
    return out


def _unit_of(q):
    return _text(q.get("code")) or _text(q.get("unit"))


def _measured(q):
    return isinstance(q, dict) and number(q.get("value")) is not None


def _nested(p, name):
    values = p.all(name)
    for index, value in enumerate(values):
        if not isinstance(value, Parts):
            raise RefusedAll([f"{name}[{index}] must be a part with nested parts."])
    return values


def _conditions(p):
    """(reference, Condition) for each diagnosis supplied as `resource`."""
    out = []
    for resource in p.all("resource"):
        if not isinstance(resource, dict):
            continue
        entries = [{"resource": resource}]
        if resource.get("resourceType") == "Bundle":
            entries = resource.get("entry") or []
        for entry in entries:
            condition = entry.get("resource") if isinstance(entry, dict) else None
            if not isinstance(condition, dict) or condition.get("resourceType") != "Condition":
                continue
            ref = entry.get("fullUrl")
            if ref is None and condition.get("id"):
                ref = f"Condition/{condition['id']}"
            if ref:
                out.append((ref, condition))
    return out


def _status_of(condition, field):
    try:
        return condition[field]["coding"][0]["code"]
    except (KeyError, IndexError, TypeError):
        return None


class _Plan:
    def __init__(self, body, base, now, new_uuid, terms):
        self.terms = terms
        self.p = Parts(body.get("parameter"))
        self.base, self.now, self.new_uuid = base, now, new_uuid
        self.now_ms = parse_time(now)[0]
        self.today = _midnight(self.now_ms)
        self.errors, self.notes = [], []

    def entry(self, resource):
        return {"fullUrl": f"urn:uuid:{self.new_uuid()}", "resource": resource}

    def warn(self, message, label):
        self.notes.append({"severity": "warning", "code": "incomplete",
                           "diagnostics": message, "expression": [label]})

    def stop(self):
        if self.errors:
            raise RefusedAll(self.errors)

    # ── plan-level inputs ──

    def read_diagnosis(self):
        p = self.p
        conditions = _conditions(p)
        for ref, condition in conditions:
            verification = _status_of(condition, "verificationStatus")
            if verification in ("entered-in-error", "refuted"):
                self.errors.append(f"Condition {ref} is {verification}; "
                                   "a plan cannot address it.")
            clinical = _status_of(condition, "clinicalStatus")
            if clinical in ("resolved", "inactive", "remission"):
                self.notes.append({"severity": "warning", "code": "business-rule",
                                   "diagnostics": f"Condition {ref} is {clinical}; check that "
                                                  "the plan still needs to address it."})
        subject = p.text("subject")
        patients = []
        for _, condition in conditions:
            patient = (condition.get("subject") or {}).get("reference")
            if patient and patient not in patients:
                patients.append(patient)
        if len(patients) > 1:
            self.errors.append("The supplied Conditions belong to different patients "
                               f"({', '.join(patients)}).")
        elif patients:
            if subject and subject != patients[0]:
                self.errors.append(f"'subject' {subject} is not the patient of the supplied "
                                   f"diagnosis ({patients[0]}).")
            subject = subject or patients[0]
        if not subject or len(subject) > 200:
            self.stop()
            raise Refused("Parameter 'subject' is required (e.g. valueString \"Patient/123\").")

        explicit = p.texts("addresses")
        known = [ref for ref, _ in conditions]
        for address in explicit:
            if not REF_CONDITION.fullmatch(address):
                self.errors.append(f'addresses "{address[:80]}" must be a Condition reference '
                                   '("Condition/123" or a urn:uuid).')
            elif known and address not in known:
                self.errors.append(f"addresses {address} does not resolve in the supplied "
                                   "diagnosis Bundle.")
        self.subject = subject
        self.addresses = explicit or known

    def read_plan(self):
        p = self.p
        self.encounter = p.text("encounter")
        if self.encounter and not REF_ENCOUNTER.fullmatch(self.encounter):
            self.errors.append("'encounter' must be an Encounter reference such as "
                               f'"Encounter/456" (got "{self.encounter[:80]}").')
        self.author = _party(p.get("author"))
        self.sources = p.texts("source")
        if self.sources and not self.author:
            self.errors.append("'source' needs an 'author': provenance records who recorded "
                               "the plan from which sources.")
        self.status = p.text("status") or "draft"
        self.intent = p.text("intent") or "proposal"
        if self.status not in ("draft", "active"):
            self.errors.append("'status' must be draft or active.")
        if self.intent not in ("proposal", "plan", "order"):
            self.errors.append("'intent' must be proposal, plan or order.")

        start_text = p.text("effectiveDateTime")
        start = parse_time(start_text) if start_text else None
        if start_text and not start:
            self.errors.append(f'effectiveDateTime "{start_text}" is not a valid FHIR date '
                               "or dateTime.")
        self.start = start_text or self.now
        self.end = p.text("endDate")
        if self.end is None:
            return
        end = parse_time(self.end)
        if not end or end[1] != "day":
            self.errors.append(f'endDate "{self.end}" must be a full date (YYYY-MM-DD).')
        elif start and end[0] < _midnight(start[0]):
            self.errors.append("endDate is before the plan's start.")
        elif not start and end[0] < self.today:
            self.errors.append("endDate is in the past.")

    def due_date(self, raw, label):
        text = _text(raw)
        if text is None:
            return None
        due = parse_time(text)
        if not due or due[1] not in ("day", "instant"):
            self.errors.append(f'{label}.dueDate "{text}" must be a FHIR date (YYYY-MM-DD) or '
                               "dateTime with timezone.")
            return None
        if due[0] < (self.today if due[1] == "day" else self.now_ms - 5 * 60000):
            self.errors.append(f"{label}.dueDate {text} is in the past.")
            return None
        return text

    def priority(self, raw, label):
        text = _text(raw)
        if text is None:
            return None
        if text not in PRIORITIES:
            self.errors.append(f"{label}.priority must be one of {', '.join(PRIORITIES)}.")
            return None
        return text

    def check_code(self, code, allowed, label):
        wrong = ncp_codes.problem(code, allowed, self.terms, label)
        if wrong:
            self.errors.append(wrong)

    def ncp_codings(self, part, domain, label):
        """The NCP interventions that an activity or order says it is."""
        codes = part.texts("ncpCode")
        for code in codes:
            self.check_code(code, ncp_codes.ACTIVITIES[domain], f"{label}.ncpCode")
        named = dict.fromkeys(filter(None, map(ncp_codes.normal, codes)))
        return [ncp_codes.coding(self.base, c, self.terms) for c in named]

    # ── goals ──

    def check_goal(self, g, label):
        code = g.text("measureCode")
        if ncp_codes.normal(code) and not g.text("measureSystem"):
            self.check_code(code, ncp_codes.MEASURES, f"{label}.measureCode")
            if not g.text("measure"):
                self.errors.append(f"{label}.measureCode needs 'measure' (what is measured, in words).")
        start_text = g.text("startDate")
        start = parse_time(start_text) if start_text else None
        if start_text and not start:
            self.errors.append(f'{label}.startDate "{start_text}" is not a valid FHIR date or '
                               "dateTime.")
        due_text = g.text("dueDate")
        if due_text is None:
            self.warn(f"{label} has no dueDate: a goal needs a target date to be reviewed "
                      "against.", label)
        else:
            due = parse_time(due_text)
            if not due or due[1] != "day":
                self.errors.append(f'{label}.dueDate "{due_text}" must be a full date '
                                   "(YYYY-MM-DD).")
            elif start and due[0] < _midnight(start[0]):
                self.errors.append(f"{label}.dueDate {due_text} is before its startDate.")
            elif not start and due[0] < self.today:
                self.errors.append(f"{label}.dueDate {due_text} is in the past.")

        target, baseline = g.get("target"), g.get("baseline")
        direction = g.text("direction")
        if not _measured(target):
            if g.text("measure"):
                self.warn(f"{label} names a measure but has no numeric 'target', so it cannot "
                          "be evaluated.", label)
            return
        unit = _unit_of(target)
        if not unit:
            self.errors.append(f"{label}.target needs a unit; units are never guessed.")
        if _measured(baseline):
            before = _unit_of(baseline)
            aim, was = target["value"], baseline["value"]
            if not before:
                self.errors.append(f"{label}.baseline needs a unit; units are never guessed.")
            elif unit and before.lower() != unit.lower():
                self.errors.append(f'{label}: baseline unit "{before}" differs from target unit '
                                   f'"{unit}"; use one unit so progress can be evaluated.')
            if direction == "increase" and aim <= was:
                self.errors.append(f"{label}: target {text_of(aim)} is not above baseline "
                                   f"{text_of(was)} for an increase goal.")
            if direction == "decrease" and aim >= was:
                self.errors.append(f"{label}: target {text_of(aim)} is not below baseline "
                                   f"{text_of(was)} for a decrease goal.")
        if not g.text("measure"):
            self.warn(f"{label} has a target but no 'measure' (what is measured).", label)
        if not direction:
            self.warn(f"{label} has a target but no 'direction'; Goal/$evaluate needs increase, "
                      "decrease or maintain.", label)

    def goal(self, g, label):
        description = g.text("description")
        if not description:
            raise Refused(f"{label}.description is required.")
        goal = {
            "resourceType": "Goal",
            "lifecycleStatus": "proposed" if self.status == "draft" else "active",
            "category": [_concept(_system(self.base, "ncp-step"), "nutrition-intervention")],
            "description": {"text": description},
            "subject": {"reference": self.subject},
            "startDate": (g.text("startDate") or self.now)[:10],
        }
        priority = g.text("priority")
        if priority is not None:
            if priority not in ("high", "medium", "low"):
                raise Refused(f"{label}.priority must be high, medium or low.")
            goal["priority"] = _concept(f"{HL7}/goal-priority", f"{priority}-priority")
        target = _quantity(g.get("target"))
        baseline = _quantity(g.get("baseline"))
        direction = g.text("direction")
        if direction not in (None, "increase", "decrease", "maintain"):
            raise Refused(f"{label}.direction must be increase, decrease or maintain.")
        for name, read in (("target", target), ("baseline", baseline)):
            if g.get(name) and not read:
                raise Refused(f"{label}.{name} must be a Quantity with a numeric value.")
        measure, due = g.text("measure"), g.text("dueDate")
        if target or measure or due:
            t = {}
            if measure:
                t["measure"] = {"text": measure}
                code = g.text("measureCode")
                if code:
                    t["measure"]["coding"] = [ncp_codes.measure(
                        self.base, code, g.text("measureSystem"), self.terms, measure)]
            if target:
                t["detailQuantity"] = target
            if due:
                t["dueDate"] = due
            goal["target"] = [t]
        extension = []
        if direction:
            extension.append({"url": f"{self.base}/fhir/StructureDefinition/goal-direction",
                              "valueCode": direction})
        if baseline:
            extension.append({"url": f"{self.base}/fhir/StructureDefinition/goal-baseline",
                              "valueQuantity": baseline})
        if extension:
            goal["extension"] = extension
        if self.addresses:
            goal["addresses"] = _refs(self.addresses)
        if self.author and REF_ORDERER.fullmatch(self.author.get("reference", "")):
            goal["expressedBy"] = self.author
        return goal

    # ── nutrition orders ──

    def check_order(self, o, label):
        """Unit, range and schedule checks. Returns what is added to the order later."""
        kind = o.text("kind")
        ncp = self.ncp_codings(o, "nutritionOrder", label)
        for nutrient in o.all("nutrient"):
            if not isinstance(nutrient, Parts):
                continue
            amount = nutrient.get("amount")
            if _measured(amount) and (_unit_of(amount) or "").lower() not in NUTRIENT_UNITS:
                self.errors.append(
                    f'{label}.nutrient "{nutrient.text("name") or ""}": amount needs a '
                    f"recognised unit ({', '.join(NUTRIENT_UNITS)}); units are never guessed.")
        extras = {"ncp": ncp}
        quantity = o.get("quantity")
        if kind == "supplement" and _measured(quantity):
            if not _unit_of(quantity):
                self.errors.append(f"{label}.quantity needs a unit (e.g. mL, g, packet); "
                                   "units are never guessed.")
            elif quantity["value"] <= 0:
                self.errors.append(f"{label}.quantity must be above 0.")
        if kind == "enteral-formula":
            self.check_feed(o, label, extras)

        if o.has("timesPerDay"):
            times = number(o.get("timesPerDay"))
            if times is None or times != int(times) or not 1 <= times <= 24:
                self.errors.append(f"{label}.timesPerDay must be a whole number from 1 to 24.")
            else:
                extras["timesPerDay"] = int(times)
        for field in ("startDate", "endDate"):
            text = o.text(field)
            if text is None:
                continue
            parsed = parse_time(text)
            if not parsed or parsed[1] != "day":
                self.errors.append(f'{label}.{field} "{text}" must be a full date '
                                   "(YYYY-MM-DD).")
            else:
                extras[field] = text
        if extras.get("endDate", "9999") < extras.get("startDate", ""):
            self.errors.append(f"{label}.endDate is before startDate.")
        for field in ("foodPreference", "excludeFood", "allergyIntolerance"):
            extras[field] = o.texts(field)
        for allergy in extras["allergyIntolerance"]:
            if not REF_ALLERGY.fullmatch(allergy):
                self.errors.append(
                    f'{label}.allergyIntolerance "{allergy[:80]}" must be an '
                    'AllergyIntolerance reference ("AllergyIntolerance/123").')
        return extras

    def check_feed(self, o, label, extras):
        rate, volume = o.get("rate"), o.get("maxVolume")
        if _measured(rate):
            unit, value = _unit_of(rate), rate["value"]
            if (unit or "").lower() not in RATE_UNITS:
                self.errors.append(f'{label}.rate must be in mL/h (got "{unit or "no unit"}").')
            elif value <= 0 or value > 1000:
                self.errors.append(f"{label}.rate {text_of(value)} mL/h is outside the "
                                   "plausible range (above 0 to 1000).")
            else:
                extras["rate"] = {"value": plain(value), "unit": "mL/h", "system": UCUM,
                                  "code": "mL/h"}
        if _measured(volume):
            unit, value = _unit_of(volume), volume["value"]
            factor = VOLUME_UNITS.get((unit or "").lower())
            if not factor:
                self.errors.append(f"{label}.maxVolume must be in mL or L "
                                   f'(got "{unit or "no unit"}").')
            elif value <= 0 or value * factor > 20000:
                self.errors.append(f"{label}.maxVolume {text_of(value)} {unit} is outside the "
                                   "plausible range (above 0 to 20000 mL).")
            else:
                extras["maxVolume"] = {"value": plain(value * factor), "unit": "mL",
                                       "system": UCUM, "code": "mL"}

    def order(self, o, label, extras):
        base = self.base
        order = {"resourceType": "NutritionOrder", "status": self.status, "intent": self.intent,
                 "patient": {"reference": self.subject}, "dateTime": self.now}
        if self.addresses:
            order["extension"] = [
                {"url": f"{base}/fhir/StructureDefinition/addresses-condition",
                 "valueReference": {"reference": a}} for a in self.addresses]
        if extras["ncp"]:
            order.setdefault("extension", []).extend(
                {"url": f"{base}/fhir/StructureDefinition/ncp-intervention",
                 "valueCodeableConcept": {"coding": [c]}} for c in extras["ncp"])
        kind = o.text("kind")
        if kind == "oral-diet":
            order["oralDiet"] = detail = self.oral_diet(o, label)
        elif kind == "supplement":
            detail = self.supplement(o, label)
            order["supplement"] = [detail]
        elif kind == "enteral-formula":
            order["enteralFormula"] = detail = self.enteral(o, label, extras)
        else:
            raise Refused(f"{label}.kind must be {', '.join(ORDER_KINDS[:2])} or "
                          f"{ORDER_KINDS[2]}.")

        if self.encounter:
            order["encounter"] = {"reference": self.encounter}
        if self.author and REF_ORDERER.fullmatch(self.author.get("reference", "")):
            order["orderer"] = self.author
        if extras["allergyIntolerance"]:
            order["allergyIntolerance"] = _refs(extras["allergyIntolerance"])
        for field, key in (("foodPreference", "foodPreferenceModifier"),
                           ("excludeFood", "excludeFoodModifier")):
            if extras[field]:
                order[key] = [{"text": t} for t in extras[field]]
        repeat = {}
        if "timesPerDay" in extras:
            repeat = {"frequency": extras["timesPerDay"], "period": 1, "periodUnit": "d"}
        bounds = {k: extras[f"{k}Date"] for k in ("start", "end") if f"{k}Date" in extras}
        if bounds:
            repeat["boundsPeriod"] = bounds
        if repeat:
            timing = {"repeat": repeat}
            if kind == "enteral-formula":
                first = (detail.get("administration") or [{}])[0]
                detail["administration"] = [{**first, "schedule": timing}]
            else:
                detail["schedule"] = [timing]
        return order

    def oral_diet(self, o, label):
        oral = {}
        if o.text("type"):
            oral["type"] = [{"text": o.text("type")}]
        nutrients = []
        for n in o.all("nutrient"):
            name = n.text("name") if isinstance(n, Parts) else None
            amount = _quantity(n.get("amount")) if isinstance(n, Parts) else None
            if not name or not amount:
                raise Refused(f"{label}.nutrient needs 'name' and a numeric 'amount' Quantity.")
            nutrients.append({"modifier": {"text": name}, "amount": amount})
        if nutrients:
            oral["nutrient"] = nutrients
        if o.texts("texture"):
            oral["texture"] = [{"modifier": {"text": t}} for t in o.texts("texture")]
        if o.texts("fluidConsistency"):
            oral["fluidConsistencyType"] = [{"text": t} for t in o.texts("fluidConsistency")]
        if o.text("instruction"):
            oral["instruction"] = o.text("instruction")
        if not oral:
            raise Refused(f"{label}: oral-diet needs at least one of type, nutrient, texture, "
                          "fluidConsistency or instruction.")
        return oral

    def supplement(self, o, label):
        kind, product = o.text("type"), o.text("productName")
        if not kind and not product:
            raise Refused(f"{label}: supplement needs 'type' and/or 'productName'.")
        out = {}
        if kind:
            out["type"] = {"text": kind}
        if product:
            out["productName"] = product
        if o.get("quantity"):
            out["quantity"] = _quantity(o.get("quantity"))
            if not out["quantity"]:
                raise Refused(f"{label}.quantity must be a Quantity with a numeric value.")
        if o.text("instruction"):
            out["instruction"] = o.text("instruction")
        return out

    def enteral(self, o, label, extras):
        formula, product = o.text("baseFormulaType"), o.text("productName")
        if not formula and not product:
            raise Refused(f"{label}: enteral-formula needs 'baseFormulaType' and/or "
                          "'productName'.")
        out = {}
        if formula:
            out["baseFormulaType"] = {"text": formula}
        if product:
            out["baseFormulaProductName"] = product
        if o.text("route"):
            out["routeofAdministration"] = {"text": o.text("route")}
        for name in ("rate", "maxVolume"):
            if not o.get(name):
                continue
            quantity = extras.get(name) or _quantity(o.get(name))
            if not quantity:
                raise Refused(f"{label}.{name} must be a Quantity with a numeric value.")
            if name == "rate":
                out["administration"] = [{"rateQuantity": quantity}]
            else:
                out["maxVolumeToDeliver"] = quantity
        if o.text("instruction"):
            out["administrationInstruction"] = o.text("instruction")
        return out

    # ── education, counseling, coordination, follow-up, referral ──

    def read_activities(self):
        specs = []
        for domain, (display, required) in ACTIVITY.items():
            for i, x in enumerate(_nested(self.p, domain)):
                label = f"{domain}[{i}]"
                notes = []
                if domain == "education":
                    notes = [("Audience", x.text("audience")), ("Method", x.text("method"))]
                elif domain == "counseling":
                    notes = [("Approach", x.text("approach"))]
                else:
                    notes = [("With", x.text("with"))]
                shown = [f"{name}: {value}" for name, value in notes if value]
                specs.append({
                    "domain": domain, "display": display, "label": label,
                    "ncp": self.ncp_codings(x, domain, label),
                    "required": required, "text": x.text(required),
                    "performer": _party(x.get("assignedTo")),
                    "owner": _party(x.get("assignedTo")),
                    "due": self.due_date(x.get("dueDate"), label),
                    "priority": self.priority(x.get("priority"), label),
                    "task_note": x.text("note"),
                    "note": " | ".join(filter(None, [*shown, x.text("note")])),
                })
        for i, x in enumerate(_nested(self.p, "followUp")):
            label = f"followUp[{i}]"
            reason = x.text("reason")
            if not reason:
                self.errors.append(f"{label}.reason (what the follow-up is for) is required.")
            if not x.has("dueDate"):
                self.errors.append(f"{label}.dueDate is required: a follow-up without a date "
                                   "cannot be scheduled.")
            monitor, method = x.texts("monitor"), x.text("method")
            note = " | ".join(filter(None, [
                method and f"Method: {method}",
                monitor and f"Monitor: {'; '.join(monitor)}", x.text("note")]))
            specs.append({
                "domain": "follow-up", "display": "Nutrition follow-up", "label": label,
                "text": reason and f"Nutrition follow-up: {reason}", "reason": reason,
                "performer": _party(x.get("assignedTo")), "owner": _party(x.get("assignedTo")),
                "due": self.due_date(x.get("dueDate"), label),
                "priority": self.priority(x.get("priority"), label),
                "note": note, "task_note": note, "new": True,
            })
        for i, x in enumerate(_nested(self.p, "referral")):
            label = f"referral[{i}]"
            to, reason = x.text("to"), x.text("reason")
            if not to:
                self.errors.append(f"{label}.to (the service or professional referred to) is "
                                   "required.")
            if not reason:
                self.errors.append(f"{label}.reason is required.")
            performer = _party(x.get("performer"))
            specs.append({
                "domain": "referral", "ncp": self.ncp_codings(x, "referral", label),
                "display": "Referral to another professional or service", "label": label,
                "text": to and f"Referral to {to}", "reason": reason, "performer": performer,
                "owner": performer, "due": self.due_date(x.get("dueDate"), label),
                "priority": self.priority(x.get("priority"), label),
                "note": x.text("note"), "task_note": x.text("note"), "new": True,
                "referral": True,
            })
        return specs

    def request(self, spec):
        if "required" in spec and not spec["text"]:
            raise Refused(f"{spec['label']}.{spec['required']} is required.")
        category = [
            _concept(_system(self.base, "ncp-step"), "nutrition-intervention"),
            _concept(_system(self.base, "ncp-intervention-domain"), spec["domain"],
                     display=spec["display"]),
        ]
        if spec.get("referral"):
            category.append(_concept(SNOMED, "3457005", display="Patient referral"))
        request = {"resourceType": "ServiceRequest", "status": self.status,
                   "intent": self.intent, "category": category,
                   "code": {**({"coding": spec["ncp"]} if spec.get("ncp") else {}),
                            "text": spec["text"]}, "subject": {"reference": self.subject},
                   "authoredOn": self.now}
        if spec["priority"]:
            request["priority"] = spec["priority"]
        if spec["due"]:
            request["occurrenceDateTime"] = spec["due"]
        if self.encounter:
            request["encounter"] = {"reference": self.encounter}
        if self.author:
            request["requester"] = self.author
        if spec["performer"]:
            request["performer"] = [spec["performer"]]
        if self.addresses:
            request["reasonReference"] = _refs(self.addresses)
        if spec.get("reason"):
            request["reasonCode"] = [{"text": spec["reason"]}]
        if spec["note"]:
            request["note"] = [{"text": spec["note"]}]
        return request

    def task(self, spec, request, plan_url):
        task = {
            "resourceType": "Task",
            "status": "draft" if self.status == "draft" else "requested",
            "intent": self.intent,
            "basedOn": [{"reference": plan_url}],
            "focus": {"reference": request["fullUrl"]},
            "code": _concept(_system(self.base, "ncp-intervention-domain"), spec["domain"],
                             display=spec["display"]),
            "description": request["resource"]["code"]["text"],
            "for": {"reference": self.subject},
            "authoredOn": self.now,
            "lastModified": self.now,
        }
        if self.encounter:
            task["encounter"] = {"reference": self.encounter}
        if self.author:
            task["requester"] = self.author
        if spec["owner"]:
            task["owner"] = spec["owner"]
        if spec["priority"]:
            task["priority"] = spec["priority"]
        if spec["due"]:
            task["restriction"] = {"period": {"end": spec["due"]}}
        if self.addresses:
            task["reasonReference"] = _refs(self.addresses)
        if spec.get("reason"):
            task["reasonCode"] = {"text": spec["reason"]}
        if spec["task_note"]:
            task["note"] = [{"text": spec["task_note"]}]
        return task

    def provenance(self, targets):
        resource = {
            "resourceType": "Provenance",
            "target": _refs(t["fullUrl"] for t in targets),
            "recorded": self.now,
            "activity": _concept(f"{HL7}/v3-DataOperation", "CREATE", display="create"),
            "agent": [{"type": _concept(f"{HL7}/provenance-participant-type", "author",
                                        display="Author"), "who": self.author}],
        }
        entity = [{"role": "derivation", "what": {"reference": a}} for a in self.addresses]
        entity += [{"role": "source", "what": {"display": s}} for s in self.sources]
        if entity:
            resource["entity"] = entity
        return resource

    def build(self):
        self.read_diagnosis()
        self.read_plan()
        goals = _nested(self.p, "goal")
        for i, g in enumerate(goals):
            self.check_goal(g, f"goal[{i}]")
        orders = _nested(self.p, "nutritionOrder")
        checked = [self.check_order(o, f"nutritionOrder[{i}]") for i, o in enumerate(orders)]
        specs = self.read_activities()
        self.stop()

        goal_entries = [self.entry(self.goal(g, f"goal[{i}]")) for i, g in enumerate(goals)]
        order_entries = [
            self.entry(self.order(o, f"nutritionOrder[{i}]", checked[i]))
            for i, o in enumerate(orders)]
        requested = [(s, self.entry(self.request(s))) for s in specs if not s.get("new")]
        if not (goal_entries or order_entries or specs):
            raise Refused("Nothing to plan: supply at least one 'goal', 'nutritionOrder', "
                          "'education', 'counseling', 'coordination', 'followUp' or "
                          "'referral' part.")

        plan = {
            "resourceType": "CarePlan", "status": self.status, "intent": self.intent,
            "category": [_concept(_system(self.base, "ncp-step"), "nutrition-intervention")],
            "title": self.p.text("title") or "Nutrition care plan",
            "subject": {"reference": self.subject}, "created": self.now,
            "period": {"start": self.start}, "note": [{"text": NOTE}],
        }
        if self.end:
            plan["period"]["end"] = self.end
        if self.encounter:
            plan["encounter"] = {"reference": self.encounter}
        if self.author:
            plan["author"] = self.author
        if self.addresses:
            plan["addresses"] = _refs(self.addresses)
        else:
            plan["note"].append({"text": "This plan is not linked to a nutrition diagnosis: no "
                                         "Condition was supplied or referenced ('resource' or "
                                         "'addresses')."})
            self.notes.append({
                "severity": "information", "code": "informational",
                "diagnostics": "The plan is not linked to a nutrition diagnosis (no "
                               "'resource' or 'addresses')."})
        if goal_entries:
            plan["goal"] = _refs(g["fullUrl"] for g in goal_entries)
        plan_entry = self.entry(plan)

        added = [(s, self.entry(self.request(s))) for s in specs if s.get("new")]
        requested += added
        activities = [e["fullUrl"] for e in order_entries]
        activities += [e["fullUrl"] for _, e in requested]
        if activities:
            plan["activity"] = [{"reference": {"reference": url}} for url in activities]

        tasks = [self.entry(self.task(s, e, plan_entry["fullUrl"]))
                 for s, e in requested if s.get("new") or s["owner"] or s["due"]]
        requests = [e for _, e in requested]
        entries = [plan_entry, *goal_entries, *order_entries, *requests, *tasks]
        if self.author:
            entries.append(self.entry(self.provenance(entries)))
        if self.notes:
            entries.append(self.entry({"resourceType": "OperationOutcome", "issue": self.notes}))
        return {"resourceType": "Bundle", "type": "collection", "entry": entries}


def intervene(body, base, now, new_uuid=uuid.uuid4, terms=None):
    """`terms` is {code: row} for the NCP codes in the request (ncp_codes.sent)."""
    if not isinstance(body, dict) or body.get("resourceType") != "Parameters":
        raise Refused('Body must be a FHIR Parameters resource (resourceType: "Parameters").')
    return _Plan(body, base, now, new_uuid, terms).build()
