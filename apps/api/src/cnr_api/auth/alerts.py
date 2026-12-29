"""Security alerts, ported from securityNotify.js. A client is shown as a short HMAC tag,
never as its IP. The old API's country field came from Cloudflare and is left out."""

import hashlib
import hmac
import re

import redis

from cnr_api.auth import limits
from cnr_api.core import notify
from cnr_api.core.config import settings


def client_tag(ip):
    secret = settings.admin_api_key or "chakudya-tag"
    return hmac.new(secret.encode(), (ip or "unknown").encode(), hashlib.sha256).hexdigest()[:8]


def route_pattern(path):
    """/foods/123 -> /foods/:id, and the same for UUIDs and long hex ids."""
    ids = r"[0-9]+|[0-9a-fA-F]{8}-[0-9a-fA-F-]{27,}|[0-9a-fA-F]{20,}"
    parts = (":id" if re.fullmatch(ids, part) else part for part in str(path or "/").split("/"))
    return "/".join(parts)[:120] or "/"


def _count_and_alert(counter, threshold, kind, details):
    """Counts inside a fixed window and alerts once when the count reaches the threshold."""
    if not notify.telegram():
        return
    window = max(1, min(settings.security_window_min, 120))
    key = f"notify:sec:{counter}"
    try:
        pipe = limits.client().pipeline()
        pipe.set(key, 0, ex=window * 60, nx=True)
        pipe.incr(key)
        pipe.ttl(key)
        _, count, left = pipe.execute()
    except redis.RedisError:
        return
    if count >= max(2, threshold):
        notify.notify(kind, {**details, "attempts": count, "window": f"{window} min"},
                      dedupe=f"sec:{counter}", ttl=left)


def auth_failure(ip, route):
    tag = client_tag(ip)
    _count_and_alert(f"auth:{tag}", settings.security_auth_fail_threshold,
                     "security.auth_failures", {"client": tag, "route": route})


def rate_limited(ip, route, key_id=None):
    tag = client_tag(ip)
    who = f"developer key #{key_id}" if key_id is not None else f"client {tag}"
    counter = f"rate:{f'k{key_id}' if key_id is not None else tag}"
    _count_and_alert(counter, settings.security_rate_limit_threshold,
                     "security.rate_limit", {"who": who, "route": route})


def admin_denied(ip, route, role, needed, label):
    """A valid non-root key was refused. Alerts at once, then is quiet for an hour."""
    tag = client_tag(ip)
    notify.notify("security.admin_denied",
                  {"route": route, "role": role, "needed": needed, "label": label, "client": tag},
                  dedupe=f"sec.denied:{label or tag}:{route}", ttl=3600)
