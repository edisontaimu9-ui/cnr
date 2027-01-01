"""Sign in with Google or Facebook.

/auth/{provider}/start sends the browser to the provider, which returns it to the callback.
The callback gives the account page a one-use code, traded at /auth/exchange for a session,
so a session token never appears in an address. An account is matched by email address, and
only one the provider says it has verified.
"""

import hmac
import json
import logging
import secrets
import urllib.parse
import urllib.request
from dataclasses import dataclass

import psycopg
from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import RedirectResponse

from cnr_api.accounts import letters, store
from cnr_api.accounts.routes import (
    account_url,
    address,
    error,
    fields,
    reply,
    signed_in,
    with_database,
)
from cnr_api.auth import key_notices
from cnr_api.core.config import settings

log = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["accounts"])
COOKIE = "cnr_oauth"


@dataclass(frozen=True)
class Provider:
    name: str
    authorize: str
    token: str
    profile: str
    scope: str

    @property
    def client_id(self):
        return getattr(settings, f"{self.name}_client_id")

    @property
    def secret(self):
        return getattr(settings, f"{self.name}_client_secret")


PROVIDERS = {p.name: p for p in (
    Provider("google", "https://accounts.google.com/o/oauth2/v2/auth",
             "https://oauth2.googleapis.com/token",
             "https://openidconnect.googleapis.com/v1/userinfo", "openid email"),
    Provider("facebook", "https://www.facebook.com/dialog/oauth",
             "https://graph.facebook.com/oauth/access_token",
             "https://graph.facebook.com/me?fields=email", "email"),
)}


def configured(name):
    provider = PROVIDERS.get(name)
    return provider if provider and provider.client_id and provider.secret else None


def redirect_uri(provider):
    """Must be listed, exactly, among the provider's allowed redirect URIs."""
    base = (settings.public_url or settings.fhir_base_url).rstrip("/")
    return f"{base}/auth/{provider.name}/callback"


def _fetch(url, data=None, headers=None):
    request = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)


def verified_email(provider, code):
    """The address the provider vouches for, or None."""
    try:
        form = urllib.parse.urlencode({
            "client_id": provider.client_id, "client_secret": provider.secret, "code": code,
            "redirect_uri": redirect_uri(provider), "grant_type": "authorization_code"})
        token = _fetch(provider.token, form.encode(),
                       {"Content-Type": "application/x-www-form-urlencoded",
                        "Accept": "application/json"})["access_token"]
        profile = _fetch(provider.profile, headers={"Authorization": f"Bearer {token}"})
    except (OSError, ValueError, KeyError, TypeError):
        log.exception("%s sign-in failed", provider.name)
        return None
    # Facebook only returns an address it has confirmed; Google says whether it has.
    if provider.name == "google" and profile.get("email_verified") not in (True, "true"):
        return None
    return address(profile.get("email"))


def back(**query):
    """To the account page, clearing the state cookie."""
    response = RedirectResponse(f"{account_url()}?{urllib.parse.urlencode(query)}", 302,
                                {"Cache-Control": "no-store"})
    response.delete_cookie(COOKIE, path="/auth")
    return response


def confirmed_code(conn, email):
    """(a one-use login code for this verified address, its account, whether that is new)."""
    user = store.account_for(conn, email)
    conn.execute("update public.cnr_users set confirmed_at = coalesce(confirmed_at, now()) "
                 "where id = %s", (user["id"],))
    return store.new_login_code(conn, user["id"]), user["id"], store.just_joined(conn, user["id"])


@router.get("/providers")
def providers():
    """Which sign-in buttons the account page should show."""
    return reply(**{name: configured(name) is not None for name in PROVIDERS})


@router.get("/{name}/start")
def start(name: str):
    provider = configured(name)
    if not provider:
        return error("That sign-in method is not set up on this server", 404)
    state = f"{name}.{secrets.token_urlsafe(24)}"
    query = urllib.parse.urlencode({
        "client_id": provider.client_id, "redirect_uri": redirect_uri(provider),
        "response_type": "code", "scope": provider.scope, "state": state})
    response = RedirectResponse(f"{provider.authorize}?{query}", 302,
                                {"Cache-Control": "no-store"})
    # Ties the answer to the browser that asked, so nobody can be signed in by a link.
    response.set_cookie(COOKIE, state, max_age=600, path="/auth", httponly=True,
                        samesite="lax", secure=redirect_uri(provider).startswith("https:"))
    return response


@router.get("/{name}/callback")
async def callback(name: str, request: Request, tasks: BackgroundTasks):
    provider = configured(name)
    if not provider:
        return error("That sign-in method is not set up on this server", 404)
    sent = request.query_params.get("state", "")
    kept = request.cookies.get(COOKIE, "")
    if not (kept.startswith(f"{name}.") and hmac.compare_digest(sent.encode(), kept.encode())):
        return back(error="That sign-in expired. Please try again.")
    code = request.query_params.get("code")
    if not code:
        return back(error="Sign-in was cancelled.")
    email = await run_in_threadpool(verified_email, provider, code)
    if not email:
        return back(error=f"{name.title()} did not give a verified email address. "
                          "Sign up with your email instead.")
    try:
        login_code, user_id, new = await run_in_threadpool(with_database, confirmed_code, email)
    except psycopg.Error:
        log.exception("sign-in could not be saved")
        return back(error="Sign-in failed. Please try again.")
    if new:
        tasks.add_task(key_notices.joined, user_id, name)
        tasks.add_task(letters.send, "welcome", user_id, email)
    return back(code=login_code)


@router.post("/exchange")
async def exchange(request: Request):
    code = (await fields(request)).get("code")
    if not isinstance(code, str) or not code:
        return error("'code' is required")

    def use(conn):
        user = store.use_login_code(conn, code)
        if not user:
            return error("That sign-in code is invalid or has expired. Sign in again.")
        return signed_in(conn, *user)

    return await run_in_threadpool(with_database, use)
