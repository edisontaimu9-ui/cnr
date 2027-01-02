"""Who changed a food, when, and what it said before: /admin/food-changes.

The writes of /foods go through here, so that a change and its record are kept together or not at
all. Undoing one is a change too, so it is recorded and can itself be undone.
"""

from fastapi import APIRouter, Request
from psycopg import sql
from psycopg.types.json import Jsonb

from cnr_api.auth.admin_views import at_most, page, rows
from cnr_api.foods import library
from cnr_api.foods.manage import error, food_id, with_database

router = APIRouter(prefix="/admin/food-changes")
# A change can be undone while the food still says what the change made it say, and a deletion
# while the food is gone. Otherwise a newer change would be lost without a word.
CAN_UNDO = """case action
  when 'changed' then exists (select from public.foods f
                              where f.id = c.food_id and to_jsonb(f) @> c.after)
  when 'deleted' then not exists (select from public.foods f where f.id = c.food_id)
    and not exists (select from public.food_changes n where n.food_id = c.food_id and n.id > c.id)
  else false end"""


def record(conn, food, action, who, before=None, after=None, undoes=None):
    conn.execute(
        "insert into public.food_changes (food_id, food_name, action, actor, before, after, "
        "undoes) values (%s, %s, %s, %s, %s, %s, %s)",
        (food["id"], food.get("food_name"), action, who,
         None if before is None else Jsonb(before), None if after is None else Jsonb(after),
         undoes))


def held(conn, number):
    """The row as it is now, kept from changing until the transaction ends. None if it is gone."""
    row = conn.execute("select to_jsonb(f) from public.foods f where id = %s for update",
                       (number,)).fetchone()
    return row and row[0]


def insert(conn, items, who):
    with conn.transaction():
        made = library.insert(conn, items)
        for food in made:
            record(conn, food, "added", who, after=food)
    return made


def update(conn, number, row, replace, who, undoes=None):
    with conn.transaction():
        before = held(conn, number)
        done = library.update(conn, number, row, replace)
        if done is None:
            return None
        changed = [name for name in done if done[name] != before[name]]
        if changed:
            record(conn, before, "changed", who, {n: before[n] for n in changed},
                   {n: done[n] for n in changed}, undoes)
    return done


def delete(conn, number, who):
    with conn.transaction():
        before = held(conn, number)
        if before is None:
            return False
        library.delete(conn, number)
        record(conn, before, "deleted", who, before)
    return True


def put_back(conn, food):
    """The same food with the same id, which favourites and logs refer to."""
    names = sql.SQL(", ").join(map(sql.Identifier, sorted(set(food) & library.columns(conn))))
    conn.execute(sql.SQL(
        "insert into public.foods ({names}) overriding system value select {names} "
        "from jsonb_populate_record(null::public.foods, %s)").format(names=names), (Jsonb(food),))
    return held(conn, food["id"])


def undo(conn, number, who):
    with conn.transaction():
        change = conn.execute("select food_id, action, before from public.food_changes "
                              "where id = %s", (number,)).fetchone() if number else None
        if not change:
            return error("There is no such change", 404)
        food, action, before = change
        held(conn, food)  # before looking, as two people can press the button at once
        able = conn.execute(f"select {CAN_UNDO} from public.food_changes c where id = %s",
                            (number,)).fetchone()[0]
        if not able:
            return error("This can't be undone: the food has been changed again since, or this "
                         "is undone already. Undo the newest change first.", 409)
        if action == "deleted":
            done = put_back(conn, before)
            record(conn, done, "added", who, after=done, undoes=number)
        else:
            done = update(conn, food, before, False, who, undoes=number)
    return {"status": "success", "message": "The change is undone", "data": done}


def changes_data(conn, food, limit, offset):
    where = "where food_id = %s" if food is not None else ""
    values = [] if food is None else [food]
    found = rows(conn, f"select to_jsonb(c) || jsonb_build_object('can_undo', {CAN_UNDO}) "
                       f"from public.food_changes c {where} order by id desc limit %s offset %s",
                 (*values, limit + 1, offset))
    return {"changes": found[:limit], "has_more": len(found) > limit}


@router.get("")
def list_changes(request: Request):
    params = request.query_params
    food = food_id(params["food"]) if params.get("food") else None
    if params.get("food") and food is None:
        return error("'food' must be a food's id")
    return page(changes_data, food, at_most(params, "limit", 30, 100),
                at_most(params, "offset", 0, 1_000_000))


@router.post("/{number}/undo")
def undo_change(number: str, request: Request):
    return with_database(undo, food_id(number), request.state.caller.label)
