"""Counts of calls, failures and slow requests, ported from requestLog.js and routeUsage.js.

Every counted request adds to one row per day, method and route. Only failed or slow requests get
a row of their own. Nothing here holds a key, address, query string or body, and nothing here can
fail a response.
"""

import datetime
import logging
import math

import psycopg

from cnr_api.auth.alerts import route_pattern
from cnr_api.core.config import settings

log = logging.getLogger(__name__)
COLUMNS = ("ms_le_50", "ms_le_100", "ms_le_250", "ms_le_500", "ms_le_1000", "ms_le_2500",
           "ms_le_5000", "ms_gt_5000")
EDGES = (0, 50, 100, 250, 500, 1000, 2500, 5000)  # where each column starts
_trouble = None


def round0(value):
    return math.floor(value + 0.5)


def percent(part, whole):
    return round0(part / whole * 1000) / 10 if whole else 0


def is_failure(status):
    return status == 429 or status >= 400 and status not in (401, 404)


def counted(method, path):
    """Not the health checks or the admin pages, which would drown real use."""
    first = path.strip("/").split("/")[0]
    return method != "OPTIONS" and first not in ("", "health", "ready", "admin")


def route_name(path, status, known):
    """The route with ids replaced. Addresses that lead nowhere share one name, so that a
    scanner trying thousands of them does not fill the table."""
    name = route_pattern(path)
    if status not in (401, 404):
        return name
    parts = name.split("/")
    first = parts[1] if len(parts) > 1 else ""
    if first not in known:
        return "/:unknown"
    rest = [p if p == ":id" or p == "" else ":other" for p in parts[2:]]
    return "/".join(["", first, *rest][:5])


def log_row(request_id, method, route, status, ms):
    """The request_log row, or None if the request was neither failed nor slow."""
    failed, slow = is_failure(status), ms >= max(100, settings.request_log_slow_ms)
    if not failed and not slow:
        return None
    return (request_id, method, route, status, round0(ms),
            "both" if failed and slow else "error" if failed else "slow")


def record(request_id, method, path, status, ms, known):
    """Runs after the response has been sent."""
    global _trouble
    route = route_name(path, status, known)
    row = log_row(request_id, method, route, status, ms) if method != "OPTIONS" else None
    count = counted(method, path)
    if not row and not count:
        return
    try:
        with psycopg.connect(settings.database_url, connect_timeout=5, autocommit=True) as conn:
            if count:
                conn.execute("select public.bump_route_usage(%s, %s, %s, %s)",
                             (method, route, is_failure(status), round0(ms)))
            if row:
                conn.execute("insert into public.request_log "
                             "(request_id, method, route, status, duration_ms, kind) "
                             "values (%s, %s, %s, %s, %s, %s)", row)
        _trouble = None
    except (psycopg.Error, UnicodeError) as error:
        if type(error) is not _trouble:  # said once, not on every request
            _trouble = type(error)
            log.warning("requests are not being counted: %s", error)


def clean_up(conn):
    conn.execute("delete from public.request_log where at < now() - interval '30 days'")
    conn.execute("delete from public.route_usage where day < current_date - 400")
    conn.execute("delete from public.upstream_failures where day < current_date - 400")
    conn.execute("delete from public.health_checks where at < now() - interval '30 days'")


# ── the figures ─────────────────────────────────────────────────────────────

def summarised(rows):
    """Failing and slow endpoints from request_log rows."""
    failing, slow, by_status = {}, {}, {}
    for r in rows:
        key, status = (r["method"], r["route"]), str(r["status"])
        if r["kind"] in ("error", "both"):
            by_status[status] = by_status.get(status, 0) + 1
            f = failing.setdefault(key, {"method": r["method"], "route": r["route"], "count": 0,
                                         "statuses": {}, "last_at": r["at"]})
            f["count"] += 1
            f["statuses"][status] = f["statuses"].get(status, 0) + 1
            f["last_at"] = max(f["last_at"], r["at"])
        if r["kind"] in ("slow", "both"):
            s = slow.setdefault(key, {"method": r["method"], "route": r["route"], "count": 0,
                                      "total": 0, "max_ms": 0, "last_at": r["at"]})
            s["count"] += 1
            s["total"] += r["duration_ms"]
            s["max_ms"] = max(s["max_ms"], r["duration_ms"])
            s["last_at"] = max(s["last_at"], r["at"])
    slowest = [{k: v for k, v in s.items() if k != "total"}
               | {"avg_ms": round0(s["total"] / s["count"])} for s in slow.values()]
    return {
        "totals": {"failed": sum(f["count"] for f in failing.values()),
                   "slow": sum(s["count"] for s in slowest), "by_status": by_status},
        "failing_endpoints": sorted(failing.values(), key=lambda f: -f["count"])[:15],
        "slow_endpoints": sorted(slowest, key=lambda s: -s["max_ms"])[:15],
    }


def p95(counts):
    """(estimate, whether it is only a minimum), from how many requests fell in each column."""
    total, seen = sum(counts), 0
    if not total:
        return None, False
    rank = total * 0.95
    for i, count in enumerate(counts):
        if count and seen + count >= rank:
            if i == len(EDGES) - 1:
                return EDGES[i], True
            return round0(EDGES[i] + (rank - seen) / count * (EDGES[i + 1] - EDGES[i])), False
        seen += count
    return EDGES[-1], True


def usage_summary(rows, days):
    """Calls by day and by route, from route_usage rows. `days` is oldest first."""
    routes, per_day, everything = {}, {}, [0] * len(COLUMNS)
    for r in rows:
        per_day[r["day"]] = per_day.get(r["day"], 0) + r["calls"]
        x = routes.setdefault((r["method"], r["route"]), {
            "method": r["method"], "route": r["route"], "calls": 0, "errors": 0, "ms": 0,
            "last_day": r["day"], "counts": [0] * len(COLUMNS)})
        for i, column in enumerate(COLUMNS):
            x["counts"][i] += r.get(column) or 0
            everything[i] += r.get(column) or 0
        x["calls"] += r["calls"]
        x["errors"] += r["errors"]
        x["ms"] += r["total_ms"]
        x["last_day"] = max(x["last_day"], r["day"])
    calls = sum(x["calls"] for x in routes.values())
    estimate, over = p95(everything)
    return {
        "totals": {"calls": calls, "errors": sum(x["errors"] for x in routes.values()),
                   "routes": len(routes), "p95_ms": estimate, "p95_over_cap": over},
        "daily": [{"day": day, "count": per_day.get(day, 0)} for day in days],
        "top": [{
            "method": x["method"], "route": x["route"], "calls": x["calls"],
            "errors": x["errors"], "last_day": x["last_day"],
            "avg_ms": round0(x["ms"] / x["calls"]) if x["calls"] else 0,
            "p95_ms": p95(x["counts"])[0], "error_rate": percent(x["errors"], x["calls"]),
            "share": percent(x["calls"], calls),
        } for x in sorted(routes.values(), key=lambda x: -x["calls"])[:25]],
    }


def since(hours):
    return datetime.datetime.now(datetime.UTC) - datetime.timedelta(hours=hours)
