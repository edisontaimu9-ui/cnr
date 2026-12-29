"""Alerts and key usage, compared with the old code's answers on made-up input."""

import json
from pathlib import Path

import pytest
from conftest import REAL_CHECK
from fastapi.testclient import TestClient

from cnr_api.auth import alerts, gate, keys, limits, routes
from cnr_api.core import notify
from cnr_api.core.config import settings
from cnr_api.main import app

DATA = json.loads((Path(__file__).parent / "fixtures/security_alerts.json").read_text())


class Store:
    """The few Valkey commands the alerts use. Expiry is not simulated."""

    def __init__(self):
        self.data, self.queued = {}, []

    def pipeline(self):
        return self

    def set(self, key, value, ex=None, nx=False):
        def run():
            if not (nx and key in self.data):
                self.data[key] = value
        return self._queue(run) if nx else run()

    def incr(self, key):
        def run():
            self.data[key] = int(self.data.get(key, 0)) + 1
            return self.data[key]
        return run() if key.startswith("notify:cap") else self._queue(run)

    def ttl(self, key):
        return self._queue(lambda: 600)

    def get(self, key):
        return self.data.get(key)

    def expire(self, key, seconds):
        pass

    def _queue(self, run):
        self.queued.append(run)

    def execute(self):
        results, self.queued = [run() for run in self.queued], []
        return results


@pytest.fixture
def sent(monkeypatch):
    messages, store = [], Store()
    monkeypatch.setattr(gate, "check", REAL_CHECK)
    monkeypatch.setattr(limits, "client", lambda: store)
    monkeypatch.setattr(notify, "send", lambda text: messages.append(text) or True)
    monkeypatch.setattr(settings, "telegram_bot_token", "made-up")
    monkeypatch.setattr(settings, "telegram_chat_id", "1")
    return messages


@pytest.mark.parametrize(("value", "expected"), DATA["scrubs"])
def test_scrub(value, expected):
    assert notify.scrub(value) == expected


@pytest.mark.parametrize("case", DATA["messages"])
def test_message(case):
    assert notify.message(case["type"], case["fields"], case["at"]) == case["text"]


def test_client_tag_and_route_pattern(monkeypatch):
    monkeypatch.setattr(settings, "admin_api_key", "made-up-root")
    for ip, tag in DATA["tags"]:
        assert alerts.client_tag(ip) == tag
    for path, pattern in DATA["routes"]:
        assert alerts.route_pattern(path) == pattern


def test_key_overview_matches_the_old_one():
    case = DATA["overview"]
    days = [f"2026-01-0{n}" for n in range(1, 8)]
    usage = {int(k): v for k, v in case["usage"].items()}
    result = routes.key_overview(case["rows"], days, lambda ids, _: {i: usage[i] for i in ids})
    result["usage_daily"] = [day["count"] for day in result["usage_daily"]]
    assert result == case["expected"]


def test_alerts_once_after_ten_bad_keys(sent, monkeypatch):
    monkeypatch.setattr(gate, "resolve", lambda token: None)
    client = TestClient(app)
    for _ in range(12):
        client.get("/admin/keys", headers={"Authorization": "Bearer wrong"})
    assert len(sent) == 1
    assert "Repeated failed authentication" in sent[0] and "GET /admin/keys" in sent[0]
    assert "wrong" not in sent[0]


def test_alerts_when_a_key_is_refused_an_admin_route(sent, monkeypatch):
    monkeypatch.setattr(gate, "resolve", lambda token: keys.Caller("Reviewer", "reviewer", 3))
    client = TestClient(app)
    for _ in range(2):
        assert client.get("/admin/overview",
                          headers={"Authorization": "Bearer x"}).status_code == 401
    assert len(sent) == 1 and "Admin route denied" in sent[0]


def test_nothing_is_sent_when_telegram_is_not_set(sent, monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "")
    assert not notify.notify("security.admin_denied", {"route": "GET /x"})
    assert sent == []
