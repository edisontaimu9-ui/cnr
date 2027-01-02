"""/batch and the admin monitor figures against the old API's, then the stored counts."""

import json
import os
import time
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from cnr_api import worker
from cnr_api.accounts import store
from cnr_api.auth import admin_views, gate, key_notices, limits
from cnr_api.auth.alerts import route_pattern
from cnr_api.core import batch, monitoring
from cnr_api.core.config import settings
from cnr_api.main import app

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "admin_and_batch.json").read_text("utf-8"))
DATABASE = os.environ.get("TEST_DATABASE_URL")
SQL = Path(__file__).parents[3] / "infra" / "sql"
client = TestClient(app)


# ── the same figures ────────────────────────────────────────────────────────

def test_figures_match_the_old_api():
    assert monitoring.summarised(FIXTURE["log"]) == FIXTURE["log_summary"]
    days = [f"2027-01-0{n}" for n in range(1, 6)]
    assert monitoring.usage_summary(FIXTURE["usage"], days) == FIXTURE["usage_summary"]
    for counts, want in FIXTURE["p95"]:
        assert monitoring.p95(counts) == ((want["p95_ms"], want["over_cap"]) if want
                                          else (None, False))
    shown = admin_views.latest(FIXTURE["keys"], FIXTURE["reviews"], [], 30)
    assert shown["events"] == FIXTURE["events"]


def test_what_is_logged_matches_the_old_api():
    for status, ms, want in FIXTURE["rows"]:
        row = monitoring.log_row("r", "GET", "/foods/:id", status, ms)
        assert row == (want and tuple(want[k] for k in (
            "request_id", "method", "route", "status", "duration_ms", "kind")))
    for method, path, want in FIXTURE["counted"]:
        assert monitoring.counted(method, path) is want, path
    for path, want in FIXTURE["patterns"]:
        assert route_pattern(path) == want


@pytest.mark.parametrize("path,status,name", [
    ("/foods/12", 200, "/foods/:id"), ("/foods/12", 404, "/foods/:id"),
    ("/foods/wp-login.php", 404, "/foods/:other"), ("/.env", 401, "/:unknown"),
    ("/wp-admin/x/y", 401, "/:unknown"), ("/foods/a/b/c/d/e/f", 401, "/foods/:other/:other/:other"),
    ("/sports/energy", 400, "/sports/energy")])
def test_scanners_cannot_fill_the_table(path, status, name):
    assert monitoring.route_name(path, status, {"foods", "sports"}) == name


# ── batch ───────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("number", range(len(FIXTURE["batch"])))
def test_batch_matches_the_old_api(monkeypatch, number):
    monkeypatch.setattr(gate, "check", lambda request: setattr(
        request.state, "caller", type("Root", (), {"is_root": True})()))
    monkeypatch.setattr(settings, "groq_api_key", "")
    case = FIXTURE["batch"][number]
    sent = b"{" if case["sent"] == "nope" else json.dumps(case["sent"]).encode()
    response = client.post("/batch", content=sent)
    got, want = response.json(), case["body"]
    for body in (got, want):
        body.get("meta", {}).pop("duration_ms", None)
    assert (response.status_code, got) == (case["status"], want)


def test_each_batched_request_passes_the_gate(monkeypatch):
    seen = []

    def check(request):
        seen.append((request.url.path, request.headers.get("authorization"),
                     gate.client_ip(request), request.headers.get("cookie")))
        if request.url.path == "/ingredients/parse":
            raise gate.Refusal(429, "Slow down", headers={"Retry-After": "9"})

    monkeypatch.setattr(gate, "check", check)
    body = client.post("/batch", headers={
        "Authorization": "Bearer made-up", "X-Forwarded-For": "10.0.0.9", "Cookie": "a=b"}, json={
        "requests": [{"method": "POST", "path": "/ingredients/parse", "body": {}},
                     {"path": "/health"}, {"path": "/nowhere"}]}).json()
    assert [r["status"] for r in body["data"]] == [429, 200, 404]
    assert sorted(seen[1:]) == [(path, "Bearer made-up", "10.0.0.9", None) for path in (
        "/health", "/ingredients/parse", "/nowhere")]


@pytest.mark.parametrize("path,says", [
    ("//evil.example/foods", "Invalid `path`"), ("/%62atch", "nested"), ("//batch", "Invalid"),
    ("/batch/", "nested"), ("/%ff", "Invalid `path`"), ("/a\ud800", "Invalid `path`")])
def test_odd_batch_paths_are_refused(path, says):
    body = client.post("/batch", content=json.dumps({"requests": [{"path": path}]})).json()
    assert body["data"][0]["status"] == 400
    assert says in body["data"][0]["body"]["message"]


def test_one_crash_does_not_stop_the_batch(monkeypatch):
    real = batch.call

    async def call(request, method, path, *rest):
        if path == "/ready":
            raise RuntimeError("made-up crash")
        return await real(request, method, path, *rest)

    monkeypatch.setattr(batch, "call", call)
    body = client.post("/batch", json={"requests": [{"path": "/ready"}, {"path": "/health"}]})
    assert [r["status"] for r in body.json()["data"]] == [500, 200]


# ── stored counts and the admin pages ───────────────────────────────────────

@pytest.fixture
def database(monkeypatch):
    if not DATABASE:
        pytest.skip("TEST_DATABASE_URL is not set")
    monkeypatch.setattr(settings, "database_url", DATABASE)
    monkeypatch.setattr(settings, "request_log_store", True)
    monkeypatch.setattr(limits, "daily_usage", lambda ids, days: {i: [0] * len(days) for i in ids})
    with psycopg.connect(DATABASE, autocommit=True) as conn:
        conn.execute("drop table if exists request_log, route_usage, packaged_foods, "
                     "rag_ingest_jobs, api_keys cascade")
        for name in ("monitoring.sql", "monitoring.sql", "accounts.sql", "api_keys.sql"):
            conn.execute((SQL / name).read_text("utf-8"))
        yield conn


def test_requests_are_counted(database):
    with TestClient(app) as running:  # a batched request is counted just after the answer
        running.get("/health")
        running.get("/log/summary")  # a 400
        running.get("/no-such-thing")
        running.post("/batch", json={"requests": [{"path": "/log/summary"}]})
        for _ in range(100):
            if database.execute("select sum(calls) from route_usage").fetchone()[0] == 4:
                break
            time.sleep(0.05)
    used = client.get("/admin/usage?days=3").json()["data"]
    assert used["available"] and len(used["daily"]) == 3
    assert {(t["method"], t["route"]): (t["calls"], t["errors"]) for t in used["top"]} == {
        ("GET", "/log/summary"): (2, 2), ("GET", "/:unknown"): (1, 0), ("POST", "/batch"): (1, 0)}
    assert used["totals"]["p95_ms"] is not None
    seen = client.get("/admin/monitoring").json()["data"]
    assert seen["totals"]["failed"] == 2 and seen["truncated"] is False
    assert seen["recent"][0]["route"] == "/log/summary"


def test_counting_never_breaks_an_answer(monkeypatch):
    monkeypatch.setattr(settings, "request_log_store", True)
    monkeypatch.setattr(settings, "database_url", "postgresql://nobody@127.0.0.1:1/none")
    assert client.get("/log/summary").status_code == 400


def test_pages_survive_missing_tables(database):
    database.execute("drop table request_log, route_usage")
    data = client.get("/admin/overview").json()["data"]
    assert data["packaged_review"] == {"pending": None, "approved": None, "rejected": None}
    assert data["api_keys"]["total"] == 0
    assert next(t for t in data["registry"] if t["table"] == "packaged_foods")["count"] is None
    assert client.get("/admin/usage").json()["data"]["available"] is False
    assert client.get("/admin/monitoring?hours=9999").json()["data"]["window_hours"] == 168
    assert client.get("/admin/activity").json()["data"]["sources"] == {
        "api_keys": True, "packaged_reviews": False, "food_changes": False}


def test_overview_and_activity(database):
    database.execute(
        "create table packaged_foods (id int, product_name text, brand text, barcode text, "
        "status text, reviewed_at timestamptz, reviewed_by text, rejection_reason text);"
        "insert into packaged_foods values (1, 'Oats', null, '1', 'approved', now(), 'ann', null),"
        " (2, 'Milk', null, '2', 'pending', null, null, null)")
    database.execute("insert into api_keys (key_hash, label, role, created_at, revoked_at) values "
                     "('h', 'ops', 'admin', now() - interval '9 days', now() - interval '1 hour')")
    data = client.get("/admin/overview").json()["data"]
    assert data["packaged_review"] == {"pending": 1, "approved": 1, "rejected": 0}
    events = client.get("/admin/activity?limit=2").json()["data"]["events"]
    assert [e["type"] for e in events] == ["packaged_approved", "key_revoked"]


def test_old_counts_are_removed(database, monkeypatch):
    database.execute("insert into request_log (at, method, route, status, duration_ms, kind) "
                     "values (now() - interval '31 days', 'GET', '/a', 500, 1, 'error'), "
                     "(now(), 'GET', '/b', 500, 1, 'error')")
    worker.clean_up()
    assert database.execute("select route from request_log").fetchall() == [("/b",)]
    database.execute("drop table request_log")
    worker.clean_up()  # logged, not raised


# ── Telegram ────────────────────────────────────────────────────────────────

def test_keys_and_sign_ups_are_announced(database, monkeypatch):
    told = []
    monkeypatch.setattr(key_notices, "notify", lambda *args: told.append(args))
    database.execute("delete from cnr_users where email = 'made@up.example'")
    link = store.new_link(database, store.account_for(database, "made@up.example")["id"])
    sent = {"token": link, "password": "made-up-password"}
    token = client.post("/auth/set-password", json=sent).json()["token"]
    mine = {"Authorization": f"Bearer {token}"}
    made = [client.post("/developer/keys", json={"label": f"app {n}"}, headers=mine).json()
            for n in (1, 2)]
    client.delete(f"/developer/keys/{made[0]['data']['id']}", headers=mine)
    admin = client.post("/admin/keys", json={"label": "ops", "role": "reviewer"}).json()
    client.delete(f"/admin/keys/{admin['data']['id']}")
    assert [t[0] for t in told] == ["user.signup", "key.created", "user.new", "key.created",
                                    "key.revoked", "key.created", "key.revoked"]
    shown = json.dumps([t[:2] for t in told])
    for secret in (made[0]["key"], made[0]["data"]["key_prefix"], "made@up", admin["key"]):
        assert secret not in shown
    told.clear()
    with psycopg.connect(DATABASE, autocommit=True) as conn:  # a later reset is not a sign-up
        conn.execute("update cnr_users set confirmed_at = now() - interval '1 day'")
        link = store.new_link(conn, store.account_for(conn, "made@up.example")["id"])
    assert client.post("/auth/set-password", json={**sent, "token": link}).status_code == 200
    assert told == []
