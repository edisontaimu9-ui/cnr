"""The weekly surveillance report, and /surveillance/report. Ported from surveillanceEmail.js.

It holds districts, counts and percentages only, from the same hidden-when-small figures.
"""

import datetime
import logging

import psycopg
import redis
from fastapi import APIRouter, Request

from cnr_api.accounts import mail
from cnr_api.auth import limits
from cnr_api.auth.routes import with_database
from cnr_api.core.config import settings
from cnr_api.foods.manage import error
from cnr_api.surveillance import analysis, registry
from cnr_api.surveillance.registry import GROUPS, MALAWI
from cnr_api.surveillance.store import Store

log = logging.getLogger(__name__)
router = APIRouter(prefix="/surveillance", tags=["surveillance"])
HOUR, LISTED = 7, 12
_sent = set()


def recipient():
    return settings.surveillance_report_to or settings.summary_email_to


def collect(now=None):
    first, last = registry.window({}, now)
    return with_database(lambda conn: analysis.insights(Store(conn), GROUPS, first, last,
                                                        cell=registry.min_cell()))


def subject(data, day):
    counts = data["summary"]
    urgent, total = counts["critical"] + counts["high"], counts["insights"]
    lead = "no new findings"
    if total:
        number, kind = (urgent, "priority finding") if urgent else (total, "finding")
        lead = f"{number} {kind}{'' if number == 1 else 's'}"
    return f"Chakudya nutrition surveillance report {day}: {lead}"


def text(data, day):
    good, counts, listed = data["data_quality"], data["summary"], data["insights"][:LISTED]
    windows = data["comparison_windows"]
    lines = [
        f"CHAKUDYA NUTRITION SURVEILLANCE REPORT, week of {day}",
        (f"Window: {data['window']['from']} to {data['window']['to']} "
         f"({good['months_in_window']} months)"), "", "OVERVIEW",
        f"  Records in window: {good['records']}",
        f"  Districts reporting: {good['districts_reporting']} of {good['districts_total']}",
        (f"  Findings: {counts['insights']} (critical {counts['critical']}, high {counts['high']}, "
         f"medium {counts['medium']}, info {counts['info']})"),
        f"  Compared: recent {windows['recent']} against baseline {windows['baseline']}", ""]
    if not listed:
        lines += ["FINDINGS", ("  No hotspots, rising districts or trends met the reporting "
                               "thresholds this week.")]
    else:
        lines.append(f"FINDINGS (top {len(listed)} of {counts['insights']}, most urgent first)")
    for i, item in enumerate(listed, 1):
        lines += ["", f"{i}. [{item['priority'].upper()}] {item['title']}", f"   {item['detail']}"]
        if item.get("confidence"):
            lines.append(f"   Confidence: {item['confidence']}")
        lines += [f"   Action: {action}" for action in item["suggested_actions"][:2]]
    if counts["insights"] > len(listed):
        lines += ["", (f"{counts['insights'] - len(listed)} further finding(s) are available from "
                       "GET /surveillance/insights.")]
    if good["notes"]:
        lines += ["", "DATA QUALITY", *(f"  - {note}" for note in good["notes"])]
    return "\n".join([*lines, "", registry.CAVEAT, "", (
        "Sent automatically. Preview or resend: GET or POST /surveillance/report (admin key).")])


def send(now):
    """The subject if the email went out, else None."""
    day, data = now.date(), collect(now)
    title = subject(data, day)
    return title if mail.send(recipient(), title, text(data, day), "surveillance report") else None


def enabled():
    return settings.surveillance_store and bool(recipient()) and mail.configured()


def send_due(now=None):
    """Called every five minutes. Sends one report a week, on Monday at seven."""
    now = (now or datetime.datetime.now(MALAWI)).astimezone(MALAWI)
    if not enabled() or now.weekday() != 0 or now.hour != HOUR:
        return
    key = f"surveillance-report:{now.date()}"
    try:
        known = key in _sent or limits.client().get(key)
    except redis.RedisError:
        known = False
    if known or not send(now):
        return
    _sent.add(key)
    log.info("surveillance report sent")
    try:
        limits.client().set(key, "1", ex=10 * 86400)
    except redis.RedisError:
        pass


@router.get("/report")
def preview():
    day = datetime.datetime.now(MALAWI).date()
    try:
        data = collect()
    except psycopg.Error:
        log.exception("surveillance report could not be built")
        return error("Could not build the report: the records are not readable", 502)
    return {"status": "success", "data": {"subject": subject(data, day), "text": text(data, day),
                                          "data": data}}


@router.post("/report")
def send_now(request: Request):
    if request.query_params.get("send") != "true":
        return error("Add ?send=true to send the report now")
    if not enabled():
        return error("The report is not set up (the GMAIL values, and SURVEILLANCE_REPORT_TO or "
                     "SUMMARY_EMAIL_TO)")
    try:
        title = send(datetime.datetime.now(MALAWI))
    except psycopg.Error:
        log.exception("surveillance report could not be built")
        title = None
    if not title:
        return error("Not sent. The server log says why", 502)
    return {"status": "success", "data": {"sent": True, "subject": title}}
