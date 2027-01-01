"""GET /foods/lookup: one food by name or barcode, from here first and then from outside.

Ported from lookupFoodCascade. Order: the foods table, approved packaged foods (barcode), the
fuzzy search, foods an outside source gave before, then USDA, Open Food Facts and FatSecret.
The old API's AI hint about a food's usual form is not ported.

Unlike the old API: a food kept from before is found by its words in any order, and only by whole
ones ("egg" no longer finds a kept "Eggplant"). A source that could not be reached is named.
"""

import json
import logging

import psycopg
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from cnr_api.foods import external, label, manage, matching
from cnr_api.foods.store import Store

log = logging.getLogger(__name__)
router = APIRouter(prefix="/foods", tags=["foods"])
WIDTH, FUZZY, MIN_SIMILARITY = 25, 8, 0.35
CLOSE = 10  # a smaller lead than this over the next food is not a confident match
LONGEST = 200
NOT_SURE = ("This match wasn't confident \u2014 the query didn't clearly favour it over other "
            "similarly-named foods. See 'alternates'.")


def shaped(row, source):
    """Local rows lack some names that outside ones have."""
    energy = row.get("energy_kcal")
    return {**row, "energy_kcal": row.get("kcal") if energy is None else energy,
            "barcode": row.get("barcode"), "external_id": row.get("external_id"),
            "source": source if row.get("source") is None else row["source"]}


def found_here(row, source, **extra):
    return {"food": shaped(row, source), "source": source, "cached": False, **extra}


def by_name(store, query):
    rows = store.named_like(query, WIDTH)
    wanted = query.strip().lower()
    exact = next((r for r in rows if (r.get("food_name") or "").strip().lower() == wanted), None)
    if exact or not rows:
        return found_here(exact, "local") if exact else None
    scored = matching.score_candidates(rows, query)
    if len(scored) > 1 and scored[0][0] - scored[1][0] < CLOSE:
        return found_here(scored[0][2], "local", alternates=[
            {"id": r["id"], "food_name": r["food_name"]} for _, _, r in scored[1:4]])
    return found_here(scored[0][2], "local")


def by_spelling(store, query):
    """(the closest food, whether it is a different form from the one asked for)."""
    def fetch(term, width):
        return store.fuzzy(term, width, MIN_SIMILARITY, "")

    rows = matching.search_ranked(fetch, query, FUZZY)
    if not rows:
        return None, False
    reasons = matching.score_candidates(rows[:1], query)[0][1]
    return (found_here(rows[0], "local_fuzzy"),
            "state_conflict" in reasons or "variety_conflict" in reasons)


def kept(conn, query, barcode):
    """A food that USDA or Open Food Facts gave before."""
    where = "e.barcode = %s" if barcode else "e.food_name ilike all(%s)"
    value = barcode or [f"%{word}%" for word in external.words(query)]
    if not value:
        return None
    rows = [r[0] for r in conn.execute(
        f"select to_jsonb(e) from public.external_foods_cache e where {where} "
        "and e.source <> 'fatsecret' order by e.id limit %s", (value, WIDTH))]
    if not barcode:
        rows = [r for r in rows if external.overlap(query, r["food_name"]) >= external.OVERLAP]
        rows = matching.rank_rows(rows, query)
    return rows[0] if rows else None


def save(conn, food):
    """The stored row, or None if it could not be stored."""
    names = ", ".join(external.COLUMNS)
    values = ", ".join(f"%({name})s" for name in external.COLUMNS)
    changes = ", ".join(f"{n} = excluded.{n}" for n in external.COLUMNS
                        if n not in ("source", "external_id"))
    try:
        return conn.execute(
            f"insert into public.external_foods_cache as e ({names}) values ({values}) "
            f"on conflict (source, external_id) do update set {changes} returning to_jsonb(e)",
            {**food, "raw_data": json.dumps(food["raw_data"])}).fetchone()[0]
    except psycopg.Error:
        log.exception("an outside food could not be kept")
        return None


def live(conn, sources, query="", barcode=""):
    """Ask outside, and keep what comes back. None if no source has it."""
    asked = [("barcode", barcode), ("name", query)]
    for kind, text in asked:
        food = external.recent(kind, text) if text else None
        if food:
            return {"food": food, "source": "fatsecret", "cached": True}
    for kind, text, ask in (("barcode", barcode, sources.open_food_facts),
                            ("barcode", barcode, sources.fatsecret_barcode),
                            ("name", query, sources.usda),
                            ("name", query, sources.fatsecret_name)):
        food = ask(text) if text else None
        if not food:
            continue
        if food["source"] == "fatsecret":
            stored = external.keep(kind, text, food)
        else:
            row = save(conn, food)
            stored, food = bool(row), row or food
        return {"food": food, "source": food["source"], "cached": False, "freshly_cached": stored}
    return None


def find(conn, sources, query="", barcode="", wider=False):
    """{food, source, cached, ...}, or None. `wider` skips the local foods."""
    store, other = Store(conn), None
    query, barcode = query.strip()[:LONGEST], barcode.strip()[:LONGEST]
    if query and not wider:
        found = by_name(store, query)
        if found:
            return found
    if barcode:
        row = conn.execute("select to_jsonb(p) from public.packaged_foods p where p.barcode = %s "
                           "and p.status = 'approved' order by p.id limit 1", (barcode,)
                           ).fetchone()
        if row:
            return found_here(row[0], "local_packaged")
    if query and not wider:
        other, conflicting = by_spelling(store, query)
        if other and not conflicting:
            return other
    row = kept(conn, query, barcode)
    if row:
        return {"food": row, "source": row["source"], "cached": True}
    # "Rice, soaked" is the answer to "cooked rice" only if nothing better is found
    return live(conn, sources, query, barcode) or other


def nothing_found(sources):
    body = {"status": "not_found", "message": "No match in local data or any external source"}
    if sources.down:
        body |= {"message": "No match in local data. Some external sources could not be reached, "
                            "so the food may still exist. Try again later",
                 "not_checked": sources.down}
    return JSONResponse(body, 404)


@router.get("/lookup")
def lookup_route(request: Request):
    """?tier=wider asks for the outside food although a local one exists."""
    params = request.query_params
    query, barcode = params.get("q", "").strip(), params.get("barcode", "").strip()
    if not query and not barcode:
        return manage.error("Provide 'q' (food name) or 'barcode'")
    sources = external.Sources()

    def run(conn):
        found = find(conn, sources, query, barcode, params.get("tier") == "wider")
        if not found:
            return nothing_found(sources)
        food, source = found["food"], found["source"]
        if params.get("with_servings") in manage.TRUE:
            food["serving_sizes"] = label.serving_sizes(food)
        body = {"status": "success", "source": source, "cached": found["cached"],
                "freshly_cached": found.get("freshly_cached", False), "data": food}
        if source in external.ATTRIBUTION:
            body["attribution"] = external.ATTRIBUTION[source]
        if found.get("alternates"):
            body |= {"ambiguous": True, "note": NOT_SURE, "alternates": found["alternates"]}
        return body

    return manage.with_database(run)
