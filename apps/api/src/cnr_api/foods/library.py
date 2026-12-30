"""The foods table itself: listing, reading and changing rows."""

import re

from psycopg import sql
from psycopg.types.json import Jsonb

from cnr_api.foods.store import like_literal

BABY_CATEGORY = "Baby foods"
BABY_WORDS = re.compile(
    r"\b(baby|babies|infant|infants|toddler|weaning|nestum|cerelac|lactogen|formula|puree|purée)\b",
    re.IGNORECASE | re.ASCII)
LIST_COLUMNS = (
    "id", "food_name", "category", "measure", "weight_g", "kcal", "kj", "protein_g",
    "carbs_g", "fat_g", "fiber_g", "safa_g", "sugar_total_g", "vita_rae_mcg", "vitc_mg",
    "vitd_mcg", "vitb12_mcg", "folate_mcg", "calcium_mg", "iron_mg", "zinc_mg",
    "magnesium_mg", "potassium_mg", "sodium_mg", "iodine_mcg",
)
BULK_MAX = 500


class Invalid(Exception):
    pass


def _contains(text):
    return f"%{like_literal(text).replace('*', '%')}%"


def _where(search="", category="", without_baby=False):
    parts, values = [], []
    if category:
        parts.append("category = %s")
        values.append(category)
    if search:
        parts.append("food_name ilike %s")
        values.append(_contains(search))
    if without_baby:
        parts.append("(category is null or category <> %s)")
        values.append(BABY_CATEGORY)
    return (" where " + " and ".join(parts) if parts else ""), values


def _select(where, tail):
    columns = ", ".join(LIST_COLUMNS)
    return (f"select to_jsonb(t) from (select {columns} from public.foods{where} {tail}) t")


def page(conn, search, category, limit, offset=0, cursor=None, include_baby=False):
    """(rows, total or None). With a cursor (0 to start) rows go by id and nothing is counted."""
    without_baby = bool(search and not category and not include_baby
                        and not BABY_WORDS.search(search))
    if without_baby:
        # Fall back to everything if the search would otherwise find nothing.
        where, values = _where(search, category, True)
        without_baby = bool(conn.execute(
            f"select 1 from public.foods{where} limit 1", values).fetchone())
    where, values = _where(search, category, without_baby)
    return _page(conn, where, values, limit, offset, cursor)


def baby(conn, search, limit, offset=0, cursor=None):
    where, values = _where(search, BABY_CATEGORY)
    return _page(conn, where, values, limit, offset, cursor)


def _page(conn, where, values, limit, offset, cursor):
    if cursor is not None:
        where = f"{where} and id > %s" if where else " where id > %s"
        query = _select(where, "order by id limit %s")
        return [r[0] for r in conn.execute(query, [*values, cursor, limit + 1])], None
    total = conn.execute(f"select count(*) from public.foods{where}", values).fetchone()[0]
    query = _select(where, "order by food_name limit %s offset %s")
    return [r[0] for r in conn.execute(query, [*values, limit, offset])], total


def columns(conn, table="foods", writing=False):
    """The table's column names. With writing, leave out those Postgres always fills itself."""
    extra = " and identity_generation is distinct from 'ALWAYS'" if writing else ""
    rows = conn.execute(
        "select column_name from information_schema.columns "
        f"where table_schema = 'public' and table_name = %s and is_generated = 'NEVER'{extra}",
        (table,))
    return {r[0] for r in rows}


def _checked(conn, row, allowed=None):
    """The row's column names, refusing anything that is not a column."""
    if not isinstance(row, dict) or not row:
        raise Invalid("Request body required")
    allowed = columns(conn) if allowed is None else allowed
    unknown = sorted(set(row) - allowed)
    if unknown:
        raise Invalid(f"Unknown column(s): {', '.join(unknown[:10])}")
    return list(row)


def _names(names):
    return sql.SQL(", ").join(map(sql.Identifier, names))


def insert(conn, rows, table="foods"):
    """Add rows, all or none. Values are converted to the column types by Postgres."""
    allowed, made = columns(conn, table, writing=True), []
    with conn.transaction():
        for row in rows:
            names = _checked(conn, row, allowed)
            query = sql.SQL(
                "insert into {table} ({names}) select {names} from "
                "jsonb_populate_record(null::{table}, %s) "
                "returning to_jsonb({short}.*)").format(
                    table=sql.Identifier("public", table), short=sql.Identifier(table),
                    names=_names(names))
            made.append(conn.execute(query, (Jsonb(row),)).fetchone()[0])
    return made


def update(conn, row_id, row, replace=False, table="foods"):
    """The changed row, or None if there is no such row."""
    allowed = columns(conn, table, writing=True)
    if isinstance(row, dict) and str(row.get("id")) == str(row_id):
        row = {name: value for name, value in row.items() if name != "id"}
    names = _checked(conn, row, allowed)
    if replace:
        missing = sorted(allowed - set(row) - {"id", "created_at", "updated_at"})
        if missing:
            raise Invalid("PUT replaces the whole row. Use PATCH, or also send: "
                          f"{', '.join(missing[:10])}")
    names = [n for n in names if n != "id"]
    if not names:
        raise Invalid("Nothing to change")
    target = sql.SQL("({})").format(_names(names))
    if len(names) == 1:
        target = sql.Identifier(names[0])
    query = sql.SQL(
        "update {table} f set {target} = (select {names} from "
        "jsonb_populate_record(null::{table}, %s)) where f.id = %s "
        "returning to_jsonb(f.*)").format(
            table=sql.Identifier("public", table), target=target, names=_names(names))
    done = conn.execute(query, (Jsonb(row), row_id)).fetchone()
    return done[0] if done else None


def delete(conn, row_id, table="foods"):
    query = sql.SQL("delete from {} where id = %s returning id").format(
        sql.Identifier("public", table))
    return conn.execute(query, (row_id,)).fetchone() is not None
