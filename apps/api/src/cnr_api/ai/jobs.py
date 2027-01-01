"""The ingestion queue, and the work of turning one document into chunks.

The queue is the rag_ingest_jobs table. Taking a job sets run_after ten minutes ahead, so if the
worker dies the job is taken again. A job is tried three times.
"""

import logging
import time

from psycopg.types.json import Jsonb

from cnr_api.ai import chunking, extract, files, providers, store
from cnr_api.fhir.routes import database

log = logging.getLogger(__name__)
MAX_TRIES = 3
LEASE = "interval '10 minutes'"
STALE = "interval '10 minutes'"
EMBED_BATCH = 96
MIN_TEXT = 200
ROW = "to_jsonb(j) - 'run_after' - 'tries'"
TABLE = "public.rag_ingest_jobs"


class Gone(Exception):
    """The job was dismissed, queued again or taken over while it was being worked on."""


def one(sql, values=()):
    with database() as conn:
        row = conn.execute(sql, values).fetchone()
    return row[0] if row else None


# ── the queue ───────────────────────────────────────────────────────────────

def create(file_path, file_name, source, context, replace):
    return one(
        f"insert into {TABLE} as j (file_path, file_name, source, context, replace, run_after) "
        f"values (%s, %s, %s, %s, %s, now()) returning {ROW}",
        (file_path, file_name, source, context, replace))


def get(job_id):
    return one(f"select {ROW} from {TABLE} j where id = %s", (job_id,))


def waiting_for(file_path):
    return one(f"select id::text from {TABLE} where file_path = %s "
               "and status in ('queued', 'processing') limit 1", (file_path,))


def listing(status, limit, offset):
    where, values = ("where status = %s", [status]) if status else ("", [])
    with database() as conn:
        total = conn.execute(f"select count(*) from {TABLE} {where}", values).fetchone()[0]
        rows = conn.execute(f"select {ROW} from {TABLE} j {where} order by created_at desc, id "
                            "limit %s offset %s", [*values, limit, offset]).fetchall()
    return [row[0] for row in rows], total


def queue_again(job_id):
    return one(f"update {TABLE} set status = 'queued', error = null, tries = 0, "
               "run_after = now(), updated_at = now() where id = %s returning id::text", (job_id,))


def dismiss(job_id):
    """The job's last status, or None if it may still be running."""
    return one(f"delete from {TABLE} where id = %s and not (status in ('queued', 'processing') "
               f"and updated_at > now() - {STALE}) returning status", (job_id,))


def take():
    """The next job, marked as processing, or None."""
    with database() as conn:
        conn.execute(
            f"update {TABLE} set status = 'failed', run_after = null, updated_at = now(), "
            "error = 'The worker stopped while processing this file, three times' "
            "where run_after <= now() and tries >= %s", (MAX_TRIES,))
        row = conn.execute(
            f"update {TABLE} j set status = 'processing', error = null, attempts = attempts + 1, "
            f"tries = tries + 1, updated_at = now(), run_after = now() + {LEASE} where id = ("
            f"select id from {TABLE} where run_after <= now() order by run_after "
            "limit 1 for update skip locked) returning to_jsonb(j)").fetchone()
    return row[0] if row else None


MINE = "id = %s and attempts = %s and status = 'processing'"


def keep(job):
    """Say the job is still being worked on."""
    if not one(f"update {TABLE} set updated_at = now(), run_after = now() + {LEASE} "
               f"where {MINE} returning true", (job["id"], job["attempts"])):
        raise Gone


def give_back(job):
    """Let the job be taken again at once, without counting this try."""
    one(f"update {TABLE} set status = 'queued', tries = tries - 1, updated_at = now(), "
        f"run_after = now() where {MINE} returning true", (job["id"], job["attempts"]))


def fail(job, message, permanent):
    """Until its last try a failed job waits 30 or 60 seconds and runs again."""
    wait = None if permanent or job["tries"] >= MAX_TRIES else 30 * job["tries"]
    one(f"update {TABLE} set status = 'failed', error = %s, updated_at = now(), "
        f"run_after = now() + %s * interval '1 second' where {MINE} returning true",
        (message.replace("\x00", "")[:500], wait, job["id"], job["attempts"]))


def finish(job, rows):
    """Swap the old chunks for the new ones and close the job, all or nothing."""
    with database() as conn, conn.transaction():
        if not conn.execute(f"select 1 from {TABLE} where {MINE} for update",
                            (job["id"], job["attempts"])).fetchone():
            raise Gone
        conn.execute("delete from rag_knowledge_base where metadata->>'job_id' = %s", (job["id"],))
        if job["replace"]:
            conn.execute("delete from rag_knowledge_base where source = %s", (job["source"],))
        with conn.cursor() as cursor:
            cursor.executemany(
                "insert into rag_knowledge_base (content, embedding, source, context, metadata) "
                "values (%s, %s::vector, %s, %s, %s)",
                [(content, store.vector(embedding), job["source"], job["context"], Jsonb(about))
                 for content, embedding, about in rows])
        conn.execute(f"update {TABLE} set status = 'done', chunk_count = %s, error = null, "
                     "run_after = null, updated_at = now() where id = %s", (len(rows), job["id"]))


# ── the work ────────────────────────────────────────────────────────────────

def embedded(texts):
    """Embeddings for up to 96 texts, waiting out rate limits and brief failures."""
    for attempt in range(1, 5):
        try:
            return providers.embed_many(texts)
        except providers.Failed as failure:
            if attempt == 4 or not failure.passing:
                raise
            time.sleep(2 * attempt)


def about(job, chunk, number, total):
    pages = {"page": chunk["page"]} if chunk["page"] else {}
    if chunk["page_end"] and chunk["page_end"] != chunk["page"]:
        pages["page_end"] = chunk["page_end"]
    return {"doc": job["source"], "type": chunk["type"], "heading": chunk["heading"], **pages,
            "chunk": number, "of": total, "job_id": job["id"], "file": job["file_name"],
            "ingest": "auto"}


def ingest(job):
    """Read, chunk and embed the document, then save it. Returns the number of chunks."""
    text = extract.text_of(job["file_name"], files.read(job["file_path"]))
    if len(text.strip()) < MIN_TEXT:
        raise extract.Unreadable("Almost no text extracted \u2014 likely a scanned/image-only "
                                 "file. Use manual ingest (OCR) for this one.")
    chunks = chunking.without_bibliography(chunking.chunks(text))
    if not chunks:
        raise extract.Unreadable("No chunks produced from extracted text")
    rows = []
    for start in range(0, len(chunks), EMBED_BATCH):
        keep(job)
        batch = chunks[start:start + EMBED_BATCH]
        for chunk, embedding in zip(batch, embedded([c["content"] for c in batch]), strict=True):
            rows.append((chunk["content"], embedding,
                         about(job, chunk, len(rows) + 1, len(chunks))))
    finish(job, rows)
    return len(rows)


def run(job):
    try:
        log.info("job %s: %d chunks", job["id"], ingest(job))
    except Gone:
        log.info("job %s was dismissed or queued again", job["id"])
    except SystemExit:
        give_back(job)
        raise
    except (extract.Unreadable, providers.Failed, OSError) as error:
        log.warning("job %s failed: %s", job["id"], error)
        fail(job, str(error), isinstance(error, extract.Unreadable))
    except Exception as error:
        log.exception("job %s failed", job["id"])
        fail(job, str(error) or type(error).__name__, False)
