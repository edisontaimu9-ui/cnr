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

from cnr_api.ai import cache
from cnr_api.ai.ask import ask
from cnr_api.ai.routes import Refused, answer, write
from cnr_api.auth import keys
from cnr_api.auth.admin_views import at_most, rows, size, tried
from cnr_api.auth.admin_views import page as admin_page
from cnr_api.auth.routes import with_database
from cnr_api.clinical import dri
from cnr_api.core.config import settings
from cnr_api.foods import packaged, scan
from cnr_api.foods.lookup import lookup_route
from cnr_api.foods.notices import told
from cnr_api.foods.scan import clean

router = APIRouter()
CALLER = keys.Caller("website", "consumer", owner_id="website")
MAX_BODY = 16 * 1024
SESSION = re.compile(r"nm_[a-z0-9]{12,40}")  # made by NutriMind in the visitor's browser
ANSWER_ID = re.compile(r"[a-z0-9]{8,40}")
ALLOWED = {"rating": ("up", "down", "none"), "mode": ("both", "general", "clinical"),
           "reason": ("", "inaccurate", "incomplete", "unclear", "other")}
MAX_PHOTOS = 4_500_000
PHOTO = re.compile(r"data:image/(?:jpeg|png|webp);base64,[A-Za-z0-9+/]+={0,2}")
TYPED = ("energy_kcal", "protein_g", "fat_g", "saturated_fat_g", "carbs_g", "sugar_g", "fiber_g",
         "sodium_mg", "salt_g")
SHOWN = ("status", "message", "needs_review", "already_exists")
THANKS = {"status": "success", "message": "Submitted for review"}
COUNTED = (("foods", "foods"), ("glycaemic", "glycaemic_index_data"),
           ("exchange", "exchange_lists"), ("renal", "renal_foods"),
           ("formulas", "enteral_formulas"), ("interactions", "drug_nutrient_interactions"))
GROWTH = ("bmi_for_age", "who_bmi_for_age_under_5", "who_weight_for_age",
          "who_length_height_for_age", "who_weight_for_length_height", "who_hc_for_age",
          "who_muac_for_age", "who_weight_velocity", "who_length_velocity", "who_hc_velocity")


def text(value, most):
    return value.strip()[:most] if isinstance(value, str) else ""


async def read(request, most=MAX_BODY):
    raw = await request.body()
    if len(raw) > most:
        raise Refused("Request body too large.", 413)
    try:
        body = json.loads(raw)
    except (ValueError, RecursionError):
        body = None
    if not isinstance(body, dict):
        raise Refused("Invalid JSON.")
    return clean(body)


async def reply(request, work, most=MAX_BODY):
    try:
        body = await read(request, most)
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


# ── foods ───────────────────────────────────────────────────────────────────

@router.get("/p/foods/lookup")
def food(request: Request):
    return lookup_route(request)


def received(given, via):
    """What the visitor may see: how it went, and not the row, which can name its reviewer."""
    if isinstance(given, dict):
        sent = told(given, "submitted", via)
        return JSONResponse({k: given[k] for k in SHOWN if k in given},
                            background=getattr(sent, "background", None))
    body = json.loads(given.body)
    return JSONResponse({k: body[k] for k in SHOWN if k in body}, given.status_code)


def barcode_in(body):
    given = body.get("barcode")
    return re.sub(r"[\s-]", "", str(given)) if isinstance(given, str | int) else ""


def typed(body):
    """Only what the form has. A visitor can't say who reviewed it, or that it is approved."""
    if text(body.get("website"), 9):
        return THANKS  # a field people can't see, so a machine filled it in
    name, serving, per = text(body.get("product_name"), 120), text(
        body.get("serving_size"), 30), body.get("per")
    row = {"barcode": barcode_in(body), "product_name": name}
    if not re.fullmatch(r"[0-9]{8,14}", row["barcode"]):
        raise Refused("Barcode must be 8 to 14 digits.")
    if len(name) < 2:
        raise Refused("Product name is required.")
    if per in ("100g", "100ml", "serving"):
        row["per"] = per
    if per == "serving" and not serving:
        raise Refused("Add the serving size (for example 30g) when values are per serving.")
    row |= {k: v for k, v in (("brand", text(body.get("brand"), 80)), ("serving_size", serving),
                              ("ingredients_text", text(body.get("ingredients_text"), 1000))) if v}
    for nutrient in TYPED:
        if body.get(nutrient) in (None, ""):
            continue
        amount = packaged.number(body[nutrient])
        if amount is None or not 0 <= amount <= 10_000:
            raise Refused(f"{nutrient} must be a number from 0 to 10000.")
        row[nutrient] = packaged.plain(amount)
    if "energy_kcal" not in row:
        raise Refused("Energy (kcal) is required.")
    return received(packaged.add(row), "submit")


def photographed(body):
    if text(body.get("website"), 9):
        return THANKS
    barcode, photos = barcode_in(body), body.get("images")
    if scan.valid_barcode(barcode) != barcode:
        raise Refused("A valid barcode is required.")
    if not isinstance(photos, list) or not 1 <= len(photos) <= 5:
        raise Refused("Send 1 to 5 photos.")
    if not all(isinstance(p, str) and len(p) <= 1_200_000 and PHOTO.fullmatch(p) for p in photos):
        raise Refused("Photos must be JPEG, PNG or WebP images.")
    if sum(map(len, photos)) > 4_200_000:
        raise Refused("The photos are too large together.")
    return received(scan.scan({"images": photos, "barcode": barcode}), "scan")


@router.post("/p/packaged/submit")
async def submit_route(request: Request):
    return await reply(request, typed)


@router.post("/p/packaged/scan", max_body_size=MAX_PHOTOS)
async def scan_route(request: Request):
    return await reply(request, photographed, MAX_PHOTOS)


# ── the home page's numbers ─────────────────────────────────────────────────

def counted(conn):
    """{name: rows}. One that can't be read is left out, never guessed."""
    found = {name: tried(size, conn, table) for name, table in COUNTED}
    found["packaged"] = tried(lambda: conn.execute(
        "select count(*) from public.packaged_foods where status = 'approved'").fetchone()[0])
    growth = [tried(size, conn, table) for table in GROWTH]
    found["growth"] = None if None in growth else sum(growth)
    found["life_stages"] = len(dri.life_stages()["life_stages"])
    return {name: n for name, n in found.items() if n}


@router.get("/p/numbers")
def numbers():
    found = cache.get("website", ["numbers"])
    if not found:
        found = tried(with_database, counted) or {}
        if found:
            cache.put("website", ["numbers"], found, 300)
    return {"status": "success", "data": found}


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
