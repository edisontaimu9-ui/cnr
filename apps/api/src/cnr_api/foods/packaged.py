"""/packaged: community packaged foods and their review queue, ported from handlePackaged,
handlePackagedPending, handlePackagedApprove and handlePackagedReject. The photo scan is in
scan.py.

Unlike the old API: a submitter cannot set the columns the server owns; per-serving numbers
sent as text are scaled like the rest; resubmitting a rejected barcode clears the rejected
entry's nutrients, ingredients and allergens instead of keeping those not sent again; unknown
columns are refused; GET /packaged/{id} gives that row; and a missing row is a 404.
"""

import math
import re
from datetime import UTC, datetime

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from cnr_api.foods import library
from cnr_api.foods.manage import body_of, error, food_id, listing, whole, with_database
from cnr_api.foods.notices import told
from cnr_api.foods.store import like_literal
from cnr_api.foods.tables import Table, page

NAME = "packaged_foods"
router = APIRouter(prefix="/packaged", tags=["foods"])
NUTRIENTS = (
    "energy_kcal", "protein_g", "fat_g", "saturated_fat_g", "carbs_g", "sugar_g", "fiber_g",
    "sodium_mg", "salt_g", "calcium_mg", "iron_mg", "zinc_mg", "magnesium_mg", "potassium_mg",
    "folate_mcg", "vita_rae_mcg", "vitc_mg", "vitd_mcg", "vitb12_mcg", "iodine_mcg")
SERVER_OWNED = ("id", "source", "ai_confidence", "ocr_raw", "submitted_at", "status",
                "reviewed_at", "reviewed_by", "rejection_reason")
CLEARED = (*NUTRIENTS, "brand", "ingredients_text", "allergens", "ai_confidence", "ocr_raw")
STATUSES = ("approved", "pending", "rejected")


def number(value):
    """A finite number from a number or numeric text, else None."""
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        return None
    try:
        found = float(value)
    except (ValueError, OverflowError):
        return None
    return found if math.isfinite(found) else None


def plain(value):
    return int(value) if value == int(value) else value


def round2(value):
    return plain(math.floor(value * 100 + 0.5) / 100)


def round0(value):
    return math.floor(value + 0.5)


def serving_amount(serving_size):
    """The grams or millilitres in "30 g" or "1 cup (250ml)", or 0."""
    size = re.search(r"(\d+(?:\.\d*)?|\.\d+)\s*(?:g|ml)\b", str(serving_size or ""),
                     re.IGNORECASE | re.ASCII)
    return float(size[1]) if size else 0


def per_100(row, per, serving_size):
    """The nutrients per 100 g or ml, when they were entered per serving."""
    amount = serving_amount(serving_size) if per == "serving" else 0
    if not amount:
        return row
    scaled = {name: round2(number(row[name]) * (100 / amount))
              for name in NUTRIENTS if number(row.get(name)) is not None}
    return {**row, **scaled}


def macro_check(row):
    values = [number(row.get(n)) for n in ("energy_kcal", "protein_g", "fat_g", "carbs_g")]
    if None in values:
        return None
    kcal, protein, fat, carbs = values
    calculated = round2(protein * 4 + carbs * 4 + fat * 9)
    difference = round2(abs(calculated - kcal))
    tolerance = round2(max(20, kcal * 0.15))
    return {"checked": True, "calculated_kcal": calculated, "declared_kcal": plain(kcal),
            "difference": difference, "tolerance": tolerance,
            "matches": difference <= tolerance}


def now():
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def one(conn, row_id):
    row = conn.execute(
        "select to_jsonb(t) from public.packaged_foods as t where id = %s", (row_id,)).fetchone()
    return row[0] if row else None


def duplicate_of(conn, barcode):
    """The row already holding a barcode, an approved one first."""
    rows = [r[0] for r in conn.execute(
        "select to_jsonb(t) from public.packaged_foods as t where barcode = %s "
        "order by submitted_at desc limit 10", (str(barcode),))]
    return next((r for r in rows if r.get("status") == "approved"), rows[0] if rows else None)


def already_there(row):
    return JSONResponse({
        "status": "success",
        "message": f"This barcode already has a {row['status']} entry "
                   f"(\"{row.get('product_name')}\", id {row['id']}) — not submitting a "
                   "duplicate.",
        "already_exists": True, "data": row}, 409)


def store_pending(conn, row, rejected=None):
    """Add the row to the review queue, over the rejected one that holds its barcode if any."""
    row = {**row, "reviewed_at": None, "reviewed_by": None, "rejection_reason": None}
    if not rejected:
        return library.insert(conn, [row], NAME)[0]
    columns = library.columns(conn, NAME, writing=True)
    cleared = {name: None for name in CLEARED if name in columns}
    return library.update(conn, rejected["id"], {**cleared, **row}, table=NAME)


def not_found():
    return error("Packaged food not found", 404)


@router.get("")
def list_packaged(request: Request):
    params = request.query_params
    where = []
    if params.get("barcode"):
        where.append(("barcode = %s", params["barcode"]))
    if params.get("search"):
        where.append(("product_name ilike %s", f"%{like_literal(params['search'])}%"))
    if params.get("status", "").lower() in STATUSES:
        where.append(("status = %s", params["status"].lower()))

    def fetch(conn, limit, offset, cursor):
        return page(conn, Table("", NAME, *[""] * 6), where, limit, offset, cursor)

    return listing(request, fetch, with_servings=False)


@router.get("/pending")
def pending(request: Request):
    params = request.query_params
    where = [("status = %s", "pending")]
    if params.get("source"):
        where.append(("source = %s", params["source"]))
    limit = min(max(whole(params, "limit", 50), 1), 100)
    offset = whole(params, "offset", 0)
    queue = Table("", NAME, *[""] * 6, order="submitted_at")

    def run(conn):
        rows, total = page(conn, queue, where, limit, offset, None)
        return {"status": "success", "count": total, "limit": limit, "offset": offset,
                "data": rows}

    return with_database(run)


@router.get("/{key}")
def one_packaged(key: str):
    row_id = food_id(key)

    def run(conn):
        row = one(conn, row_id) if row_id is not None else None
        return {"status": "success", "data": row} if row else not_found()

    return with_database(run)


def add(payload):
    if not isinstance(payload, dict) or not payload:
        return error("Request body required")
    for name in ("barcode", "product_name"):
        if not payload.get(name):
            return error(f"'{name}' is required")

    def run(conn):
        duplicate = duplicate_of(conn, payload["barcode"])
        if duplicate and duplicate.get("status") != "rejected":
            return already_there(duplicate)
        sent = {k: v for k, v in payload.items() if k not in (*SERVER_OWNED, "per")}
        row = per_100(sent, payload.get("per"), payload.get("serving_size"))
        row = {"serving_size": None, **row, "submitted_at": now(), "status": "pending"}
        check = macro_check(row)
        saved = store_pending(conn, row, duplicate)
        mismatch = bool(check and not check["matches"])
        if duplicate:
            message = ("Packaged food resubmitted for review (a previous submission with this "
                       "barcode was rejected).")
        elif mismatch:
            message = (f"Packaged food submitted for review — declared calories "
                       f"({check['declared_kcal']} kcal) don't closely match protein/carbs/fat "
                       f"(~{check['calculated_kcal']} kcal calculated). Please double-check the "
                       "label.")
        else:
            message = "Packaged food submitted for review"
        answer = {"status": "success", "message": message, "needs_review": mismatch}
        if check:
            answer["macro_check"] = check
        if duplicate:
            answer["resubmission_of_rejected"] = duplicate["id"]
        return {**answer, "data": saved}

    return with_database(run)


@router.post("/submit")
async def submit(request: Request):
    return told(await run_in_threadpool(add, await body_of(request)), "submitted", "submit")


def reviewer(request, payload):
    given = payload.get("reviewed_by")
    if isinstance(given, str) and given.strip():
        return given.strip()
    caller = getattr(request.state, "caller", None)
    return (caller.label if caller else None) or "admin"


async def save(row_id, row, message, replace=False):
    def run(conn):
        done = library.update(conn, row_id, row, replace, NAME)
        if done is None:
            return not_found()
        return {"status": "success", "message": message, "data": done}

    return await run_in_threadpool(with_database, run)


@router.post("/{key}/approve")
async def approve(key: str, request: Request):
    row_id = food_id(key)
    if row_id is None:
        return not_found()
    payload = await body_of(request)
    payload = payload if isinstance(payload, dict) else {}
    ignored = ("id", "status", "reviewed_at", "reviewed_by")
    row = {**{k: v for k, v in payload.items() if k not in ignored},
           "status": "approved", "reviewed_at": now(), "reviewed_by": reviewer(request, payload)}
    return told(await save(row_id, row, f"Packaged food {row_id} approved"), "approved")


@router.post("/{key}/reject")
async def reject(key: str, request: Request):
    row_id = food_id(key)
    if row_id is None:
        return not_found()
    payload = await body_of(request)
    reason = payload.get("reason") if isinstance(payload, dict) else None
    if not isinstance(reason, str) or not reason.strip():
        return error("'reason' is required to reject a submission")
    row = {"status": "rejected", "reviewed_at": now(), "reviewed_by": reviewer(request, payload),
           "rejection_reason": reason.strip()}
    return told(await save(row_id, row, f"Packaged food {row_id} rejected"), "rejected")


async def change(key, request, replace):
    row_id = food_id(key)
    if row_id is None:
        return not_found()
    row = await body_of(request)
    if not isinstance(row, dict):
        return error("Request body required")
    return await save(row_id, row, "Packaged food replaced" if replace
                      else "Packaged food updated", replace)


@router.put("/{key}")
async def replace_packaged(key: str, request: Request):
    return await change(key, request, True)


@router.patch("/{key}")
async def update_packaged(key: str, request: Request):
    return await change(key, request, False)


@router.delete("/{key}")
def delete_packaged(key: str):
    row_id = food_id(key)

    def run(conn):
        if row_id is None or not library.delete(conn, row_id, NAME):
            return not_found()
        return {"status": "success", "message": f"Packaged food {row_id} deleted", "data": None}

    return with_database(run)
