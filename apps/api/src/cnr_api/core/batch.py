"""POST /batch: up to 20 requests in one, ported from handleBatch.

Each one goes through the whole API as if it had been sent alone, with the caller's own key and
address, so it needs the same access and counts against the same limits.
"""

import asyncio
import json
import logging
import time
import urllib.parse

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

log = logging.getLogger(__name__)
router = APIRouter()
MOST, AT_ONCE = 20, 5  # a few at a time, so one batch cannot hold every worker thread
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
_running = set()


def refuse(message):
    return 400, {"status": "error", "message": message}


async def call(request, method, path, query, body):
    """(status, body bytes) of one request made inside this process."""
    forwarded = [(name, value) for name, value in request.scope["headers"]
                 if name in (b"authorization", b"x-forwarded-for")]
    headers = [*forwarded, (b"host", b"batch"), (b"content-length", str(len(body)).encode())]
    if body:
        headers.append((b"content-type", b"application/json"))
    scope = {"type": "http", "asgi": request.scope.get("asgi", {"version": "3.0"}), "http_version": "1.1",
             "method": method, "scheme": request.scope["scheme"], "path": path,
             "raw_path": urllib.parse.quote(path).encode(), "query_string": query.encode(),
             "root_path": "", "headers": headers, "client": request.scope["client"],
             "server": request.scope.get("server")}
    sent, finished = False, asyncio.Event()
    status, parts, done = 500, [], asyncio.get_running_loop().create_future()

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        await finished.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        nonlocal status
        if message["type"] == "http.response.start":
            status = message["status"]
        elif message["type"] == "http.response.body":
            parts.append(message.get("body", b""))
            if not message.get("more_body") and not done.done():
                finished.set()
                done.set_result(None)

    async def run():
        try:
            await request.app(scope, receive, send)
        except Exception as error:
            if done.done():
                log.exception("work after a batched request failed")
            else:
                done.set_exception(error)
        else:
            if not done.done():
                done.set_result(None)

    # Alerts and counts run after the answer, so the batch does not wait for the task itself
    task = asyncio.create_task(run())
    _running.add(task)
    task.add_done_callback(_running.discard)
    await done
    return status, b"".join(parts)


async def answer(request, item):
    """(status, body) for one item."""
    item = item if isinstance(item, dict) else {}
    method = str(item.get("method") or "GET").upper()
    if method not in METHODS:
        return refuse(f"Unsupported method '{method}'")
    target = item.get("path")
    if not isinstance(target, str) or not target.startswith("/"):
        return refuse("Each sub-request needs a `path` starting with '/'")
    try:
        parts = urllib.parse.urlsplit(target)
        query = urllib.parse.quote(parts.query, safe="%=&+/:,;@!$'()*?-._~")
        path = urllib.parse.unquote(parts.path, errors="strict")
        path.encode()
    except (ValueError, UnicodeError):
        return refuse("Invalid `path`")
    if parts.netloc:
        return refuse("Invalid `path`")
    path = path.rstrip("/") or "/"
    if path.strip("/").split("/")[0] == "batch":
        return refuse("Batches cannot contain nested /batch sub-requests")
    body = b""
    if method != "GET" and "body" in item:
        body = json.dumps(item["body"]).encode()
    try:
        status, content = await call(request, method, path, query, body)
    except Exception:
        log.exception("a batched request failed")
        return 500, {"status": "error", "message": "Sub-request failed"}
    text = content.decode(errors="replace")
    try:
        return status, json.loads(text) if text else None
    except ValueError:
        return status, text


@router.post("/batch")
async def batch(request: Request):
    def error(message):
        return JSONResponse(refuse(message)[1], 400)

    try:
        payload = await request.json()
    except (ValueError, RecursionError):
        return error("Invalid JSON body")
    items = payload.get("requests") if isinstance(payload, dict) else None
    if not isinstance(items, list):
        return error('Body must be { "requests": [ { "method", "path", "body"? , "id"? }, ... ] }')
    if not items:
        return error("`requests` must contain at least one item")
    if len(items) > MOST:
        return error(f"Too many sub-requests — max {MOST} per batch, got {len(items)}")
    started, turns = time.monotonic(), asyncio.Semaphore(AT_ONCE)

    async def one(index, item):
        async with turns:
            status, body = await answer(request, item)
        given = item.get("id") if isinstance(item, dict) else None
        return {"id": str(index if given is None else given), "status": status, "body": body}

    results = await asyncio.gather(*(one(i, item) for i, item in enumerate(items)))
    good = sum(r["status"] < 400 for r in results)
    return {"status": "success", "data": results, "meta": {
        "total": len(results), "succeeded": good, "failed": len(results) - good,
        "duration_ms": int((time.monotonic() - started) * 1000)}}
