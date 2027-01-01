"""The food, exchange, formula and interaction rows /rag/ask reads.

row_to_json keeps the columns in table order. That matters here: long rows are cut short before
the model sees them, so the first columns are the ones it gets.
"""

import logging

import psycopg

from cnr_api.foods import external, lookup, matching
from cnr_api.foods import store as foods
from cnr_api.research import jsvalues as js

log = logging.getLogger(__name__)
SCAN_LIMIT = 2000
BEST = 8
MAX_TERMS = 6
MIN_SIMILARITY = 0.35


def quietly(work, *args):
    """The rows, or none if this source cannot be read. The other sources still answer."""
    try:
        return work(*args)
    except psycopg.Error:
        log.exception("/rag/ask could not read a source")
        return []


def select(conn, table, where, values, limit, order=" order by id"):
    query = f"select row_to_json(t) from public.{table} t where {where}{order} limit %s"
    return [r[0] for r in conn.execute(query, (*values, limit))]


def named(conn, table, column, term, limit):
    pattern = f"%{foods.like_literal(term).replace('*', '%')}%"
    status = " and status = 'approved'" if table == "packaged_foods" else ""
    return select(conn, table, f"{column} ilike %s{status}", (pattern,), limit)


def by_terms(conn, table, column, terms, limit):
    """One row per term in turn, so a food with many variants leaves room for the next."""
    found = [named(conn, table, column, term, limit)
             for term in list(dict.fromkeys(terms))[:MAX_TERMS]]
    merged = {}
    for i in range(max(map(len, found), default=0)):
        for rows in found:
            if i < len(rows):
                merged.setdefault(rows[i]["id"], rows[i])
    return list(merged.values())[:limit]


def containing(conn, table, words):
    """Up to eight rows holding the most of the words anywhere in them."""
    scored = []
    for row in select(conn, table, "true", (), SCAN_LIMIT) if words else []:
        everything = js.dumps(row).lower()
        score = sum(word in everything for word in words)
        if score:
            scored.append((score, row))
    return [row for _, row in sorted(scored, key=lambda s: -s[0])[:BEST]]


def shaped(row, source):
    """Add the names an external food row has, where a local one lacks them."""
    def first(*names):
        return next((row[n] for n in names if row.get(n) is not None), None)

    return {**row, "energy_kcal": first("energy_kcal", "kcal"), "barcode": row.get("barcode"),
            "source": source if row.get("source") is None else row["source"],
            "external_id": row.get("external_id")}


def cached_external(conn, where, value):
    """A food an external source gave before."""
    rows = select(conn, "external_foods_cache", f"{where} and source <> 'fatsecret'", (value,), 1,
                  order="")
    return [(rows[0]["source"], rows[0])] if rows else []


def outside(conn, query="", barcode=""):
    """A food from USDA, Open Food Facts or FatSecret, asked now."""
    found = lookup.live(conn, external.Sources(), query[:lookup.LONGEST], barcode)
    return [(found["source"], found["food"])] if found else []


def by_barcode(conn, barcode):
    """[(source, row)], or nothing."""
    rows = select(conn, "packaged_foods", "barcode = %s and status = 'approved'", (barcode,), 1)
    if rows:
        return [("local_packaged", shaped(rows[0], "local_packaged"))]
    return cached_external(conn, "barcode = %s", barcode) or outside(conn, barcode=barcode)


def by_spelling(conn, query):
    """[(source, row)] for a name no exact search found, or nothing."""
    def fetch(term, width):
        return foods.Store(conn).fuzzy(term, width, MIN_SIMILARITY, "")

    def local(food):
        rows = select(conn, "foods", "id = %s", (food["id"],), 1)
        return [("local_fuzzy", shaped(rows[0], "local_fuzzy"))] if rows else []

    best = quietly(matching.search_ranked, fetch, query)
    if best:
        reasons = matching.score_candidates(best[:1], query)[0][1]
        # "Rice, soaked" is not the answer to "cooked rice" if something better is known
        if "state_conflict" not in reasons and "variety_conflict" not in reasons:
            return local(best[0])
    pattern = f"%{foods.like_literal(query).replace('*', '%')}%"
    return (quietly(cached_external, conn, "food_name ilike %s", pattern)
            or quietly(outside, conn, query) or (local(best[0]) if best else []))
