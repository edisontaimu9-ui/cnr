"""/ml/status, /ml/models, /ml/assess/{slug} and POST /hooks/ml-lab."""

import hmac
import json
import logging
import re
import time

import redis
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from cnr_api.auth import limits
from cnr_api.core.config import settings
from cnr_api.core.notify import notify
from cnr_api.foods.manage import body_of
from cnr_api.ml import lab

log = logging.getLogger(__name__)
router = APIRouter(tags=["ml"])
EVENT_TTL, STATE_TTL = 86400, 90 * 86400
WINDOW, MAX_BYTES = 300, 16 * 1024
NOT_CONFIGURED = "The ML laboratory is not configured (set ML_LAB_URL and the ML_LAB_KEY secret)"


def success(data, message=None):
    body = {"status": "success", "data": data}
    return body | {"message": message} if message else body


def error(message, status=400, headers=None):
    return JSONResponse({"status": "error", "message": message}, status, headers)


def relay(result, message):
    if result["ok"]:
        return success(result["data"], message)
    status, text, retry = lab.relay(result)
    return error(text, status, {"Retry-After": retry} if retry else None)


def last_events():
    try:
        store, found = limits.client(), {}
        for key in store.scan_iter("mllab:model:*"):
            key = key.decode() if isinstance(key, bytes) else key
            value = store.get(key)
            if value:
                found[key.removeprefix("mllab:model:")] = json.loads(value)
        return found
    except (redis.RedisError, ValueError):
        return {}


@router.get("/ml/status")
def status_route():
    if not lab.configured():
        return error(NOT_CONFIGURED, 503)
    health = lab.call("/health", auth=False)
    models = lab.call(lab.MODELS_PATH)
    data = health.get("data") if isinstance(health.get("data"), dict) else {}
    if health["ok"]:
        state = data.get("status") or "ok"
    else:
        state = health.get("reason") or f"HTTP {health['status']}"
    listed = models.get("data") if models["ok"] and isinstance(models.get("data"), dict) else {}
    deployed = [{k: m[k] for k in ("slug", "version", "available") if k in m}
                for m in listed.get("models") or [] if isinstance(m, dict)]
    return success({
        "contract": lab.CONTRACT, "lab_reachable": health["ok"], "lab_status": state,
        "key_accepted": models["ok"], "deployed_models": deployed,
        "webhook_secret_configured": bool(settings.ml_lab_webhook_secret.strip()),
        "last_events": last_events()}, "ML laboratory status")


@router.get("/ml/models")
def models_route():
    if not lab.configured():
        return error(NOT_CONFIGURED, 503)
    result = lab.call(lab.MODELS_PATH)
    if not result["ok"]:
        return relay(result, None)
    data = result["data"] if isinstance(result["data"], dict) else {}
    return success(data | {"last_events": last_events()}, "Deployed models")


@router.post("/ml/assess")
@router.post("/ml/assess/{slug}")
async def assess_route(request: Request, slug: str = ""):
    if not lab.configured():
        return error(NOT_CONFIGURED, 503)
    if not lab.SLUG.fullmatch(slug):
        return error("Use POST /ml/assess/{model-slug}")
    try:
        cases = lab.cases_of(await body_of(request))
    except lab.Refused as refusal:
        return error(str(refusal))
    given = request.headers.get("x-request-id")
    correlation = given if given and lab.CORRELATION.fullmatch(given) else None
    result = await run_in_threadpool(
        lab.call, f"/v1/integration/cnr/assess/{slug}", {"cases": cases}, correlation)
    return relay(result, "Risk estimates (decision support only, not diagnoses)")


def remember(event):
    """False when this event_id was already accepted. The lab stays the authority."""
    try:
        store = limits.client()
        if not store.set(f"mllab:evt:{event['id']}", "1", ex=EVENT_TTL, nx=True):
            return False
        state = {k: event[k] for k in ("event", "version", "at")}
        store.set(f"mllab:model:{event['slug']}", json.dumps(state), ex=STATE_TTL)
    except redis.RedisError:
        log.warning("could not store the laboratory event")
    return True


@router.post("/hooks/ml-lab")
async def webhook_route(request: Request):
    secret = settings.ml_lab_webhook_secret.strip()
    if len(secret) < 32:
        return error("ML_LAB_WEBHOOK_SECRET is not configured (32+ characters)", 503)
    stamp = request.headers.get("x-ml-lab-timestamp", "")
    if not re.fullmatch(r"[0-9]{9,12}", stamp) or abs(time.time() - int(stamp)) > WINDOW:
        return error("Unauthorized", 401)
    raw = (await request.body()).decode("utf-8-sig", "replace")
    if len(raw) > MAX_BYTES:
        return error("Payload too large", 413)
    signature = request.headers.get("x-ml-lab-signature", "")
    if not hmac.compare_digest(signature.encode(), lab.sign(secret, stamp, raw).encode()):
        return error("Unauthorized", 401)
    try:
        event = lab.event_of(raw)
    except lab.Refused as refusal:
        return error(str(refusal))
    if not await run_in_threadpool(remember, event):
        return success({"received": True, "duplicate": True})
    details = {"model": event["slug"], "version": str(event["version"]), "event": event["event"]}
    task = BackgroundTask(notify, "ml.model", details, f"ml.model:{event['id']}", EVENT_TTL)
    return JSONResponse(success({"received": True}), background=task)
