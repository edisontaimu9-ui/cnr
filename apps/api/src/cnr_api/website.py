"""What the website's own pages may ask without an API key, ported from the /p routes of
chakudya-gateway. The gate lets through only what policy.WEBSITE lists.

Everything here acts as one developer, "website", so a visitor can never reach another app's
memory. Visitors' words come back only to the admin, at /admin/feedback.
"""

import json
import re

import psycopg
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from cnr_api.ai.ask import ask
from cnr_api.ai.routes import Refused, answer, write
from cnr_api.auth import keys
from cnr_api.auth.admin_views import at_most, rows
from cnr_api.auth.admin_views import page as admin_page
from cnr_api.core.config import settings
from cnr_api.foods.scan import clean

router = APIRouter()
CALLER = keys.Caller("website", "consumer", owner_id="website")
MAX_BODY = 16 * 1024
SESSION = re.compile(r"nm_[a-z0-9]{12,40}")  # made by NutriMind in the visitor's browser
ANSWER_ID = re.compile(r"[a-z0-9]{8,40}")
ALLOWED = {"rating": ("up", "down", "none"), "mode": ("both", "general", "clinical"),
           "reason": ("", "inaccurate", "incomplete", "unclear", "other")}


def text(value, most):
    return value.strip()[:most] if isinstance(value, str) else ""


async def read(request):
    raw = await request.body()
    if len(raw) > MAX_BODY:
        raise Refused("Request body too large.", 413)
    try:
        body = json.loads(raw)
    except (ValueError, RecursionError):
        body = None
    if not isinstance(body, dict):
        raise Refused("Invalid JSON.")
    return clean(body)


async def reply(request, work):
    try:
        body = await read(request)
    except Refused as refusal:
        return JSONResponse({"status": "error", "message": str(refusal)}, refusal.status)
    return await answer(work, body)


def question(body):
    """A session id that NutriMind did not make is left out, and the question still answered."""
    session = body.get("session_id")
    if not (isinstance(session, str) and SESSION.fullmatch(session)):
        body = {k: v for k, v in body.items() if k != "session_id"}
    return ask(CALLER, body)


def note(body):
    session, content = text(body.get("session_id"), 60), text(body.get("content"), 300)
    if not SESSION.fullmatch(session) or not content:
        raise Refused("Invalid memory entry.")
    return write(CALLER, {"session_id": session, "content": content, "kind": "fact"})


def rating(body):
    row = {"fid": text(body.get("fid"), 40), "rating": text(body.get("rating"), 8),
           "reason": text(body.get("reason"), 16), "mode": text(body.get("mode"), 8) or "both",
           "question": text(body.get("question"), 600), "answer": text(body.get("answer"), 4000)}
    if (not ANSWER_ID.fullmatch(row["fid"]) or not row["question"]
            or any(row[name] not in allowed for name, allowed in ALLOWED.items())):
        raise Refused("Invalid feedback.")
    with psycopg.connect(settings.database_url, connect_timeout=5) as conn:
        conn.execute("insert into public.nutrimind_feedback "
                     "(fid, rating, reason, mode, question, answer) values (%(fid)s, %(rating)s, "
                     "%(reason)s, %(mode)s, %(question)s, %(answer)s)", row)
    return JSONResponse({"status": "success"}, 201)


@router.post("/p/rag/ask")
async def ask_route(request: Request):
    return await reply(request, question)


@router.post("/p/memory/write")
async def memory_route(request: Request):
    return await reply(request, note)


@router.post("/p/feedback")
async def feedback_route(request: Request):
    return await reply(request, rating)


# ── for the admin ───────────────────────────────────────────────────────────

def feedback_data(conn, wanted, limit, offset):
    """The last word on each answer. One that was taken back is not counted."""
    totals = dict(conn.execute("select rating, count(*) from public.nutrimind_feedback_latest "
                               "where rating <> 'none' group by 1").fetchall())
    reasons = dict(conn.execute("select reason, count(*) from public.nutrimind_feedback_latest "
                                "where rating = 'down' group by 1").fetchall())
    shown = rows(conn, "select to_jsonb(f) from public.nutrimind_feedback_latest f "
                 "where rating = any(%s) order by created_at desc, id desc limit %s offset %s",
                 (list(wanted), limit, offset))
    return {"up": totals.get("up", 0), "down": totals.get("down", 0), "reasons": reasons,
            "ratings": shown}


@router.get("/admin/feedback")
def feedback(request: Request):
    params = request.query_params
    chosen = params.get("rating")
    return admin_page(feedback_data, (chosen,) if chosen in ("up", "down") else ("up", "down"),
                      at_most(params, "limit", 50, 200), at_most(params, "offset", 0, 100_000))
