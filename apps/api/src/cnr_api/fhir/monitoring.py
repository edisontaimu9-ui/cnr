"""POST /fhir/Goal/$evaluate and /fhir/CarePlan/$monitor, ported from the old API. Pure.

NCP step 4: the dietitian's follow-up values compared with a baseline, and each goal's
progress. A goal that is off track gets a review Task and a DRAFT successor CarePlan;
the original plan is never edited. Nothing here decides the revised plan or notifies anyone.
Ported from src/fhirMonitoring.js and the goal rules in src/fhirNcp.js. Unlike the old API,
a `goal` sent without nested parts is refused by $evaluate (it crashed there).
tests/fixtures/fhir_monitor.json holds the old API's answers.
"""

import copy
import math
import uuid

from cnr_api.fhir import ncp_codes, nutrition_assessment
from cnr_api.fhir.growth import Refused, number, plain
from cnr_api.fhir.intervention import (
    REF_ENCOUNTER,
    RefusedAll,
    _midnight,
    _party,
    _quantity,
    parse_time,
)
from cnr_api.fhir.observations import ITEMS, Parts, read_all
from cnr_api.fhir.screening import _system, _text

HL7 = "http://terminology.hl7.org/CodeSystem"
MAX_GOALS = 50
OFF_TRACK = ("worsening", "no-change", "not-achieved")
MET = ("achieved", "sustaining")


def _dict(value):
    return value if isinstance(value, dict) else {}


def _items(value):
    return value if isinstance(value, list) else []


def _first(value):
    return _dict(_items(value)[0]) if _items(value) else {}


def _given(value):
    """True unless the value is missing, false, zero or empty text."""
    return value is not None and value != "" and value != 0


def _rounded(value, places):
    factor = 10**places
    return plain(math.floor(value * factor + 0.5) / factor)


def _unit_key(q):
    q = _dict(q)
    return str(q.get("code") or q.get("unit") or "").lower()


def _step(base, code):
    return [{"coding": [{"system": _system(base, "ncp-step"), "code": code}]}]


def _definition(base, name):
    return f"{base}/fhir/StructureDefinition/{name}"


def _extension(resource, name):
    for x in _items(_dict(resource).get("extension")):
        url = _dict(x).get("url")
        if isinstance(url, str) and url.endswith(f"/StructureDefinition/{name}"):
            return x
    return None


def _parameters(body):
    if not isinstance(body, dict) or body.get("resourceType") != "Parameters":
        raise Refused('Body must be a FHIR Parameters resource (resourceType: "Parameters").')
    return read_all(body.get("parameter"))


# ── goal rules ───────────────────────────────────────────────────────────────


def evaluate_one(goal, label):
    """One goal judged from its values. Raises Refused."""
    description = _text(goal.first("description"))
    if not description:
        raise Refused(f"{label}.description is required.")
    direction = _text(goal.first("direction"))
    if direction not in ("increase", "decrease", "maintain"):
        raise Refused(f"{label}.direction must be increase, decrease or maintain.")
    current = _quantity(goal.first("current"))
    if not current:
        raise Refused(f"{label}.current (Quantity, the measured value now) is required.")
    bounds = {}
    for name in ("target", "baseline", "lowerBound", "upperBound"):
        sent = goal.first(name)
        bounds[name] = q = _quantity(sent) if _given(sent) else None
        if _given(sent) and not q:
            raise Refused(f"{label}.{name} must be a Quantity with a numeric value.")
        if q and _unit_key(q) != _unit_key(current):
            raise Refused(
                f'{label}: unit mismatch — {name} is "{_unit_key(q) or "(none)"}" but current '
                f'is "{_unit_key(current) or "(none)"}". Convert to one unit; no silent '
                "conversion.")
    tolerance = number(goal.first("noChangeTolerance"))
    tolerance = 0.02 if tolerance is None else tolerance
    value, progress = current["value"], None
    target, baseline = bounds["target"], bounds["baseline"]

    if direction == "maintain":
        low, high = bounds["lowerBound"], bounds["upperBound"]
        if not low and not high:
            raise Refused(f"{label}: 'maintain' goals need 'lowerBound' and/or 'upperBound'.")
        within = (not low or value >= low["value"]) and (not high or value <= high["value"])
        status = "sustaining" if within else "not-achieved"
        where = "within" if within else "outside"
        reason = f"Current value is {where} the maintenance range."
    else:
        if not target:
            raise Refused(f"{label}.target is required for {direction} goals.")
        down = direction == "decrease"
        if (value <= target["value"]) if down else (value >= target["value"]):
            status, progress, reason = "achieved", 1, "Target reached."
        elif not baseline:
            status = "in-progress"
            reason = "No baseline supplied, so the direction of change cannot be assessed."
        else:
            sign = -1 if down else 1
            gap = sign * (target["value"] - baseline["value"])
            if gap <= 0:
                raise Refused(f"{label}: baseline is already at/past the target in the "
                              f"{direction} direction.")
            progress = sign * (value - baseline["value"]) / gap
            status = ("improving" if progress > tolerance
                      else "worsening" if progress < -tolerance else "no-change")
            reason = (f"Progress {math.floor(progress * 100 + 0.5)}% of the way from baseline "
                      "to target.")
    return {"description": description, "direction": direction, "current": current,
            "target": target, "baseline": baseline, "status": status, "progress": progress,
            "reason": reason, "measure": _text(goal.first("measure")),
            "measureCode": _text(goal.first("measureCode")),
            "measureSystem": _text(goal.first("measureSystem"))}


def _check_measure(part, terms, label):
    """What is wrong with a goal's NCP measureCode, or None."""
    code = _text(part.first("measureCode"))
    if not ncp_codes.normal(code) or _text(part.first("measureSystem")):
        return None
    return ncp_codes.problem(code, ncp_codes.MEASURES, terms, f"{label}.measureCode")


def evaluate_goals(body, base, now, new_uuid=uuid.uuid4, terms=None):
    p = _parameters(body)
    sent = _text(p.first("subject"))
    if not sent or len(sent) > 200:
        raise Refused("Parameter 'subject' is required (e.g. valueString \"Patient/123\").")
    subject = {"reference": sent}
    goals = p.all("goal")
    if not goals:
        raise Refused("At least one 'goal' part is required.")
    if len(goals) > MAX_GOALS:
        raise Refused(f"At most {MAX_GOALS} goals per request.")
    effective = _text(p.first("effectiveDateTime")) or now

    def entry(resource):
        return {"fullUrl": f"urn:uuid:{new_uuid()}", "resource": resource}

    entries = []
    for i, part in enumerate(goals):
        if not isinstance(part, Parts):
            raise Refused(f"goal[{i}] must be a part with nested parts.")
        r = evaluate_one(part, f"goal[{i}]")
        wrong = _check_measure(part, terms, f"goal[{i}]")
        if wrong:
            raise Refused(wrong)
        code, measure = r["measureCode"], r["measure"]
        if code:
            coding = ncp_codes.measure(base, code, r["measureSystem"], terms, measure)
            concept = {"coding": [coding], "text": measure or code}
        else:
            concept = {"text": measure or r["description"]}
        observation = entry({
            "resourceType": "Observation", "status": "final",
            "category": _step(base, "nutrition-monitoring"), "code": concept,
            "subject": subject, "effectiveDateTime": effective,
            "valueQuantity": r["current"]})
        extension = [{"url": _definition(base, "goal-direction"), "valueCode": r["direction"]}]
        if r["baseline"]:
            extension.append({"url": _definition(base, "goal-baseline"),
                              "valueQuantity": r["baseline"]})
        if r["progress"] is not None:
            extension.append({"url": _definition(base, "goal-progress-fraction"),
                              "valueDecimal": _rounded(r["progress"], 3)})
        goal = {
            "resourceType": "Goal", "lifecycleStatus": "active",
            "achievementStatus": {"coding": [
                {"system": f"{HL7}/goal-achievement", "code": r["status"]}]},
            "category": _step(base, "nutrition-monitoring"),
            "description": {"text": r["description"]}, "subject": subject,
            "statusDate": effective[:10],
            "outcomeReference": [{"reference": observation["fullUrl"]}],
            "note": [{"text": r["reason"]}], "extension": extension}
        if r["target"]:
            goal["target"] = [{**({"measure": {"text": measure}} if measure else {}),
                               "detailQuantity": r["target"]}]
        entries += [entry(goal), observation]
    return {"resourceType": "Bundle", "type": "collection", "entry": entries}


# ── monitoring ───────────────────────────────────────────────────────────────


def _ref(entry, resource):
    if entry.get("fullUrl") is not None:
        return entry["fullUrl"]
    if resource.get("id"):
        return f"{resource.get('resourceType')}/{resource['id']}"
    return None


def _collect(values):
    """[(reference, resource)] from Bundles or single resources."""
    out = []
    for value in values:
        if not isinstance(value, dict):
            continue
        if value.get("resourceType") == "Bundle":
            for entry in _items(value.get("entry")):
                resource = _dict(entry).get("resource")
                if isinstance(resource, dict):
                    out.append((_ref(entry, resource), resource))
        elif value.get("resourceType"):
            out.append((_ref({}, value), value))
    return out


def _codings(obs):
    return [c for c in _items(_dict(obs.get("code")).get("coding")) if _dict(c).get("code")]


def _keys(obs):
    return {f"{c.get('system') or ''}|{c['code']}" for c in _codings(obs)}


def _time(obs):
    at = parse_time(obs.get("effectiveDateTime"))
    return at[0] if at else None


def _numeric(obs):
    q = _dict(obs.get("valueQuantity"))
    return q if number(q.get("value")) is not None else None


def _label(obs):
    first = _codings(obs)[0] if _codings(obs) else {}
    text = _dict(obs.get("code")).get("text")
    if text is None:
        text = first.get("display", first.get("code", "measurement"))
    return text


def _pool(entries):
    """(reference, Observation, time) for earlier numeric values."""
    return [(ref, obs, _time(obs)) for ref, obs in entries
            if obs.get("resourceType") == "Observation" and _numeric(obs)
            and obs.get("status") not in ("entered-in-error", "cancelled")
            and _time(obs) is not None]


def _earliest(pool):
    return min(pool, key=lambda item: item[2])


def _latest(pool):
    return max(pool, key=lambda item: item[2])


def _view(goal):
    """What a Goal from the plan asks for."""
    target = _first(goal.get("target"))
    measure = _dict(target.get("measure"))
    return {
        "description": _dict(goal.get("description")).get("text"),
        "direction": _dict(_extension(goal, "goal-direction")).get("valueCode"),
        "baseline": _dict(_extension(goal, "goal-baseline")).get("valueQuantity"),
        "target": target.get("detailQuantity"),
        "due": target.get("dueDate"),
        "measureText": measure.get("text"),
        "measureCode": _first(measure.get("coding")).get("code"),
    }


def _follow_up(view, measures):
    """The latest new (reference, Observation) for a goal's measure."""
    wanted = set()
    code = view["measureCode"]
    if code:
        wanted.add(code)
        loinc = ITEMS.get(code, {}).get("loinc")
        if loinc:
            wanted.add(loinc)
        wanted |= ncp_codes.same_measurement(code, ITEMS)
    text = str(view["measureText"] or "").lower()
    hits = []
    for ref, obs in measures:
        if not _numeric(obs):
            continue
        names = [_dict(obs.get("code")).get("text")] + [c.get("display") for c in _codings(obs)]
        if (any(c["code"] in wanted for c in _codings(obs))
                or (text and any(n and n.lower() == text for n in names))):
            hits.append((ref, obs))
    return max(hits, key=lambda hit: _time(hit[1]) or 0) if hits else None


class _Visit:
    def __init__(self, body, base, now, new_uuid, terms):
        self.p = _parameters(body)
        self.terms = terms
        self.body, self.base, self.now, self.new_uuid = body, base, now, new_uuid
        self.notes, self.errors = [], []
        self.baseline_used = {}

    def warn(self, message):
        self.notes.append({"severity": "warning", "code": "business-rule",
                           "diagnostics": message})

    def info(self, message):
        self.notes.append({"severity": "information", "code": "informational",
                           "diagnostics": message})

    def urn(self):
        return f"urn:uuid:{self.new_uuid()}"

    def check(self):
        if self.errors:
            raise RefusedAll(self.errors)

    def context(self):
        """The plan, patient, encounter, author and dates."""
        p, errors = self.p, self.errors
        supplied = _collect(p.all("resource"))
        plans = [x for x in supplied if x[1].get("resourceType") == "CarePlan"]
        if len(plans) > 1:
            errors.append("Supply one CarePlan in 'resource': monitoring is recorded against "
                          "a single plan.")
        self.plan_ref, self.plan = plans[0] if plans else (None, None)
        if self.plan is not None and not self.plan_ref:
            errors.append("The supplied CarePlan has no id or fullUrl, so follow-up results "
                          "cannot be linked to it. Pass the Bundle returned by "
                          "CarePlan/$intervene.")
        self.goals = [x for x in supplied if x[1].get("resourceType") == "Goal"]
        errors += ["A supplied Goal has no id or fullUrl, so its progress cannot be traced. "
                   "Pass the Bundle returned by CarePlan/$intervene."
                   for ref, _ in self.goals if not ref]
        self.baseline = _pool(_collect(p.all("baseline")))
        self.previous = _pool(_collect(p.all("previous")))

        subject = _text(p.first("subject"))
        owners = [self.plan or {}, *(goal for _, goal in self.goals)]
        named = list(dict.fromkeys(
            r for r in (_dict(o.get("subject")).get("reference") for o in owners) if r))
        if len(named) > 1:
            errors.append("The supplied plan and goals belong to different patients "
                          f"({', '.join(named)}).")
        elif named:
            if subject and subject != named[0]:
                errors.append(f"'subject' {subject} is not the patient of the supplied plan "
                              f"({named[0]}).")
            subject = subject or named[0]
        self.subject = subject
        if not subject:
            errors.append("'subject' is required (e.g. valueString \"Patient/123\"), unless "
                          "the supplied plan names the patient.")
        self.encounter = encounter = _text(p.first("encounter"))
        if not encounter:
            errors.append("'encounter' is required: follow-up results belong to an encounter "
                          "(e.g. \"Encounter/456\").")
        elif not REF_ENCOUNTER.fullmatch(encounter):
            errors.append("'encounter' must be an Encounter reference such as "
                          f"\"Encounter/456\" (got \"{encounter[:80]}\").")
        if not any(p.all(n) for n in ("resource", "goal", "observation",
                                      "questionnaireResponse")):
            errors.append("Nothing to monitor: supply 'resource' (the care plan Bundle), "
                          "'observation' / 'questionnaireResponse' parts, or 'goal' parts.")

        self.author = _party(p.first("author"))
        self.sources = [s for s in map(_text, p.all("source")) if s]
        if self.sources and not self.author:
            errors.append("'source' needs an 'author': provenance records who recorded the "
                          "follow-up from which sources.")
        self.effective = _text(p.first("effectiveDateTime")) or self.now
        if not parse_time(self.effective):
            errors.append(f'effectiveDateTime "{self.effective}" is not a valid FHIR date or '
                          "dateTime.")
        self.review_due = due = _text(p.first("reviewDueDate"))
        if due is not None:
            at = parse_time(due)
            if not at or at[1] != "day":
                errors.append(f'reviewDueDate "{due}" must be a full date (YYYY-MM-DD).')
            elif at[0] < _midnight(parse_time(self.now)[0]):
                errors.append(f"reviewDueDate {due} is in the past.")
        if len(p.all("goal")) + len(self.goals) > MAX_GOALS:
            errors.append(f"At most {MAX_GOALS} goals per request.")
        self.check()

    def record(self):
        """Follow-up values, validated by the same code as $nutrition-assessment."""
        p = self.p
        self.observations, self.responses = [], []
        self.has_data = bool(p.all("observation") or p.all("questionnaireResponse"))
        if not self.has_data:
            return
        author = _text(p.first("author"))
        forward = [
            {"name": "subject", "valueString": self.subject},
            {"name": "encounter", "valueString": self.encounter},
            {"name": "effectiveDateTime", "valueString": self.effective},
            *([{"name": "author", "valueString": author}] if author else []),
            *([{"name": "ageYears", "valueInteger": p.first("ageYears")}]
              if "ageYears" in p else []),
            *(x for x in _items(self.body.get("parameter"))
              if _dict(x).get("name") in ("observation", "questionnaireResponse")),
        ]
        bundle = nutrition_assessment.assess(
            {"resourceType": "Parameters", "parameter": forward}, self.base, self.now,
            new_uuid=self.new_uuid)
        step = _system(self.base, "ncp-step")
        based_on = [{"reference": self.plan_ref}]
        for entry in bundle["entry"]:
            resource, ref = entry["resource"], entry.get("fullUrl")
            kind = resource["resourceType"]
            if kind == "Observation":
                for category in resource.get("category", []):
                    for coding in category.get("coding", []):
                        if (coding.get("system") == step
                                and coding.get("code") == "nutrition-assessment"):
                            coding["code"] = "nutrition-monitoring"
                if self.plan_ref:
                    resource["basedOn"] = based_on
                self.observations.append((ref, resource))
            elif kind == "QuestionnaireResponse":
                if self.plan_ref:
                    resource["basedOn"] = based_on
                self.responses.append((ref, resource))
            elif kind == "OperationOutcome":
                self.notes += [i for i in resource.get("issue", [])
                               if not _expected(i.get("diagnostics", ""))]
        if not self.plan_ref:
            self.info("No care plan was supplied, so the follow-up Observations are not linked "
                      "to a plan (pass the CarePlan/$intervene Bundle as 'resource').")

    def change(self, obs, at, pool, pick):
        """(earlier item, difference) against an earlier value in the same unit."""
        q, keys = _numeric(obs), _keys(obs)
        candidates = [c for c in pool if c[2] < at and keys & _keys(c[1])]
        if not candidates:
            return None
        hit = pick(candidates)
        before = _numeric(hit[1])
        if _unit_key(before) != _unit_key(q):
            self.warn(f"{_label(obs)}: not compared with {hit[0] or 'an earlier value'} because "
                      f'the units differ ("{_unit_key(before) or "none"}" vs '
                      f'"{_unit_key(q) or "none"}"). Units are never converted.')
            return None
        return hit, q["value"] - before["value"]

    def compare(self):
        compared = 0
        for _, obs in self.observations:
            q, at = _numeric(obs), _time(obs)
            if not q or at is None:
                continue

            def amount(value, q=q):
                keep = {k: q[k] for k in ("unit", "system", "code") if q.get(k)}
                return {"value": _rounded(value, 4), **keep}

            extension = []

            def add(name, field, value, extension=extension):
                extension.append({"url": _definition(self.base, name), field: value})

            first = self.change(obs, at, self.baseline, _earliest)
            if first:
                compared += 1
                (ref, earlier, _), difference = first
                if ref:
                    add("baseline-observation", "valueReference", {"reference": ref})
                    self.baseline_used[ref] = earlier
                add("change-from-baseline", "valueQuantity", amount(difference))
                start = _numeric(earlier)["value"]
                if start != 0:
                    add("percent-change-from-baseline", "valueDecimal",
                        _rounded(difference / start * 100, 1))
            last = self.change(obs, at, self.baseline + self.previous, _latest)
            if last and not (first and last[0][0] and last[0][0] == first[0][0]):
                if last[0][0]:
                    add("previous-observation", "valueReference", {"reference": last[0][0]})
                add("change-from-previous", "valueQuantity", amount(last[1]))
            if extension:
                obs["extension"] = obs.get("extension", []) + extension
        if (self.baseline or self.previous) and self.observations and not compared:
            self.info("No follow-up value could be compared with the supplied baseline (no "
                      "earlier Observation with the same code and unit).")

    def goal_inputs(self):
        """(origin, reference or label, plan Goal, view, part) for each goal to judge."""
        planned = {ref for ref, _ in self.goals}
        overrides, inline = {}, []
        for i, part in enumerate(self.p.all("goal")):
            if not isinstance(part, Parts):
                self.errors.append(f"goal[{i}] must be a part with nested parts.")
                continue
            reference = _text(part.first("reference"))
            if not reference:
                inline.append((i, part))
                wrong = _check_measure(part, self.terms, f"goal[{i}]")
                if wrong:
                    self.errors.append(wrong)
            elif reference not in planned:
                self.errors.append(f"goal[{i}].reference {reference} does not resolve to a Goal "
                                   "in the supplied plan.")
            else:
                overrides[reference] = part
        self.check()
        out = []
        for ref, goal in self.goals:
            status = goal.get("lifecycleStatus")
            if status in ("completed", "cancelled", "rejected", "entered-in-error"):
                self.info(f"Goal {ref} is {status} and was not re-evaluated.")
                continue
            out.append(("plan", ref, goal, _view(goal), overrides.get(ref, Parts())))
        for i, part in inline:
            out.append(("inline", f"goal[{i}]", None, {
                "description": _text(part.first("description")),
                "direction": _text(part.first("direction")),
                "baseline": part.first("baseline"), "target": part.first("target"),
                "due": _text(part.first("dueDate")),
                "measureText": _text(part.first("measure")),
                "measureCode": _text(part.first("measureCode")),
            }, part))
        return out

    def evaluate(self):
        self.outcomes, self.updated, self.added, self.evaluated = [], [], [], []
        for origin, name, original, view, part in self.goal_inputs():
            label = f"Goal {name}" if origin == "plan" else name

            def fatal(message, origin=origin, label=label):
                if origin == "inline":
                    self.errors.append(f"{label}: {message}")
                else:
                    self.warn(f"{label} was not evaluated: {message}")

            if not view["description"]:
                fatal("a description is required.")
                continue
            direction = _text(part.first("direction")) or view["direction"]
            if not direction:
                fatal("it has no direction (increase, decrease or maintain).")
                continue
            source = None
            if "current" in part:
                current = part.first("current")
                if number(_dict(current).get("value")) is None:
                    fatal("'current' must be a Quantity with a numeric value.")
                    continue
            else:
                source = _follow_up(view, self.observations)
                if not source:
                    wanted = view["measureText"] or view["measureCode"] or "its measure"
                    fatal(f'no follow-up value for "{wanted}" was supplied (record the '
                          "measurement, or pass 'current').")
                    continue
                current = _numeric(source[1])
            baseline, derived = part.first("baseline"), None
            if baseline is None:
                baseline = view["baseline"]
            if not _given(baseline) and source:
                matches = [c for c in self.baseline if _keys(source[1]) & _keys(c[1])]
                hit = _earliest(matches) if matches else None
                if hit and _unit_key(_numeric(hit[1])) == _unit_key(current):
                    baseline, derived = _numeric(hit[1]), hit

            values = {"description": view["description"], "direction": direction,
                      "current": current, "target": view["target"], "baseline": baseline,
                      "lowerBound": part.first("lowerBound"),
                      "upperBound": part.first("upperBound"),
                      "noChangeTolerance": part.first("noChangeTolerance"),
                      "measure": view["measureText"]}
            try:
                r = evaluate_one(
                    Parts({k: [v] for k, v in values.items() if v is not None}), label)
            except Refused as error:
                fatal(error.message)
                continue
            self.judged(origin, name, original, view, part, r, source, derived, direction)
        self.check()

    def judged(self, origin, name, original, view, part, r, source, derived, direction):
        """Record one goal's result and the Observation that shows it."""
        base = self.base
        code, measure = view["measureCode"], view["measureText"]
        if source:
            outcome = source[0]
        else:
            outcome = self.urn()
            if code:
                coding = ncp_codes.measure(base, code, None, self.terms, measure)
                concept = {"coding": [coding], "text": code if measure is None else measure}
            else:
                concept = {"text": view["description"] if measure is None else measure}
            self.outcomes.append({"fullUrl": outcome, "resource": {
                "resourceType": "Observation", "status": "final",
                "category": _step(base, "nutrition-monitoring"), "code": concept,
                "subject": {"reference": self.subject},
                "encounter": {"reference": self.encounter},
                "effectiveDateTime": self.effective,
                **({"performer": [self.author]} if self.author else {}),
                **({"basedOn": [{"reference": self.plan_ref}]} if self.plan_ref else {}),
                "valueQuantity": r["current"]}})

        progress = _definition(base, "goal-progress-fraction")
        goal = copy.deepcopy(original) if original else {
            "resourceType": "Goal", "category": _step(base, "nutrition-monitoring"),
            "description": {"text": view["description"]},
            "subject": {"reference": self.subject}}
        extension = [x for x in _items(goal.get("extension"))
                     if _dict(x).get("url") != progress]
        if derived and not _extension({"extension": extension}, "goal-baseline"):
            extension.append({"url": _definition(base, "goal-baseline"),
                              "valueQuantity": r["baseline"]})
        if r["progress"] is not None:
            extension.append({"url": progress, "valueDecimal": _rounded(r["progress"], 3)})
        if derived and derived[0]:
            self.baseline_used[derived[0]] = derived[1]
        if not _extension({"extension": extension}, "goal-direction"):
            extension.append({"url": _definition(base, "goal-direction"),
                              "valueCode": direction})

        who = self.author or {}
        author = ({"authorReference": who} if who.get("reference")
                  else {"authorString": who["display"]} if who.get("display") else {})

        def note(text):
            return {"text": text, "time": self.now, **author}

        response = _text(part.first("response"))
        goal["lifecycleStatus"] = "completed" if r["status"] == "achieved" else "active"
        goal["achievementStatus"] = {"coding": [
            {"system": f"{HL7}/goal-achievement", "code": r["status"]}]}
        goal["statusDate"] = self.effective[:10]
        goal["outcomeReference"] = [*_items(goal.get("outcomeReference")),
                                    {"reference": outcome}]
        if goal.get("target") is None and _given(view["target"]):
            goal["target"] = [{
                **({"measure": {"text": measure}} if measure else {}),
                "detailQuantity": view["target"],
                **({"dueDate": view["due"]} if view["due"] else {})}]
        goal["note"] = [*_items(goal.get("note")), note(r["reason"]),
                        *([note(f"Patient response: {response}")] if response else [])]
        goal["extension"] = extension

        ref = name if origin == "plan" else self.urn()
        (self.updated if origin == "plan" else self.added).append(
            {"fullUrl": ref, "resource": goal})
        self.evaluated.append({"ref": ref, "status": r["status"], "due": view["due"],
                               "description": view["description"]})

    def review(self):
        """A review Task per goal off track, and a draft successor plan."""
        base, today = self.base, self.effective[:10]

        def overdue(g):
            return isinstance(g["due"], str) and bool(g["due"]) and g["due"] < today

        off = [g for g in self.evaluated
               if g["status"] in OFF_TRACK or (overdue(g) and g["status"] not in MET)]

        def why(g):
            if g["status"] in OFF_TRACK:
                return f"status is {g['status']}"
            return f"due date {g['due']} has passed and the goal is {g['status']}"

        based_on = {"basedOn": [{"reference": self.plan_ref}]} if self.plan_ref else {}
        self.tasks = [{"fullUrl": self.urn(), "resource": {
            "resourceType": "Task", "status": "requested", "intent": "proposal", **based_on,
            "focus": {"reference": g["ref"]},
            "code": {"coding": [{"system": _system(base, "ncp-monitoring-action"),
                                 "code": "plan-review",
                                 "display": "Review and revise the nutrition care plan"}]},
            "description": ("Review the nutrition intervention for the goal "
                            f'"{g["description"]}": {why(g)}.'),
            "for": {"reference": self.subject}, "encounter": {"reference": self.encounter},
            "authoredOn": self.now, "lastModified": self.now,
            **({"requester": self.author} if self.author else {}),
            **({"restriction": {"period": {"end": self.review_due}}}
               if self.review_due else {}),
            "reasonCode": {"text": f"Goal {why(g)}"}}} for g in off]

        self.successor = []
        if off and self.plan is not None:
            plan = copy.deepcopy(self.plan)
            plan.pop("id", None)
            plan.pop("meta", None)
            plan.update(status="draft", intent="proposal",
                        replaces=[{"reference": self.plan_ref}], created=self.now,
                        encounter={"reference": self.encounter})
            if self.author:
                plan["author"] = self.author
            title = self.plan.get("title")
            plan["title"] = f"{'Nutrition care plan' if title is None else title} (revision)"
            refs = dict.fromkeys([ref for ref, _ in self.observations]
                                 + [o["fullUrl"] for o in self.outcomes])
            if refs:
                plan["supportingInfo"] = [*_items(self.plan.get("supportingInfo")),
                                          *({"reference": r} for r in refs)]
            goals = "; ".join(f'"{g["description"]}" ({why(g)})' for g in off)
            plan["note"] = [*_items(self.plan.get("note")), {
                "text": (f"Draft revision after monitoring on {today}. Goals to review: "
                         f"{goals}. Edit the activities, then record the revised plan with "
                         "CarePlan/$intervene."),
                "time": self.now}]
            self.successor = [{"fullUrl": self.urn(), "resource": plan}]
        elif off:
            self.info("Goals need review, but no CarePlan was supplied, so no draft revision "
                      "was made (pass the CarePlan/$intervene Bundle as 'resource').")
        if self.evaluated:
            if not off and all(g["status"] in MET for g in self.evaluated):
                self.info("Every evaluated goal is achieved or sustained: consider closing the "
                          "plan or setting new goals. The plan was not changed.")
            tally = {}
            for g in self.evaluated:
                tally[g["status"]] = tally.get(g["status"], 0) + 1
            counts = ", ".join(f"{n} {status}" for status, n in tally.items())
            self.info(f"Evaluated {len(self.evaluated)} goal(s): {counts}.")
        if not self.goals and not self.p.all("goal") and self.has_data:
            self.info("No goals were supplied, so only the follow-up measurements were "
                      "recorded (pass the CarePlan/$intervene Bundle as 'resource' to evaluate "
                      "goals).")

    def bundle(self):
        entries = [{"fullUrl": ref, "resource": resource}
                   for ref, resource in self.responses + self.observations]
        entries += self.outcomes + self.updated + self.added + self.tasks + self.successor
        if not entries:
            message = ("Nothing was recorded or evaluated. Supply follow-up 'observation' parts, "
                       "or a plan with goals and matching measurements.")
            error = RefusedAll([message])
            error.status = 422
            raise error
        if self.author:
            entity = [{"role": "derivation", "what": {"reference": self.plan_ref}}
                      ] if self.plan_ref else []
            entity += [{"role": "source", "what": {"reference": r}} for r in self.baseline_used]
            entity += [{"role": "source", "what": {"display": s}} for s in self.sources]
            entries.append({"fullUrl": self.urn(), "resource": {
                "resourceType": "Provenance",
                "target": [{"reference": e["fullUrl"]} for e in entries],
                "recorded": self.now,
                "activity": {"coding": [{"system": f"{HL7}/v3-DataOperation",
                                         "code": "CREATE", "display": "create"}]},
                "agent": [{"type": {"coding": [{
                    "system": f"{HL7}/provenance-participant-type", "code": "author",
                    "display": "Author"}]}, "who": self.author}],
                "entity": entity}})
        if self.notes:
            entries.append({"fullUrl": self.urn(), "resource": {
                "resourceType": "OperationOutcome", "issue": self.notes}})
        return {"resourceType": "Bundle", "type": "collection", "timestamp": self.now,
                "entry": entries}


def _expected(message):
    """Assessment notes that mean nothing at a follow-up visit."""
    return (message.startswith("No ") and message.endswith(" data supplied.")) or message in (
        "BMI not computed: body height is missing.", "BMI not computed: body weight is missing.")


def monitor(body, base, now, new_uuid=uuid.uuid4, terms=None):
    """`terms` is {code: row} for the NCP codes in the request (ncp_codes.sent)."""
    visit = _Visit(body, base, now, new_uuid, terms)
    visit.context()
    visit.record()
    visit.compare()
    visit.evaluate()
    visit.review()
    return visit.bundle()
