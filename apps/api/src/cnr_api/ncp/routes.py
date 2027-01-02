"""Finding NCP terms. The whole list is for admins only: a search gives a few at a time and no pages."""

import logging

import psycopg
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from psycopg.rows import dict_row

from cnr_api.careplan.pes import renumbered
from cnr_api.core.config import settings
from cnr_api.ncp import terms

log = logging.getLogger(__name__)
router = APIRouter(prefix="/ncp")
SOURCE = ("Nutrition Care Process Terminology (eNCPT), 2020 edition, Academy of Nutrition and Dietetics. "
          "Used under licence.")


def failure(message, status):
    return JSONResponse({"status": "error", "message": message}, status)


def asked(work, *args):
    """(result, None), or (None, the answer that says why not)."""
    try:
        with (psycopg.connect(settings.database_url, connect_timeout=5) as conn,
              conn.cursor(row_factory=dict_row) as cursor):
            found = work(cursor, *args)
            if not found and not terms.loaded(cursor):
                return None, failure("The NCP terms are not loaded on this server.", 503)
            return found, None
    except psycopg.Error:
        log.exception("could not read the NCP terms")
        return None, failure("The NCP terms could not be read.", 503)


@router.get("/search")
def search(q: str = "", step: str = ""):
    q = q.strip()
    if len(q) > 100 or not any(len(w) > 1 for w in terms.words(q)):
        return failure("'q' must be a code such as FH-1.1, or words of 2 letters or more "
                       "(100 characters at most).", 400)
    if step and step not in terms.STEPS:
        return failure(f"'step' must be one of: {', '.join(terms.STEPS)}", 400)
    found, refused = asked(terms.find, q, step or None)
    if refused:
        return refused
    more = len(found) > terms.MOST
    found = [terms.shown(row) for row in found[:terms.MOST]]
    return {"status": "success", "count": len(found), "more": more, "data": found, "source": SOURCE,
            **({"message": "There are more. Add a word or a step to narrow the search."} if more else {})}


@router.get("/terms")
def every(prefix: str = ""):
    prefix = prefix.strip().upper()
    if prefix and prefix not in terms.DOMAINS:
        return failure(f"'prefix' must be one of: {', '.join(terms.DOMAINS)}", 400)
    found, refused = asked(terms.listed, prefix or None)
    return refused or {"status": "success", "count": len(found), "source": SOURCE, "data": [
        {**terms.shown(row), "parent_code": row["parent_code"], "anduid": row["anduid"]} for row in found]}


@router.get("/terms/{code}")
def one(code: str):
    code = code.strip().upper()
    if not terms.CODE.fullmatch(code):
        return failure("That is not an NCP code. One looks like FH-1.1.1.1.", 400)
    found, refused = asked(terms.get, [code])
    if refused:
        return refused
    if not found:
        return failure(renumbered(code) or f"{code} is not in the 2020 edition.", 404)
    row = found[code]
    return {"status": "success", "source": SOURCE, "data": {
        **terms.shown(row), "parent_code": row["parent_code"], "anduid": row["anduid"]}}
