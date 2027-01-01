"""/rag/ingest, /retrieve, /source and /memory/write, /recall, /consolidate."""

import logging

import psycopg
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from cnr_api.ai import cache, providers, store
from cnr_api.auth import scope
from cnr_api.core.config import settings
from cnr_api.foods.manage import body_of
from cnr_api.research import jsvalues as js

log = logging.getLogger(__name__)
router = APIRouter(tags=["ai"])
CONTEXTS = ("clinical", "general", "both")
RAG_TTL, MEMORY_TTL = 600, 120
MIN_FACTS = 6
PROMPT = (
    "You are compressing a clinical dietitian's session notes into a single concise memory "
    "summary. Below are raw notes captured during one patient session, in chronological order."
    "\n\n{facts}\n\nWrite ONE paragraph (max ~120 words) capturing the key patient facts, "
    "clinical context, goals, and any plan/decisions made so far. Preserve specific clinical "
    "values (weights, lab results, diagnoses, targets) exactly as given \u2014 do not round or "
    "approximate them. Do not add information that wasn't in the notes. Output only the summary "
    "paragraph, no preamble.")


class Refused(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def success(data, message=None, **extra):
    body = {"status": "success", "data": data, **extra}
    return body | {"message": message} if message else body


def error(message, status=400):
    return JSONResponse({"status": "error", "message": message}, status)


async def answer(work, *args):
    try:
        return await run_in_threadpool(work, *args)
    except Refused as refusal:
        return error(str(refusal), refusal.status)
    except psycopg.Error:
        log.exception("AI route database failure")
        return error("The database could not complete the request", 500)


async def read(request):
    body = await body_of(request)
    return body if isinstance(body, dict) else None


def embed(text, input_type):
    try:
        return providers.embed(text, input_type)
    except providers.Failed as failure:
        raise Refused(f"Embedding failed: {failure}", 502) from None


def limit_of(value, default=5):
    try:
        return max(0, min(int(float(value)), 20))
    except (TypeError, ValueError, OverflowError):
        return default


# ── RAG ─────────────────────────────────────────────────────────────────────

def context_of(body):
    context = body.get("context", "both")
    if context not in CONTEXTS:
        raise Refused(f"'context' must be one of: {', '.join(CONTEXTS)} (got "
                      f"\"{js.string(context)}\")")
    return context


def ingest(body):
    if body is None:
        raise Refused("Request body required")
    for name in ("content", "source"):
        if not body.get(name):
            raise Refused(f"'{name}' is required")
    context = context_of(body)
    content = js.string(body["content"])
    added = store.add_chunk(content, embed(content, "search_document"),
                            js.string(body["source"]), context, body.get("metadata", {}))
    return success(added[0], "Document ingested into RAG knowledge base")


def retrieve(body):
    if body is None:
        raise Refused("Request body required")
    if not body.get("query"):
        raise Refused("'query' is required")
    context, query = context_of(body), js.string(body["query"])
    count = limit_of(body.get("top_k", 5))
    parts = ["rag", context, str(count), cache.normalised(query)]
    chunks, state = cache.get("ragcache", parts), "HIT"
    if chunks is None:
        state = "MISS"
        chunks = store.search_chunks(embed(query, "search_query"), count,
                                     None if context == "both" else context, query)
        cache.put("ragcache", parts, chunks, RAG_TTL)
    return success(chunks, query=query, context=context, count=len(chunks), cache=state)


def delete_source(source):
    if not source:
        raise Refused("'source' query param is required, e.g. DELETE "
                      "/rag/source?source=YourCitationString")
    count = store.delete_source(source)
    return success({"deleted": count, "source": source},
                   f'Deleted {count} chunk(s) for source "{source}"')


@router.post("/rag/ingest")
async def ingest_route(request: Request):
    return await answer(ingest, await read(request))


@router.post("/rag/retrieve")
@router.post("/rag")
async def retrieve_route(request: Request):
    return await answer(retrieve, await read(request))


@router.delete("/rag/source")
async def delete_source_route(request: Request):
    return await answer(delete_source, request.query_params.get("source"))


# ── memory ──────────────────────────────────────────────────────────────────

def scoped(caller, session_id):
    try:
        return scope.scoped_id(caller, session_id, "session_id")
    except scope.Refused as refusal:
        raise Refused(str(refusal), refusal.status) from None


def write(caller, body):
    if body is None:
        raise Refused("Request body required")
    if not body.get("session_id"):
        raise Refused("'session_id' is required")
    content = js.trim(js.string(body.get("content") or ""))
    if not content:
        raise Refused("'content' is required")
    kind = body.get("kind", "fact")
    if kind not in ("fact", "summary"):
        raise Refused("'kind' must be 'fact' or 'summary'")
    stored = scoped(caller, body["session_id"])
    label = body.get("patient_label")
    added = store.add_memory(stored, js.string(label) if label else None, content, kind,
                             embed(content, "search_document"))
    return success(scope.unscoped(caller, added[0], "session_id"), "Memory written")


def recall(caller, session_id, query, top_k):
    if not session_id:
        raise Refused("'session_id' is required")
    if not query:
        raise Refused("'query' is required")
    stored, query = scoped(caller, session_id), js.string(query)
    count = limit_of(top_k)
    # The stored id carries the owner, so one developer is never served another's cached recall
    parts = ["memory", stored, str(count), cache.normalised(query)]
    found, state = cache.get("memcache", parts), "HIT"
    if found is None:
        state = "MISS"
        found = store.search_memory(embed(query, "search_query"), stored, count)
        cache.put("memcache", parts, found, MEMORY_TTL)
    return success(found, session_id=session_id, query=query, count=len(found), cache=state)


def consolidate_session(session_id):
    """(summary id, None), or (None, why it was skipped)."""
    facts = store.open_facts(session_id)
    if len(facts) < MIN_FACTS:
        return None, "Not enough unconsolidated facts yet"
    if not settings.groq_api_key:
        return None, "GROQ_API_KEY not configured"
    try:
        summary = providers.complete(
            PROMPT.format(facts="\n".join(f"- {f['content']}" for f in facts)))
    except providers.Failed as failure:
        return None, f"Groq summarization failed: {failure}"
    if not summary:
        return None, "Empty summary from Groq"
    try:
        embedding = providers.embed(summary, "search_document")
    except providers.Failed as failure:
        return None, f"Embedding failed: {failure}"
    label = next((f["patient_label"] for f in facts if f.get("patient_label")), None)
    added = store.add_memory(session_id, label, summary, "summary", embedding, True)
    store.mark_consolidated([f["id"] for f in facts])
    return added[0]["id"], None


def consolidate(body):
    session_id = (body or {}).get("session_id")
    if not session_id:
        raise Refused("'session_id' is required")
    summary_id, reason = consolidate_session(js.string(session_id))
    if reason:
        return {"status": "skipped", "reason": reason}
    return success({"session_id": session_id, "summary_id": summary_id}, "Session consolidated")


@router.post("/memory/write")
async def write_route(request: Request):
    return await answer(write, getattr(request.state, "caller", None), await read(request))


@router.post("/memory/recall")
async def recall_route(request: Request):
    body = await read(request)
    if body is None:
        return error("Request body required")
    top_k = body.get("top_k")
    return await answer(recall, getattr(request.state, "caller", None), body.get("session_id"),
                        body.get("query"), top_k if isinstance(top_k, int | float) else 5)


@router.get("/memory/recall")
async def recall_get_route(request: Request):
    query = request.query_params
    return await answer(recall, getattr(request.state, "caller", None), query.get("session_id"),
                        query.get("query"), query.get("top_k", 5))


@router.post("/memory/consolidate")
async def consolidate_route(request: Request):
    return await answer(consolidate, await read(request))
