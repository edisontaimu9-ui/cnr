"""The old API's answers, with a made-up database and made-up Cohere replies."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.ai import cache, providers, routes, store
from cnr_api.auth import scope
from cnr_api.core.config import settings
from cnr_api.main import app

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "rag_memory.json").read_text("utf-8"))
CHUNK = {"id": 1, "content": "Made-up chunk", "source": "Made-up book", "context": "both",
         "metadata": {}, "similarity": 0.5}
MEMORY = {"id": 2, "content": "Made-up fact", "kind": "fact",
          "created_at": "2027-01-01T00:00:00+00:00", "similarity": 0.5}
client = TestClient(app)


@pytest.fixture(autouse=True)
def fakes(monkeypatch):
    monkeypatch.setattr(providers, "embed", lambda *args: [0.1, 0.2])
    monkeypatch.setattr(cache, "get", lambda *args: None)
    monkeypatch.setattr(cache, "put", lambda *args: None)
    monkeypatch.setattr(scope, "owner", lambda caller: "root")
    monkeypatch.setattr(store, "add_chunk", lambda content, embedding, source, context, metadata: [
        {"content": content, "embedding": "[0.1,0.2]", "source": source, "context": context,
         "metadata": metadata}])
    monkeypatch.setattr(store, "delete_source", lambda source: 2)
    monkeypatch.setattr(store, "search_chunks", lambda *args: [CHUNK])
    monkeypatch.setattr(store, "add_memory", lambda session, label, content, kind, embedding: [
        {"session_id": session, "patient_label": label, "content": content, "kind": kind,
         "embedding": "[0.1,0.2]", "consolidated": False, "id": 3}])
    monkeypatch.setattr(store, "search_memory", lambda *args: [MEMORY])
    monkeypatch.setattr(store, "open_facts", lambda session: [])


def test_answers_match_the_old_api():
    for case in FIXTURE:
        response = client.request(case["method"], case["path"], json=case["sent"])
        assert (response.status_code, response.json()) == (case["status"], case["body"]), case



def test_consolidation_marks_the_facts(monkeypatch):
    facts = [{"id": i, "content": f"fact {i}", "patient_label": None} for i in range(6)]
    marked, prompts = [], []
    monkeypatch.setattr(settings, "groq_api_key", "made-up")
    monkeypatch.setattr(store, "open_facts", lambda session: facts)
    monkeypatch.setattr(providers, "complete", lambda prompt: prompts.append(prompt) or "Summary")
    monkeypatch.setattr(store, "add_memory", lambda *args: [{"id": 9}])
    monkeypatch.setattr(store, "mark_consolidated", marked.extend)
    assert routes.consolidate_session("root:a") == (9, None)
    assert marked == list(range(6))
    assert "- fact 0\n- fact 1" in prompts[0]
