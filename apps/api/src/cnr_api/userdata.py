"""/favorites, /history, /log and /log/summary, ported from handleFavorites, handleHistory,
handleFoodLog and handleLogSummary.

The client picks the user_id; it is stored under the caller's developer account, so nobody can
read another developer's users. Unlike the old API: a day starts at midnight in Malawi, not at
2 am; the summary counts every entry, however many there are; and a date that does not exist or
a resource_id that is not a whole number is refused by name.
"""

import datetime
import re

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool

from cnr_api.auth import scope
from cnr_api.foods.label import rounded
from cnr_api.foods.manage import body_of, error, food_id, listing, with_database
from cnr_api.foods.packaged import number
from cnr_api.research import jsvalues as js

router = APIRouter(tags=["user data"])
RESOURCES = ("food", "packaged")
MEALS = ("breakfast", "lunch", "snack", "dinner")
MALAWI = datetime.timezone(datetime.timedelta(hours=2))
ENTRY_MISSING = ("Log entry not found", 404)


class Refused(Exception):
    def __init__(self, message, status=400):
        super().__init__(message, status)


def caller_of(request):
    return getattr(request.state, "caller", None)


def text(value):
    return js.trim(value) if isinstance(value, str) else ""


def owned(request, user_id):
    """The stored form of a client's user_id."""
    try:
        return scope.scoped_id(caller_of(request), user_id)
    except scope.Refused as refusal:
        raise Refused(str(refusal), refusal.status) from None


def query_user(request, why=""):
    user_id = request.query_params.get("user_id")
    if not user_id:
        raise Refused(f"'user_id' query param is required{why}")
    return owned(request, user_id)


def day(given, name):
    """A date from YYYY-MM-DD text, or None if nothing was given."""
    if not given:
        return None
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", given, re.ASCII):
        raise Refused(f"'{name}' must be in YYYY-MM-DD format")
    try:
        return datetime.date.fromisoformat(given)
    except ValueError:
        raise Refused(f"Invalid '{name}'") from None


def today():
    return datetime.datetime.now(MALAWI).date()


def answer(work, *args):
    try:
        return work(*args)
    except Refused as refusal:
        return error(*refusal.args)


def done(data, message, **extra):
    return {"status": "success", "message": message, **extra, "data": data}


def one(request, sql, values):
    """One row, with the client's own user_id. Gives the error answer if the query is refused."""
    def run(conn):
        row = conn.execute(sql, values).fetchone()
        return scope.unscoped(caller_of(request), row[0]) if row else None

    return with_database(run)


def rows_for(request, table, where, order):
    def fetch(conn, limit, offset, cursor):
        parts, values = [p for p, _ in where], [v for _, v in where]
        paged = cursor is not None
        clause = " and ".join([*parts, "id > %s"] if paged else parts)
        sql = f"select to_jsonb(t) from public.{table} t where {clause} order by "
        if paged:
            found = conn.execute(f"{sql} id limit %s", [*values, cursor, limit + 1])
            total = None
        else:
            total = conn.execute(f"select count(*) from public.{table} where {clause}",
                                 values).fetchone()[0]
            found = conn.execute(f"{sql} {order} limit %s offset %s", [*values, limit, offset])
        caller = caller_of(request)
        return [scope.unscoped(caller, row[0]) for row in found], total

    return listing(request, fetch, with_servings=False)


# ── favorites and history ───────────────────────────────────────────────────

def chosen(request, payload):
    """(stored user id, resource type, resource id) from a request body."""
    payload = payload if isinstance(payload, dict) else {}
    user_id, resource = text(payload.get("user_id")), text(payload.get("resource_type"))
    resource_id = payload.get("resource_id")
    if not user_id:
        raise Refused("'user_id' is required")
    if resource not in RESOURCES:
        raise Refused(f"'resource_type' must be one of: {', '.join(RESOURCES)}")
    if resource_id is None or resource_id == "":
        raise Refused("'resource_id' is required")
    found = None if isinstance(resource_id, bool) else food_id(js.string(resource_id))
    if found is None:
        raise Refused("'resource_id' must be a whole number")
    return owned(request, user_id), resource, found


def list_saved(request, table, order):
    where = [("user_id = %s", query_user(request))]
    if request.query_params.get("resource_type"):
        where.append(("resource_type = %s", request.query_params["resource_type"]))
    return rows_for(request, table, where, order)


def save(request, payload, table, refresh, message):
    """Saving the same thing again is not an error, and gives the row that is there."""
    values = chosen(request, payload)
    row = one(request, f"insert into public.{table} as t (user_id, resource_type, resource_id) "
              "values (%s, %s, %s) on conflict (user_id, resource_type, resource_id) "
              f"do update set {refresh} returning to_jsonb(t)", values)
    return done(row, message) if isinstance(row, dict) else row


def unfavorite(request, payload):
    values = chosen(request, payload)
    row = one(request, "delete from public.favorites t where user_id = %s and resource_type = %s "
              "and resource_id = %s returning to_jsonb(t)", values)
    if row is None:
        return done(None, "Not in favorites (nothing to remove)", removed=False)
    return done(None, "Removed from favorites", removed=True) if isinstance(row, dict) else row


@router.get("/favorites")
def favorites(request: Request):
    return answer(list_saved, request, "favorites", "created_at desc, id desc")


@router.post("/favorites")
async def add_favorite(request: Request):
    return await run_in_threadpool(answer, save, request, await body_of(request), "favorites",
                                   "user_id = excluded.user_id", "Saved to favorites")


@router.delete("/favorites")
async def remove_favorite(request: Request):
    return await run_in_threadpool(answer, unfavorite, request, await body_of(request))


@router.get("/history")
def history(request: Request):
    return answer(list_saved, request, "view_history", "viewed_at desc, id desc")


@router.post("/history")
async def add_view(request: Request):
    return await run_in_threadpool(answer, save, request, await body_of(request), "view_history",
                                   "viewed_at = now()", "Logged")


# ── the food log ────────────────────────────────────────────────────────────

def log_food(request, payload):
    payload = payload if isinstance(payload, dict) else {}
    user_id, meal = text(payload.get("user_id")), text(payload.get("meal_type")).lower()
    if not user_id:
        raise Refused("'user_id' is required")
    if meal not in MEALS:
        raise Refused(f"'meal_type' must be one of: {', '.join(MEALS)}")
    calories = number(payload.get("calories"))
    if calories is None or calories < 0:
        raise Refused("'calories' is required and must be a non-negative number")
    given = payload.get("entry_date")
    eaten = day(js.trim(js.string(given)) if given else None, "entry_date") or today()
    food = payload.get("food_name")
    food = js.trim(js.well_formed(js.string(food))) if food else None
    row = one(request, "insert into public.food_log_entries as t "
              "(user_id, meal_type, calories, food_name, entry_date) values (%s, %s, %s, %s, %s) "
              "returning to_jsonb(t)", (owned(request, user_id), meal, calories, food, eaten))
    return done(row, "Logged") if isinstance(row, dict) else row


def list_log(request):
    where = [("user_id = %s", query_user(request))]
    eaten = day(request.query_params.get("date"), "date")
    if eaten:
        where.append(("entry_date = %s", eaten))
    return rows_for(request, "food_log_entries", where,
                    "entry_date desc, created_at desc, id desc")


def one_entry(request, key):
    """Another developer's entry looks the same as one that is not there."""
    entry, tag = food_id(key), scope.owner(caller_of(request))
    if entry is None or not tag:
        raise Refused(*ENTRY_MISSING)
    row = one(request, "select to_jsonb(t) from public.food_log_entries t where id = %s "
              "and starts_with(user_id, %s)", (entry, f"{tag}:"))
    if row is None:
        raise Refused(*ENTRY_MISSING)
    return {"status": "success", "data": row} if isinstance(row, dict) else row


def delete_entry(request, key):
    user_id, entry = query_user(request, " to delete a log entry"), food_id(key)
    if entry is None:
        raise Refused(*ENTRY_MISSING)
    row = one(request, "delete from public.food_log_entries t where id = %s and user_id = %s "
              "returning to_jsonb(t)", (entry, user_id))
    if row is None:
        raise Refused(*ENTRY_MISSING)
    return done(None, "Log entry deleted") if isinstance(row, dict) else row


def summary(request):
    params = request.query_params
    user_id, period = query_user(request), (params.get("period") or "daily").lower()
    if period not in ("daily", "weekly"):
        raise Refused("'period' must be 'daily' or 'weekly'")
    end = day(params.get("date"), "date") or today()
    try:
        days = [end - datetime.timedelta(days=n) for n in range(6 if period == "weekly" else 0,
                                                                -1, -1)]
    except OverflowError:
        raise Refused("Invalid 'date'") from None

    def run(conn):
        return conn.execute(
            "select entry_date, meal_type, sum(calories), count(*) from public.food_log_entries "
            "where user_id = %s and entry_date between %s and %s group by 1, 2",
            (user_id, days[0], end)).fetchall()

    found = with_database(run)
    if not isinstance(found, list):
        return found
    by_meal, by_day = dict.fromkeys(MEALS, 0), dict.fromkeys(days, 0)
    for eaten, meal, calories, _ in found:
        by_meal[meal] += calories
        by_day[eaten] += calories
    total = sum(by_day.values())
    shared = {"by_meal": {meal: plain(v) for meal, v in by_meal.items()}}
    count = sum(row[3] for row in found)
    if period == "daily":
        data = {"period": "daily", "date": str(end), "total_calories": plain(total), **shared}
    else:
        data = {"period": "weekly", "start_date": str(days[0]), "end_date": str(end),
                "total_calories": plain(total), "average_daily_calories": rounded(total / 7),
                **shared,
                "by_date": [{"date": str(d), "total_calories": plain(v)}
                            for d, v in by_day.items()]}
    return {"status": "success",
            "data": {"user_id": params["user_id"], **data, "entry_count": count}}


def plain(value):
    return int(value) if value == int(value) else float(value)


@router.get("/log")
def food_log(request: Request):
    return answer(list_log, request)


@router.post("/log")
async def add_entry(request: Request):
    return await run_in_threadpool(answer, log_food, request, await body_of(request))


@router.delete("/log")
def delete_nothing():
    return error("Entry id required, e.g. DELETE /log/5?user_id=...")


@router.get("/log/summary")
def log_summary(request: Request):
    return answer(summary, request)


@router.get("/log/{key}")
def log_entry(key: str, request: Request):
    return answer(one_entry, request, key)


@router.delete("/log/{key}")
def remove_entry(key: str, request: Request):
    return answer(delete_entry, request, key)
