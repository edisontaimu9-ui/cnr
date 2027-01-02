"""The gateway's own answers, replayed. Rows are kept when TEST_DATABASE_URL is set."""

import json
import os
from pathlib import Path

import psycopg
import pytest
from conftest import REAL_CHECK
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from cnr_api import website
from cnr_api.auth import gate, keys, limits, scope
from cnr_api.core.config import settings
from cnr_api.foods import notices
from cnr_api.main import app

HERE = Path(__file__).parent
CASES = json.loads((HERE / "fixtures" / "website.json").read_text("utf-8"))
SCHEMA = HERE.parents[2] / "infra" / "sql" / "nutrimind.sql"
DATABASE = os.environ.get("TEST_DATABASE_URL")
GOOD = {"fid": "abcd1234", "rating": "up", "question": "Made-up question?", "answer": "Yes."}
client = TestClient(app)


@pytest.fixture(autouse=True)
def real_gate(monkeypatch):
    monkeypatch.setattr(gate, "check", REAL_CHECK)
    monkeypatch.setattr(settings, "admin_api_key", "root-secret")
    monkeypatch.setattr(limits, "retry_after", lambda bucket, limit: None)


@pytest.fixture
def database(monkeypatch):
    if not DATABASE:
        pytest.skip("TEST_DATABASE_URL is not set")
    monkeypatch.setattr(settings, "database_url", DATABASE)
    with psycopg.connect(DATABASE, autocommit=True) as conn:
        conn.execute("drop table if exists nutrimind_feedback cascade")
        for _ in range(2):
            conn.execute(SCHEMA.read_text("utf-8"))
        yield conn


def send(route, raw, **more):
    return client.post(f"/p/{route}", content=raw, **more)


@pytest.mark.parametrize("case", CASES, ids=lambda c: f"{c['route']} {c['status']}")
def test_what_gets_through_is_what_the_gateway_let_through(case, monkeypatch):
    got = []

    def took(caller, body):
        got.append((caller, body))
        return {"status": "success"}

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, query, row):
            got.append((None, row))

    monkeypatch.setattr(website, "ask", took)
    monkeypatch.setattr(website, "write", took)
    monkeypatch.setattr(website.packaged, "add", lambda body: took(website.CALLER, body))
    monkeypatch.setattr(website.scan, "scan", lambda body: took(website.CALLER, body))
    monkeypatch.setattr(psycopg, "connect", lambda *args, **more: Connection())
    response = send(case["route"], case["raw"])
    assert response.status_code == case["status"]
    assert [body for _, body in got] == ([case["sent"]] if case["sent"] else [])
    assert all(caller in (None, website.CALLER) for caller, _ in got)


@pytest.mark.parametrize(("route", "module", "work"), [
    ("submit", "packaged", "add"), ("scan", "scan", "scan")])
def test_a_visitor_sees_how_it_went_and_not_the_row(route, module, work, monkeypatch):
    row = {"id": 4, "product_name": "Made-up", "reviewed_by": "someone@example.org"}
    sent = {"barcode": "5901234123457", "product_name": "Made-up", "energy_kcal": 1,
            "images": ["data:image/png;base64,AAAA"]}
    told, answers = [], [
        {"status": "success", "message": "Thanks", "needs_review": True, "data": row},
        JSONResponse({"status": "success", "message": "There already", "data": row}, 409)]
    monkeypatch.setattr(getattr(website, module), work, lambda body: answers.pop(0))
    monkeypatch.setattr(notices, "notify", lambda *args: told.append(args[0]))
    first, second = (send(f"packaged/{route}", json.dumps(sent)) for _ in range(2))
    assert first.json() == {"status": "success", "message": "Thanks", "needs_review": True}
    assert (second.status_code, second.json()) == (
        409, {"status": "success", "message": "There already"})
    assert told == ["food.submitted"]
    trap = send(f"packaged/{route}", json.dumps(sent | {"website": "http://spam.example"}))
    assert trap.json() == website.THANKS  # and nothing was added: no answers are left


def test_the_numbers_leave_out_what_cannot_be_read(monkeypatch):
    class Connection:
        def execute(self, query, *args):
            raise psycopg.OperationalError("no such table")

    monkeypatch.setattr(website, "size", lambda conn, table: {"foods": 5, "renal_foods": 0}.get(
        table, 2) if table != "who_hc_velocity" else Connection().execute(""))
    monkeypatch.setattr(website, "with_database", lambda work: work(Connection()))
    monkeypatch.setattr(website.cache, "get", lambda *args: None)
    monkeypatch.setattr(website.cache, "put", lambda *args: None)
    found = client.get("/p/numbers").json()["data"]
    assert found.pop("life_stages") > 10
    assert found == {"foods": 5, "glycaemic": 2, "exchange": 2, "formulas": 2, "interactions": 2}


@pytest.mark.parametrize("path", ["foods/lookup?q=", "foods?cursor=x", "foods/compare"])
def test_some_of_the_apis_own_routes_work_without_a_key(path):
    direct = client.get(f"/{path}", headers={"Authorization": "Bearer root-secret"})
    forwarded = client.get(f"/p/{path}")
    assert client.get(f"/{path}").status_code == 401
    assert (forwarded.status_code, forwarded.json()) == (400, direct.json())


def test_a_key_changes_nothing(monkeypatch):
    """Nobody becomes somebody else here, even with the root key."""
    seen = []
    monkeypatch.setattr(website, "ask", lambda caller, body: seen.append(caller) or {})
    send("rag/ask", '{"query": "q"}', headers={"Authorization": "Bearer root-secret"})
    assert seen == [website.CALLER]
    assert scope.owner(website.CALLER) == "u:website"


@pytest.mark.parametrize(("method", "path"), [
    ("GET", "/p"), ("GET", "/p/rag/ask"), ("POST", "/p/rag/ingest"), ("POST", "/p//rag/ask/x"),
    ("DELETE", "/p/feedback"), ("POST", "/p/admin/keys"), ("GET", "/p/admin/feedback")])
def test_only_what_is_listed(method, path):
    assert client.request(method, path, json={}).status_code == 403


def test_one_visitor_and_everybody_are_limited(monkeypatch):
    asked, full = [], "everybody"

    def retry_after(bucket, limit):
        asked.append((bucket, limit))
        return 9 if bucket.startswith(full) else None

    monkeypatch.setattr(limits, "retry_after", retry_after)
    monkeypatch.setattr(website, "ask", lambda *args: pytest.fail("it was asked"))
    refused = send("rag/ask", '{"query": "q"}', headers={"X-Forwarded-For": "192.0.2.1"})
    assert (refused.status_code, refused.headers["Retry-After"]) == (429, "9")
    assert asked == [("ip:192.0.2.1:p/rag/ask", 15), ("everybody:p/rag/ask", 45)]


def test_only_an_admin_reads_it(monkeypatch):
    assert client.get("/admin/feedback").status_code == 401
    monkeypatch.setattr(gate, "resolve", lambda token: keys.Caller("rev", "admin", 9))
    assert client.get("/admin/feedback", headers={"Authorization": "Bearer x"}).status_code == 401


def test_the_last_word_counts(database):
    for change in ({}, {"rating": "down", "reason": "unclear"},  # a changed mind
                   {"fid": "efgh5678"}, {"fid": "efgh5678", "rating": "none"},  # taken back
                   {"fid": "ijkl9012", "question": "Nul\x00 \ud83c\udf3d?"}):
        assert send("feedback", json.dumps(GOOD | change)).status_code == 201

    def read(query=""):
        return client.get(f"/admin/feedback{query}",
                          headers={"Authorization": "Bearer root-secret"}).json()["data"]

    data = read()
    assert (data["up"], data["down"], data["reasons"]) == (1, 1, {"unclear": 1})
    assert [(r["fid"], r["question"]) for r in data["ratings"]] == [
        ("ijkl9012", "Nul \U0001f33d?"), ("abcd1234", "Made-up question?")]
    assert [r["rating"] for r in read("?rating=down")["ratings"]] == ["down"]
    assert [r["fid"] for r in read("?limit=1&offset=1")["ratings"]] == ["abcd1234"]
    assert database.execute("select count(*) from nutrimind_feedback").fetchone() == (5,)
