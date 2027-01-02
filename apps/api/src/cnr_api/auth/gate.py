"""The check every request passes before its route runs (authAndRateGate in the old API)."""

import logging
import re

import psycopg
from fastapi.responses import JSONResponse

from cnr_api.accounts import store
from cnr_api.auth import alerts, keys, limits, policy
from cnr_api.core.config import settings

log = logging.getLogger(__name__)
ISSUE_CODES = {401: "login", 403: "forbidden", 429: "throttled", 503: "exception"}


class Refusal(Exception):
    def __init__(self, status, message, code=None, headers=None, extra=None):
        self.status, self.message, self.code = status, message, code
        self.headers, self.extra = headers or {}, extra or {}


def bearer(request):
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    return token.strip() if scheme.lower() == "bearer" else ""


def client_ip(request):
    """Caddy sets X-Forwarded-For itself, and the API is only reachable through it."""
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
    return forwarded or (request.client.host if request.client else "unknown")


def resolve(token):
    """The Caller for a token, or None. Without a root key every token is refused.

    Somebody in ADMIN_EMAILS who signed in within the last hours can do what the root key can.
    """
    if not token or not settings.admin_api_key:
        return None
    if keys.is_root(token, settings.admin_api_key):
        return keys.Caller("root", "admin", is_root=True)
    try:
        with psycopg.connect(settings.database_url, connect_timeout=5, autocommit=True) as conn:
            if token.startswith("cnrs_"):  # a signed-in person, not a key
                admin = store.admin_of(conn, token)
                return keys.Caller(admin[0], "admin", is_root=True) \
                    if admin and admin[1] else None
            return keys.find(conn, token)
    except psycopg.Error as error:
        log.exception("API key lookup failed")
        raise Refusal(503, "API keys could not be checked. Try again shortly.") from error


def base(request):
    """This API as the client reached it, as more than one name can lead here."""
    host = request.headers.get("host", "")
    if not re.fullmatch(r"[A-Za-z0-9.\-]{1,200}(:\d{1,5})?", host):
        host = "localhost"
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    return f"{'https' if proto == 'https' else 'http'}://{host}"


def key_required(request=None):
    """For /mcp the answer also says where to sign in, which is how assistants find it."""
    challenge = 'Bearer realm="chakudya"'
    if request and request.url.path.rstrip("/") == "/mcp":
        challenge += f', resource_metadata="{base(request)}/.well-known/oauth-protected-resource"'
    return Refusal(
        401,
        "An API key is required. Create a free key at "
        f"{settings.account_url or f'{settings.docs_url}/#/account'} and send it as 'Authorization: Bearer YOUR_API_KEY'.",
        headers={"WWW-Authenticate": challenge},
        extra={"code": "api_key_required"})


def tell(request, alert, *args):
    """Leaves a security alert for the middleware to send after the response."""
    route = f"{request.method} {alerts.route_pattern(request.url.path)}"
    request.state.alert = (alert, (client_ip(request), route, *args))


def website(request, route):
    """The website's own pages. No key: what they may ask is listed, and limited twice."""
    limit = policy.WEBSITE.get((request.method, route))
    if not limit:
        raise Refusal(403, "Not available through the website.")
    for bucket, most in zip((f"ip:{client_ip(request)}", "everybody"), limit, strict=True):
        wait = limits.retry_after(f"{bucket}:p/{route}", most)
        if wait is not None:
            raise Refusal(429, "Too many requests. Please slow down.",
                          headers={"Retry-After": str(wait)})
    if (request.method, route) in policy.FORWARDED:
        request.scope["path"] = f"/{route}"


def check(request):
    """Raises Refusal. Returns the Caller, or None for an open route called without a key."""
    method = request.method
    segments = [s for s in request.url.path.split("/") if s]
    resource, param, action = (segments + ["", "", ""])[:3]
    if resource == "p":
        return website(request, "/".join(segments[1:]))
    rule = policy.route_policy(resource, method, param, action)
    token = bearer(request)
    opened = policy.is_open(resource, method, param, action)
    # "login" routes carry a session token, not an API key, and check it themselves.
    caller = resolve(token) if rule.auth != "login" and (token or not opened) else None
    request.state.caller = caller

    if resource == "fhir":
        refused = policy.fhir_refusal(method, param, action, caller)
        if refused:
            status, code, message = refused
            request.state.denied = message
            challenge = {"WWW-Authenticate": 'Bearer realm="chakudya-fhir"'}
            raise Refusal(status, message, code, challenge if status == 401 else None)

    if rule.auth == "admin":
        if not caller:
            tell(request, alerts.auth_failure)
            raise Refusal(401, "Valid API key required for this action")
        if resource == "admin" and param in policy.ADMIN_AREAS and not caller.is_root:
            tell(request, alerts.admin_denied, caller.role, "root", caller.label)
            raise Refusal(401, "Only the root admin key can manage API keys")
        rank = keys.ROOT_ROLE_RANK.get(caller.role, 0)
        if not caller.is_root and rank < keys.ROOT_ROLE_RANK[rule.role]:
            tell(request, alerts.admin_denied, caller.role, rule.role, caller.label)
            raise Refusal(401, f"This action requires the '{rule.role}' role (this key has "
                               f"'{caller.role}')")
        return caller

    # "login" and "secret" routes check their own credential.
    if rule.auth == "key" and token and not caller:
        tell(request, alerts.auth_failure)
    if rule.auth == "key" and not opened and not caller:
        raise key_required(request)

    consumer = bool(caller and caller.role == "consumer" and caller.key_id is not None)
    name = resource or "root"
    bucket = f"key:{caller.key_id}:{name}" if consumer else f"ip:{client_ip(request)}:{name}"
    limit = rule.limit * limits.CONSUMER_MULTIPLIER if consumer else rule.limit
    wait = limits.retry_after(bucket, limit)
    if wait is not None:
        tell(request, alerts.rate_limited, caller.key_id if consumer else None)
        raise Refusal(429, "Rate limit exceeded. Try again shortly.",
                      headers={"Retry-After": str(wait)})
    if consumer and resource != "mcp":  # the requests that its tools make are counted
        limits.count_use(caller.key_id)
    return caller


def refusal_response(request, refusal):
    if request.url.path.startswith("/fhir/"):
        code = refusal.code or ISSUE_CODES.get(refusal.status, "invalid")
        body = {"resourceType": "OperationOutcome", "issue": [
            {"severity": "error", "code": code, "diagnostics": refusal.message}]}
        return JSONResponse(body, refusal.status, refusal.headers,
                            media_type="application/fhir+json; charset=utf-8")
    body = {"status": "error", **refusal.extra, "message": refusal.message}
    return JSONResponse(body, refusal.status, refusal.headers)
