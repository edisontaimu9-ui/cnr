"""The old API's answers and what it asked Groq and Cohere, with made-up rows and replies."""

import contextlib
import json
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from cnr_api.ai import ask, cache, prompts, providers, registry, store
from cnr_api.auth import scope
from cnr_api.core.config import settings
from cnr_api.foods.store import Store
from cnr_api.main import app

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "rag_ask.json").read_text("utf-8"))
TABLES, CHUNKS = FIXTURE["tables"], FIXTURE["chunks"]
MEMORY = {"id": 1, "content": "Likes testfish", "kind": "fact", "similarity": 0.8}
client = TestClient(app)


def select(conn, table, where, values, limit, order=""):
    rows, column = TABLES[table], where.split()[0]
    if "ilike" in where:
        rows = [r for r in rows
                if values[0].strip("%").lower() in (r.get(column) or "").lower()]
    elif " = %s" in where:
        rows = [r for r in rows if r.get(column) == values[0]]
    if "approved" in where:
        rows = [r for r in rows if r["status"] == "approved"]
    return rows[:limit]


def fuzzy(self, term, limit, min_similarity, category):
    return [r for r in TABLES["foods"] if r["id"] == {"cassva": 7, "testrise": 8}.get(
        (term or "").split()[-1].lower())]


@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    monkeypatch.setattr(cache, "get", lambda *args: None)
    monkeypatch.setattr(cache, "put", lambda *args: None)
    monkeypatch.setattr(scope, "owner", lambda caller: "root")
    monkeypatch.setattr(providers, "post", unreachable)
    monkeypatch.setattr(ask, "database", contextlib.nullcontext)
    monkeypatch.setattr(registry, "select", select)
    monkeypatch.setattr(Store, "fuzzy", fuzzy)
    monkeypatch.setattr(store, "search_chunks", lambda *args: CHUNKS)
    monkeypatch.setattr(store, "search_memory", lambda *args: [MEMORY])


def unreachable(*args):
    raise providers.Failed("no network in tests")


def replay(monkeypatch, case):
    """Answer each call to Groq or Cohere as recorded, if it asks what the old API asked."""
    calls = list(case["calls"])

    def post(url, key, body, timeout=30):
        if not key:
            raise providers.Failed("no key")
        call = calls.pop(0)
        sent = json.loads(json.dumps(body).replace(
            json.dumps(prompts.ANSWER), json.dumps("<<ANSWER>>")))
        assert (url, sent) == (call["url"], call["body"])
        if call.get("status", 200) != 200:
            reply = call["reply"]
            raise providers.Failed(
                reply.get("message") or reply.get("error", {}).get("message") or call["status"])
        return call["reply"]

    monkeypatch.setattr(settings, "groq_api_key", "made-up" if case["groq"] else "")
    monkeypatch.setattr(settings, "cohere_api_key", "made-up")
    monkeypatch.setattr(settings, "groq_text_model", "")
    monkeypatch.setattr(providers, "post", post)
    if not case["cohere"]:
        monkeypatch.setattr(providers, "embed", lambda *args: [0.1, 0.2])
        monkeypatch.setattr(settings, "cohere_api_key", "")
        calls = [c for c in calls if "embed" not in c["url"]]
    monkeypatch.setattr(store, "search_chunks", lambda *args: CHUNKS if case["chunks"] else [])
    return calls


@pytest.mark.parametrize("number", range(len(FIXTURE["cases"])))
def test_matches_the_old_api(monkeypatch, number):
    case = FIXTURE["cases"][number]
    left = replay(monkeypatch, case)
    response = client.post("/rag/ask", json=case["sent"])
    assert (response.status_code, response.json()) == (case["status"], case["body"])
    assert not left


def test_the_answer_prompt_is_unchanged():
    assert prompts.ANSWER == FIXTURE["answer_prompt"]


def keyed(monkeypatch, *replies):
    """Both keys set, no reranking, and these replies from the language model."""
    replies = [("{}", "stop"), *replies]
    monkeypatch.setattr(settings, "groq_api_key", "made-up")
    monkeypatch.setattr(settings, "cohere_api_key", "")
    monkeypatch.setattr(providers, "embed", lambda *args: [0.1, 0.2])
    monkeypatch.setattr(providers, "chat", lambda *args, **kwargs: replies.pop(0))


def test_a_cut_off_answer_keeps_its_spaces(monkeypatch):
    keyed(monkeypatch, ("Take 20 ", "length"), ("150 g\n", "stop"))
    assert client.post("/rag/ask", json={"query": "testfish"}).json()["data"][
        "answer"] == "Take 20 150 g"


@pytest.mark.parametrize("sent,reply,kept", [
    ({}, "An answer", True), ({}, "", False), ({"session_id": "a"}, "An answer", False)])
def test_what_is_cached(monkeypatch, sent, reply, kept):
    put = []
    keyed(monkeypatch, (reply, "stop"))
    monkeypatch.setattr(cache, "put", lambda prefix, *args: put.append(prefix))
    client.post("/rag/ask", json={"query": "testfish", **sent})
    assert ("askcache" in put) is kept


def test_a_cached_answer_is_served(monkeypatch):
    monkeypatch.setattr(cache, "get", lambda prefix, parts:
                        {"answer": "Kept"} if prefix == "askcache" else None)
    assert client.post("/rag/ask", json={"query": " testfish "}).json() == {
        "status": "success", "query": "testfish", "context": "both", "cache": "HIT",
        "data": {"answer": "Kept"}}


def test_memory_is_used_when_the_search_was_cached(monkeypatch):
    keyed(monkeypatch, ("ok", "stop"))
    monkeypatch.setattr(cache, "get", lambda prefix, parts:
                        CHUNKS if prefix == "asksemcache" else None)
    sources = client.post("/rag/ask", json={"query": "testfish", "session_id": "a"}).json()[
        "data"]["sources"]
    assert "session_memory" in [s["source"] for s in sources]


def test_one_unreadable_source_does_not_stop_the_rest(monkeypatch):
    def broken(conn, table, *args, **kwargs):
        if table == "packaged_foods":
            raise psycopg.errors.UndefinedTable("gone")
        return select(conn, table, *args, **kwargs)

    keyed(monkeypatch, ("ok", "stop"))
    monkeypatch.setattr(registry, "select", broken)
    sources = client.post("/rag/ask", json={"query": "testfish"}).json()["data"]["sources"]
    assert "malawi_fct" in [s["source"] for s in sources]


def test_broken_text_is_repaired():
    response = client.post("/rag/ask", content=b'{"query": "testfish \\ud800"}')
    assert response.json()["query"] == "testfish \ufffd"
