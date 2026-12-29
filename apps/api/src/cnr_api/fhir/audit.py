"""The FHIR audit trail (AuditEvent), ported from src/fhirGovernance.js and src/index.js.

One event per clinical or audit request under /fhir, and per failed one. It never holds a
body, a query string or a full IP address, and no patient unless the operator opts in.
The API only ever adds and reads rows. tests/fixtures/fhir_audit.json holds the old API's
answers.
"""

import datetime
import json
import logging
import re

import psycopg
from fastapi import APIRouter, Request
from psycopg.types.json import Jsonb

from cnr_api.core.config import settings
from cnr_api.fhir.growth import outcome
from cnr_api.fhir.observations import read_all
from cnr_api.fhir.screening import _text

log = logging.getLogger(__name__)
HL7 = "http://terminology.hl7.org/CodeSystem"
REFERENCE = re.compile(r"[A-Za-z]+/[A-Za-z0-9\-.]{1,64}")
DATE = re.compile(r"(eq|ge|le|gt|lt)?(\d{4}-\d{2}-\d{2}(?:T[\d:.]+(?:Z|[+-]\d{2}:\d{2}))?)",
                  re.ASCII)
COMPARE = {"eq": "=", "ge": ">=", "le": "<=", "gt": ">", "lt": "<"}


def truncate_ip(ip):
    """IPv4 to a.b.c.0, IPv6 to its first three groups. Never the full address."""
    if not isinstance(ip, str):
        return None
    if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", ip, re.ASCII):
        return ".".join(ip.split(".")[:3]) + ".0"
    return ":".join(ip.split(":")[:3]) + "::" if ":" in ip else None


def _coded(system, code, display):
    return {"system": system, "code": code, "display": display}


def build(*, base, request_id, now, method, path, status, actor, ip, patient=None,
          denied=None):
    """One AuditEvent. `actor` is the key's label, or None for an anonymous caller."""
    operation = bool(re.search(r"/\$[A-Za-z-]+\Z", path))
    action = "E" if operation else {"GET": "R", "POST": "C", "DELETE": "D"}.get(method, "U")
    if operation:
        sub = "operation"
    elif method == "GET":
        sub = "read" if re.search(r"/fhir/[A-Za-z]+/[^/]+\Z", path) else "search-type"
    else:
        sub = method.lower()
    who = "anonymous"
    agent = {"name": who}
    if actor is not None:
        who = actor[:120]
        agent = {"who": {"identifier": {"value": who}}, "name": who}
    code, display = (("humanuser", "human user") if actor is None
                     else ("dataauthenticator", "data authenticator"))
    address = truncate_ip(ip)
    entity = [{"type": _coded(f"{HL7}/audit-entity-type", "2", "System Object"),
               "role": _coded(f"{HL7}/object-role", "13", "Security Resource"),
               "name": f"{method} {path}"[:200]}]
    if patient and REFERENCE.fullmatch(patient):
        entity.append({"what": {"reference": patient},
                       "type": _coded(f"{HL7}/audit-entity-type", "1", "Person"),
                       "role": _coded(f"{HL7}/object-role", "1", "Patient")})
    return {
        "resourceType": "AuditEvent",
        "id": request_id,
        "meta": {"profile": [f"{base}/fhir/StructureDefinition/ncp-audit-event"]},
        "type": _coded(f"{HL7}/audit-event-type", "rest", "RESTful Operation"),
        "subtype": [_coded("http://hl7.org/fhir/restful-interaction", sub, sub)],
        "action": action,
        "recorded": now,
        "outcome": "8" if status >= 500 else "4" if status >= 400 else "0",
        "outcomeDesc": f"HTTP {status}: {denied}" if denied else f"HTTP {status}",
        "agent": [{
            "type": {"coding": [_coded(f"{HL7}/extra-security-role-type", code, display)]},
            **agent, "requestor": True,
            **({"network": {"address": address, "type": "2"}} if address else {})}],
        "source": {
            "site": base,
            "observer": {"display": "Chakudya Nutrition Registry (CNR) FHIR facade"},
            "type": [_coded(f"{HL7}/security-source-type", "4", "Application Server")]},
        "entity": entity,
    }


def subject_of(raw):
    """The subject reference of a Parameters body, if it has a plain one."""
    try:
        sent = _text(read_all(json.loads(raw).get("parameter")).first("subject"))
    except (ValueError, AttributeError, TypeError, RecursionError):
        return None
    return sent if sent and REFERENCE.fullmatch(sent) else None


def connect():
    return psycopg.connect(settings.database_url, connect_timeout=5, autocommit=True)


def record(event, duration_ms):
    """Log the event and, unless storage is off, keep it. Never fails the request."""
    log.info(json.dumps({"type": "fhir_audit_event", "request_id": event["id"],
                         "duration_ms": duration_ms, "audit_event": event}))
    if not settings.fhir_audit_store:
        return
    try:
        with connect() as conn:
            conn.execute(
                "insert into public.fhir_audit_events "
                "(id, recorded, outcome, action, agent, operation, event) "
                "values (%s, %s, %s, %s, %s, %s, %s)",
                (event["id"], event["recorded"], event["outcome"], event["action"],
                 event["agent"][0].get("name"), event["entity"][0]["name"], Jsonb(event)))
    except psycopg.Error:
        log.exception("AuditEvent %s was not stored", event["id"])


# ── reading ──────────────────────────────────────────────────────────────────


class BadSearch(Exception):
    pass


def search_query(params):
    """(where clause, values, limit, offset) from the query string."""
    where, values = [], []
    for sent in params.getlist("date")[:2]:
        match = DATE.fullmatch(sent)
        try:
            when = match[2] if "T" in match[2] else f"{match[2]}T00:00:00Z"
            datetime.datetime.fromisoformat(when)
        except (TypeError, ValueError):
            raise BadSearch(f'Invalid date parameter "{sent}". Use date=ge2026-10-01 style '
                            "values.") from None
        where.append(f"recorded {COMPARE[match[1] or 'eq']} %s::timestamptz")
        values.append(when)
    wanted = params.get("outcome")
    if wanted:
        if wanted not in ("0", "4", "8", "12"):
            raise BadSearch("outcome must be 0, 4, 8 or 12.")
        where.append("outcome = %s")
        values.append(wanted)
    agent = params.get("agent-name")
    if agent:
        where.append("agent = %s")
        values.append(agent[:120])
    needle = re.sub(r"[^A-Za-z0-9 /$._-]", "", params.get("operation") or "")[:80]
    if needle:
        where.append("strpos(lower(operation), lower(%s)) > 0")
        values.append(needle)

    def whole(name, default):
        found = re.match(r"\s*-?\d{1,9}", params.get(name) or "", re.ASCII)
        return int(found[0]) if found else default

    limit = min(max(whole("_count", 50) or 50, 1), 200)
    offset = max(whole("_offset", 0), 0)
    return (f" where {' and '.join(where)}" if where else ""), values, limit, offset


router = APIRouter(prefix="/fhir/AuditEvent", tags=["fhir"])
UNAVAILABLE = "Audit query failed (has infra/sql/fhir_audit_events.sql been run?)"


def _answer(content, status=200):
    from cnr_api.fhir.routes import answer

    return answer(content, status)


def _off():
    return _answer(outcome("AuditEvent storage is not enabled on this deployment. Audit events "
                           "are still written to the API logs.", "not-supported"), 501)


@router.get("")
def search(request: Request):
    if not settings.fhir_audit_store:
        return _off()
    try:
        where, values, limit, offset = search_query(request.query_params)
    except BadSearch as error:
        return _answer(outcome(str(error)), 400)
    try:
        with connect() as conn:
            total = conn.execute(f"select count(*) from public.fhir_audit_events{where}",
                                 values).fetchone()[0]
            rows = conn.execute(
                f"select id, event from public.fhir_audit_events{where} "
                "order by recorded desc limit %s offset %s", [*values, limit, offset]).fetchall()
    except psycopg.Error:
        log.exception("AuditEvent search failed")
        return _answer(outcome(UNAVAILABLE, "exception"), 502)
    now = datetime.datetime.now(datetime.UTC).isoformat(timespec="milliseconds")
    return _answer({
        "resourceType": "Bundle", "type": "searchset",
        "timestamp": now.replace("+00:00", "Z"), "total": total,
        "entry": [{"fullUrl": f"{settings.fhir_base_url}/fhir/AuditEvent/"
                              f"{event.get('id', row_id)}",
                   "resource": event, "search": {"mode": "match"}} for row_id, event in rows]})


@router.get("/{event_id}")
def one(event_id: str):
    if not settings.fhir_audit_store:
        return _off()
    if not re.fullmatch(r"[A-Za-z0-9\-.]{1,64}", event_id):
        return _answer(outcome("Invalid AuditEvent id."), 400)
    try:
        with connect() as conn:
            row = conn.execute("select event from public.fhir_audit_events where id = %s",
                               (event_id,)).fetchone()
    except psycopg.Error:
        log.exception("AuditEvent read failed")
        return _answer(outcome(UNAVAILABLE, "exception"), 502)
    if not row:
        return _answer(outcome(f"AuditEvent/{event_id} not found.", "not-found"), 404)
    return _answer(row[0])
