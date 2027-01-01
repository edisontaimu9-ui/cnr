"""Is everything the API needs working? Ported from handleHealth, healthMonitor.js and
healthAlert.js.

The worker checks every five minutes, stores the result, and sends an alert when things break or
recover. Two bad checks in a row are needed, so one slow reply alerts nobody. What it remembers
is in Valkey and in memory, never in the database, so a database outage is still reported.
"""

import concurrent.futures
import contextlib
import datetime
import http.client
import json
import logging
import time
import urllib.error
import urllib.request

import psycopg
import redis
from psycopg.types.json import Jsonb

from cnr_api.auth import limits
from cnr_api.core import checks, notify
from cnr_api.core.config import settings
from cnr_api.core.monitoring import percent, round0

log = logging.getLogger(__name__)
EVERY, STALE = 5, 15  # minutes
# "supabase" is in rows copied from the old API
REQUIRED = ("api", "database", "valkey", "cohere", "groq", "supabase")
MALAWI = datetime.timezone(datetime.timedelta(hours=2))
MOST_WAITING, MOST_INCIDENTS = 300, 50
LATEST, STATE = "health:latest", "health:alert-state"
_memory = {}  # used when Valkey cannot be
_waiting = []  # rows the database could not take yet


def text_time(moment):
    return moment.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parsed(text):
    return datetime.datetime.fromisoformat(text)


def minutes(start, end):
    return max(0, round0((parsed(end) - parsed(start)).total_seconds() / 60))


def remember(key, value, ttl):
    _memory[key] = value
    with contextlib.suppress(redis.RedisError):
        limits.client().set(key, json.dumps(value), ex=ttl)


def recall(key):
    """What this process last knew, else what Valkey holds."""
    if key in _memory:
        return _memory[key]
    try:
        return json.loads(limits.client().get(key) or "null")
    except (redis.RedisError, ValueError):
        return None


# ── the checks ──────────────────────────────────────────────────────────────

def ping(url, headers=None, any_answer=False):
    """None if it answered, else a short reason."""
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "chakudya-api",
                                                       **(headers or {})})
        with urllib.request.urlopen(request, timeout=5):
            return None
    except urllib.error.HTTPError as error:
        return None if any_answer else f"HTTP {error.code}"
    except TimeoutError:
        return "Timed out"
    except (OSError, http.client.HTTPException, ValueError) as error:
        late = isinstance(getattr(error, "reason", None), TimeoutError)
        return "Timed out" if late else "No answer"


def groq():
    return ping("https://api.groq.com/openai/v1/models",
                {"Authorization": f"Bearer {settings.groq_api_key}"})


def database():
    return None if checks.database_ok() else "No answer"


def valkey():
    return None if checks.cache_ok() else "No answer"


def api():
    """Any answer will do: /ready also refuses when only the database is down."""
    return ping(f"{settings.api_url.rstrip('/')}/ready", any_answer=True)


def timed(check):
    started = time.monotonic()
    problem = check()
    found = {"status": "error", "detail": problem} if problem else {"status": "ok"}
    return {**found, "ms": round0((time.monotonic() - started) * 1000)}


def collect(names):
    """{service: {status, ms, detail?}} for these checks, all at once."""
    found = {}
    if "groq" in names and not settings.groq_api_key:
        names = [n for n in names if n != "groq"]
        found["groq"] = {"status": "not_configured"}
    with concurrent.futures.ThreadPoolExecutor() as pool:
        running = {name: pool.submit(timed, globals()[name]) for name in names}
        found |= {name: task.result() for name, task in running.items()}
    # Not called: Cohere's trial keys have a small monthly quota. Real failures still alert.
    found["cohere"] = {"status": "configured" if settings.cohere_api_key else "not_configured"}
    return found


def verdict(services):
    bad = any(services.get(name, {}).get("status") == "error" for name in REQUIRED)
    return "degraded" if bad else "healthy"


def current():
    """The public answer: our own parts checked now, the rest from the worker's last check."""
    services = collect(["database", "valkey"])
    services["api"] = {"status": "ok"}
    last, now = None, datetime.datetime.now(datetime.UTC)
    with contextlib.suppress(redis.RedisError, ValueError):
        last = json.loads(limits.client().get(LATEST) or "null")
    fresh = last and minutes(last["at"], text_time(now)) <= STALE
    services["worker"] = {"status": "ok" if fresh else "not_seen"}
    if not settings.groq_api_key:
        services["groq"] = {"status": "not_configured"}
    else:
        services["groq"] = last["services"].get("groq") if fresh else {"status": "configured"}
    return {"status": verdict(services), "checked_at": text_time(now), "services": services}


# ── every five minutes ──────────────────────────────────────────────────────

def store(row):
    """Save the row and any that are waiting. During a database outage they wait in memory."""
    _waiting.append(row)
    del _waiting[:-MOST_WAITING]
    try:
        with psycopg.connect(settings.database_url, connect_timeout=5, autocommit=True) as conn, \
                conn.transaction(), conn.cursor() as cursor:
            cursor.executemany(
                "insert into public.health_checks (at, status, duration_ms, services) "
                "values (%s, %s, %s, %s)",
                [(r["at"], r["status"], r["duration_ms"], Jsonb(r["services"]))
                 for r in _waiting])
        _waiting.clear()
    except psycopg.Error as error:
        log.warning("health check not stored yet: %s", error)


def probe():
    started, now = time.monotonic(), datetime.datetime.now(datetime.UTC)
    services = collect(["api", "database", "valkey", "groq"])
    row = {"at": text_time(now), "status": verdict(services), "services": services,
           "duration_ms": round0((time.monotonic() - started) * 1000)}
    remember(LATEST, row, 3600)
    alert_if_changed(row)  # before storing, so a slow database cannot hold it back
    store(row)
    return row


def watch():
    """Runs for as long as the worker does, in its own thread, so a long job cannot delay it."""
    while True:
        try:
            probe()
        except Exception:
            log.exception("health check failed")
        time.sleep(EVERY * 60 - time.time() % (EVERY * 60))


# ── alerts ──────────────────────────────────────────────────────────────────

def failing(row):
    return [f"{name} ({s['detail']})" if s.get("detail") else name
            for name, s in row["services"].items() if s["status"] == "error"]


def webhook():
    """A plain https webhook. One that is a Telegram address is used as Telegram instead."""
    url = settings.alert_webhook_url
    return url if url.lower().startswith("https://") and not (
        "api.telegram.org" in url.lower()) else None


def webhook_body(row, since):
    bad = row["status"] == "degraded"
    names = failing(row)
    if bad:
        text = "Chakudya API is DEGRADED" + (f": {', '.join(names)}" if names else "")
    else:
        text = f"Chakudya API has RECOVERED after about {minutes(since, row['at'])} min"
    return {"text": text, "content": text,  # Slack reads one, Discord the other
            "event": "health.degraded" if bad else "health.recovered", "status": row["status"],
            "at": row["at"], "failing_services": names, "degraded_since": since}


def post(url, body):
    try:
        request = urllib.request.Request(url, json.dumps(body).encode(),
                                         {"Content-Type": "application/json",
                                          "User-Agent": "chakudya-api"})
        with urllib.request.urlopen(request, timeout=5) as response:
            return 200 <= response.status < 300
    except (OSError, http.client.HTTPException, ValueError):
        log.warning("health webhook not delivered")
        return False


def deliver(row, since):
    """True if at least one of Telegram and the webhook took it."""
    sent = []
    if webhook():
        sent.append(post(webhook(), webhook_body(row, since)))
    if notify.telegram():
        if row["status"] == "degraded":
            kind, details = "system.down", {"failing": failing(row), "since": since}
        else:
            kind, details = "system.recovered", {"downtime_min": minutes(since, row["at"]),
                                                 "since": since}
        sent.append(notify.notify(kind, details))
    return any(sent)


def alert_if_changed(row):
    """"degraded" or "recovered" if an alert was sent, else None."""
    if not webhook() and not notify.telegram():
        return None
    now, state = row["status"], recall(STATE)
    month = 30 * 86400
    if not state:
        remember(STATE, {"status": now, "since": row["at"]}, month)
        return None
    settled = {"status": state["status"], "since": state["since"]}
    if now == state["status"]:
        if state.get("pending") or not _memory.get(STATE):
            remember(STATE, settled, month)
        return None
    pending = state.get("pending") or {"count": 0, "first_at": row["at"]}
    pending = {**pending, "count": pending["count"] + 1}
    if pending["count"] < max(1, settings.alert_confirm_checks):
        remember(STATE, {**settled, "pending": pending}, month)
        return None
    # The trouble began, or ended, at the first check that showed it
    since = pending["first_at"] if now == "degraded" else state["since"]
    if not deliver(row, since):
        remember(STATE, {**settled, "pending": pending}, month)  # tried again next time
        return None
    remember(STATE, {"status": now, "since": pending["first_at"]}, month)
    return "degraded" if now == "degraded" else "recovered"


# ── the history page ────────────────────────────────────────────────────────

def incidents(rows, now):
    """Runs of bad checks, newest first. `rows` is oldest first."""
    found, run = [], None
    for row in rows:
        if row["status"] == "degraded":
            if not run:
                run = {"started_at": row["at"], "resolved_at": None, "checks": 0, "names": set(),
                       "detail": None}
                found.append(run)
            run["checks"] += 1
            for name in REQUIRED:
                service = row["services"].get(name) or {}
                if service.get("status") == "error":
                    run["names"].add(name)
                    if not run["detail"] and service.get("detail"):
                        run["detail"] = f"{name}: {service['detail']}"
        elif run:
            run["resolved_at"], run = row["at"], None
    return [{"started_at": r["started_at"], "resolved_at": r["resolved_at"],
             "ongoing": not r["resolved_at"], "checks": r["checks"],
             "duration_minutes": minutes(r["started_at"], r["resolved_at"] or now),
             "failing_services": sorted(r["names"]), "detail": r["detail"]}
            for r in reversed(found)][:MOST_INCIDENTS]


def service_figures(rows):
    seen = {}
    for row in rows:
        for name, service in row["services"].items():
            x = seen.setdefault(name, {"ok": 0, "error": 0, "ms": []})
            if service["status"] in ("ok", "error"):
                x[service["status"]] += 1
                if service.get("ms") is not None:
                    x["ms"].append(service["ms"])
    out = {}
    for name, x in sorted(seen.items()):
        ms, count = sorted(x["ms"]), x["ok"] + x["error"]
        out[name] = {
            "checks": count, "errors": x["error"],
            "uptime_pct": percent(x["ok"], count) if count else None,
            "avg_ms": round0(sum(ms) / len(ms)) if ms else None,
            "p95_ms": ms[max(0, -(-95 * len(ms) // 100) - 1)] if ms else None,
            "max_ms": ms[-1] if ms else None, "required": name in REQUIRED}
    return out


def summary(rows, hours, now):
    """Uptime, outages and each service's figures. `rows` in any order, times as text."""
    rows = sorted({r["at"]: r for r in rows}.values(), key=lambda r: r["at"])
    total, good = len(rows), sum(r["status"] == "healthy" for r in rows)
    expected, last, days = 0, rows[-1] if rows else None, {}
    if rows:
        start = max(parsed(now) - datetime.timedelta(hours=hours), parsed(rows[0]["at"]))
        expected = int((parsed(now) - start).total_seconds() // (EVERY * 60)) + 1
    for row in rows:
        day = str(parsed(row["at"]).astimezone(MALAWI).date())
        d = days.setdefault(day, {"day": day, "checks": 0, "healthy": 0})
        d["checks"] += 1
        d["healthy"] += row["status"] == "healthy"
    age = minutes(last["at"], now) if last else None
    return {
        "totals": {"checks": total, "healthy": good, "degraded": total - good},
        "uptime_pct": percent(good, total) if total else None,
        "coverage_pct": min(100, percent(total, expected)) if expected else None,
        "current": last and {
            "at": last["at"], "status": last["status"], "age_minutes": age, "stale": age > STALE,
            "services": {name: s["status"] for name, s in last["services"].items()}},
        "services": service_figures(rows),
        "incidents": incidents(rows, now),
        "daily": [{**d, "uptime_pct": percent(d["healthy"], d["checks"])} for d in days.values()],
    }
