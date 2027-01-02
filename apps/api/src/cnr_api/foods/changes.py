"""POST, PUT, PATCH and DELETE /foods, ported from handleFoods and handleBulkInsert.

The gate lets only admins here. Unlike the old API, unknown columns are refused by name, a bulk
insert names the row that is wrong, and history.py keeps what each change did.
"""

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool

from cnr_api.foods import history, library
from cnr_api.foods.manage import body_of, error, food_id, with_database

router = APIRouter(prefix="/foods", tags=["foods"])


def caller(request):
    return request.state.caller.label


@router.post("")
async def create_food(request: Request):
    row, who = await body_of(request), caller(request)
    if not isinstance(row, dict) or not row.get("food_name"):
        return error("'food_name' is required")

    def run(conn):
        return {"status": "success", "message": "Food created",
                "data": history.insert(conn, [row], who)[0]}

    return await run_in_threadpool(with_database, run)


@router.post("/bulk")
async def create_many(request: Request):
    body, who = await body_of(request), caller(request)
    items = body.get("items") if isinstance(body, dict) else None
    if not isinstance(items, list) or not items:
        return error("'items' must be a non-empty array")
    if len(items) > library.BULK_MAX:
        return error(f"Too many items — max {library.BULK_MAX} per request, got {len(items)}")
    for i, item in enumerate(items):
        if not isinstance(item, dict) or not item.get("food_name"):
            return error(f"Item at index {i} is missing required field 'food_name'")

    def run(conn):
        made = history.insert(conn, items, who)
        return {"status": "success", "message": f"{len(made)} foods created",
                "count": len(made), "data": made}

    return await run_in_threadpool(with_database, run)


async def change(key, request, replace):
    number = food_id(key)
    if number is None:
        return error("Food not found", 404)
    row, who = await body_of(request), caller(request)

    def run(conn):
        done = history.update(conn, number, row, replace, who)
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
def delete_food(key: str, request: Request):
    number, who = food_id(key), caller(request)

    def run(conn):
        if number is None or not history.delete(conn, number, who):
            return error("Food not found", 404)
        return {"status": "success", "message": f"Food {number} deleted", "data": None}

    return with_database(run)
