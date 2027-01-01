"""The database flow runs when TEST_DATABASE_URL points at a throwaway Postgres."""

import os
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import psycopg
import pytest
from conftest import REAL_CHECK
from fastapi.testclient import TestClient

from cnr_api.accounts import mail, oauth, store
from cnr_api.accounts.developer import clean_label
from cnr_api.accounts.routes import address, password_problem
from cnr_api.auth import gate, limits
from cnr_api.core.config import settings
from cnr_api.main import app

client = TestClient(app)
ROOT = Path(__file__).parents[3]
DATABASE = os.environ.get("TEST_DATABASE_URL")


def test_input_checks():
    assert address(" Ed@Example.TEST ") == "ed@example.test"
    for bad in (None, "", "x", "a@b", "a@b.c\nBcc: d@e.f", "a@b.c,d@e.f", "a" * 260 + "@b.cd"):
        assert address(bad) is None, bad
    assert password_problem("12345678") is None
    assert password_problem("short") and password_problem("é" * 40) and password_problem(None)
    assert clean_label("  my   app ") == ("my app", None)
    for bad in (None, "", "<b>", "x" * 61):
        assert clean_label(bad)[1], bad


def test_passwords():
    stored = store.hash_password("correct horse")
    assert store.matches("correct horse", stored)
    assert not store.matches("wrong", stored)
    assert not store.matches("nobody", None)


def test_sign_up_is_off_without_email():
    assert client.post("/auth/signup", json={"email": "a@b.cd"}).status_code == 503


@pytest.mark.skipif(not DATABASE, reason="TEST_DATABASE_URL is not set")
def test_an_account_from_sign_up_to_revoking_a_key(monkeypatch):
    with psycopg.connect(DATABASE, autocommit=True) as conn:
        for name in ("api_keys", "accounts"):
            conn.execute((ROOT / "infra" / "sql" / f"{name}.sql").read_text())
        conn.execute("truncate public.cnr_users, public.api_keys cascade")
    sent = []
    monkeypatch.setattr(settings, "database_url", DATABASE)
    monkeypatch.setattr(settings, "admin_api_key", "root-secret")
    monkeypatch.setattr(gate, "check", REAL_CHECK)
    monkeypatch.setattr(limits, "retry_after", lambda bucket, limit: None)
    monkeypatch.setattr(limits, "usage", lambda key_id: {"today": 0, "last_7_days": 0})
    monkeypatch.setattr(mail, "configured", lambda: True)
    monkeypatch.setattr(mail, "send", lambda *args: sent.append(args))

    assert client.post("/auth/signup", json={"email": "ed@example.test"}).status_code == 200
    link = re.search(r"token=(\S+)", sent[-1][2])[1]
    nobody = {"email": "ed@example.test", "password": "correct horse"}
    assert client.post("/auth/login", json=nobody).status_code == 401
    made = client.post("/auth/set-password", json={"token": link, "password": "correct horse"})
    assert made.status_code == 200
    again = {"token": link, "password": "another password"}
    assert client.post("/auth/set-password", json=again).status_code == 400  # one use

    token = client.post("/auth/login", json=nobody).json()["token"]
    session = {"Authorization": f"Bearer {token}"}
    assert client.get("/auth/user", headers=session).json()["user"]["email"] == nobody["email"]
    assert client.get("/meal-plan/reference", headers=session).status_code == 401  # not a key

    # An admin is somebody in ADMIN_EMAILS who signed in lately
    monkeypatch.setattr(settings, "admin_emails", "other@example.test")
    assert client.get("/admin/keys", headers=session).status_code == 401
    assert client.get("/auth/user", headers=session).json()["user"]["admin"] is None
    monkeypatch.setattr(settings, "admin_emails", "other@example.test, ED@example.test")
    assert client.get("/admin/keys", headers=session).status_code == 200
    assert client.get("/auth/user", headers=session).json()["user"]["admin"] is True
    made = client.post("/admin/keys", json={"label": "x", "role": "admin"}, headers=session)
    path = f"/admin/keys/{made.json()['data']['id']}"
    root = {"Authorization": "Bearer root-secret"}
    assert [client.delete(path, headers=h).status_code for h in (root, session)] == [200, 200]
    events = client.get("/admin/activity", headers=session).json()["data"]["events"]
    assert [(e["type"], e["actor"]) for e in events[:2]] == [
        ("key_revoked", "root"), ("key_created", "ed@example.test")]  # the first to revoke it
    with psycopg.connect(DATABASE, autocommit=True) as conn:
        conn.execute("update public.cnr_sessions set expires_at = expires_at - interval '13 hours'")
    assert client.get("/admin/keys", headers=session).status_code == 401
    assert client.get("/auth/user", headers=session).json()["user"]["admin"] is False
    monkeypatch.setattr(settings, "admin_emails", "")

    created = [client.post("/developer/keys", json={"label": f"app {n}"}, headers=session)
               for n in range(4)]
    assert [r.status_code for r in created] == [200, 200, 200, 409]
    key = {"Authorization": f"Bearer {created[0].json()['key']}"}
    assert client.get("/meal-plan/reference", headers=key).status_code == 200
    assert client.get("/developer/keys", headers=key).status_code == 401  # not a session
    listed = client.get("/developer/keys", headers=session).json()
    assert len(listed["data"]) == 3 and "key_hash" not in listed["data"][0]
    first = created[0].json()["data"]["id"]
    assert client.delete(f"/developer/keys/{first}", headers=session).status_code == 200
    assert client.get("/meal-plan/reference", headers=key).status_code == 401

    client.post("/auth/forgot-password", json={"email": "ed@example.test"})
    reset = re.search(r"token=(\S+)", sent[-1][2])[1]
    client.post("/auth/set-password", json={"token": reset, "password": "a new password"})
    assert client.get("/auth/user", headers=session).status_code == 401  # signed out
    assert client.post("/auth/login", json=nobody).status_code == 401


@pytest.fixture
def google(monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "id")
    monkeypatch.setattr(settings, "google_client_secret", "secret")
    profile = {"email": "Social@Example.test", "email_verified": True}
    monkeypatch.setattr(
        oauth, "_fetch",
        lambda url, data=None, headers=None: {"access_token": "t"} if data else profile)
    return profile


def begin():
    browser = TestClient(app, base_url="https://testserver", follow_redirects=False)
    location = browser.get("/auth/google/start").headers["location"]
    return browser, parse_qs(urlparse(location).query)


def landed(response):
    return parse_qs(urlparse(response.headers["location"].replace("#/", "")).query)


def test_an_unconfigured_provider_is_off():
    assert client.get("/auth/google/start").status_code == 404
    assert client.get("/auth/nope/callback").status_code == 404


def test_the_page_can_ask_which_providers_are_set_up(google):
    got = client.get("/auth/providers").json()
    assert (got["google"], got["facebook"]) == (True, False)


def test_start_sends_the_browser_to_google(google):
    browser, query = begin()
    assert query["redirect_uri"] == [f"{settings.fhir_base_url}/auth/google/callback"]
    assert query["state"][0] == browser.cookies["cnr_oauth"]


def test_an_answer_for_another_browser_is_refused(google):
    _, query = begin()
    stranger = TestClient(app, follow_redirects=False)
    response = stranger.get(f"/auth/google/callback?code=c&state={query['state'][0]}")
    assert "expired" in landed(response)["error"][0]


def test_an_unverified_address_is_refused(google):
    google["email_verified"] = False
    browser, query = begin()
    response = browser.get(f"/auth/google/callback?code=c&state={query['state'][0]}")
    assert "verified email" in landed(response)["error"][0]


@pytest.mark.skipif(not DATABASE, reason="TEST_DATABASE_URL is not set")
def test_signing_in_with_google(google, monkeypatch):
    with psycopg.connect(DATABASE, autocommit=True) as conn:
        conn.execute((ROOT / "infra" / "sql" / "accounts.sql").read_text())
        conn.execute("truncate public.cnr_users cascade")
    monkeypatch.setattr(settings, "database_url", DATABASE)
    browser, query = begin()
    response = browser.get(f"/auth/google/callback?code=c&state={query['state'][0]}")
    code = landed(response)["code"][0]
    made = client.post("/auth/exchange", json={"code": code})
    assert made.json()["user"] == {"email": "social@example.test"}
    assert client.post("/auth/exchange", json={"code": code}).status_code == 400  # one use
    session = {"Authorization": f"Bearer {made.json()['token']}"}
    assert client.get("/auth/user", headers=session).status_code == 200
