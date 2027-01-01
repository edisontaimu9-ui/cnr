"""/auth: sign up, sign in and reset a password. Replaces Supabase Auth.

Signing up and resetting are the same step: the address gets a one-use link, and the
password is chosen there. So nobody can set a password on an address they cannot read.
"""

import logging
import re

import psycopg
from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from cnr_api.accounts import letters, mail, store
from cnr_api.auth import gate, key_notices, limits
from cnr_api.core.config import settings

log = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["accounts"])
EMAIL = re.compile(r"[^\s@<>,;\"]+@[^\s@<>,;\"]+\.[^\s@<>,;\"]+")
SENT = "If that address can receive mail, a link to set your password is on its way."


def reply(status=200, **body):
    body = {"status": "success" if status < 400 else "error", **body}
    return JSONResponse(body, status, {"Cache-Control": "no-store"})


def error(message, status=400):
    return reply(status, message=message)


def with_database(function, *args):
    with psycopg.connect(settings.database_url, connect_timeout=5, autocommit=True) as conn:
        return function(conn, *args)


async def fields(request):
    try:
        body = await request.json()
    except (ValueError, RecursionError):
        return {}
    return body if isinstance(body, dict) else {}


def address(value):
    email = value.strip().lower() if isinstance(value, str) else ""
    return email if len(email) <= 254 and EMAIL.fullmatch(email) else None


def password_problem(value):
    if not isinstance(value, str) or len(value) < 8:
        return "'password' must be at least 8 characters"
    if len(value.encode("utf-8", "replace")) > 72:
        return "'password' must be 72 bytes or fewer"
    return None


def account_url():
    return settings.account_url or f"{settings.docs_url}/#/account"


def send_link(email):
    """Runs after the reply, so its timing says nothing about who has an account."""
    try:
        token = with_database(
            lambda conn: store.new_link(conn, store.account_for(conn, email)["id"]))
    except psycopg.Error:
        log.exception("could not make an account link")
        return
    mail.send(email, "Set your Chakudya password",
              "Open this link to set your password. It works once, for one hour.\n\n"
              f"{account_url()}?token={token}\n\n"
              "If you did not ask for this, ignore this email. Nothing has changed.")


@router.post("/signup")
@router.post("/forgot-password")
async def request_link(request: Request, tasks: BackgroundTasks):
    email = address((await fields(request)).get("email"))
    if not email:
        return error("A valid 'email' is required")
    if not mail.configured():
        return error("Account email is not set up on this server", 503)
    # One mail a minute to an address, twenty a minute in all. Silent, to say nothing.
    allowed = await run_in_threadpool(
        lambda: limits.retry_after(f"mail:{email}", 1) is None
        and limits.retry_after("mail:all", 20) is None)
    if allowed:
        tasks.add_task(send_link, email)
    return reply(message=SENT)


def signed_in(conn, user_id, email):
    return reply(token=store.new_session(conn, user_id), token_type="Bearer",
                 expires_in=store.SESSION_DAYS * 86400, user={"email": email})


@router.post("/set-password")
async def set_password(request: Request, tasks: BackgroundTasks):
    body = await fields(request)
    link, password = body.get("token"), body.get("password")
    problem = password_problem(password)
    if problem:
        return error(problem)
    if not isinstance(link, str) or not link:
        return error("'token' from the emailed link is required")

    def use(conn):
        user_id = store.set_password(conn, link, password)
        if not user_id:
            return error("That link is invalid or has expired. Ask for a new one.")
        email = conn.execute("select email from public.cnr_users where id = %s",
                             (user_id,)).fetchone()[0]
        if store.just_joined(conn, user_id):
            tasks.add_task(key_notices.joined, user_id, "email")
            tasks.add_task(letters.send, "welcome", user_id, email)
        return signed_in(conn, user_id, email)

    return await run_in_threadpool(with_database, use)


@router.post("/login")
async def login(request: Request):
    body = await fields(request)
    email, password = address(body.get("email")), body.get("password")
    if not email or not isinstance(password, str) or not password:
        return error("'email' and 'password' are required")

    def check():
        if limits.retry_after(f"login:{email}", 5) is not None:
            return error("Too many attempts for this account. Wait a minute.", 429)

        def sign_in(conn):
            user = store.by_email(conn, email)
            stored = user["password_hash"] if user and user["confirmed_at"] else None
            if not store.matches(password, stored):
                return error("Wrong email or password. If you have not set a password "
                             "yet, use the reset link.", 401)
            return signed_in(conn, user["id"], email)

        return with_database(sign_in)

    return await run_in_threadpool(check)


@router.get("/user")
def current_user(request: Request):
    """`admin` is null, or for an admin whether this sign-in still opens the admin pages."""
    token = gate.bearer(request)
    user = with_database(store.session_user, token)
    if not user:
        return error("Your session is invalid or has expired. Sign in again.", 401)
    admin = with_database(store.admin_of, token)
    return reply(user={"id": str(user["id"]), "email": user["email"],
                       "admin": admin[1] if admin else None})


@router.post("/logout")
def logout(request: Request):
    with_database(store.end_session, gate.bearer(request))
    return reply(message="Signed out")
