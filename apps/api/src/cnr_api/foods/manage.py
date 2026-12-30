"""GET/POST /foods, /foods/{id} and the routes beside them, ported from handleFoods,
handleFoodsByCategory, handleBabyFoods, handleFoodsLabel and handleBulkInsert.

The gate lets anyone with a key read, and only admins write. Unlike the old API, unknown
columns are refused by name and a bulk insert names the row that is wrong.
"""

import logging

import psycopg
from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from cnr_api.core.config import settings
from cnr_api.foods import label, library, search, store

log = logging.getLogger(__name__)
router = APIRouter(prefix="/foods", tags=["foods"])
TRUE = ("true", "1", "yes")


def error(message, status=400):
    return JSONResponse({"status": "error", "message": message}, status)


def with_database(function, *args):
    """Run a query, turning database refusals into answers."""
    try:
        with psycopg.connect(settings.database_url, connect_timeout=5, autocommit=True) as conn:
            return function(conn, *args)
    except library.Invalid as problem:
        return error(str(problem))
    except (psycopg.errors.IntegrityError, psycopg.errors.DataError) as problem:
        return error(problem.diag.message_primary or "Invalid data")
    except psycopg.Error:
        log.exception("foods query failed")
        return error("Query failed", 502)


def whole(params, name, default):
    text = params.get(name, "")
    sign = text[:1] == "-"
    digits = text[sign:sign + 12]
    digits = digits[:len(digits) - len(digits.lstrip("0123456789"))]
    return default if not digits else 0 if sign else int(digits)


def food_id(text):
    return int(text) if text.isascii() and text.isdigit() and len(text) < 19 else None


def listing(request, fetch, with_servings=True):
    """Offset paging, or cursor paging when 'cursor' is sent (empty to start)."""
    params = request.query_params
    limit = min(max(whole(params, "limit", 50), 1), 100)
    servings = with_servings and params.get("with_servings") in TRUE
    cursor = params.get("cursor")
    if cursor is not None:
        if cursor and food_id(cursor) is None:
            return error("Invalid 'cursor' — must be a numeric id, taken from a previous "
                         "response's next_cursor")
        cursor = food_id(cursor) if cursor else 0
    offset = whole(params, "offset", 0)

    def run(conn):
        rows, total = fetch(conn, limit, offset, cursor)
        more = cursor is not None and len(rows) > limit
        rows = rows[:limit]
        if servings:
            rows = [{**r, "serving_sizes": label.serving_sizes(r)} for r in rows]
        if cursor is not None:
            return {"status": "success", "limit": limit, "has_more": more,
                    "next_cursor": rows[-1]["id"] if more and rows else None, "data": rows}
        return {"status": "success", "count": total, "limit": limit, "offset": offset,
                "data": rows}

    return with_database(run)


async def body_of(request):
    try:
        return await request.json()
    except (ValueError, RecursionError):
        return None


@router.get("")
def list_foods(request: Request):
    params = request.query_params

    def fetch(conn, limit, offset, cursor):
        return library.page(conn, params.get("search", ""), params.get("category", ""), limit,
                            offset, cursor, params.get("include_baby_foods") in TRUE)

    return listing(request, fetch)


@router.get("/baby-foods")
def baby_foods(request: Request):
    wanted = request.query_params.get("search", "").strip()

    def fetch(conn, limit, offset, cursor):
        return library.baby(conn, wanted, limit, offset, cursor)

    return listing(request, fetch)


@router.get("/by-category")
def by_category(request: Request):
    category = request.query_params.get("category", "").strip()
    if not category:
        return error("'category' query param is required")
    limit = min(max(whole(request.query_params, "max_results", 20), 1), 100)

    def run(conn):
        found = search.run(store.Store(conn), "", category, limit, 0.35)["data"]
        rows = [{**r, "_match_type": "category"} for r in found]
        return {"status": "success", "count": len(rows), "category": category, "data": rows}

    return with_database(run)


@router.get("/{key}/label")
def food_label(key: str, request: Request):
    number = food_id(key)
    if number is None:
        return error(f"Invalid food ID '{key}' — must be a positive integer")

    def run(conn):
        food = store.Store(conn).by_id(number)
        if not food:
            return error("Food not found", 404)
        answer = label.for_food(food, request.query_params.get("serving", ""))
        return answer or error("Invalid serving weight for this food — cannot build a label "
                               "from it", 422)

    return with_database(run)


@router.get("/{key}")
def one_food(key: str, request: Request):
    number = food_id(key)
    if number is None:
        return error("Food not found", 404)

    def run(conn):
        food = store.Store(conn).by_id(number)
        if not food:
            return error("Food not found", 404)
        if request.query_params.get("with_servings") in TRUE:
            food["serving_sizes"] = label.serving_sizes(food)
        return {"status": "success", "data": food}

    return with_database(run)


@router.post("")
async def create_food(request: Request):
    row = await body_of(request)
    if not isinstance(row, dict) or not row.get("food_name"):
        return error("'food_name' is required")

    def run(conn):
        return {"status": "success", "message": "Food created",
                "data": library.insert(conn, [row])[0]}

    return await run_in_threadpool(with_database, run)


@router.post("/bulk")
async def create_many(request: Request):
    body = await body_of(request)
    items = body.get("items") if isinstance(body, dict) else None
    if not isinstance(items, list) or not items:
        return error("'items' must be a non-empty array")
    if len(items) > library.BULK_MAX:
        return error(f"Too many items — max {library.BULK_MAX} per request, got {len(items)}")
    for i, item in enumerate(items):
        if not isinstance(item, dict) or not item.get("food_name"):
            return error(f"Item at index {i} is missing required field 'food_name'")

    def run(conn):
        made = library.insert(conn, items)
        return {"status": "success", "message": f"{len(made)} foods created",
                "count": len(made), "data": made}

    return await run_in_threadpool(with_database, run)


async def change(key, request, replace):
    number = food_id(key)
    if number is None:
        return error("Food not found", 404)
    row = await body_of(request)

    def run(conn):
        done = library.update(conn, number, row, replace)
        if done is None:
            return error("Food not found", 404)
        return {"status": "success", "data": done,
                "message": "Food replaced" if replace else "Food updated"}

    return await run_in_threadpool(with_database, run)


@router.put("/{key}")
async def replace_food(key: str, request: Request):
    return await change(key, request, True)


@router.patch("/{key}")
async def update_food(key: str, request: Request):
    return await change(key, request, False)


@router.delete("/{key}")
def delete_food(key: str):
    number = food_id(key)

    def run(conn):
        if number is None or not library.delete(conn, number):
            return error("Food not found", 404)
        return {"status": "success", "message": f"Food {number} deleted", "data": None}

    return with_database(run)
