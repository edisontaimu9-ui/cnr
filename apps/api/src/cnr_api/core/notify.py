"""Telegram notifications, ported from notify.js. Sensitive details are dropped or scrubbed,
duplicates and storms are held back with Valkey, and nothing here raises."""

import datetime
import http.client
import json
import logging
import re
import urllib.parse
import urllib.request

import redis

from cnr_api.auth import limits
from cnr_api.core.config import settings

log = logging.getLogger(__name__)
SERVICE_LABEL = "chakudya-api"
# type: (emoji, title, skips the hourly cap)
EVENTS = {
    "ml.model": ("\U0001f9e0", "ML laboratory: model status changed", False),
    "user.signup": ("\U0001f44b", "New developer sign-up", False),
    "user.new": ("\U0001f464", "New developer (first API key)", False),
    "key.created": ("\U0001f511", "API key created", False),
    "key.revoked": ("\U0001f5dd\ufe0f", "API key revoked", False),
    "food.submitted": ("\U0001f195", "Food submitted for review", False),
    "food.approved": ("\u2705", "Food approved", False),
    "food.rejected": ("\u274c", "Food rejected", False),
    "payment.received": ("\U0001f49a", "Contribution received", False),
    "dhis2.push_failed": ("\U0001f4e4", "DHIS2 / OpenHIM push failed", False),
    "email.failed": ("\U0001f4e7", "Email not sent", False),
    "api.error": ("\U0001f6a8", "API error (5xx)", False),
    "upstream.failure": ("\u26a0\ufe0f", "Upstream service failing", False),
    "system.down": ("\U0001f534", "System degraded", True),
    "system.recovered": ("\U0001f7e2", "System recovered", True),
    "security.auth_failures": ("\U0001f6e1\ufe0f", "Repeated failed authentication", True),
    "security.rate_limit": ("\U0001f6e1\ufe0f", "Rate-limit abuse", False),
    "security.admin_denied": ("\U0001f6e1\ufe0f", "Admin route denied", True),
}
SENSITIVE = frozenset({
    "token", "secret", "password", "passwd", "authorization", "auth", "key", "apikey", "cookie",
    "email", "phone", "ip", "address", "body", "query", "stack", "payload", "bearer", "jwt",
    "session", "signature", "credentials", "cred",
})
SCRUB = (
    (r"\b\d{6,}:[A-Za-z0-9_-]{30,}\b", "[redacted]", re.ASCII),
    (r"Bearer\s+[A-Za-z0-9._~+/=-]+", "Bearer [redacted]", re.IGNORECASE),
    (r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]*", "[redacted]", 0),
    (r"\b(?:sk|gsk|sbp|sb_secret|sb_publishable|pk|ghp|github_pat|cnr)_[A-Za-z0-9_]{8,}",
     "[redacted]", re.ASCII),
    (r"\b[A-Za-z0-9_]{32,}\b", "[redacted]", re.ASCII),
    (r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[email]", 0),
    (r"\b\d{1,3}(?:\.\d{1,3}){3}\b", "[ip]", re.ASCII),
    (r"\b(?:[0-9a-f]{1,4}:){3,7}[0-9a-f]{1,4}\b", "[ip]", re.IGNORECASE | re.ASCII),
    (r"\?[^\s]*=[^\s]*", "", 0),
    (r"\s+", " ", 0),
)
ISO_UTC = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z", re.ASCII)
CAT = datetime.timezone(datetime.timedelta(hours=2))


def scrub(value, limit=200):
    text = str("" if value is None else value)
    for pattern, replacement, flags in SCRUB:
        text = re.sub(pattern, replacement, text, flags=flags)
    text = text.strip()
    return f"{text[:limit - 1]}\u2026" if len(text) > limit else text


def is_sensitive(name):
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", str(name)).lower()
    return any(part in SENSITIVE for part in re.split(r"[^a-z0-9]+", spaced))


def formatted_time(at=None):
    try:
        moment = datetime.datetime.fromisoformat(at) if at else None
    except ValueError:
        moment = None
    moment = moment or datetime.datetime.now(datetime.UTC)
    return moment.astimezone(CAT).strftime("%Y-%m-%d %H:%M:%S CAT")


def _plain(value):
    return str(value).lower() if isinstance(value, bool) else value


def safe_fields(details):
    """Flat, primitive, scrubbed and capped: [(name, value), ...]."""
    out = []
    for name, value in (details or {}).items():
        if len(out) >= 10:
            break
        if is_sensitive(name) or value is None:
            continue
        if isinstance(value, list):
            shown = [x for x in value if isinstance(x, (str, int, float))][:5]
            text = ", ".join(scrub(_plain(x), 80) for x in shown)
        elif isinstance(value, str) and ISO_UTC.fullmatch(value):
            text = formatted_time(value)
        elif isinstance(value, (str, int, float)):
            text = scrub(_plain(value))
        else:
            continue
        if text:
            out.append((re.sub(r"[^A-Za-z0-9 _.-]", "", str(name))[:30], text))
    return out


def escape(value):
    return str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def message(kind, details, at=None):
    emoji, title, _ = EVENTS.get(kind, ("\u2139\ufe0f", kind, False))
    lines = [f"{emoji} <b>{escape(title)}</b>"]
    lines += [f"<b>{escape(k)}:</b> {escape(v)}" for k, v in safe_fields(details)]
    lines += [f"\U0001f552 {formatted_time(at)}", f"\U0001f3f7 {SERVICE_LABEL} \u00b7 {escape(kind)}"]
    text = "\n".join(lines)
    return f"{text[:3799]}\u2026" if len(text) > 3800 else text


def telegram():
    """(token, chat id), from the two settings or a Telegram sendMessage URL. None when off."""
    if settings.telegram_bot_token and settings.telegram_chat_id:
        return settings.telegram_bot_token, settings.telegram_chat_id
    url = urllib.parse.urlsplit(settings.alert_webhook_url)
    path = re.fullmatch(r"/bot([^/]+)/sendMessage/?", url.path)
    chat = urllib.parse.parse_qs(url.query).get("chat_id")
    if url.scheme == "https" and url.hostname == "api.telegram.org" and path and chat:
        return urllib.parse.unquote(path[1]), chat[0]
    return None


def send(text):
    target = telegram()
    if not target:
        return False
    token, chat = target
    body = json.dumps({"chat_id": chat, "text": text, "parse_mode": "HTML",
                       "disable_web_page_preview": True}).encode()
    try:
        request = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage",
                                         body, {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=5) as response:
            return 200 <= response.status < 300
    except (OSError, http.client.HTTPException, ValueError):
        log.warning("Telegram message not sent")  # no traceback: the URL holds the token
        return False


def notify(kind, details, dedupe=None, ttl=3600):
    """True if sent. The same dedupe key is not sent again within ttl seconds."""
    try:
        if not telegram():
            return False
        store = limits.client()
        key = f"notify:d:{scrub(dedupe, 150)}" if dedupe else None
        try:
            if key and store.get(key):
                return False
            if not EVENTS.get(kind, ("", "", False))[2]:
                cap = max(1, min(settings.telegram_max_per_hour, 200))
                bucket = f"notify:cap:{datetime.datetime.now(datetime.UTC):%Y-%m-%dT%H}"
                used = store.incr(bucket)
                store.expire(bucket, 7200)
                if used > cap:
                    if used == cap + 1:
                        send(f"\u23f8 <b>Notification limit reached</b>\nMore than {cap} alerts "
                             "this hour; the rest are held back until the next hour.\n"
                             f"\U0001f552 {formatted_time()}\n\U0001f3f7 {SERVICE_LABEL}")
                    return False
        except redis.RedisError:
            pass  # a repeated alert is better than a lost one
        if not send(message(kind, details)):
            return False
        if key:
            store.set(key, "1", ex=max(60, ttl))
        return True
    except Exception:
        log.warning("notification failed", exc_info=True)
        return False
