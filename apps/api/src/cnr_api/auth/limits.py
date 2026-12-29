"""Fixed-window rate limits and daily usage counts in Valkey.

If Valkey is down, requests are let through (as the old API did without its store) and the
failure is logged.
"""

import datetime
import logging
import math
import time

import redis

from cnr_api.core.config import settings

log = logging.getLogger(__name__)
WINDOW = 60
CONSUMER_MULTIPLIER = 3
MALAWI = datetime.timezone(datetime.timedelta(hours=2))
_client = None


def client():
    global _client
    if _client is None:
        _client = redis.from_url(settings.valkey_url, socket_connect_timeout=1, socket_timeout=1)
    return _client


def retry_after(bucket, limit, now=None):
    """Count one request. None if allowed, else seconds until the window ends."""
    now = time.time() if now is None else now
    window = int(now // WINDOW)
    key = f"rl:{bucket}:{window}"
    try:
        pipe = client().pipeline()
        pipe.incr(key)
        pipe.expire(key, WINDOW + 5)
        count = pipe.execute()[0]
    except redis.RedisError:
        log.exception("rate limit check failed, request allowed")
        return None
    return math.ceil((window + 1) * WINDOW - now) if count > limit else None


def usage(key_id):
    """Today's and the last seven days' requests (Malawi days)."""
    today = datetime.datetime.now(MALAWI).date()
    days = [f"usage:{key_id}:{today - datetime.timedelta(days=n)}" for n in range(7)]
    try:
        counts = [int(v or 0) for v in client().mget(days)]
    except redis.RedisError:
        log.warning("usage could not be read for key %s", key_id)
        counts = [0]
    return {"today": counts[0], "last_7_days": sum(counts)}


def usage_days(n=7, now=None):
    """The last n Malawi days, oldest first."""
    today = (now or datetime.datetime.now(MALAWI)).astimezone(MALAWI).date()
    return [(today - datetime.timedelta(days=back)).isoformat() for back in range(n - 1, -1, -1)]


def daily_usage(key_ids, days):
    """{key id: [requests per day]} in one read. Zeros if Valkey cannot be read."""
    names = [f"usage:{key_id}:{day}" for key_id in key_ids for day in days]
    try:
        counts = [int(v or 0) for v in client().mget(names)] if names else []
    except redis.RedisError:
        log.warning("usage could not be read")
        counts = [0] * len(names)
    width = len(days)
    return {key_id: counts[i * width:(i + 1) * width] for i, key_id in enumerate(key_ids)}


def count_use(key_id):
    key = f"usage:{key_id}:{datetime.datetime.now(MALAWI).date().isoformat()}"
    try:
        pipe = client().pipeline()
        pipe.incr(key)
        pipe.expire(key, 8 * 86400)
        pipe.execute()
    except redis.RedisError:
        log.warning("usage count failed for key %s", key_id)
