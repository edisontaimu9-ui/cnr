"""/developer/keys: signed-in people manage their own consumer keys. Ported from
handleDeveloperKeys, with sessions from /auth in place of Supabase tokens."""

import re

from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.encoders import jsonable_encoder
from psycopg.rows import dict_row

from cnr_api.accounts import mail, store
from cnr_api.accounts.routes import error, fields, reply, with_database
from cnr_api.auth import gate, key_notices, keys, limits

router = APIRouter(prefix="/developer/keys", tags=["developer"])
OWNER = "developer key"
ROLE, SCOPES, MAX_KEYS, MAX_LABEL = "consumer", "system/*.*", 3, 60
MINE = "owner_user_id = %s and role = 'consumer' and revoked_at is null"
SHOWN = "id, label, key_prefix, created_at, last_used_at"


def view(row, usage=None):
    return jsonable_encoder({**row, "usage": usage or {"today": 0, "last_7_days": 0}})


def signed_in_user(conn, request):
    user = store.session_user(conn, gate.bearer(request))
    if not user:
        return None, error("Sign in first and send your session token as "
                           "'Authorization: Bearer <token>'", 401)
    return user, None


def _list(conn, request):
    user, refused = signed_in_user(conn, request)
    if refused:
        return refused
    rows = conn.cursor(row_factory=dict_row).execute(
        f"select {SHOWN} from public.api_keys where {MINE} order by created_at desc limit 50",
        (user["id"],)).fetchall()
    return reply(email=user["email"], max_keys=MAX_KEYS,
                 data=[view(r, limits.usage(r["id"])) for r in rows])


def clean_label(value):
    label = " ".join(str("" if value is None else value).split())
    if not label:
        return None, "'label' is required, e.g. the app or project this key is for"
    if len(label) > MAX_LABEL:
        return None, f"'label' must be {MAX_LABEL} characters or fewer"
    if re.search("[<>\x00]", label):
        return None, "'label' must not contain < or >"
    return label, None


def _create(conn, request, label):
    user, refused = signed_in_user(conn, request)
    if refused:
        return refused, None
    label, problem = clean_label(label)
    if problem:
        return error(problem), None
    with conn.transaction():
        # One creation at a time per person, so the limit holds.
        conn.execute("select pg_advisory_xact_lock(hashtext(%s))", (str(user["id"]),))
        held = conn.execute(f"select count(*) from public.api_keys where {MINE}",
                            (user["id"],)).fetchone()[0]
        if held >= MAX_KEYS:
            return error(f"You already have {MAX_KEYS} active keys. Revoke one before "
                         "creating another", 409), None
        raw, row = keys.create(conn, label, ROLE, SCOPES)
        conn.execute("update public.api_keys set owner_user_id = %s, owner_email = %s "
                     "where id = %s", (user["id"], user["email"], row["id"]))
        first = conn.execute("select count(*) = 1 from public.api_keys where owner_user_id = %s",
                             (user["id"],)).fetchone()[0]
    made = {name: row[name] for name in SHOWN.split(", ")}
    note = (user["email"], "A new Chakudya API key was created",
            (f"A key named \"{label}\" (starting {row['key_prefix']}) was created on your "
            "account.\n\nIf this was not you, reset your password and revoke the key."))
    told = {"key_id": row["id"], "label": label, "user_id": user["id"] if first else None}
    return reply(data=view(made), key=raw,
                 message="API key created. Copy it now, it will not be shown again"), (note, told)


def _revoke(conn, request, key_id):
    user, refused = signed_in_user(conn, request)
    if refused:
        return refused
    if not (key_id.isascii() and key_id.isdigit() and len(key_id) < 19):
        return error("API key not found", 404)
    row = conn.execute(
        f"update public.api_keys set revoked_at = now() where id = %s and {MINE} returning id",
        (int(key_id), user["id"])).fetchone()
    if not row:
        return error("API key not found", 404)
    return reply(data={"id": row[0]}, message=f"API key {row[0]} revoked")


@router.get("")
async def list_keys(request: Request):
    return await run_in_threadpool(with_database, _list, request)


@router.post("")
async def create_key(request: Request, tasks: BackgroundTasks):
    label = (await fields(request)).get("label")
    response, news = await run_in_threadpool(with_database, _create, request, label)
    if news:
        note, told = news
        tasks.add_task(key_notices.key_made, told["key_id"], told["label"], ROLE, OWNER)
        if told["user_id"]:
            tasks.add_task(key_notices.first_key, told["user_id"], told["label"])
        if mail.configured():
            tasks.add_task(mail.send, *note)
    return response


@router.delete("/{key_id}")
async def revoke_key(key_id: str, request: Request, tasks: BackgroundTasks):
    response = await run_in_threadpool(with_database, _revoke, request, key_id)
    if response.status_code == 200:
        tasks.add_task(key_notices.key_revoked, int(key_id), OWNER)
    return response
