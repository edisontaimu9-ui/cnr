"""/openmrs: writing growth measurements into a patient's OpenMRS chart. Ported from openmrsPush.js.

A clinic app sends the Bundle from /fhir/Observation/$evaluate-growth with the OpenMRS patient's
uuid. Each measurement is written once. The z-score and status go into its note, as OpenMRS has
nowhere else for them. Nothing is stored here, and bodies are never logged.
"""

import datetime
import json
import math
import re

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from cnr_api.core import outbound
from cnr_api.core.config import settings
from cnr_api.foods.manage import body_of, error
from cnr_api.research import jsvalues as js

router = APIRouter(prefix="/openmrs", tags=["openmrs"])
LOINC = "http://loinc.org"
CATEGORY = "http://terminology.hl7.org/CodeSystem/observation-category"
MOST = 25
UUID = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,63}")
WHEN = re.compile(r"\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})?)?",
                  re.ASCII)
DISCLAIMER = "Screening aid from Chakudya, not a diagnosis."
NOT_SET = "OpenMRS is not configured (set OPENMRS_URL)"


class Refused(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def text(value):
    return value.strip() if isinstance(value, str) else ""


def items(value):
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def part(value, name):
    found = value.get(name) if isinstance(value, dict) else None
    return found if isinstance(found, dict) else {}


def codings(concept):
    return items(concept.get("coding"))


# ── what to write ───────────────────────────────────────────────────────────

def concept_map():
    """OPENMRS_CONCEPT_MAP: the clinic's own code for a LOINC one. OpenMRS refuses codes that its
    dictionary does not hold."""
    if not settings.openmrs_concept_map.strip():
        return {}
    try:
        given = json.loads(settings.openmrs_concept_map)
    except (ValueError, RecursionError):
        raise Refused("OPENMRS_CONCEPT_MAP is not valid JSON", 500) from None
    if not isinstance(given, dict):
        raise Refused("OPENMRS_CONCEPT_MAP must be an object", 500)
    out = {}
    for loinc, value in given.items():
        if not isinstance(value, dict) or not text(value.get("code")):
            raise Refused(f"OPENMRS_CONCEPT_MAP.{loinc} needs a code", 500)
        out[loinc] = {k: text(value[k]) for k in ("system", "code", "display")
                      if text(value.get(k))}
    return out


def observations_of(body):
    bundle = body.get("bundle")
    if isinstance(bundle, dict):
        if bundle.get("resourceType") != "Bundle" or not isinstance(bundle.get("entry"), list):
            raise Refused("'bundle' must be a FHIR Bundle with entries")
        found = [e.get("resource") for e in items(bundle["entry"])]
    elif isinstance(body.get("observation"), dict):
        found = [body["observation"]]
    elif isinstance(body.get("observations"), list):
        found = body["observations"]
    elif body.get("resourceType") == "Observation":
        found = [body]
    else:
        raise Refused("Send 'bundle', 'observations' or 'observation'")
    found = [o for o in items(found) if o.get("resourceType") == "Observation"]
    if not found:
        raise Refused("No Observation resources found")
    if len(found) > MOST:
        raise Refused(f"Send at most {MOST} observations per request")
    return found


def number(value):
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


def note(observation):
    """One line on what the growth screen found."""
    def component(name):
        return next((c for c in items(observation.get("component"))
                     if any(k.get("code") == name for k in codings(part(c, "code")))), {})

    def first(name, key):
        return next(iter(codings(part(component(name), "valueCodeableConcept"))), {}).get(key)

    indicator, status = first("indicator", "display"), first("status", "code")
    z = part(component("z-score"), "valueQuantity").get("value")
    said = [*([js.string(indicator)] if indicator else []),
            *([f"z-score {js.number(z)}"] if number(z) else []),
            *([f"status {js.string(status)}"] if status else [])]
    return f"Chakudya growth screen: {', '.join(said)}." if said else None


def build(found, patient, encounter, when, concepts):
    """(Observations for OpenMRS, what was left out and why)."""
    made, notes, skipped = {}, {}, []
    for o in found:
        names, size = codings(part(o, "code")), part(o, "valueQuantity")
        loinc = next((c for c in names if c.get("system") == LOINC and text(c.get("code"))), None)
        if not loinc:
            skipped.append({"reason": "no LOINC code, so no OpenMRS concept",
                            "code": names[0].get("code") if names else None})
            continue
        code, value = loinc["code"], size.get("value")
        if not number(value):
            skipped.append({"reason": "no numeric value", "code": code})
            continue
        taken = text(o.get("effectiveDateTime")) or when
        # Weight feeds two indicators, but it was measured once
        key = code, value, js.string(size.get("code") or size.get("unit") or ""), taken
        said = notes.setdefault(key, [])
        line = note(o)
        if line and line not in said:
            said.append(line)
        made.setdefault(key, {
            "resourceType": "Observation", "status": "final",
            "category": [{"coding": [{"system": CATEGORY, "code": "vital-signs"}]}],
            "code": {"coding": [concepts.get(code) or {
                "system": LOINC, "code": code,
                **({"display": loinc["display"]} if loinc.get("display") else {})}]},
            "subject": {"reference": f"Patient/{patient}"},
            **({"encounter": {"reference": f"Encounter/{encounter}"}} if encounter else {}),
            "effectiveDateTime": taken,
            "valueQuantity": {"value": value, **{k: size[k] for k in ("unit", "system", "code")
                                                 if size.get(k)}}})
    return [resource | {"note": [{"text": " ".join([*notes[key], DISCLAIMER])[:500]}]}
            for key, resource in made.items()], skipped


# ── writing it ──────────────────────────────────────────────────────────────

def target():
    """(base address, headers)."""
    address = settings.openmrs_url.strip()
    if not address:
        raise Refused("openmrs_not_configured", 503)
    wrong = outbound.problem_with(address)
    if wrong:
        raise Refused(f"openmrs_url_{wrong}")
    if not settings.openmrs_username.strip() or not settings.openmrs_password.strip():
        raise Refused("openmrs_credentials_missing")
    return address.rstrip("/"), {
        "Accept": "application/fhir+json", "Content-Type": "application/fhir+json",
        "Authorization": outbound.basic(settings.openmrs_username, settings.openmrs_password)}


def blocked(reply):
    """A bot check in front of OpenMRS answers with a web page. The login is not the problem."""
    return reply.headers.get("cf-mitigated") == "challenge" or (
        reply.status >= 400 and "text/html" in reply.headers.get("content-type", "").lower())


def complaint(body):
    """The reason in an OpenMRS OperationOutcome, on one short line."""
    body = body if isinstance(body, dict) else {}
    issue = next(iter(items(body.get("issue"))), {})
    said = (issue.get("diagnostics") or part(issue, "details").get("text")
            or part(body, "error").get("message") or body.get("message") or "")
    return re.sub(r"\s+", " ", js.string(said))[:200]


def write(base, headers, resource):
    result = {"code": resource["code"]["coding"][0]["code"], "ok": False}
    reply = outbound.call("POST", f"{base}/Observation", headers, resource)
    if reply is None:
        return {**result, "error": "network_error"}
    if blocked(reply):
        return {**result, "status": reply.status, "error": "blocked_by_gateway"}
    body = reply.json()
    if not reply.ok:
        return {**result, "status": reply.status,
                "error": complaint(body) or f"http_{reply.status}"}
    place = [p for p in reply.headers.get("location", "").split("/") if p]
    made = body.get("id") if isinstance(body, dict) else None
    return {**result, "ok": True, "id": made or (place[-1] if place else None)}


def push(body, send):
    if not isinstance(body, dict):
        raise Refused("Invalid JSON body")
    patient, encounter = text(body.get("patient")), text(body.get("encounter"))
    if not UUID.fullmatch(patient):
        raise Refused("'patient' must be the OpenMRS patient uuid")
    if encounter and not UUID.fullmatch(encounter):
        raise Refused("'encounter' must be an OpenMRS encounter uuid")
    when = datetime.datetime.now(datetime.UTC).isoformat(timespec="milliseconds")[:23] + "Z"
    if "effectiveDateTime" in body:
        when = text(body["effectiveDateTime"])
        try:
            if not WHEN.fullmatch(when):
                raise ValueError
            datetime.datetime.fromisoformat(when)
        except ValueError:
            raise Refused("'effectiveDateTime' must be an ISO date-time") from None
    resources, skipped = build(observations_of(body), patient, encounter, when, concept_map())
    if not resources:
        raise Refused("Nothing can be written to OpenMRS from these observations (each needs a "
                      "LOINC code and a numeric value)")
    if not send:
        return {"status": "success",
                "message": "Preview only. Add ?send=true to write to OpenMRS",
                "data": {"sent": False, "preview": True, "would_send": resources,
                         "skipped": skipped}}
    try:
        base, headers = target()
    except Refused as refusal:
        raise Refused(f"Not sent: {refusal}", refusal.status) from None
    results = [write(base, headers, resource) for resource in resources]
    pushed = sum(r["ok"] for r in results)
    data = {"sent": pushed == len(results), "pushed": pushed, "failed": len(results) - pushed,
            "results": results, "skipped": skipped}
    if data["sent"]:
        return {"status": "success", "message": f"Wrote {pushed} observation(s) to OpenMRS",
                "data": data}
    if pushed:
        message, status = f"Only {pushed} of {len(results)} observation(s) were written", 207
    else:
        message, status = "No observation was written to OpenMRS", 502
    return JSONResponse({"status": "error", "message": message, "data": data}, status)


@router.post("/push")
async def push_route(request: Request):
    """A preview, unless ?send=true."""
    if not settings.openmrs_url.strip():
        return error(NOT_SET, 503)
    body = await body_of(request)
    try:
        return await run_in_threadpool(push, body, request.query_params.get("send") == "true")
    except Refused as refusal:
        return error(str(refusal), refusal.status)


@router.get("/status")
def status_route():
    """Does OpenMRS answer? Many servers show /metadata without checking the login."""
    if not settings.openmrs_url.strip():
        return error(NOT_SET, 503)

    def failed(reason, status=502):
        return error(f"OpenMRS check failed: {reason}", status)

    try:
        base, headers = target()
    except Refused as refusal:
        return failed(refusal, refusal.status)
    reply = outbound.call("GET", f"{base}/metadata", headers)
    if reply is None:
        return failed("network_error")
    if blocked(reply):
        return failed("blocked_by_gateway")
    if reply.status in (401, 403):
        return failed("login_rejected", 400)
    if not reply.ok:
        return failed(f"http_{reply.status}")
    body = reply.json()
    about = part(body, "software")
    return {"status": "success", "message": "OpenMRS reachable", "data": {
        "ok": True, "fhir_version": body.get("fhirVersion") if isinstance(body, dict) else None,
        "software": about.get("name"), "software_version": about.get("version")}}
