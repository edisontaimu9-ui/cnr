"""Connecting an assistant: OAuth 2.1 with PKCE, for Claude and other MCP clients.

The old server let everybody in and gave each the same secret. Here somebody signs in on the account
page, sees which app asks and where it will send them, and allows it. The app then gets an API key of
its own, in that person's name: it has their limits, shows on their account page and ends when they
remove it there.

Nothing is stored until then. A client's id, and the request the account page is shown, are signed
by us and hold all there is to know of them. Only the one-use code waits, in Valkey, for a minute.
"""

import base64
import hashlib
import hmac
import json
import logging
import re
import secrets
import time
import urllib.parse

import redis
from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse

from cnr_api.accounts import store
from cnr_api.accounts.developer import ROLE, SCOPES
from cnr_api.accounts.routes import error, fields, reply, with_database
from cnr_api.auth import gate, key_notices, keys, limits
from cnr_api.core.config import settings

log = logging.getLogger(__name__)
router = APIRouter()
BY = "connect"  # how these keys are told from those people make themselves
MOST_APPS, WAITS, CODE_LIFE = 10, 900, 60
NEVER = ("javascript", "data", "vbscript", "file", "blob", "about", "view-source")
HOME = ("localhost", "127.0.0.1", "::1")


# ── what we signed ──────────────────────────────────────────────────────────

def _mark(body, kind):
    secret = f"connect:{kind}:{settings.admin_api_key}".encode()
    return hmac.new(secret, body.encode(), hashlib.sha256).hexdigest()


def signed(kind, held):
    raw = json.dumps(held, separators=(",", ":")).encode()
    body = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    return f"{body}.{_mark(body, kind)}"


def opened(kind, text):
    """What we signed, or None if it was not us, was for something else, or is too old."""
    if not settings.admin_api_key or not isinstance(text, str) or len(text) > 8000:
        return None
    body, _, mark = text.partition(".")
    if not hmac.compare_digest(mark.encode(), _mark(body, kind).encode()):
        return None
    held = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    return None if "until" in held and held["until"] < time.time() else held


# ── addresses ───────────────────────────────────────────────────────────────

def split(address):
    """The parts of an address an app may send people back to, or None."""
    if not isinstance(address, str) or len(address) > 500 or re.search(r"[\s\x00-\x1f\\]", address):
        return None
    try:
        url = urllib.parse.urlsplit(address)
        url.port  # noqa: B018, raises if it is not a number
    except ValueError:
        return None
    if url.fragment or "@" in url.netloc or "://" not in address or url.scheme in NEVER:
        return None
    if url.scheme == "https":
        return url if url.hostname else None
    if url.scheme == "http":
        return url if url.hostname in HOME else None
    return url if re.fullmatch(r"[a-z][a-z0-9+.\-]{1,40}", url.scheme) else None  # an app's own


def registered(address, allowed):
    """Exactly as it was registered. On the person's own computer the port can differ."""
    url = split(address)
    if not url:
        return False
    for one in allowed:
        other = split(one)
        if address == one or (other and url.scheme == "http" == other.scheme and (
                url.hostname, url.path, url.query) == (other.hostname, other.path, other.query)):
            return True
    return False


def onward(address, **query):
    url = urllib.parse.urlsplit(address)
    pairs = [*urllib.parse.parse_qsl(url.query, keep_blank_values=True),
             *((k, v) for k, v in query.items() if v)]
    return urllib.parse.urlunsplit(url._replace(query=urllib.parse.urlencode(pairs)))


def app_name(value):
    text = re.sub(r"[^\w .,'()&+\-]", "", value if isinstance(value, str) else "")
    return " ".join(text.split())[:40] or "An app"


# ── what the client asks ────────────────────────────────────────────────────

@router.get("/.well-known/oauth-protected-resource")
@router.get("/.well-known/oauth-protected-resource/mcp")
def resource(request: Request):
    return {"resource": f"{gate.base(request)}/mcp", "authorization_servers": [gate.base(request)],
            "bearer_methods_supported": ["header"], "scopes_supported": ["mcp"]}


@router.get("/.well-known/oauth-authorization-server")
@router.get("/.well-known/oauth-authorization-server/mcp")
def metadata(request: Request):
    here = gate.base(request)
    return {"issuer": here, "authorization_endpoint": f"{here}/connect/authorize",
            "token_endpoint": f"{here}/connect/token",
            "registration_endpoint": f"{here}/connect/register",
            "response_types_supported": ["code"], "grant_types_supported": ["authorization_code"],
            "code_challenge_methods_supported": ["S256"], "scopes_supported": ["mcp"],
            "token_endpoint_auth_methods_supported": ["none"],
            "authorization_response_iss_parameter_supported": True}


def refused(code, says, status=400):
    return JSONResponse({"error": code, "error_description": says}, status,
                        {"Cache-Control": "no-store"})


@router.post("/connect/register")
async def register(request: Request):
    body = await fields(request)
    back = body.get("redirect_uris")
    if (not isinstance(back, list) or not 1 <= len(back) <= 5
            or not all(split(one) for one in back)):
        return refused("invalid_redirect_uri", "redirect_uris needs one to five addresses: https, "
                                               "localhost, or an app's own scheme")
    if not settings.admin_api_key:
        return refused("server_error", "Connecting is not set up on this server", 503)
    name, now = app_name(body.get("client_name")), int(time.time())
    return JSONResponse({
        "client_id": signed("client", {"name": name, "back": back, "at": now}),
        "client_id_issued_at": now, "client_name": name, "redirect_uris": back,
        "token_endpoint_auth_method": "none", "grant_types": ["authorization_code"],
        "response_types": ["code"]}, 201, {"Cache-Control": "no-store"})


@router.get("/connect/authorize")
def authorize(request: Request):
    """To the account page, with what it needs to ask. Until we know the client, nobody is sent on."""
    asked = request.query_params
    client, back = opened("client", asked.get("client_id", "")), asked.get("redirect_uri", "")
    if not client or not registered(back, client["back"]):
        return PlainTextResponse("This app is not known here, or it gave another return address than "
                                 "it registered. Remove it in the app and add it again.", 400)
    state, here = asked.get("state", "")[:1000], gate.base(request)
    if asked.get("response_type") != "code":
        return RedirectResponse(onward(back, error="unsupported_response_type", state=state), 302)
    if asked.get("code_challenge_method") != "S256" or not re.fullmatch(
            r"[A-Za-z0-9_\-]{43}", asked.get("code_challenge", ""), re.ASCII):
        return RedirectResponse(onward(back, error="invalid_request", state=state,
                                       error_description="PKCE with S256 is needed"), 302)
    if not settings.account_url:
        return PlainTextResponse("Connecting is not set up on this server (ACCOUNT_URL).", 503)
    ask = signed("ask", {"name": client["name"], "back": back, "state": state, "iss": here,
                         "challenge": asked["code_challenge"], "until": int(time.time()) + WAITS})
    return RedirectResponse(onward(settings.account_url, connect=ask), 302,
                            {"Cache-Control": "no-store"})


# ── what the account page asks ──────────────────────────────────────────────

OLD = "This request is too old or not one of ours. Start again from the app."


@router.post("/connect/ask")
async def ask_route(request: Request):
    """Who is asking, for the page to show."""
    asked = opened("ask", (await fields(request)).get("request"))
    if not asked:
        return error(OLD)
    url = urllib.parse.urlsplit(asked["back"])
    own = url.scheme not in ("http", "https") or url.hostname in HOME
    return reply(data={"name": asked["name"], "goes_to": None if own else url.hostname})


def _code_key(code):
    return f"connect:{hashlib.sha256(code.encode()).hexdigest()}"


def answered(conn, token, body):
    user = store.session_user(conn, token)
    if not user:
        return error("Sign in first", 401)
    asked = opened("ask", body.get("request"))
    if not asked:
        return error(OLD)
    if body.get("allow") is not True:
        return reply(data={"to": onward(asked["back"], error="access_denied", iss=asked["iss"],
                                        state=asked["state"])})
    if held(conn, user["id"]) >= MOST_APPS:
        return error(f"You have {MOST_APPS} connected apps. Remove one on this page first.", 409)
    code = secrets.token_urlsafe(32)
    waiting = {"user": str(user["id"]), "email": user["email"], "name": asked["name"],
               "back": asked["back"], "challenge": asked["challenge"]}
    try:
        limits.client().set(_code_key(code), json.dumps(waiting), ex=CODE_LIFE)
    except redis.RedisError:
        log.exception("a connection could not be kept")
        return error("This can't be done right now. Try again in a minute.", 503)
    return reply(data={"to": onward(asked["back"], code=code, state=asked["state"],
                                    iss=asked["iss"])})


@router.post("/connect/answer")
async def answer_route(request: Request):
    body = await fields(request)
    return await run_in_threadpool(with_database, answered, gate.bearer(request), body)


def held(conn, user):
    return conn.execute("select count(*) from public.api_keys where owner_user_id = %s and "
                        "created_by = %s and revoked_at is null", (user, BY)).fetchone()[0]


# ── the key ─────────────────────────────────────────────────────────────────

def key_for(conn, waiting):
    with conn.transaction():
        raw, row = keys.create(conn, waiting["name"], ROLE, SCOPES, BY)
        conn.execute("update public.api_keys set owner_user_id = %s, owner_email = %s "
                     "where id = %s", (waiting["user"], waiting["email"], row["id"]))
    return raw, row["id"]


async def sent(request):
    """The form of the standard, or JSON, which some clients send instead."""
    if "json" in request.headers.get("content-type", ""):
        return await fields(request)
    raw = (await request.body())[:20_000].decode("utf-8", "replace")
    return dict(urllib.parse.parse_qsl(raw))


@router.post("/connect/token")
async def token(request: Request, tasks: BackgroundTasks):
    body = await sent(request)
    if body.get("grant_type") != "authorization_code":
        return refused("unsupported_grant_type", "Only authorization_code is offered")
    code, verifier = str(body.get("code") or ""), str(body.get("code_verifier") or "")
    client = opened("client", body.get("client_id"))
    try:
        found = await run_in_threadpool(limits.client().getdel, _code_key(code))  # works once
    except redis.RedisError:
        return refused("server_error", "Try again in a minute", 503)
    waiting = json.loads(found) if found else None
    proof = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    if (not waiting or not hmac.compare_digest(proof, waiting["challenge"]) or not client
            or not registered(waiting["back"], client["back"])
            or body.get("redirect_uri", waiting["back"]) != waiting["back"]):
        return refused("invalid_grant", "The code is wrong, used or too old. Connect again")
    raw, ident = await run_in_threadpool(with_database, key_for, waiting)
    tasks.add_task(key_notices.key_made, ident, waiting["name"], ROLE, "connected app")
    return JSONResponse({"access_token": raw, "token_type": "Bearer", "scope": "mcp"}, 200,
                        {"Cache-Control": "no-store"})
