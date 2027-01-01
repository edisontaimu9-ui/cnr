"""/rag/upload, /rag/enqueue, /rag/jobs and /rag/webhook, ported from handleRagPipeline.

Files go to the ragfiles volume instead of Supabase Storage, and the worker container reads the
queue. Unlike the old API, a path that is not in the folder is refused at once.
"""

import datetime
import hmac
import logging
import re
import uuid

from fastapi import APIRouter, Request
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException

from cnr_api.ai import extract, files, jobs
from cnr_api.ai.routes import CONTEXTS, Refused, answer, context_of, error, read, success
from cnr_api.core.config import settings
from cnr_api.research import jsvalues as js

log = logging.getLogger(__name__)
router = APIRouter(tags=["ai"])
BUCKET = "rag-uploads"
MAX_MB = 25
MAX_BYTES = MAX_MB * 1024 * 1024
MAX_BODY = MAX_BYTES + 100_000  # the form around the file
STATUSES = ("queued", "processing", "done", "failed")
JOB_ID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.IGNORECASE)
TYPES = ", ".join(extract.ALLOWED)
TOO_LARGE = f"File too large (max {MAX_MB} MB)"


def without_extension(name):
    return re.sub(r"\.[^.]+\Z", "", name)


def safe_name(name):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name)[-120:] or "file"


def queued(job):
    return success(job, f"Queued. Poll GET /rag/jobs/{job['id']}")


def whole(text, default):
    found = re.match(r"\s*([+-]?\d{1,9})", text or "", re.ASCII)
    return int(found[1]) if found else default


# ── upload ──────────────────────────────────────────────────────────────────

def store_upload(upload, form):
    name = (upload.filename or "").encode(errors="replace").decode().replace("\x00", "")
    kind = extract.extension(name)
    if kind not in extract.ALLOWED:
        raise Refused(f'Unsupported file type ".{kind}". Allowed: {TYPES}')
    if upload.size > MAX_BYTES:
        raise Refused(TOO_LARGE, 413)

    def field(key):
        value = form.get(key)
        return value.replace("\x00", "") if isinstance(value, str) else ""

    context = field("context") or "both"
    if context not in CONTEXTS:
        raise Refused(f"'context' must be one of: {', '.join(CONTEXTS)}")
    source = js.trim(field("source")) or js.trim(without_extension(name)) or name
    month = datetime.datetime.now(datetime.UTC).strftime("%Y-%m")
    path = f"api/{month}/{uuid.uuid4()}-{safe_name(name)}"
    try:
        files.save(path, upload.file)
    except OSError:
        log.exception("could not save an upload")
        raise Refused("Storage upload failed: the file could not be saved", 502) from None
    try:
        return queued(jobs.create(path, name, source, context,
                                  field("replace").lower() in ("true", "1", "yes")))
    except Exception:
        files.delete(path)
        raise


@router.post("/rag/upload", max_body_size=MAX_BODY)
async def upload_route(request: Request):
    if whole(request.headers.get("content-length"), 0) > MAX_BODY:
        return error(TOO_LARGE, 413)
    try:
        form = await request.form(max_files=1, max_fields=10)
    except HTTPException as problem:
        if problem.status_code == 413:
            return error(TOO_LARGE, 413)
        return error("Send multipart/form-data with a 'file' field")
    try:
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            return error("'file' field is required" if form else
                         "Send multipart/form-data with a 'file' field")
        return await answer(store_upload, upload, form)
    finally:
        await form.close()


# ── enqueue ─────────────────────────────────────────────────────────────────

def enqueue(body):
    if body is None:
        raise Refused("Request body required")
    if body.get("job_id"):
        job_id = js.string(body["job_id"])
        found = jobs.queue_again(job_id) if JOB_ID.fullmatch(job_id) else None
        if not found:
            raise Refused("Job not found", 404)
        return success({"id": found, "status": "queued"}, "Re-queued")
    path, source = body.get("path"), body.get("source")
    if not path:
        raise Refused("'path' (inside the rag-uploads bucket) is required")
    if not source:
        raise Refused("'source' is required")
    context, path = context_of(body), js.well_formed(js.string(path))
    if extract.extension(path) not in extract.ALLOWED:
        raise Refused(f"Unsupported file type. Allowed: {TYPES}")
    if not files.exists(path):
        raise Refused(f'"{path}" is not in the upload folder', 404)
    return queued(jobs.create(path, path.split("/")[-1], js.well_formed(js.string(source)),
                              context, bool(body.get("replace"))))


@router.post("/rag/enqueue")
async def enqueue_route(request: Request):
    return await answer(enqueue, await read(request))


# ── jobs ────────────────────────────────────────────────────────────────────

def list_jobs(params):
    status = params.get("status")
    if status and status not in STATUSES:
        raise Refused(f"'status' must be one of: {', '.join(STATUSES)}")
    limit = min(max(whole(params.get("limit"), 20) or 20, 1), 100)
    offset = max(whole(params.get("offset"), 0), 0)
    rows, total = jobs.listing(status, limit, offset)
    return success(rows, count=len(rows), total=total, limit=limit, offset=offset)


def one_job(job_id):
    job = jobs.get(job_id) if JOB_ID.fullmatch(job_id) else None
    if not job:
        raise Refused("Job not found", 404)
    return success(job)


def dismiss(job_id):
    if not JOB_ID.fullmatch(job_id):
        raise Refused("A valid job id is required, e.g. DELETE /rag/jobs/<id>")
    job = one_job(job_id)["data"]
    status = jobs.dismiss(job_id)
    if not status:
        raise Refused("This job is still running. Try again once it has finished or has been idle "
                      "for 10 minutes.", 409)
    return success({"id": job["id"], "dismissed": True, "status": status},
                   "Job dismissed. Ingested chunks were not changed.")


@router.get("/rag/jobs")
async def jobs_route(request: Request):
    return await answer(list_jobs, request.query_params)


@router.get("/rag/jobs/{job_id}")
async def job_route(job_id: str):
    return await answer(one_job, job_id)


@router.delete("/rag/jobs/{job_id}")
async def dismiss_route(job_id: str):
    return await answer(dismiss, job_id)


# ── webhook ─────────────────────────────────────────────────────────────────

def arrived(body):
    """Queue a file something else put in the folder. Its first folder gives the context."""
    body = body or {}
    name = body.get("name")
    if body.get("bucket") != BUCKET or not name or not isinstance(name, str):
        raise Refused("'bucket' and 'name' are required")
    name = js.well_formed(name)
    if name.startswith("api/"):
        return success({"skipped": "api upload"})
    kind = extract.extension(name)
    if kind not in extract.ALLOWED:
        return success({"skipped": f"unsupported .{kind}"})
    if not files.exists(name):
        raise Refused(f'"{name}" is not in the upload folder', 404)
    waiting = jobs.waiting_for(name)
    if waiting:
        return success({"skipped": "already queued", "id": waiting})
    first, file_name = name.split("/")[0], name.split("/")[-1]
    context = first if "/" in name and first in CONTEXTS else "both"
    source = js.trim(re.sub(r"_+", " ", without_extension(file_name))) or file_name
    return success(jobs.create(name, file_name, source, context, True),
                   "Queued from storage trigger")


@router.post("/rag/webhook")
async def webhook_route(request: Request):
    secret = settings.ingest_webhook_secret.strip()
    if not secret:
        return error("INGEST_WEBHOOK_SECRET is not configured", 503)
    given = request.headers.get("x-webhook-secret", "")
    if not hmac.compare_digest(given.encode(), secret.encode()):
        return error("Unauthorized", 401)
    return await answer(arrived, await read(request))
