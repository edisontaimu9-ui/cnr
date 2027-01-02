"""Runs the gate before every route, and audits what happens under /fhir."""

import datetime
import logging
import time
import uuid

from fastapi import Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from starlette.background import BackgroundTask, BackgroundTasks

from cnr_api.auth import gate, policy
from cnr_api.core import monitoring, trouble
from cnr_api.core.config import settings
from cnr_api.fhir import audit


def _event(request, request_id, status, subject):
    caller = getattr(request.state, "caller", None)
    now = datetime.datetime.now(datetime.UTC).isoformat(timespec="milliseconds")
    return audit.build(
        base=settings.fhir_base_url, request_id=request_id, now=now.replace("+00:00", "Z"),
        method=request.method, path=request.url.path, status=status,
        actor=caller.label if caller else None, ip=gate.client_ip(request), patient=subject,
        denied=getattr(request.state, "denied", None))


def audited(method, path, status):
    """Every clinical or AuditEvent request, and any failure. Public reads are left out."""
    if not path.startswith("/fhir/"):
        return False
    segments = [s for s in path.split("/") if s]
    param = segments[1] if len(segments) > 1 else ""
    public = method == "GET" and (param == "metadata" or param in policy.CONFORMANCE)
    clinical = not public and (method == "POST" or (method == "GET" and param == "AuditEvent"))
    return clinical or status >= 400


log = logging.getLogger(__name__)
_known = {}


def known_resources(app):
    """The first part of every address the API has."""
    if app not in _known:
        _known[app] = {path.split("/")[1] for path in app.openapi()["paths"]}
    return _known[app]


def failed(request, request_id):
    """An id to quote, and nothing of what went wrong."""
    return gate.refusal_response(request, gate.Refusal(
        500, "Internal server error", "exception", {"X-Request-Id": request_id},
        {"request_id": request_id}))


async def access_control(request: Request, call_next):
    started, request_id = time.monotonic(), str(uuid.uuid4())
    subject = None
    if (settings.fhir_audit_include_patient and request.method == "POST"
            and request.url.path.startswith("/fhir/")):
        subject = audit.subject_of(await request.body())

    def elapsed():
        return int((time.monotonic() - started) * 1000)

    try:
        try:
            await run_in_threadpool(gate.check, request)
        except gate.Refusal as refusal:
            response = gate.refusal_response(request, refusal)
        else:
            response = await call_next(request)
    except Exception:
        if settings.request_log_store:
            await run_in_threadpool(monitoring.record, request_id, request.method,
                                    request.url.path, 500, elapsed(),
                                    known_resources(request.app))
        if trouble.worth_telling(request.method, request.url.path, 500):
            await run_in_threadpool(trouble.api_error, request.method, request.url.path, 500,
                                    request_id)
        if audited(request.method, request.url.path, 500):
            await run_in_threadpool(audit.record, _event(request, request_id, 500, subject),
                                    elapsed())
        log.exception("%s %s failed, request %s", request.method, request.url.path, request_id)
        return failed(request, request_id)
    if response.status_code == 413 and "json" not in response.headers.get("content-type", ""):
        # The server refuses an oversized body in plain text, before the route sees it
        response = JSONResponse({"status": "error", "message": "The request is too large"}, 413)
    response.headers["X-Request-Id"] = request_id
    tasks = []
    if audited(request.method, request.url.path, response.status_code):
        event = _event(request, request_id, response.status_code, subject)
        tasks.append(BackgroundTask(audit.record, event, elapsed()))
    if settings.request_log_store:
        tasks.append(BackgroundTask(monitoring.record, request_id, request.method,
                                    request.url.path, response.status_code, elapsed(),
                                    known_resources(request.app)))
    if trouble.worth_telling(request.method, request.url.path, response.status_code):
        tasks.append(BackgroundTask(trouble.api_error, request.method, request.url.path,
                                    response.status_code, request_id))
    alert = getattr(request.state, "alert", None)
    if alert:
        tasks.append(BackgroundTask(alert[0], *alert[1]))
    if tasks:
        response.background = BackgroundTasks(tasks)
    return response
