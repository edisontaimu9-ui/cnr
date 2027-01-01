"""/glycaemic-index, /exchange, /renal, /formulas and /drug-interactions, ported from
handleGlycaemicIndex, handleExchange, handleRenal, handleFormulas, handleDrugInteractions,
handleDrugInteractionsSearch and handleBulkInsert.

The gate lets anyone with a key read, and only admins write. Unlike the old API: unknown
columns are refused by name; GET /exchange/{id}, /renal/{id} and /formulas/{id} give that row
(the old API ignored the id and listed everything); changing or deleting a row that is not there is a 404;
and a glycaemic entry cannot lose its name, keywords or source through bulk, PUT or PATCH.
"""

import json
import re
from dataclasses import dataclass

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from psycopg import sql

from cnr_api.foods import library
from cnr_api.foods.manage import body_of, error, food_id, listing, whole, with_database
from cnr_api.foods.store import like_literal


@dataclass(frozen=True)
class Table:
    path: str
    name: str
    label: str  # in bulk messages
    missing: str
    created: str
    replaced: str
    updated: str
    deleted: str
    order: str = "id"
    check: object = None  # (row, partial) -> message or None
    required: str = ""  # a column every bulk item must have
    equals: tuple = ()  # (query parameter, column) exact-match filters


def text(value):
    return isinstance(value, str) and value.strip()


def check_drug(row, partial=False):
    if (not partial or "drug" in row) and not text(row.get("drug")):
        return "'drug' is required"
    return None


def check_glycaemic(row, partial=False):
    """No GI/GL value without a name, something to match on and a traceable source."""
    if (not partial or "food_name" in row) and not text(row.get("food_name")):
        return "'food_name' is required"
    words = row.get("match_keywords")
    if (not partial or "match_keywords" in row) and not (
            isinstance(words, list) and words and all(text(w) for w in words)):
        return ("'match_keywords' is required — a non-empty array of lowercase keywords to "
                "match this entry against food names")
    if (not partial or "source" in row) and not text(row.get("source")):
        return "'source' (citation) is required — GI/GL values are never accepted without a traceable source"
    return None


TABLES = (
    Table("/glycaemic-index", "glycaemic_index_data", "glycaemic index entries",
          "Glycaemic index entry", "Glycaemic index entry created",
          "Glycaemic index entry updated", "Glycaemic index entry updated",
          "Glycaemic index entry {} deleted", order="food_name", check=check_glycaemic,
          required="food_name"),
    Table("/exchange", "exchange_lists", "exchange entries", "Exchange entry",
          "Exchange list entry created", "Exchange entry replaced", "Exchange entry updated",
          "Exchange entry {} deleted", equals=(("type", "exchange_type"),)),
    Table("/renal", "renal_foods", "renal entries", "Renal entry", "Renal food entry created",
          "Renal entry replaced", "Renal entry updated", "Renal entry {} deleted"),
    Table("/formulas", "enteral_formulas", "formulas", "Formula", "Formula created",
          "Formula replaced", "Formula updated", "Formula {} deleted",
          equals=(("route", "route"),)),
    Table("/drug-interactions", "drug_nutrient_interactions", "drug-nutrient interaction entries",
          "Drug-nutrient interaction entry", "Drug-nutrient interaction entry created",
          "Drug-nutrient interaction entry replaced", "Drug-nutrient interaction entry updated",
          "Drug-nutrient interaction entry {} deleted", check=check_drug, required="drug",
          equals=(("category", "category"), ("severity", "severity"))),
)


def filters(table, params):
    found = [(f"{column} = %s", params[name]) for name, column in table.equals if params.get(name)]
    if table.path == "/glycaemic-index" and params.get("search"):
        found.append(("food_name ilike %s", f"%{like_literal(params['search'])}%"))
    return found


STOPWORDS = frozenset(["the", "and", "for", "with", "what", "is", "are", "how", "much", "many", "does", "that", "this", "can", "should", "have", "has", "from", "about", "into", "per", "food", "foods", "you", "your", "tell", "me", "please", "need", "want", "would", "could", "give", "list", "any"])


def keywords(query):
    words = re.sub(r"[^a-z0-9\s]", " ", query.lower()).split()
    return [w for w in words if len(w) >= 3 and w not in STOPWORDS]


def best_matches(rows, words):
    """Up to eight rows containing the most of the words anywhere in them."""
    scored = []
    for row in rows:
        everything = json.dumps(row, ensure_ascii=False, separators=(",", ":")).lower()
        score = sum(word in everything for word in words)
        if score:
            scored.append({**row, "match_score": score})
    return sorted(scored, key=lambda r: -r["match_score"])[:8]


search_router = APIRouter(tags=["foods"])


@search_router.get("/drug-interactions/search")
def search_interactions(request: Request):
    params = request.query_params
    query = params.get("q") or params.get("drug") or ""
    if not query.strip():
        return error("'q' (or 'drug') query param is required")
    words = keywords(query)
    if not words:
        return {"status": "success", "message": "Query too short/generic to search on",
                "query": query, "data": []}
    scan = min(max(whole(params, "scan_limit", 300), 1), 1000)

    def run(conn):
        rows = conn.execute("select to_jsonb(t) from public.drug_nutrient_interactions as t "
                            "order by id limit %s", (scan,))
        found = best_matches([r[0] for r in rows], words)
        return {"status": "success", "query": query, "count": len(found), "data": found}

    return with_database(run)


def page(conn, table, where, limit, offset, cursor):
    """(rows, total or None), the same two ways of paging as /foods."""
    name = sql.Identifier("public", table.name)
    parts, values = [p for p, _ in where], [v for _, v in where]
    if cursor is not None:
        parts.append("id > %s")
        values.append(cursor)
    clause = sql.SQL((" where " + " and ".join(parts)) if parts else "")
    select = sql.SQL("select to_jsonb(t) from {} as t{} order by {} limit %s offset %s")
    if cursor is not None:
        query = select.format(name, clause, sql.Identifier("id"))
        return [r[0] for r in conn.execute(query, [*values, limit + 1, 0])], None
    count = sql.SQL("select count(*) from {}{}").format(name, clause)
    total = conn.execute(count, values).fetchone()[0]
    order = sql.SQL(", ").join(map(sql.Identifier, dict.fromkeys((table.order, "id"))))
    query = select.format(name, clause, order)
    return [r[0] for r in conn.execute(query, [*values, limit, offset])], total


async def create_many(table, request):
    body = await body_of(request)
    items = body.get("items") if isinstance(body, dict) else None
    if not isinstance(items, list) or not items:
        return error("'items' must be a non-empty array")
    if len(items) > library.BULK_MAX:
        return error(f"Too many items — max {library.BULK_MAX} per request, got {len(items)}")
    for i, item in enumerate(items):
        if not isinstance(item, dict) or (table.required and not item.get(table.required)):
            wanted = table.required
            return error(f"Item at index {i} is missing required field '{wanted}'" if wanted
                         else f"Item at index {i} must be an object")
        problem = table.check(item) if table.check else None
        if problem:
            return error(f"Item at index {i}: {problem}")

    def run(conn):
        made = library.insert(conn, items, table.name)
        return {"status": "success", "message": f"{len(made)} {table.label} created",
                "count": len(made), "data": made}

    return await run_in_threadpool(with_database, run)


def router_for(table):
    router = APIRouter(prefix=table.path, tags=["foods"])

    def not_found():
        return error(f"{table.missing} not found", 404)

    @router.get("")
    def list_rows(request: Request):
        where = filters(table, request.query_params)

        def fetch(conn, limit, offset, cursor):
            return page(conn, table, where, limit, offset, cursor)

        return listing(request, fetch, with_servings=False)

    @router.get("/{key}")
    def one_row(key: str):
        number = food_id(key)
        if number is None:
            return not_found()

        def run(conn):
            query = sql.SQL("select to_jsonb(t) from {} as t where id = %s").format(
                sql.Identifier("public", table.name))
            row = conn.execute(query, (number,)).fetchone()
            return {"status": "success", "data": row[0]} if row else not_found()

        return with_database(run)

    @router.post("")
    async def create(request: Request):
        row = await body_of(request)
        if not isinstance(row, dict) or not (row or table.check):
            return error("'food_name' is required" if table.check else "Request body required")
        problem = table.check(row) if table.check else None
        if problem:
            return error(problem)

        def run(conn):
            made = library.insert(conn, [row], table.name)[0]
            return {"status": "success", "message": table.created, "data": made}

        return await run_in_threadpool(with_database, run)

    @router.post("/bulk")
    async def bulk(request: Request):
        return await create_many(table, request)

    async def change(key, request, replace):
        number = food_id(key)
        if number is None:
            return not_found()
        row = await body_of(request)
        if not isinstance(row, dict):
            return error("Request body required")
        problem = table.check(row, partial=True) if table.check else None
        if problem:
            return error(problem)

        def run(conn):
            done = library.update(conn, number, row, replace, table.name)
            if done is None:
                return not_found()
            return {"status": "success", "data": done,
                    "message": table.replaced if replace else table.updated}

        return await run_in_threadpool(with_database, run)

    @router.put("/{key}")
    async def replace_row(key: str, request: Request):
        return await change(key, request, True)

    @router.patch("/{key}")
    async def update_row(key: str, request: Request):
        return await change(key, request, False)

    @router.delete("/{key}")
    def delete_row(key: str):
        number = food_id(key)

        def run(conn):
            if number is None or not library.delete(conn, number, table.name):
                return not_found()
            return {"status": "success", "message": table.deleted.format(number), "data": None}

        return with_database(run)

    return router


routers = tuple(map(router_for, TABLES))
