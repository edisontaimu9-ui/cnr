import json
from pathlib import Path
from types import SimpleNamespace

import psycopg
import pytest
import redis
from conftest import REAL_CHECK
from fastapi.testclient import TestClient

from cnr_api.auth import gate, keys, limits, policy, routes
from cnr_api.core.config import settings
from cnr_api.main import app

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "auth_policy.json").read_text())
ROOT = {"Authorization": "Bearer root-secret"}
client = TestClient(app)


class Counter:
    """The little of Valkey the limiter uses."""

    def __init__(self):
        self.counts, self.queued = {}, []

    def pipeline(self):
        return self

    def incr(self, key):
        self.queued.append(key)

    def expire(self, key, seconds):
        pass

    def execute(self):
        key = self.queued.pop(0)
        self.counts[key] = self.counts.get(key, 0) + 1
        return [self.counts[key], True]


@pytest.fixture(autouse=True)
def real_gate(monkeypatch):
    monkeypatch.setattr(gate, "check", REAL_CHECK)
    monkeypatch.setattr(settings, "admin_api_key", "root-secret")
    store = Counter()
    monkeypatch.setattr(limits, "client", lambda: store)
    stored = {
        "cnr_consumer": keys.Caller("app", "consumer", 7),
        "cnr_reviewer": keys.Caller("rev", "reviewer", 8),
        "cnr_admin": keys.Caller("ops", "admin", 9),
    }
    monkeypatch.setattr(keys, "find", lambda conn, token: stored.get(token))

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(psycopg, "connect", lambda *args, **kwargs: Connection())
    return store


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_policy_matches_the_old_api():
    for resource, method, param, action, auth, limit, role in FIXTURE["rows"]:
        got = policy.route_policy(resource, method, param, action)
        assert (got.auth, got.limit, got.role) == (auth, limit, role), (resource, method, param)


def test_fhir_access_matches_the_old_api():
    for who, method, param, action, want in FIXTURE["fhir"]:
        caller = who and keys.Caller("x", who["role"], 1, who.get("isRoot", False),
                                     keys.parse_scopes(who.get("scopes")))
        got = policy.fhir_refusal(method, param, action, caller)
        assert (list(got) if got else None) == want, (who, method, param, action)


def test_a_key_is_required():
    refused = client.get("/meal-plan/reference")
    assert refused.status_code == 401
    assert refused.json()["code"] == "api_key_required"
    assert client.get("/meal-plan/reference", headers=bearer("wrong")).status_code == 401
    for token in ("root-secret", "cnr_consumer"):
        assert client.get("/meal-plan/reference", headers=bearer(token)).status_code == 200


def test_open_routes_need_no_key():
    assert client.get("/health").status_code == 200
    assert client.get("/fhir/ConceptMap/growth-metric-to-loinc").status_code == 200


def test_fhir_refusals_are_operation_outcomes():
    refused = client.post("/fhir/$validate", json={})
    assert refused.status_code == 401
    assert refused.json()["resourceType"] == "OperationOutcome"
    assert client.get("/fhir/Questionnaire/x", headers=bearer("bad")).status_code == 404


def test_no_root_key_refuses_every_key(monkeypatch):
    monkeypatch.setattr(settings, "admin_api_key", "")
    for token in ("root-secret", "cnr_consumer", ""):
        assert client.get("/meal-plan/reference", headers=bearer(token)).status_code == 401


def test_only_the_root_key_manages_keys(monkeypatch):
    monkeypatch.setattr(routes, "with_database", lambda function, *args: [])
    for token in ("cnr_consumer", "cnr_reviewer", "cnr_admin"):
        assert client.get("/admin/keys", headers=bearer(token)).status_code == 401
    assert client.get("/admin/keys", headers=ROOT).status_code == 200


def test_making_and_revoking_keys(monkeypatch):
    made = []

    def database(function, *args):
        made.append((function, args))
        if function is keys.create:
            return "cnr_raw", {"id": 1, "label": args[0]}
        return {"id": args[0]}

    monkeypatch.setattr(routes, "with_database", database)
    for body in ({}, {"label": "x"}, {"label": "x", "role": "root"},
                 {"label": "x", "role": "admin", "fhir_scopes": "everything"}):
        assert client.post("/admin/keys", json=body, headers=ROOT).status_code == 400
    assert not made
    created = client.post("/admin/keys", json={"label": "Reviewer", "role": "reviewer"},
                          headers=ROOT)
    assert created.json()["key"] == "cnr_raw"
    assert client.delete("/admin/keys/1", headers=ROOT).status_code == 200
    assert client.delete("/admin/keys/abc", headers=ROOT).status_code == 404


def test_a_database_failure_is_not_a_bad_key(monkeypatch):
    def down(*args, **kwargs):
        raise psycopg.OperationalError("down")

    monkeypatch.setattr(psycopg, "connect", down)
    assert client.get("/meal-plan/reference", headers=bearer("cnr_x")).status_code == 503
    assert client.get("/meal-plan/reference", headers=ROOT).status_code == 200


def test_rate_limits(real_gate, monkeypatch):
    # Counts start again each minute, so the minute must not turn over during the test
    monkeypatch.setattr(limits, "time", SimpleNamespace(time=lambda: 1_000_000_010))

    def statuses(token, times):
        return [client.get("/meal-plan/reference", headers=bearer(token)).status_code
                for _ in range(times)]

    assert statuses("root-secret", 61)[-2:] == [200, 429]  # 60 a minute, by address
    assert statuses("cnr_consumer", 181)[-2:] == [200, 429]  # three times that, by key
    refused = client.get("/meal-plan/reference", headers=ROOT)
    assert 0 < int(refused.headers["Retry-After"]) <= 60


def test_requests_pass_if_valkey_is_down(monkeypatch):
    def down():
        raise redis.ConnectionError("down")

    monkeypatch.setattr(limits, "client", down)
    assert client.get("/meal-plan/reference", headers=ROOT).status_code == 200
