"""Contributions, with a made-up PayChangu. Rows are kept when TEST_DATABASE_URL is set."""

import hashlib
import hmac
import io
import json
import os
import urllib.error
from pathlib import Path

import psycopg
import pytest
from conftest import REAL_CHECK
from fastapi.testclient import TestClient

from cnr_api import payments
from cnr_api.auth import gate, limits
from cnr_api.core.config import settings
from cnr_api.main import app

SCHEMA = Path(__file__).parents[3] / "infra" / "sql" / "contributions.sql"
DATABASE = os.environ.get("TEST_DATABASE_URL")
REF = "cnr-0123456789abcdef01234567"
LINK = "https://checkout.paychangu.com/made-up"
ROOT = {"Authorization": "Bearer root-secret"}
client = TestClient(app)


@pytest.fixture(autouse=True)
def set_up(monkeypatch):
    monkeypatch.setattr(gate, "check", REAL_CHECK)
    monkeypatch.setattr(limits, "retry_after", lambda bucket, limit: None)
    for name, value in (("admin_api_key", "root-secret"), ("paychangu_secret_key", "sec-test-x"),
                        ("paychangu_webhook_secret", "hook-secret"),
                        ("account_url", "https://example.org/account/")):
        monkeypatch.setattr(settings, name, value)


@pytest.fixture
def told(monkeypatch):
    sent = []
    monkeypatch.setattr(payments, "notify", lambda *args: sent.append(args))
    return sent


@pytest.fixture
def database(monkeypatch):
    if not DATABASE:
        pytest.skip("TEST_DATABASE_URL is not set")
    monkeypatch.setattr(settings, "database_url", DATABASE)
    with psycopg.connect(DATABASE, autocommit=True) as conn:
        conn.execute("drop table if exists contributions")
        for _ in range(2):
            conn.execute(SCHEMA.read_text("utf-8"))
        yield conn


@pytest.fixture
def paychangu(monkeypatch):
    """Answers every call with `.says`, and keeps what was asked."""
    class Made:
        says, asked = {}, []

        def call(self, path, body=None):
            self.asked.append((path, body))
            return self.says

    made = Made()
    made.asked = []
    monkeypatch.setattr(payments, "call", made.call)
    return made


def paid(ref=REF, amount=5000, currency="MWK", **more):
    return {"status": "success", "data": {
        "tx_ref": ref, "amount": amount, "currency": currency, "status": "success",
        "mode": "live", "reference": "20193542126",
        "authorization": {"channel": "Mobile Money"}, **more}}


def add(conn, ref=REF, age="0 minutes", status="waiting", checked=None):
    conn.execute("insert into contributions (ref, amount, currency, status, created_at, "
                 "checked_at) values (%s, 5000, 'MWK', %s, now() - %s::interval, "
                 "now() - %s::interval)", (ref, status, age, checked))


def state(conn, ref=REF):
    return conn.execute("select status from contributions where ref = %s", (ref,)).fetchone()[0]


def hook(body, secret="hook-secret", **headers):
    raw = json.dumps(body).encode()
    signed = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return client.post("/hooks/paychangu", content=raw, headers={"Signature": signed} | headers)


# ── what PayChangu's answers mean ───────────────────────────────────────────

@pytest.mark.parametrize(("said", "means"), [
    (paid(), "paid"), (paid(amount="5,000.00"), "paid"), (paid(amount=6000), "paid"),
    (paid(amount=4999), "waiting"), (paid(amount=None), "waiting"), (paid(amount=True), "waiting"),
    (paid(amount="nan"), "waiting"), (paid(currency="USD"), "waiting"),
    (paid(ref="cnr-another"), "waiting"), (paid(status="pending"), "waiting"),
    (paid() | {"status": "failed"}, "waiting"), (paid(status="failed"), "failed"),
    ({"status": "failed", "data": None}, "waiting"), ({}, "waiting"), ({"data": [1]}, "waiting")])
def test_only_the_whole_amount_for_this_payment_counts(said, means):
    assert payments.judged(said, REF, 5000, "MWK") == means


@pytest.mark.parametrize(("link", "right"), [
    (LINK, True), ("https://paychangu.com/x", True), ("http://checkout.paychangu.com/x", False),
    ("https://paychangu.com.example.org/x", False), ("https://notpaychangu.com", False),
    ("https://x@example.org/.paychangu.com", False), ("javascript:alert(1)", False),
    (None, False), ("https://[", False)])
def test_people_are_only_sent_to_paychangu(link, right):
    assert payments.paychangu_page(link) is right


def test_the_key_goes_only_to_paychangu(monkeypatch):
    seen = []

    def opened(request, timeout):
        seen.append(request)
        raise urllib.error.HTTPError(request.full_url, 404, "", {}, io.BytesIO(b'{"status": "failed"}'))

    monkeypatch.setattr(payments.opener, "open", opened)
    assert payments.call(f"/verify-payment/{REF}") == {"status": "failed"}
    assert seen[0].full_url == f"https://api.paychangu.com/verify-payment/{REF}"
    assert seen[0].get_header("Authorization") == "Bearer sec-test-x"
    monkeypatch.setattr(payments.opener, "open", lambda *a, **k: io.BytesIO(b"<html>"))
    assert payments.call("/payment", {}) == {}


# ── starting ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("change", [
    {"amount": 499}, {"amount": 5000.5}, {"amount": "5000"}, {"amount": True}, {"amount": None},
    {"amount": 10**9}, {"currency": "ZAR"}, {"currency": ["MWK"]}, {"email": "no at sign"}])
def test_what_is_not_a_contribution_is_refused(change, paychangu):
    sent = {"amount": 5000, "currency": "MWK"} | change
    assert client.post("/p/support/pay", json=sent).status_code == 400
    assert not paychangu.asked


@pytest.mark.parametrize("missing", ["paychangu_secret_key", "account_url"])
def test_it_is_off_until_it_is_set_up(missing, monkeypatch, paychangu):
    assert client.get("/p/support").json()["data"]["open"] is True
    monkeypatch.setattr(settings, missing, "")
    assert client.get("/p/support").json()["data"]["open"] is False
    sent = client.post("/p/support/pay", json={"amount": 5000, "currency": "MWK"})
    assert sent.status_code == 503 and not paychangu.asked


def test_a_payment_is_started_with_our_own_reference_and_address(database, paychangu):
    paychangu.says = {"status": "success", "data": {"checkout_url": LINK}}
    sent = client.post("/p/support/pay", json={
        "amount": 5000, "currency": "MWK", "name": " Made Up ", "email": "a@example.org",
        "return_url": "https://elsewhere.example", "tx_ref": "mine"})
    assert sent.json() == {"status": "success", "data": {"checkout_url": LINK}}
    (path, asked), (ref, amount) = paychangu.asked[0], database.execute(
        "select ref, amount from contributions").fetchone()
    assert path == "/payment" and payments.REF.fullmatch(ref) and amount == 5000
    assert asked["tx_ref"] == ref and asked["first_name"] == "Made Up"
    assert asked["callback_url"] == asked["return_url"] == "https://example.org/support/"
    kept = str(database.execute("select * from contributions").fetchall())
    assert "Made Up" not in kept and "a@example.org" not in kept


@pytest.mark.parametrize("says", [
    {}, {"status": "failed", "message": "Invalid key"},
    {"status": "success", "data": {"checkout_url": "https://elsewhere.example"}}])
def test_a_payment_that_did_not_start_leaves_nothing(says, database, paychangu):
    paychangu.says = says
    sent = client.post("/p/support/pay", json={"amount": 5, "currency": "USD"})
    assert sent.status_code == 502 and "Invalid key" not in sent.text
    assert database.execute("select count(*) from contributions").fetchone() == (0,)


# ── was it paid? ────────────────────────────────────────────────────────────

def test_somebody_who_comes_back_is_told_and_so_are_we_once(database, paychangu, told):
    add(database)
    ask = lambda ref=REF: client.post("/p/support/check", json={"ref": ref})
    assert ask().json()["data"] == {"state": "waiting"}
    paychangu.says = paid(status="failed")
    assert ask().json()["data"] == {"state": "failed"}
    paychangu.says = {}
    assert ask().json()["data"] == {"state": "failed"}  # no answer changes nothing
    paychangu.says = paid()
    assert ask().json()["data"] == {"state": "paid"}  # a second try can still succeed
    asked = len(paychangu.asked)
    paychangu.says = paid(status="failed")
    assert ask().json()["data"] == {"state": "paid"} and len(paychangu.asked) == asked
    assert [t[:2] for t in told] == [
        ("payment.received", {"amount": "MWK 5,000", "reference": REF, "mode": None})]
    for other in ("cnr-ffffffffffffffffffffffff", "x/../y", "", None):
        assert ask(other).status_code == 404
    assert len(paychangu.asked) == asked


def test_a_webhook_must_be_signed_and_is_still_checked(database, paychangu, told, monkeypatch):
    add(database)
    event = {"event_type": "checkout.payment", "status": "success", "tx_ref": REF}
    assert hook(event, "another").status_code == 401
    assert hook(event, Signature="").status_code == 401
    assert hook(event, Signature="é".encode("latin-1")).status_code == 401
    assert not paychangu.asked
    paychangu.says = paid(status="pending")
    assert hook(event).status_code == 200 and state(database) == "waiting"
    paychangu.says = paid()
    assert hook(event).status_code == hook(event).status_code == 200
    assert state(database) == "paid" and len(told) == 1
    for other in ({"tx_ref": "somebody-elses"}, [1], {"tx_ref": 5}, {"data": {"tx_ref": REF}}):
        assert hook(other).status_code == 200
    monkeypatch.setattr(settings, "paychangu_webhook_secret", "")
    assert hook(event, "").status_code == 503


def test_the_worker_asks_about_those_nobody_came_back_from(database, paychangu, told):
    ages = {"new": ("1 minute", None), "due": ("20 minutes", None), "just": ("20 minutes", "2 minutes"),
            "hour": ("5 hours", "30 minutes"), "old": ("5 hours", "2 hours"),
            "gone": ("4 days", "3 days"), "dead": ("31 days", "28 days")}
    refs = {name: f"cnr-{n:024x}" for n, name in enumerate(ages)}
    for name, (age, checked) in ages.items():
        add(database, refs[name], age, checked=checked)
    payments.recheck_due()
    assert {p.rpartition("/")[2] for p, _ in paychangu.asked} == {refs["due"], refs["old"]}
    left = {r[0] for r in database.execute("select ref from contributions")}
    assert left == set(refs.values()) - {refs["dead"]}


def test_the_worker_waits_if_there_is_no_database_or_key(monkeypatch, paychangu):
    monkeypatch.setattr(settings, "database_url", "postgresql://nobody@127.0.0.1:1/nothing")
    payments.recheck_due()  # logged, not raised
    monkeypatch.setattr(settings, "paychangu_secret_key", "")
    monkeypatch.setattr(payments, "with_database", None)
    payments.recheck_due()


def test_only_an_admin_sees_them_and_test_money_is_not_counted(database, paychangu, told):
    assert client.get("/admin/contributions").status_code == 401
    assert client.get("/p/admin/contributions").status_code == 403
    refs = [f"cnr-{n:024x}" for n in range(3)]
    for ref, mode in zip(refs, ("live", "test", None), strict=True):
        add(database, ref)
        if mode:
            paychangu.says = paid(ref, mode=mode)
            payments.check(ref)
    data = client.get("/admin/contributions", headers=ROOT).json()["data"]
    assert data["totals"] == [{"currency": "MWK", "amount": 5000, "count": 1,
                               "last_30_days": 5000}]
    assert len(data["contributions"]) == 3 and data["open"] and data["webhook"]
    only = client.get("/admin/contributions?status=waiting", headers=ROOT).json()["data"]
    assert [c["ref"] for c in only["contributions"]] == [refs[2]]
    assert told[1][1]["mode"] == "test"
