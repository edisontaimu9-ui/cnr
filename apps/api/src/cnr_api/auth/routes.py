"""/admin/keys, ported from handleAdminKeys. The gate lets only the root key reach these.

Unlike the old API, 'role' must be named: it used to default to "admin".
"""

import logging

import psycopg
from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from cnr_api.auth import keys
from cnr_api.core.config import settings

log = logging.getLogger(__name__)
router = APIRouter(prefix="/admin")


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


@router.get("/keys")
async def list_keys():
    rows, error = await query(keys.listing)
    return error or reply(rows)


@router.post("/keys")
async def create_key(request: Request):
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
    made, error = await query(keys.create, label, role, scopes)
    if error:
        return error
    raw, row = made
    return reply(row, message="API key created — save this now, it will not be shown again",
                 key=raw)


@router.delete("/keys/{key_id}")
async def revoke_key(key_id: str):
    if not (key_id.isascii() and key_id.isdigit() and len(key_id) < 19):
        return failure("API key not found", 404)
    row, error = await query(keys.revoke, int(key_id))
    if error:
        return error
    if not row:
        return failure("API key not found", 404)
    return reply(row, message=f"API key {key_id} revoked")
