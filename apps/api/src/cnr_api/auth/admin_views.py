"""What the admin monitor page shows: /admin/overview, /activity, /monitoring and /usage.
Ported from adminOverview.js, adminActivity.js, requestLog.js and routeUsage.js.

The gate lets only the root key reach these, and nothing here writes. A table that cannot be read
shows as missing instead of failing the page.
"""

import datetime
import logging
import re

import psycopg
from fastapi import APIRouter, Request
from psycopg import sql

from cnr_api.auth import keys, limits
from cnr_api.auth.routes import failure, key_overview, reply, with_database
from cnr_api.core import health, monitoring
from cnr_api.core.config import settings

log = logging.getLogger(__name__)
router = APIRouter(prefix="/admin")
REGISTRY = (
    ("Foods", "foods"), ("Packaged foods", "packaged_foods"),
    ("Glycaemic index entries", "glycaemic_index_data"),
    ("Exchange list items", "exchange_lists"), ("Renal foods", "renal_foods"),
    ("Enteral formulas", "enteral_formulas"),
    ("Drug-nutrient interactions", "drug_nutrient_interactions"),
    ("Food synonyms", "food_synonyms"), ("NCP diagnosis terms", "ncp_diagnosis_terms"),
    ("Other NCP terms", "ncp_terms"),
    ("Fenton preterm rows", "fenton_preterm_lms"), ("BMI-for-age rows", "bmi_for_age"),
)
NO_KEYS = {"total": None, "active": 0, "by_role": {}, "usage_today": 0, "usage_last_7_days": 0,
           "usage_daily": [], "top": []}
LOG_ROWS, USAGE_ROWS = 2000, 5000
NOT_MADE = "{} is not readable. Run `make tables` on the server."


def now():
    moment = datetime.datetime.now(datetime.UTC).isoformat(timespec="milliseconds")
    return moment.replace("+00:00", "Z")


def tried(work, *args):
    """The result, or None if the database refuses."""
    try:
        return work(*args)
    except psycopg.Error as error:
        log.warning("admin page: %s", error)
        return None


def rows(conn, query, values=()):
    """Each row as JSON, so times are text."""
    return [r[0] for r in conn.execute(query, values).fetchall()]


def at_most(params, name, default, most):
    found = re.match(r"\s*\+?(\d{1,9})", params.get(name, ""), re.ASCII)
    return min(int(found[1]), most) if found and int(found[1]) else default


def page(work, *args):
    answer = tried(with_database, work, *args)
    return reply(answer) if answer else failure("The database could not be read", 502)


# ── overview ────────────────────────────────────────────────────────────────

def size(conn, table):
    query = sql.SQL("select count(*) from {}").format(sql.Identifier("public", table))
    return conn.execute(query).fetchone()[0]


def by_status(conn, table, names):
    """{status: rows}. Each is None if the table is not there."""
    query = sql.SQL("select status, count(*) from {} group by 1").format(
        sql.Identifier("public", table))
    found = tried(lambda: dict(conn.execute(query).fetchall()))
    return {name: None if found is None else found.get(name, 0) for name in names}


def overview_data(conn):
    held = tried(keys.listing, conn)
    return {
        "generated_at": now(),
        "registry": [{"label": label, "table": table, "count": tried(size, conn, table)}
                     for label, table in REGISTRY],
        "packaged_review": by_status(conn, "packaged_foods", ("pending", "approved", "rejected")),
        "rag_ingest_jobs": by_status(conn, "rag_ingest_jobs",
                                     ("queued", "processing", "done", "failed")),
        "api_keys": NO_KEYS if held is None else key_overview(held, limits.usage_days(),
                                                              limits.daily_usage),
    }


@router.get("/overview")
def overview():
    return page(overview_data)


# ── activity ────────────────────────────────────────────────────────────────

def key_events(found):
    """Keys made and revoked. A developer's own keys are not admin actions."""
    return [{"type": kind, "at": key[when], "actor": key.get(who),
             "subject": key["label"] or f"key #{key['id']}",
             "detail": f"role {key['role'] or 'admin'}", "ref": str(key["id"])}
            for key in found if not key["owner_user_id"]
            for kind, when, who in (("key_created", "created_at", "created_by"),
                                    ("key_revoked", "revoked_at", "revoked_by"))
            if key[when]]


def review_events(found):
    events = []
    for r in found:
        if not r["reviewed_at"] or r["status"] not in ("approved", "rejected"):
            continue
        reason = r["rejection_reason"] if r["status"] == "rejected" else None
        events.append({
            "type": f"packaged_{r['status']}", "at": r["reviewed_at"],
            "actor": r["reviewed_by"] or None,
            "subject": r["product_name"] or f"packaged food #{r['id']}",
            "detail": reason or " · ".join(x for x in (r["brand"], r["barcode"]) if x),
            "ref": str(r["id"])})
    return events


def food_events(found):
    return [{"type": f"food_{c['action']}", "at": c["at"], "actor": c["actor"],
             "subject": c["food_name"] or f"food #{c['food_id']}",
             "detail": ", ".join(c["columns"] or []), "ref": str(c["id"])} for c in found]


def latest(held, reviews, foods, limit):
    events = key_events(held or []) + review_events(reviews or []) + food_events(foods or [])
    return {"sources": {"api_keys": held is not None, "packaged_reviews": reviews is not None,
                        "food_changes": foods is not None},
            "events": sorted(events, key=lambda e: e["at"], reverse=True)[:limit]}


def activity_data(conn, limit):
    held = tried(rows, conn, (
        "select to_jsonb(t) from (select id, label, role, created_at, revoked_at, owner_user_id, "
        "created_by, revoked_by from public.api_keys where owner_user_id is null "
        "order by greatest(created_at, revoked_at) desc limit 200) t"))
    reviews = tried(rows, conn, (
        "select to_jsonb(t) from (select id, product_name, brand, barcode, status, reviewed_at, "
        "reviewed_by, rejection_reason from public.packaged_foods where reviewed_at is not null "
        "order by reviewed_at desc limit 100) t"))
    foods = tried(rows, conn, (
        "select to_jsonb(t) from (select id, at, food_id, food_name, action, actor, case when "
        "action = 'changed' then array(select jsonb_object_keys(after)) end as columns "
        "from public.food_changes order by id desc limit 100) t"))
    return {"generated_at": now(), **latest(held, reviews, foods, limit)}


@router.get("/activity")
def activity(request: Request):
    return page(activity_data, at_most(request.query_params, "limit", 30, 100))


# ── monitoring and usage ────────────────────────────────────────────────────

def monitoring_data(conn, hours):
    start = monitoring.since(hours)
    found = tried(rows, conn, (
        "select to_jsonb(t) from (select at, request_id, method, route, status, duration_ms, "
        "kind from public.request_log where at >= %s order by at desc limit %s) t"),
        (start, LOG_ROWS))
    shared = {"generated_at": now(), "window_hours": hours, "available": found is not None,
              "storage_enabled": settings.request_log_store,
              "slow_ms": max(100, settings.request_log_slow_ms)}
    if found is None:
        return {**shared, "note": NOT_MADE.format("request_log"), **monitoring.summarised([]),
                "recent": []}
    total = conn.execute("select count(*) from public.request_log where at >= %s",
                         (start,)).fetchone()[0]
    return {**shared, "truncated": total > len(found), **monitoring.summarised(found),
            "recent": found[:40]}


@router.get("/monitoring")
def monitoring_page(request: Request):
    return page(monitoring_data, at_most(request.query_params, "hours", 24, 168))


def usage_data(conn, count):
    days = limits.usage_days(count)
    found = tried(rows, conn, (
        "select to_jsonb(t) from (select * from public.route_usage where day >= %s "
        "order by day desc, calls desc limit %s) t"), (days[0], USAGE_ROWS))
    shared = {"generated_at": now(), "window_days": count, "available": found is not None,
              "storage_enabled": settings.request_log_store}
    if found is None:
        return {**shared, "note": NOT_MADE.format("route_usage"),
                **monitoring.usage_summary([], days)}
    return {**shared, "truncated": len(found) >= USAGE_ROWS,
            **monitoring.usage_summary(found, days)}


@router.get("/usage")
def usage_page(request: Request):
    return page(usage_data, at_most(request.query_params, "days", 7, 30))


# ── health history ──────────────────────────────────────────────────────────

def health_data(conn, hours):
    found = tried(rows, conn, (
        "select to_jsonb(t) from (select at, status, services from public.health_checks "
        "where at >= %s order by at) t"), (monitoring.since(hours),))
    moment = now()
    shared = {"generated_at": moment, "window_hours": hours, "storage_enabled": True,
              "probe_every_minutes": health.EVERY, "available": found is not None}
    if found is None:
        return {**shared, "note": NOT_MADE.format("health_checks"),
                **health.summary([], hours, moment)}
    return {**shared, "truncated": False, **health.summary(found, hours, moment)}


@router.get("/health-history")
def health_history(request: Request):
    return page(health_data, at_most(request.query_params, "hours", 24, 720))
