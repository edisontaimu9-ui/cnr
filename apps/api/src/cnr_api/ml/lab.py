"""The client for the CNR Machine Learning Laboratory, ported from mlLab.js.

Request and response bodies are never logged or stored.
"""

import hashlib
import hmac
import http.client
import json
import re
import urllib.error
import urllib.parse
import urllib.request

from cnr_api.core.config import settings

CONTRACT = "cnr-ml-contract/1"
CASE_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")
CORRELATION = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,80}")
MAX_CASES = 50
TIMEOUT = 20
MODELS_PATH = "/v1/integration/cnr/models"
EVENTS = ("model.deployed", "model.rolled_back", "model.retired")


class Refused(ValueError):
    pass


def configured():
    return bool(settings.ml_lab_url.strip() and settings.ml_lab_key.strip())


def base():
    """The lab's origin, or None. https only, unless it is local or the lab in compose.yaml."""
    try:
        url = urllib.parse.urlsplit(settings.ml_lab_url.strip())
        port = url.port
    except ValueError:
        return None
    if url.username or url.password or not url.hostname:
        return None
    local = url.hostname in ("localhost", "127.0.0.1", "lab")
    if url.scheme != "https" and not (url.scheme == "http" and local):
        return None
    return f"{url.scheme}://{url.hostname}{f':{port}' if port else ''}"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the lab key to another address."""

    def redirect_request(self, *args, **kwargs):
        return None


opener = urllib.request.build_opener(_NoRedirect)


def _json(response):
    try:
        return json.loads(response.read())
    except (ValueError, OSError, RecursionError, http.client.HTTPException):
        return None


def call(path, body=None, correlation=None, auth=True):
    """{ok, status, data, retry_after}, or status 0 and a reason. Never raises."""
    origin = base()
    if not origin:
        return {"ok": False, "status": 0, "reason": "ML_LAB_URL is not a valid https address"}
    headers = {"Accept": "application/json", "User-Agent": "chakudya-api"}
    if auth:
        headers["X-API-Key"] = settings.ml_lab_key
    if body is not None:
        headers["Content-Type"] = "application/json"
    if correlation:
        headers["X-Request-Id"] = correlation
    try:
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(origin + path, data, headers)
        with opener.open(request, timeout=TIMEOUT) as response:
            return {"ok": True, "status": response.status, "data": _json(response),
                    "retry_after": None}
    except urllib.error.HTTPError as error:
        return {"ok": False, "status": error.code, "data": _json(error),
                "retry_after": error.headers.get("Retry-After")}
    except (OSError, http.client.HTTPException, ValueError) as error:
        timed_out = isinstance(error, TimeoutError) or isinstance(
            getattr(error, "reason", None), TimeoutError)
        return {"ok": False, "status": 0, "reason": "timeout" if timed_out else "unreachable"}


def relay(result):
    """(status, message, retry_after) for a failed call. The lab's 4xx message is kept."""
    status = result["status"]
    if status == 0:
        return 502, f"ML laboratory unreachable ({result['reason']})", None
    data = result.get("data")
    detail = data.get("detail") if isinstance(data, dict) else None
    if not isinstance(detail, str):
        detail = "The laboratory refused the request"
    if status == 429:
        return 429, detail, result.get("retry_after") or "60"
    if status in (401, 403):
        return 502, "The laboratory did not accept this service's key. Check ML_LAB_KEY.", None
    if 400 <= status < 500:
        return status, detail, None
    return 502, "The laboratory had a problem. Try again shortly.", None


def cases_of(body):
    cases = body.get("cases") if isinstance(body, dict) else None
    if not isinstance(cases, list) or not cases:
        raise Refused("'cases' must be a non-empty array")
    if len(cases) > MAX_CASES:
        raise Refused(f"At most {MAX_CASES} cases per request")
    seen = set()
    for number, case in enumerate(cases, 1):
        if not isinstance(case, dict):
            raise Refused(f"Case {number} must be an object")
        ref = case.get("case_ref")
        if not isinstance(ref, str) or not CASE_REF.fullmatch(ref):
            raise Refused(f"Case {number}: case_ref must be 1-64 letters, digits or . _ : -")
        if "@" in ref or re.search(r"[0-9]{9,}", ref):
            raise Refused(f"Case {number}: case_ref looks like an email, phone or ID number. Use "
                          "an opaque reference")
        if ref in seen:
            raise Refused("Each case_ref may appear once per request")
        seen.add(ref)
        if not isinstance(case.get("features"), dict) or not case["features"]:
            raise Refused(f"Case {number}: features must be an object of measurements")
    return [{"case_ref": c["case_ref"], "features": c["features"]} for c in cases]


def sign(secret, timestamp, raw):
    message = f"{timestamp}.{raw}".encode()
    return "sha256=" + hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def event_of(raw):
    try:
        event = json.loads(raw)
    except (ValueError, RecursionError):
        raise Refused("A JSON body is required") from None
    model = event.get("model") if isinstance(event, dict) else None
    model = model if isinstance(model, dict) else {}
    slug, version, ident = model.get("slug"), model.get("version"), None
    if isinstance(event, dict):
        ident = event.get("event_id")
    whole = (isinstance(version, int | float) and not isinstance(version, bool)
             and version >= 1 and float(version).is_integer())
    if not (isinstance(event, dict) and event.get("event") in EVENTS and isinstance(ident, str)
            and re.fullmatch(r"[a-f0-9]{8,64}", ident) and isinstance(slug, str)
            and SLUG.fullmatch(slug) and whole):
        raise Refused("Not a recognised laboratory event")
    at = event.get("occurred_at")
    return {"id": ident, "slug": slug, "event": event["event"], "version": int(version),
            "at": at[:40] if isinstance(at, str) else None}
