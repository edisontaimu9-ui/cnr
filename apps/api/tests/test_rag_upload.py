"""The old API's upload, enqueue, jobs and webhook answers, then the queue on a real database."""

import io
import json
import os
import re
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from cnr_api import worker
from cnr_api.ai import extract, files, jobs, providers, routes, store
from cnr_api.core.config import settings
from cnr_api.main import app

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "rag_upload.json").read_text("utf-8"))
DATABASE = os.environ.get("TEST_DATABASE_URL")
SQL = Path(__file__).parents[3] / "infra" / "sql"
client = TestClient(app)


@pytest.fixture(autouse=True)
def folder(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "rag_files_dir", str(tmp_path / "rag"))
    monkeypatch.setattr(settings, "ingest_webhook_secret", "s3cret")
    return tmp_path / "rag"


# ── the same answers ────────────────────────────────────────────────────────

def without_random(value):
    text = re.sub(r"api/\d{4}-\d\d/[0-9a-f-]{36}-", "api/MONTH/ID-", json.dumps(value))
    return json.loads(text)


@pytest.mark.parametrize("number", range(len(FIXTURE)))
def test_matches_the_old_api(monkeypatch, number):
    case, made = FIXTURE[number], []
    rows = case["jobs"]
    first = rows[0] if rows else None

    def create(path, name, source, context, replace):
        row = {"file_path": path, "file_name": name, "source": source, "context": context,
               "replace": replace}
        made.append(row)
        old = {"id": "d5456d45-1111-4222-8333-444455556666", "status": "queued",
               "chunk_count": None, "error": None, "attempts": 0}
        return old | row | dict.fromkeys(("created_at", "updated_at"), "2020-01-01T00:00:00+00:00")

    def listing(status, limit, offset):
        found = [r for r in rows if status in (None, r["status"])]
        return found, len(found)

    def dismiss(job_id):
        running = first["status"] in ("queued", "processing") and first["updated_at"] > "2090"
        return None if running else first["status"]

    monkeypatch.setattr(jobs, "create", create)
    monkeypatch.setattr(jobs, "listing", listing)
    monkeypatch.setattr(jobs, "dismiss", dismiss)
    monkeypatch.setattr(jobs, "get", lambda job_id: first)
    monkeypatch.setattr(jobs, "queue_again", lambda job_id: first and first["id"])
    monkeypatch.setattr(jobs, "waiting_for", lambda path: first and first["id"])
    monkeypatch.setattr(files, "exists", lambda name: True)
    form = case.get("form")
    sent = {"json": case["json"]} if "json" in case else {}
    if form:
        file = form.get("file")
        sent = {"data": form["fields"], "files": {"file": (
            file["name"], file["text"].encode())} if file else {"other": (None, "x")}}
    response = client.request(case["method"], case["path"], headers=case.get("headers"), **sent)
    assert response.status_code == case["status"]
    assert without_random(response.json()) == without_random(case["body"])
    assert without_random(made) == without_random([case["made"]] if case["made"] else [])


def test_the_upload_is_stored(monkeypatch, folder):
    monkeypatch.setattr(jobs, "create", lambda path, *args: {"id": "1", "file_path": path})
    path = client.post("/rag/upload", files={"file": ("a.txt", b"made up")}).json()["data"][
        "file_path"]
    assert (folder / path).read_bytes() == b"made up"


def test_a_failed_insert_leaves_no_file(monkeypatch, folder):
    def broken(*args):
        raise psycopg.OperationalError("gone")

    monkeypatch.setattr(jobs, "create", broken)
    assert client.post("/rag/upload", files={"file": ("a.txt", b"x")}).status_code == 500
    assert not [p for p in folder.rglob("*") if p.is_file()]


def test_a_large_file_is_refused(monkeypatch):
    def pieces():
        for _ in range(27):
            yield b"x" * 1024 * 1024

    head = b'--b\r\nContent-Disposition: form-data; name="file"; filename="a.txt"\r\n\r\n'
    kind = {"Content-Type": "multipart/form-data; boundary=b"}
    whole = head + b"".join(pieces()) + b"\r\n--b--\r\n"
    for content in (whole, (part for part in (head, *pieces(), b"\r\n--b--\r\n"))):
        response = client.post("/rag/upload", content=content, headers=kind)  # also unannounced
        assert response.status_code == 413 and "too large" in response.json()["message"]
    just_over = io.BytesIO(b"x" * (25 * 1024 * 1024 + 1))
    response = client.post("/rag/upload", files={"file": ("a.txt", just_over)})
    assert (response.status_code, response.json()["message"]) == (
        413, "File too large (max 25 MB)")


@pytest.mark.parametrize("name", ["../secret.txt", "/etc/secret.txt", "a/../../secret.txt",
                                  "missing.txt", "a\x00.txt"])
def test_a_path_outside_the_folder_is_refused(folder, name):
    folder.mkdir()
    (folder.parent / "secret.txt").write_text("x")
    assert client.post("/rag/enqueue", json={"path": name, "source": "s"}).status_code == 404
    response = client.post("/rag/webhook", json={"bucket": "rag-uploads", "name": name},
                           headers={"x-webhook-secret": "s3cret"})
    assert response.status_code == 404
    with pytest.raises(FileNotFoundError):
        files.read(name)


def test_a_link_out_of_the_folder_is_refused(folder):
    folder.mkdir()
    (folder.parent / "secret.txt").write_text("x")
    (folder / "link.txt").symlink_to(folder.parent / "secret.txt")
    assert not files.exists("link.txt")


def test_the_webhook_is_off_without_a_secret(monkeypatch):
    monkeypatch.setattr(settings, "ingest_webhook_secret", "")
    assert client.post("/rag/webhook", json={}).status_code == 503


# ── the worker ──────────────────────────────────────────────────────────────

def test_embedding_waits_out_a_rate_limit(monkeypatch):
    waits, replies = [], [True, True, [[1]]]

    def embed(texts):
        reply = replies.pop(0)
        if reply is True:
            raise providers.Failed("slow down", passing=True)
        return reply

    monkeypatch.setattr(providers, "embed_many", embed)
    monkeypatch.setattr(jobs.time, "sleep", waits.append)
    assert jobs.embedded(["a"]) == [[1]]
    assert waits == [2, 4]


def test_embedding_does_not_repeat_a_refusal(monkeypatch):
    def embed(texts):
        raise providers.Failed("bad key")

    monkeypatch.setattr(providers, "embed_many", embed)
    with pytest.raises(providers.Failed, match="bad key"):
        jobs.embedded(["a"])


def test_memory_is_condensed_once_an_hour(monkeypatch):
    done = []
    monkeypatch.setattr(jobs, "take", lambda: None)
    monkeypatch.setattr(store, "sessions_to_consolidate", lambda least: ["a", "b", "c"])

    def condense(session):
        done.append(session)
        if session == "b":
            raise RuntimeError("one bad session")
        return 1, None

    monkeypatch.setattr(routes, "consolidate_session", condense)
    now, _ = worker.step(None)
    assert worker.step(now) == (now, False)
    assert done == ["a", "b", "c"]


@pytest.fixture
def database(monkeypatch):
    if not DATABASE:
        pytest.skip("TEST_DATABASE_URL is not set")
    monkeypatch.setattr(settings, "database_url", DATABASE)
    with psycopg.connect(DATABASE, autocommit=True) as conn:
        try:
            conn.execute("create extension if not exists vector")
        except psycopg.Error:
            pytest.skip("this database has no pgvector")
        conn.execute("drop table if exists rag_ingest_jobs, rag_knowledge_base, assistant_memory "
                     "cascade")
        for _ in range(2):
            for name in ("rag_jobs.sql", "rag_memory.sql"):
                conn.execute((SQL / name).read_text("utf-8"))
        monkeypatch.setattr(providers, "embed_many",
                            lambda texts: [[0.5] * 1024 for _ in texts])
        yield conn


def upload(text, **fields):
    return client.post("/rag/upload", data=fields, files={"file": ("a.md", text.encode())}).json()[
        "data"]["id"]


LONG = "# Feeding\n\n" + "Give made-up porridge twice daily. " * 60


def sources(conn):
    return conn.execute("select source, count(*) from rag_knowledge_base group by 1 order by 1"
                        ).fetchall()


def test_a_document_becomes_chunks(database):
    job_id = upload(LONG, source="Book", context="clinical")
    assert worker.step(worker.hour())[1]
    job = client.get(f"/rag/jobs/{job_id}").json()["data"]
    assert (job["status"], job["chunk_count"], job["attempts"]) == ("done", 2, 1)
    assert "run_after" not in job and "tries" not in job
    about, context = database.execute(
        "select metadata, context from rag_knowledge_base order by id limit 1").fetchone()
    assert context == "clinical"
    assert about == {"doc": "Book", "type": "text", "heading": "Feeding", "chunk": 1, "of": 2,
                     "job_id": job_id, "file": "a.md", "ingest": "auto"}
    assert jobs.take() is None


def test_replace_swaps_and_a_repeat_does_not_double(database):
    upload(LONG, source="Book")
    worker.step(worker.hour())
    job_id = upload(LONG, source="Book", replace="true")
    worker.step(worker.hour())
    assert sources(database) == [("Book", 2)]
    client.post("/rag/enqueue", json={"job_id": job_id})
    worker.step(worker.hour())
    assert sources(database) == [("Book", 2)]


def test_old_chunks_stay_when_the_new_file_fails(database, monkeypatch):
    upload(LONG, source="Book")
    worker.step(worker.hour())
    job_id = upload(LONG, source="Book", replace="true")

    def broken(texts):
        raise providers.Failed("quota used up")

    monkeypatch.setattr(providers, "embed_many", broken)
    for attempt in range(1, 4):
        job = jobs.take()
        assert job["tries"] == attempt
        jobs.run(job)
        assert jobs.take() is None  # it waits before the next try
        database.execute("update rag_ingest_jobs set run_after = now() where run_after > now()")
    assert jobs.take() is None
    job = client.get(f"/rag/jobs/{job_id}").json()["data"]
    assert (job["status"], job["error"]) == ("failed", "quota used up")
    assert sources(database) == [("Book", 2)]


def test_a_scanned_file_is_not_tried_again(database):
    job_id = upload("short")
    jobs.run(jobs.take())
    assert database.execute("select status, run_after from rag_ingest_jobs where id = %s",
                            (job_id,)).fetchone() == ("failed", None)


def test_a_job_dismissed_midway_adds_nothing(database, monkeypatch):
    upload(LONG)
    job = jobs.take()

    def text_of(name, data):
        database.execute("delete from rag_ingest_jobs")
        return LONG

    monkeypatch.setattr(extract, "text_of", text_of)
    jobs.run(job)
    with pytest.raises(jobs.Gone):
        jobs.finish(job, [])
    assert sources(database) == []


def test_a_running_job_cannot_be_dismissed(database):
    job_id = upload(LONG)
    jobs.take()
    assert client.delete(f"/rag/jobs/{job_id}").status_code == 409
    database.execute("update rag_ingest_jobs set updated_at = now() - interval '11 minutes'")
    assert client.delete(f"/rag/jobs/{job_id}").status_code == 200
    assert client.get("/rag/jobs").json()["total"] == 0


def test_a_stopped_worker_gives_the_job_back(database, monkeypatch):
    upload(LONG)

    def stop(*args):
        raise SystemExit

    monkeypatch.setattr(extract, "text_of", stop)
    with pytest.raises(SystemExit):
        jobs.run(jobs.take())
    assert jobs.take()["tries"] == 1


def test_a_worker_that_keeps_dying_ends_the_job(database):
    job_id = upload(LONG)
    for _ in range(3):
        assert jobs.take()
        assert jobs.take() is None
        database.execute("update rag_ingest_jobs set run_after = now()")
    assert jobs.take() is None
    assert "three times" in client.get(f"/rag/jobs/{job_id}").json()["data"]["error"]
