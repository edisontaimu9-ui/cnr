"""The old API's history figures and alerts, on made-up checks, then the checks themselves."""

import copy
import json
import os
import re
import time
from pathlib import Path

import psycopg
import pytest
import redis
from conftest import REAL_HEALTH
from fastapi.testclient import TestClient

from cnr_api.ai import providers
from cnr_api.auth import limits
from cnr_api.core import checks, health, notify, trouble
from cnr_api.core.config import settings
from cnr_api.main import app

client = TestClient(app)
FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "health.json").read_text("utf-8"))
DATABASE = os.environ.get("TEST_DATABASE_URL")
SCHEMA = Path(__file__).parents[3] / "infra" / "sql" / "monitoring.sql"


class Valkey:
    def __init__(self):
        self.data, self.down = {}, False

    def _up(self):
        if self.down:
            raise redis.ConnectionError("down")

    def get(self, key):
        self._up()
        return self.data.get(key)

    def set(self, key, value, ex=None):
        self._up()
        self.data[key] = value

    def incr(self, key):
        self._up()
        self.data[key] = self.data.get(key, 0) + 1
        return self.data[key]

    def expire(self, key, seconds):
        self._up()


@pytest.fixture(autouse=True)
def valkey(monkeypatch):
    store = Valkey()
    monkeypatch.setattr(limits, "client", lambda: store)
    monkeypatch.setattr(health, "current", REAL_HEALTH)
    monkeypatch.setattr(health, "_memory", {})
    monkeypatch.setattr(health, "_waiting", [])
    for name in ("telegram_bot_token", "telegram_chat_id", "alert_webhook_url", "groq_api_key",
                 "cohere_api_key"):
        monkeypatch.setattr(settings, name, "")
    return store


@pytest.fixture
def telegram(monkeypatch):
    sent = []
    monkeypatch.setattr(settings, "telegram_bot_token", "made-up")
    monkeypatch.setattr(settings, "telegram_chat_id", "1")
    monkeypatch.setattr(notify, "send", lambda text: sent.append(text) or True)
    return sent


# ── the same figures and alerts ─────────────────────────────────────────────

@pytest.mark.parametrize("number", range(len(FIXTURE["history"])))
def test_history_matches_the_old_api(monkeypatch, number):
    # The old API counted these as it was the only kind it had
    monkeypatch.setattr(health, "REQUIRED", ("supabase", "cohere", "groq"))
    case = FIXTURE["history"][number]
    assert health.summary(case["rows"], case["hours"], case["now"]) == case["out"]


@pytest.mark.parametrize("number", range(len(FIXTURE["alerts"])))
def test_alerts_match_the_old_api(monkeypatch, valkey, number):
    case, posts, works = FIXTURE["alerts"][number], [], True
    monkeypatch.setattr(settings, "alert_webhook_url", "https://hooks.test/x")
    monkeypatch.setattr(settings, "alert_confirm_checks", case["confirm"])
    monkeypatch.setattr(health, "post", lambda url, body: posts.append(body) or works)
    for i, step in enumerate(case["steps"]):
        posts.clear()
        works = step["works"]
        if i % 7 == 3:
            health._memory.clear()  # a restarted worker carries on from Valkey
        valkey.down = i % 7 == 5  # and a running one from memory
        assert health.alert_if_changed(step["row"]) == step["alerted"], i
        assert posts == step["posts"], i


def test_api_errors_are_grouped_as_before(monkeypatch, telegram):
    for case in FIXTURE["errors"]:
        telegram.clear()
        monkeypatch.setattr(trouble.time, "time", lambda t=case["t"]: 1_800_000_000 + t)
        trouble.api_error("GET", "/foods/12", 500, "r1")

        def undated(texts):
            return [re.sub(r"\n.*CAT\n", "\n", text) for text in texts]

        assert undated(telegram) == undated(case["posts"]), case["t"]


# ── the checks ──────────────────────────────────────────────────────────────

@pytest.fixture
def working(monkeypatch):
    for name in ("database", "valkey", "api", "groq"):
        monkeypatch.setattr(health, name, lambda: None)
    monkeypatch.setattr(health, "store", lambda row: None)


def test_health_says_healthy(working, monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "made-up")
    first = client.get("/health")
    assert first.status_code == 200 and first.json()["status"] == "healthy"
    assert first.json()["services"]["worker"] == {"status": "not_seen"}
    health.probe()
    services = client.get("/health").json()["services"]
    assert services["worker"] == {"status": "ok"} and services["groq"]["status"] == "ok"
    assert services["cohere"] == {"status": "not_configured"}


def test_health_says_what_is_wrong(working, monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "made-up")
    monkeypatch.setattr(health, "groq", lambda: "HTTP 401")
    health.probe()
    response = client.get("/health")
    assert (response.status_code, response.json()["status"]) == (503, "degraded")
    assert response.json()["services"]["groq"]["detail"] == "HTTP 401"


def test_health_answers_when_valkey_is_down(working, monkeypatch, valkey):
    valkey.down = True
    monkeypatch.setattr(health, "valkey", lambda: "No answer")
    assert client.get("/health").status_code == 503


def test_ping_reasons():
    assert health.ping("http://127.0.0.1:1/") == "No answer"
    assert health.ping("not a url") == "No answer"


def test_an_outage_is_told_and_then_its_end(working, monkeypatch, telegram, valkey):
    health.probe()
    monkeypatch.setattr(health, "valkey", lambda: "No answer")
    valkey.down = True  # the alert must not depend on what is broken
    health.probe()
    assert telegram == []
    health.probe()
    health.probe()
    assert len(telegram) == 1 and "valkey (No answer)" in telegram[0]
    valkey.down = False
    monkeypatch.setattr(health, "valkey", lambda: None)
    health.probe()
    health.probe()
    assert len(telegram) == 2 and "System recovered" in telegram[1]


def test_failed_calls_outside_are_told_once(monkeypatch, telegram):
    monkeypatch.setattr(trouble.threading, "Thread", lambda target, args, daemon: type(
        "Now", (), {"start": lambda self: target(*args)})())
    monkeypatch.setattr(providers.urllib.request, "urlopen", lambda *args, **kwargs: (
        _ for _ in ()).throw(OSError("unreachable")))
    for _ in range(3):
        with pytest.raises(providers.Failed):
            providers.embed("made up")
    assert len(telegram) == 1 and "cohere" in telegram[0]
    trouble.upstream_failed("https://elsewhere.test/x", "HTTP 500")
    assert len(telegram) == 1


def test_a_crash_is_told(monkeypatch, telegram):
    def crash():
        raise RuntimeError("made-up crash")

    monkeypatch.setattr(health, "current", crash)
    quiet = TestClient(app, raise_server_exceptions=False)
    assert quiet.get("/health").status_code == 500 and telegram == []
    monkeypatch.setattr(app.router, "routes", list(app.router.routes))
    app.get("/made-up-crash")(crash)
    assert quiet.get("/made-up-crash").status_code == 500
    assert len(telegram) == 1 and "API error" in telegram[0]


# ── stored checks ───────────────────────────────────────────────────────────

@pytest.fixture
def database(monkeypatch):
    if not DATABASE:
        pytest.skip("TEST_DATABASE_URL is not set")
    with psycopg.connect(DATABASE, autocommit=True) as conn:
        conn.execute("drop table if exists health_checks, upstream_failures")
        conn.execute(SCHEMA.read_text("utf-8"))
        monkeypatch.setattr(settings, "database_url", DATABASE)
        yield conn


def test_checks_wait_for_the_database_and_are_shown(database, monkeypatch):
    rows = copy.deepcopy(FIXTURE["history"][2]["rows"])
    now = time.time()
    for i, row in enumerate(rows * 2):
        at = health.datetime.datetime.fromtimestamp(now - 60 * i, health.datetime.UTC)
        if i == 0:
            monkeypatch.setattr(settings, "database_url", "postgresql://nobody@127.0.0.1:1/none")
        else:
            monkeypatch.setattr(settings, "database_url", DATABASE)
        health.store({"duration_ms": 1, **row, "at": health.text_time(at)})
        assert len(health._waiting) == (1 if i == 0 else 0)
    data = client.get("/admin/health-history?hours=1").json()["data"]
    assert data["available"] and data["totals"]["checks"] == len(rows) * 2
    database.execute("drop table health_checks")
    assert client.get("/admin/health-history").json()["data"]["available"] is False


def test_failures_outside_are_counted(database, monkeypatch):
    monkeypatch.setattr(settings, "request_log_store", True)
    for _ in range(2):
        trouble._upstream("groq", "HTTP 429")
    assert database.execute("select service, failures from upstream_failures").fetchall() == [
        ("groq", 2)]


def test_ready(monkeypatch):
    monkeypatch.setattr(checks, "database_ok", lambda: True)
    monkeypatch.setattr(checks, "cache_ok", lambda: True)
    assert client.get("/ready").status_code == 200


def test_not_ready_when_database_is_down(monkeypatch):
    monkeypatch.setattr(checks, "database_ok", lambda: False)
    monkeypatch.setattr(checks, "cache_ok", lambda: True)
    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json() == {"database": False, "cache": True}
