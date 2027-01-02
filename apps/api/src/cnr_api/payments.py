"""Contributions through PayChangu: /p/support, POST /hooks/paychangu and /admin/contributions.

The amount that was asked for is kept here, and a payment counts only when PayChangu itself,
asked with our key, says that as much was paid. What the browser or a webhook says is only a
reason to ask. The worker asks again about those that nobody came back from.
"""

import hashlib
import hmac
import http.client
import json
import logging
import re
import secrets
import urllib.error
import urllib.parse
import urllib.request

import psycopg
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from cnr_api.ai.routes import Refused
from cnr_api.auth.admin_views import at_most, rows
from cnr_api.auth.admin_views import page as admin_page
from cnr_api.auth.routes import with_database
from cnr_api.core.config import settings
from cnr_api.core.notify import notify
from cnr_api.website import reply, text

log = logging.getLogger(__name__)
router = APIRouter()
PAYCHANGU = "https://api.paychangu.com"
TIMEOUT = 15
LEAST = {"MWK": 500, "USD": 1}
MOST = {"MWK": 20_000_000, "USD": 10_000}
REF = re.compile(r"cnr-[0-9a-f]{24}")
EMAIL = re.compile(r"[^\s@<>\"]{1,64}@[^\s@<>\"]+\.[^\s@<>\"]{2,}")
CLOSED = "Contributions can't be taken here right now."
BUSY = "The payment service did not answer. Try again in a few minutes."
STATES = ("paid", "waiting", "failed")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would carry our secret key to another address."""

    def redirect_request(self, *args, **kwargs):
        return None


opener = urllib.request.build_opener(_NoRedirect)


def call(path, body=None):
    """What PayChangu says, as a dict. Empty if it can't be reached or read. Never raises."""
    request = urllib.request.Request(
        PAYCHANGU + path, None if body is None else json.dumps(body).encode(),
        {"Accept": "application/json", "Content-Type": "application/json",
         "User-Agent": "chakudya-api",
         "Authorization": f"Bearer {settings.paychangu_secret_key.strip()}"})
    try:
        try:
            with opener.open(request, timeout=TIMEOUT) as response:
                said = json.loads(response.read())
        except urllib.error.HTTPError as error:
            # An unpaid or unknown payment is a 4xx too, so what it says still matters
            log.info("PayChangu answered %s to %s", error.code, path.split("/")[1])
            said = json.loads(error.read())
    except (OSError, http.client.HTTPException, ValueError, RecursionError) as error:
        log.warning("PayChangu could not be read: %s", type(error).__name__)
        return {}
    return said if isinstance(said, dict) else {}


def part(said, name):
    found = said.get(name)
    return found if isinstance(found, dict) else {}


def support_page():
    """The page people come back to, on the site that has the account page. None if not known."""
    try:
        url = urllib.parse.urlsplit(settings.account_url.strip())
    except ValueError:
        return None
    if url.scheme not in ("https", "http") or not url.netloc:
        return None
    return f"{url.scheme}://{url.netloc}/support/"


def is_open():
    return bool(settings.paychangu_secret_key.strip() and support_page())


# ── starting a payment ──────────────────────────────────────────────────────

def start(body):
    if not is_open():
        raise Refused(CLOSED, 503)
    currency, amount = body.get("currency"), body.get("amount")
    if not isinstance(currency, str) or currency not in LEAST:
        raise Refused("The currency must be MWK or USD.")
    if type(amount) is not int or not LEAST[currency] <= amount <= MOST[currency]:
        raise Refused(f"Give a whole amount from {currency} {LEAST[currency]:,} to "
                      f"{MOST[currency]:,}.")
    name, email = text(body.get("name"), 60), text(body.get("email"), 120)
    if email and not EMAIL.fullmatch(email):
        raise Refused("That email address doesn't look right. It can also be left empty.")
    ref, back = f"cnr-{secrets.token_hex(12)}", support_page()
    with_database(lambda conn: conn.execute(
        "insert into public.contributions (ref, amount, currency) values (%s, %s, %s)",
        (ref, amount, currency)))
    asked = {"amount": amount, "currency": currency, "tx_ref": ref,
             # The first is where people go after paying, the second after giving up
             "callback_url": back, "return_url": back,
             "customization": {"title": "Support Chakudya",
                               "description": "Support the Chakudya Nutrition Registry"}}
    asked |= {k: v for k, v in (("first_name", name), ("email", email)) if v}
    said = call("/payment", asked)
    link = part(said, "data").get("checkout_url")
    if said.get("status") != "success" or not paychangu_page(link):
        log.warning("PayChangu did not start a payment: %s", str(said.get("message"))[:200])
        with_database(lambda conn: conn.execute(
            "delete from public.contributions where ref = %s and status = 'waiting'", (ref,)))
        raise Refused(BUSY, 502)
    return {"status": "success", "data": {"checkout_url": link}}


def paychangu_page(link):
    """People are only ever sent to PayChangu."""
    try:
        url = urllib.parse.urlsplit(link if isinstance(link, str) else "")
    except ValueError:
        return False
    host = url.hostname or ""
    return url.scheme == "https" and (host == "paychangu.com" or host.endswith(".paychangu.com"))


# ── was it paid? ────────────────────────────────────────────────────────────

def money(value):
    """1000, "1000" or "1,000.00". None for anything else."""
    given = str(value).replace(",", "") if type(value) in (int, float, str) else ""
    return float(given) if re.fullmatch(r"[0-9]{1,12}(\.[0-9]+)?", given) else None


def judged(said, ref, amount, currency):
    """"paid", "failed" or "waiting", from PayChangu's answer about this payment."""
    found = part(said, "data")
    status = str(found.get("status", "")).lower()
    if said.get("status") == "success" and status == "success":
        paid = money(found.get("amount"))
        if (found.get("tx_ref") == ref and found.get("currency") == currency
                and paid is not None and paid >= float(amount)):
            return "paid"
        log.error("PayChangu says %s is paid, but not with what was asked for", ref)
        return "waiting"
    return "failed" if status in ("failed", "cancelled", "canceled") else "waiting"


def check(ref):
    """Asks PayChangu about one of our payments and keeps the answer. None if it isn't ours."""
    row = with_database(lambda conn: conn.execute(
        "select amount, currency, status from public.contributions where ref = %s",
        (ref,)).fetchone())
    if not row or row[2] == "paid":
        return row and "paid"
    amount, currency, before = row
    said = call(f"/verify-payment/{ref}")
    if not said:
        return before
    state, found = judged(said, ref, amount, currency), part(said, "data")
    if state != "paid":
        with_database(lambda conn: conn.execute(
            "update public.contributions set status = %s, checked_at = now() "
            "where ref = %s and status <> 'paid'", (state, ref)))
        return state
    mode = text(found.get("mode"), 10).lower()
    # The page, the webhook and the worker can ask at once. Only one of them changes the row
    first = with_database(lambda conn: conn.execute(
        "update public.contributions set status = 'paid', paid_at = now(), checked_at = now(), "
        "mode = %s, method = %s, receipt = %s where ref = %s and status <> 'paid' returning ref",
        (mode, text(part(found, "authorization").get("channel"), 40),
         text(str(found.get("reference") or ""), 60), ref)).fetchone())
    if first:
        notify("payment.received", {"amount": f"{currency} {amount:,}", "reference": ref,
                                    "mode": None if mode == "live" else mode or "not said"},
               f"payment:{ref}", 86400)
    return "paid"


def asked_about(body):
    ref = text(body.get("ref"), 60)
    state = check(ref) if REF.fullmatch(ref) else None
    if not state:
        raise Refused("We don't know that payment.", 404)
    return {"status": "success", "data": {"state": state}}


def recheck_due():
    """For the worker. At first every ten minutes, then every hour for three days."""
    if not settings.paychangu_secret_key.strip():
        return
    try:
        due = with_database(lambda conn: conn.execute(
            "select ref from public.contributions where status <> 'paid' "
            "and created_at between now() - interval '3 days' and now() - interval '5 minutes' "
            "and coalesce(checked_at, '-infinity') < now() - case when created_at > "
            "now() - interval '1 hour' then interval '9 minutes' else interval '1 hour' end "
            "order by checked_at nulls first limit 20").fetchall())
        for (ref,) in due:
            check(ref)
        with_database(lambda conn: conn.execute(
            "delete from public.contributions where status <> 'paid' "
            "and created_at < now() - interval '30 days'"))
    except psycopg.Error as error:
        log.warning("payments were not checked: %s", error)


# ── routes ──────────────────────────────────────────────────────────────────

@router.get("/p/support")
def support():
    return {"status": "success", "data": {"open": is_open(), "least": LEAST, "most": MOST}}


@router.post("/p/support/pay")
async def pay_route(request: Request):
    return await reply(request, start)


@router.post("/p/support/check")
async def check_route(request: Request):
    return await reply(request, asked_about)


def refused(message, status):
    return JSONResponse({"status": "error", "message": message}, status)


@router.post("/hooks/paychangu")
async def webhook_route(request: Request):
    """PayChangu's word that something happened. It is signed, and even so we ask."""
    secret = settings.paychangu_webhook_secret.strip()
    if not secret:
        return refused("PAYCHANGU_WEBHOOK_SECRET is not configured", 503)
    raw = await request.body()
    right = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    given = request.headers.get("signature", "").strip().lower()
    if not hmac.compare_digest(given.encode(), right.encode()):
        return refused("Unauthorized", 401)
    try:
        event = json.loads(raw)
    except (ValueError, RecursionError):
        event = None
    event = event if isinstance(event, dict) else {}
    ref = next((r for r in (event.get("tx_ref"), part(event, "data").get("tx_ref"))
                if isinstance(r, str) and REF.fullmatch(r)), None)
    if ref:  # the same PayChangu account can take other payments, and those are not ours to judge
        try:
            await run_in_threadpool(check, ref)
        except psycopg.Error:
            log.exception("a payment could not be kept")
            return refused("Try again later", 502)  # and PayChangu does
    return {"status": "success"}


def contributions_data(conn, wanted, limit, offset):
    """Totals are of real payments only."""
    return {
        "open": is_open(), "webhook": bool(settings.paychangu_webhook_secret.strip()),
        "totals": rows(conn, "select to_jsonb(t) from (select currency, sum(amount) as amount, "
                       "count(*) as count, coalesce(sum(amount) filter (where paid_at > now() - "
                       "interval '30 days'), 0) as last_30_days from public.contributions where "
                       "status = 'paid' and mode <> 'test' group by 1 order by 1) t"),
        "contributions": rows(conn, "select to_jsonb(c) from public.contributions c where "
                              "status = any(%s) order by created_at desc limit %s offset %s",
                              (list(wanted), limit, offset))}


@router.get("/admin/contributions")
def contributions(request: Request):
    params = request.query_params
    chosen = params.get("status")
    return admin_page(contributions_data, (chosen,) if chosen in STATES else STATES,
                      at_most(params, "limit", 50, 200), at_most(params, "offset", 0, 100_000))
