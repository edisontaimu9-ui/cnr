"""Telegram alerts for 5xx answers and for failed calls to outside services, from errorNotify.js and
upstreamFailures.js.

The first failure of a kind alerts at once. More of the same are only counted, and the next
failure after the window sends the count, so one broken route cannot flood the chat.
"""

import json
import logging
import threading
import time
import urllib.parse

import psycopg
import redis

from cnr_api.auth import limits
from cnr_api.auth.alerts import route_pattern
from cnr_api.core import notify
from cnr_api.core.config import settings
from cnr_api.core.monitoring import round0

log = logging.getLogger(__name__)
API_WINDOW, UPSTREAM_WINDOW = 15 * 60, 30 * 60
SERVICES = {"api.cohere.com": "cohere", "api.groq.com": "groq",
            "api.nal.usda.gov": "usda", "platform.fatsecret.com": "fatsecret"}


def grouped(kind, name, details, window, now=None):
    """True if a message was sent. Without Valkey it stays quiet rather than flood."""
    if not notify.telegram():
        return False
    now = time.time() if now is None else now
    key = f"notify:grp:{name}"
    try:
        store = limits.client()
        state = json.loads(store.get(key) or "null")
        if state:
            state["n"] += 1
            waited = now - state["at"]
            if waited < window:
                store.set(key, json.dumps(state), ex=window * 2)
                return False
            details = {**details, "repeats": f"{state['n']} more in the last "
                                             f"{max(1, round0(waited / 60))} min"}
        sent = notify.notify(kind, details, f"{name}:{int(now // 60)}", 90)
        if sent or state:
            store.set(key, json.dumps({"n": 0, "at": now} if sent else state), ex=window * 2)
        return sent
    except (redis.RedisError, ValueError):
        return False


def api_error(method, path, status, request_id):
    route = route_pattern(path)
    grouped("api.error", f"api:{method} {route}:{status}",
            {"route": f"{method} {route}", "status": status, "request_id": request_id},
            API_WINDOW)


def worth_telling(method, path, status):
    return status >= 500 and method != "OPTIONS" and path not in ("/health", "/ready")


def _upstream(service, detail):
    try:
        if settings.request_log_store:
            with psycopg.connect(settings.database_url, connect_timeout=5, autocommit=True) as conn:
                conn.execute(
                    "insert into public.upstream_failures as u (day, service, failures) values "
                    "((now() at time zone 'Africa/Blantyre')::date, %s, 1) on conflict "
                    "(day, service) do update set failures = u.failures + 1", (service,))
    except psycopg.Error as error:
        log.warning("failed %s call not counted: %s", service, error)
    grouped("upstream.failure", f"upstream:{service}", {"service": service, "detail": detail},
            UPSTREAM_WINDOW)


def upstream_failed(url, detail):
    """Count and tell in the background, so the person waiting does not wait longer."""
    service = SERVICES.get(urllib.parse.urlsplit(url).hostname)
    if service:
        threading.Thread(target=_upstream, args=(service, detail), daemon=True).start()
