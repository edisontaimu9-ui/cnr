"""/admin/keys, ported from handleAdminKeys. The gate lets only the root key reach these.

Unlike the old API, 'role' must be named: it used to default to "admin".
"""

import logging

import psycopg
from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from cnr_api.auth import key_notices, keys
from cnr_api.core.config import settings

log = logging.getLogger(__name__)
router = APIRouter(prefix="/admin")
OWNER = "admin/reviewer key"


def reply(data, status=200, **extra):
    content = jsonable_encoder({"status": "success", **extra, "data": data})
    return JSONResponse(content, status, {"Cache-Control": "no-store"})


def failure(message, status=400):
    return JSONResponse({"status": "error", "message": message}, status)


def with_database(function, *args):
    with psycopg.connect(settings.database_url, connect_timeout=5, autocommit=True) as conn:
        return function(conn, *args)


async def query(function, *args):
    try:
        return await run_in_threadpool(with_database, function, *args), None
    except psycopg.Error:
        log.exception("api_keys query failed")
        return None, failure("Query failed", 502)


def key_overview(rows, days, daily_usage):
    """Key counts and usage for the root key: totals, per day, and the 20 busiest keys."""
    active = [row for row in rows if not row["revoked_at"]]
    counts = daily_usage([row["id"] for row in active[:100]], days)
    by_role = {}
    for row in active:
        role = row["role"] or "admin"
        by_role[role] = by_role.get(role, 0) + 1
    used = [{"id": row["id"], "label": row["label"], "role": row["role"] or "admin",
             "owner_email": row["owner_email"] or None, "key_prefix": row["key_prefix"] or None,
             "last_used_at": row["last_used_at"] or None, "today": counts[row["id"]][-1],
             "last_7_days": sum(counts[row["id"]]), "daily": counts[row["id"]]}
            for row in active[:100]]
    return {
        "total": len(rows), "active": len(active), "by_role": by_role,
        "usage_today": sum(k["today"] for k in used),
        "usage_last_7_days": sum(k["last_7_days"] for k in used),
        "usage_daily": [{"day": day, "count": sum(k["daily"][i] for k in used)}
                        for i, day in enumerate(days)],
        "top": sorted(used, key=lambda k: -k["last_7_days"])[:20],
    }


def actor(request):
    """Who is asking: an admin's email, or "root" for the root key."""
    caller = getattr(request.state, "caller", None)
    return caller.label if caller else None


@router.get("/keys")
async def list_keys():
    rows, error = await query(keys.listing)
    return error or reply(rows)


@router.post("/keys")
async def create_key(request: Request, tasks: BackgroundTasks):
    try:
        body = await request.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        return failure("Invalid JSON body")
    label = str(body.get("label") or "").strip()
    if not label:
        return failure("'label' is required (e.g. a reviewer's name or integration name)")
    role = str(body.get("role") or "").strip()
    if role not in keys.ROLES:
        return failure(f"'role' must be one of: {', '.join(keys.ROLES)} (got \"{role}\")")
    scopes = None
    sent = body.get("fhir_scopes")
    if sent not in (None, ""):
        if not keys.parse_scopes(sent):
            return failure("'fhir_scopes' must be space-separated scopes like "
                           "\"system/Bundle.write system/*.read\" "
                           "(system/<ResourceType|*>.<read|write|*>)")
        scopes = " ".join(f"system/{kind}.{level}" for kind, level in keys.parse_scopes(sent))
    made, error = await query(keys.create, label, role, scopes, actor(request))
    if error:
        return error
    raw, row = made
    tasks.add_task(key_notices.key_made, row["id"], label, role, OWNER)
    return reply(row, message="API key created — save this now, it will not be shown again",
                 key=raw)


@router.delete("/keys/{key_id}")
async def revoke_key(key_id: str, request: Request, tasks: BackgroundTasks):
    if not (key_id.isascii() and key_id.isdigit() and len(key_id) < 19):
        return failure("API key not found", 404)
    row, error = await query(keys.revoke, int(key_id), actor(request))
    if error:
        return error
    if not row:
        return failure("API key not found", 404)
    tasks.add_task(key_notices.key_revoked, row["id"], OWNER)
    return reply(row, message=f"API key {key_id} revoked")
