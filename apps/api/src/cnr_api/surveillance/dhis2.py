"""Sending a month of surveillance counts to DHIS2, straight or through OpenHIM.

Only totals leave: for each district, group and indicator, how many were screened and how many
were cases. Cells smaller than the minimum are not sent, and neither is anything without a DHIS2
id in DHIS2_MAPPING. Off unless DHIS2_PUSH is true. Ported from dhis2Push.js.
"""

import datetime
import json
import logging
import re

import psycopg
import redis
from fastapi import APIRouter, Request

from cnr_api.auth import limits
from cnr_api.auth.routes import with_database
from cnr_api.core import outbound
from cnr_api.core.config import settings
from cnr_api.core.notify import notify
from cnr_api.foods.manage import error
from cnr_api.surveillance import analysis, registry
from cnr_api.surveillance.registry import INDICATORS, MALAWI
from cnr_api.surveillance.store import Store

log = logging.getLogger(__name__)
router = APIRouter(prefix="/surveillance", tags=["surveillance"])
UID = re.compile(r"[A-Za-z][A-Za-z0-9]{10}")
SETUP = {"mapping_invalid", "no_target", "openhim_credentials_missing",
         "dhis2_credentials_missing", "address_invalid", "address_must_be_https",
         "nothing_to_send"}
_sent = set()


class NotSent(Exception):
    def __init__(self, reason, problems=(), samples=()):
        super().__init__(reason)
        self.reason, self.problems, self.samples = reason, problems, samples

    def __str__(self):
        problems = f" ({'; '.join(self.problems[:5])})" if self.problems else ""
        return f"{self.reason}{problems}{f' [{" | ".join(self.samples)}]' if self.samples else ''}"


# ── what to send ────────────────────────────────────────────────────────────

def mapping():
    """DHIS2_MAPPING, checked. Ids belong to one DHIS2 server, so none can be guessed."""
    try:
        given = json.loads(settings.dhis2_mapping) if settings.dhis2_mapping.strip() else None
    except (ValueError, RecursionError):
        raise NotSent("mapping_invalid", ["DHIS2_MAPPING is not valid JSON"]) from None
    if not isinstance(given, dict):
        raise NotSent("mapping_invalid", ["DHIS2_MAPPING is missing"])
    problems = []

    def uid(value, where):
        if not isinstance(value, str) or not UID.fullmatch(value):
            problems.append(f"{where} is not a DHIS2 uid")

    if "dataSet" in given:
        uid(given["dataSet"], "dataSet")
    units, elements, groups = (given.get(k) for k in ("orgUnits", "elements", "groupCombos"))
    if not isinstance(units, dict) or not units:
        problems.append("orgUnits is empty")
    else:
        for name, value in units.items():
            uid(value, f"orgUnits.{name}")
    if not isinstance(elements, dict) or not elements:
        problems.append("elements is empty")
    else:
        for name, value in elements.items():
            if name not in INDICATORS:
                problems.append(f"elements.{name} is not a surveillance indicator")
            elif not isinstance(value, dict) or not (value.get("screened") or value.get("cases")):
                problems.append(f"elements.{name} needs screened and/or cases")
            else:
                for part in ("screened", "cases"):
                    if part in value:
                        uid(value[part], f"elements.{name}.{part}")
    if groups is not None and not isinstance(groups, dict):
        problems.append("groupCombos must be an object")
    for name, value in (groups.items() if isinstance(groups, dict) else ()):
        uid(value, f"groupCombos.{name}")
    if problems:
        raise NotSent("mapping_invalid", problems)
    return given


def payload(rows, month, ids, cell):
    """(the dataValueSet, what was counted, what has no id). `rows` are counts by district."""
    period, values, districts, indicators = month[:4] + month[5:7], [], set(), set()
    stats = {"cells_sent": 0, "cells_suppressed_small": 0, "cells_unmapped": 0}
    for r in rows:
        if r["indicator"] not in INDICATORS or not r["district"]:
            continue
        n, cases, _ = analysis.tally(r["counts"], r["indicator"])
        if n < cell:
            stats["cells_suppressed_small"] += 1
            continue
        unit, element = ids["orgUnits"].get(r["district"]), ids["elements"].get(r["indicator"])
        if not unit:
            districts.add(r["district"])
        if not element:
            indicators.add(r["indicator"])
        if not unit or not element:
            stats["cells_unmapped"] += 1
            continue
        combo = (ids.get("groupCombos") or {}).get(r["population_group"])
        base = {"orgUnit": unit, "period": period,
                **({"categoryOptionCombo": combo} if combo else {})}
        values += [{**base, "dataElement": element[part], "value": str(count)}
                   for part, count in (("screened", n), ("cases", cases)) if element.get(part)]
        stats["cells_sent"] += 1
    values.sort(key=lambda v: (v["orgUnit"], v["dataElement"], v.get("categoryOptionCombo", "")))
    return ({**({"dataSet": ids["dataSet"]} if ids.get("dataSet") else {}), "period": period,
             "dataValues": values},
            {**stats, "data_values": len(values)},
            {"districts_without_org_unit": sorted(districts),
             "indicators_without_data_element": sorted(indicators)})


def prepare(month):
    ids = mapping()
    try:
        rows = with_database(lambda conn: Store(conn).counts(month, month, by_district=True))
    except psycopg.Error:
        log.exception("surveillance counts could not be read")
        raise NotSent("storage_unreadable") from None
    data, stats, gaps = payload(rows, month, ids, registry.min_cell())
    return {"month": month[:7], "stats": stats, "gaps": gaps, "dataValueSet": data}


# ── sending it ──────────────────────────────────────────────────────────────

def target():
    """(via, url, headers). OpenHIM wins when both are set."""
    if settings.openhim_url.strip():
        via, address = "openhim", settings.openhim_url
        login = settings.openhim_username, settings.openhim_password
    elif settings.dhis2_url.strip():
        via, address = "dhis2", settings.dhis2_url
        login = settings.dhis2_username, settings.dhis2_password
    else:
        raise NotSent("no_target")
    if via == "dhis2" and settings.dhis2_token.strip():
        access = f"ApiToken {settings.dhis2_token.strip()}"
    elif all(part.strip() for part in login):
        access = outbound.basic(*login)
    else:
        raise NotSent(f"{via}_credentials_missing")
    wrong = outbound.problem_with(address)
    if wrong:
        raise NotSent(f"address_{wrong}")
    url = (f"{address.strip().rstrip('/')}/api/dataValueSets"
           "?importStrategy=CREATE_AND_UPDATE&async=false")
    return via, url, {"Content-Type": "application/json", "Accept": "application/json",
                      "Authorization": access}


def summary_of(body):
    """What DHIS2 did. Version 2.38 and later put it one level deeper."""
    body = body if isinstance(body, dict) else {}
    found = body["response"] if isinstance(body.get("response"), dict) else body
    counts = found["importCount"] if isinstance(found.get("importCount"), dict) else {}
    conflicts = found["conflicts"] if isinstance(found.get("conflicts"), list) else []
    done = {name: counts[name] if isinstance(counts.get(name), int) else 0
            for name in ("imported", "updated", "ignored", "deleted")}
    return {"status": str(found.get("status") or body.get("status") or "UNKNOWN").upper(), **done,
            "conflicts": len(conflicts),
            "conflict_samples": [str(c.get("value") or c.get("message") or "")[:160]
                                 if isinstance(c, dict) else "" for c in conflicts[:5]]}


def push(month):
    """Send one month. Sending it again is safe: DHIS2 writes over the same values."""
    ready = prepare(month)
    data = ready.pop("dataValueSet")
    if not data["dataValues"]:
        raise NotSent("nothing_to_send")
    via, url, headers = target()
    reply = outbound.call("POST", url, headers, data, timeout=30)
    if reply is None:
        raise NotSent("network_error")
    result = summary_of(reply.json())
    if not reply.ok or result["status"] == "ERROR":
        failed = "_import_error" if result["status"] == "ERROR" else ""
        raise NotSent(f"http_{reply.status}{failed}", samples=result["conflict_samples"])
    return {"sent": True, "via": via, **ready, "import": result}


def enabled():
    return settings.dhis2_push and settings.surveillance_store


def last_month(now):
    return registry.plus(registry.this_month(now), -1)


def push_due(now=None):
    """Called every five minutes. Sends last month once, on the chosen day and hour. A failed push
    is tried again until the hour is over."""
    now = (now or datetime.datetime.now(MALAWI)).astimezone(MALAWI)
    day, hour = min(max(settings.dhis2_push_day, 1), 28), min(max(settings.dhis2_push_hour, 0), 23)
    if not enabled() or (now.day, now.hour) != (day, hour):
        return
    month = last_month(now)
    key = f"dhis2-push:{month[:7]}"
    try:
        known = key in _sent or limits.client().get(key)
    except redis.RedisError:
        known = False
    if known:
        return
    try:
        push(month)
    except NotSent as failure:
        if failure.reason != "nothing_to_send":
            log.warning("DHIS2 push failed: %s", failure.reason)
            notify("dhis2.push_failed", {"reason": failure.reason, "month": month[:7]},
                   f"dhis2.push_failed:{failure.reason}", 6 * 3600)
        return
    _sent.add(key)
    log.info("DHIS2 push sent: %s", month[:7])
    try:
        limits.client().set(key, "1", ex=45 * 86400)
    except redis.RedisError:
        pass


# ── by hand ─────────────────────────────────────────────────────────────────

def asked_month(request):
    given = request.query_params.get("month")
    return registry.month_of(given) if given else last_month(None)


BAD_MONTH = "'month' must be like 2026-10"


@router.get("/dhis2")
def preview(request: Request):
    """What would be sent, and what has no DHIS2 id. Sends nothing."""
    month = asked_month(request)
    if not month:
        return error(BAD_MONTH)
    try:
        ready = prepare(month)
    except NotSent as failure:
        return error(f"Cannot build the payload: {failure}",
                     400 if failure.reason in SETUP else 502)
    try:
        where = {"configured": True, "via": target()[0]}
    except NotSent as failure:
        where = {"configured": False, "problem": failure.reason}
    return {"status": "success",
            "data": {"target": where, "enabled_for_schedule": enabled(), **ready}}


@router.post("/dhis2")
def push_now(request: Request):
    month = asked_month(request)
    if not month:
        return error(BAD_MONTH)
    if request.query_params.get("send") != "true":
        return error("Add ?send=true to push this month to DHIS2 now")
    try:
        return {"status": "success", "data": push(month)}
    except NotSent as failure:
        return error(f"Not pushed: {failure}", 400 if failure.reason in SETUP else 502)
