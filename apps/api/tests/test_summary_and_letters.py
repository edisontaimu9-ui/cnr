"""The summary emails, and the welcome and new-key emails, against the old API's."""

import datetime
import io
import json
import os
import urllib.error
from pathlib import Path

import psycopg
import pytest
import redis
from conftest import REAL_CHECK
from fastapi.testclient import TestClient

from cnr_api import worker
from cnr_api.accounts import letters, mail
from cnr_api.ai import providers
from cnr_api.auth import gate, keys, limits, policy
from cnr_api.core import health, summary
from cnr_api.core.config import settings
from cnr_api.main import app

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "summary.json").read_text("utf-8"))
DATABASE = os.environ.get("TEST_DATABASE_URL")
SQL = Path(__file__).parents[3] / "infra" / "sql"
client = TestClient(app)


class Valkey:
    def __init__(self):
        self.data = {}

    def get(self, key):
        return self.data.get(key)

    def set(self, key, value, ex=None, nx=False):
        if nx and key in self.data:
            return None
        self.data[key] = value
        return True

    def incr(self, key):
        self.data[key] = self.data.get(key, 0) + 1
        return self.data[key]

    def expire(self, key, seconds):
        pass


@pytest.fixture(autouse=True)
def outside(monkeypatch):
    """A made-up mail account, no model, and no way out. Returns the emails sent."""
    sent, store = [], Valkey()
    monkeypatch.setattr(limits, "client", lambda: store)
    monkeypatch.setattr(summary, "_sent", set())
    for name in ("gmail_client_id", "gmail_client_secret", "gmail_refresh_token"):
        monkeypatch.setattr(settings, name, "made-up")
    monkeypatch.setattr(settings, "gmail_sender", "registry@made-up.example")
    monkeypatch.setattr(settings, "summary_email_to", "owner@made-up.example")
    monkeypatch.setattr(settings, "groq_api_key", "")
    monkeypatch.setattr(mail, "send", lambda *args: sent.append(args) or True)
    return sent


def model_says(monkeypatch, reply):
    asked = []

    def chat(messages, **options):
        asked.append(json.dumps(messages))
        if isinstance(reply, Exception):
            raise reply
        return reply, "stop"

    monkeypatch.setattr(settings, "groq_api_key", "made-up")
    monkeypatch.setattr(providers, "chat", chat)
    return asked


# ── the summary, as before ──────────────────────────────────────────────────

def test_periods_match_the_old_api():
    for period, last, want in FIXTURE["windows"]:
        assert summary.window(period, datetime.date.fromisoformat(last)) == want
    for now, want in FIXTURE["due"]:
        found = summary.due(datetime.datetime.fromisoformat(now))
        assert [{"period": p, "lastDay": str(d)} for p, d in found] == want, now


@pytest.mark.parametrize("number", range(len(FIXTURE["figures"])))
def test_summary_matches_the_old_api(number):
    case = FIXTURE["figures"][number]
    data = case["data"]
    if case["usage"] is not None:
        assert summary.usage_figures(case["usage"]) == data["usage"]
        assert summary.health_figures(case["checks"], data["window"]) == data["health"]
    assert summary.facts(data) == case["facts"]
    assert summary.notes(data) == case["rules"]
    assert summary.subject(data) == case["subject"]
    written = {"headline": "A calm period.", "highlights": ["One thing here"], "concerns": [],
               "actions": [], "source": "groq"}
    for noted, want in ((case["rules"], case["text"]), (written, case["ai_text"])):
        assert summary.text(data, noted) == want.replace("API Worker.", "API.")


def test_model_replies_are_checked_as_before():
    figures = json.dumps({"calls": 1200, "rate": 2.5, "top": "/foods/:id"}, separators=(",", ":"))
    for reply, want in FIXTURE["openings"]:
        assert summary.opening(reply, figures) == want, reply
    for reply, want in FIXTURE["words"]:
        assert letters.wording(reply) == want, reply


def test_services_that_are_not_set_up_are_not_failures():
    row = {"status": "healthy", "services": {"cohere": {"status": "configured"},
                                             "groq": {"status": "not_configured"}}}
    assert summary.health_figures([row], summary.window("daily", summary.today()))[
        "services_with_failures"] == []


def test_the_model_writes_the_opening_or_the_rules_do(monkeypatch):
    data = FIXTURE["figures"][0]["data"]
    model_says(monkeypatch, '{"headline": "A calm and quiet day overall"}')
    assert summary.insights(data)["source"] == "groq"
    for reply in ('{"headline": "Calls grew by 987654321 today"}', providers.Failed("down")):
        model_says(monkeypatch, reply)
        assert summary.insights(data)["source"] == "rules"


# ── sending it ──────────────────────────────────────────────────────────────

MONDAY = datetime.datetime(2027, 1, 4, 6, 5, tzinfo=summary.MALAWI)


def test_each_summary_goes_once(monkeypatch, outside):
    works, tried = [False, True, True], []
    monkeypatch.setattr(summary, "send", lambda *args: tried.append(args) or works.pop(0))
    for _ in range(3):  # the daily one fails first, and is tried again
        summary.send_due(MONDAY)
    assert [t[0] for t in tried] == ["daily", "weekly", "daily"]
    summary._sent.clear()  # a restarted worker remembers from Valkey
    summary.send_due(MONDAY)
    summary.send_due(MONDAY + datetime.timedelta(hours=1))
    assert len(tried) == 3


def test_nothing_goes_without_an_address(monkeypatch):
    monkeypatch.setattr(settings, "summary_email_to", "")
    monkeypatch.setattr(summary, "send", lambda *args: pytest.fail("sent"))
    summary.send_due(MONDAY)
    assert client.post("/admin/summary?send=true").status_code == 400


def test_the_worker_carries_on_after_a_failure(monkeypatch):
    done = []

    def stop(seconds):
        assert 0 < seconds <= 300
        raise KeyboardInterrupt

    def broken():
        raise RuntimeError("made-up")

    monkeypatch.setattr(health, "probe", broken)
    broken.__name__ = "probe"
    monkeypatch.setattr(summary, "send_due", lambda: done.append(1))
    monkeypatch.setattr(worker.time, "sleep", stop)
    with pytest.raises(KeyboardInterrupt):
        worker.watch()
    assert done == [1]


@pytest.mark.parametrize("day", ["x", "2027-02-30", "20270101", "0001-01-01"])
def test_bad_days_are_refused(day):
    assert client.get(f"/admin/summary?day={day}").status_code == 400


def test_only_the_root_key_sees_it(monkeypatch):
    monkeypatch.setattr(gate, "check", REAL_CHECK)
    assert "summary" in policy.ADMIN_AREAS
    for role in ("consumer", "reviewer", "admin"):
        monkeypatch.setattr(gate, "resolve", lambda token, role=role: keys.Caller("x", role, 5))
        monkeypatch.setattr(gate, "tell", lambda *args: None)
        for method in ("GET", "POST"):
            got = client.request(method, "/admin/summary", headers={"Authorization": "Bearer x"})
            assert got.status_code == 401, (role, method)


@pytest.fixture
def database(monkeypatch):
    if not DATABASE:
        pytest.skip("TEST_DATABASE_URL is not set")
    monkeypatch.setattr(settings, "database_url", DATABASE)
    with psycopg.connect(DATABASE, autocommit=True) as conn:
        conn.execute("drop table if exists request_log, route_usage, health_checks, "
                     "upstream_failures, api_keys, rag_ingest_jobs, packaged_foods, "
                     "surveillance_records cascade")
        for name in ("monitoring.sql", "api_keys.sql", "rag_jobs.sql"):
            conn.execute((SQL / name).read_text("utf-8"))
        yield conn


def test_figures_come_from_the_tables(database, outside):
    database.execute("""
        insert into route_usage (day, method, route, calls, errors, total_ms, ms_le_50) values
          ('2027-01-03', 'GET', '/foods/:id', 10, 1, 200, 10), ('2027-01-02', 'GET', '/log', 5, 0, 50, 5),
          ('2027-01-04', 'GET', '/log', 99, 0, 50, 5);
        insert into request_log (at, method, route, status, duration_ms, kind) values
          ('2027-01-02T21:59:59Z', 'GET', '/early', 500, 1, 'error'),
          ('2027-01-02T22:00:00Z', 'GET', '/log', 500, 1, 'both'),
          ('2027-01-03T21:59:59Z', 'GET', '/log', 500, 1, 'error'),
          ('2027-01-03T22:00:00Z', 'GET', '/late', 500, 1, 'error');
        insert into health_checks (at, status, services) values
          ('2027-01-03T10:00:00Z', 'degraded', '{"groq": {"status": "error"}}'),
          ('2027-01-03T10:05:00Z', 'healthy', '{"groq": {"status": "ok"}}');
        insert into upstream_failures values ('2027-01-03', 'groq', 4);
        insert into api_keys (key_hash, label, role, created_at) values
          ('a', 'x', 'consumer', '2027-01-03T10:00:00Z'), ('b', 'y', 'admin', '2026-01-03T10:00:00Z');
        insert into rag_ingest_jobs (file_path, file_name, source, status, created_at) values
          ('a', 'a', 'a', 'failed', '2027-01-03T10:00:00Z')""")
    body = client.get("/admin/summary?day=2027-01-03").json()["data"]
    data = body["data"]
    assert (data["usage"]["calls"], data["previous_usage"]["calls"]) == (10, 5)
    assert data["failed_requests"] == {"errors": 2, "slow": 1,
                                       "top": [{"route": "/log (500)", "count": 2}]}
    assert (data["health"]["incidents"], data["health"]["uptime_pct"]) == (1, 50)
    assert data["upstream_failures"] == [{"service": "groq", "failures": 4}]
    assert data["keys"] == {"active": 2, "created": 1, "created_by_role": {"consumer": 1},
                            "revoked": 0}
    assert data["ingest"] == {"total": 1, "by_status": {"failed": 1}}
    assert data["packaged_pending_review"] is None and data["surveillance_records"] is None
    assert "Calls: 10 (+100% vs previous period)" in body["text"]

    assert client.post("/admin/summary").status_code == 400
    sent = client.post("/admin/summary?period=weekly&day=2027-01-03&send=true")
    assert sent.json()["data"]["period"] == "weekly"
    assert outside[0][0] == "owner@made-up.example" and "15 calls" in outside[0][1]


# ── the welcome and new-key emails ──────────────────────────────────────────

def test_bodies_match_the_old_api(monkeypatch):
    monkeypatch.setattr(settings, "docs_url", "https://docs.test/")
    monkeypatch.setattr(settings, "account_url", "")
    words = {"greeting": "Hi,", "opening": "Opening.", "closing": "Bye now ok."}
    for kind, info, want in FIXTURE["letters"]:
        assert letters.body(kind, words, **info) == want


def test_a_letter_goes_once_and_keeps_secrets(monkeypatch, outside):
    asked = model_says(monkeypatch, "not usable")
    for _ in range(2):
        letters.send("key_created", 5, "dev@made-up.example", "my app", "cnr_12345678")
    assert len(outside) == 1 and "Starts with: cnr_12345678..." in outside[0][2]
    assert "my app" in asked[0]
    assert "made-up.example" not in asked[0] and "cnr_1234" not in asked[0]


def test_letters_stop_at_the_daily_limit(monkeypatch, outside):
    monkeypatch.setattr(settings, "email_max_per_day", 2)
    for user in range(4):
        letters.send("welcome", user, "dev@made-up.example")
    assert len(outside) == 2


def test_letters_go_without_valkey(monkeypatch, outside):
    def down():
        raise redis.ConnectionError("down")

    monkeypatch.setattr(limits, "client", down)
    assert letters.send("welcome", 1, "dev@made-up.example")


def test_a_refused_email_is_told(monkeypatch):
    monkeypatch.undo()
    told = []

    def refuse(*args):
        raise urllib.error.HTTPError("https://x.test", 400, "Bad", {}, io.BytesIO(b""))

    monkeypatch.setattr(mail, "_post", refuse)
    monkeypatch.setattr(mail, "notify", lambda *args: told.append(args))
    assert mail.send("a@made-up.example", "s", "secret link", "welcome") is False
    assert told[0][1] == {"kind": "welcome", "reason": "Gmail sign-in: HTTP 400"}
