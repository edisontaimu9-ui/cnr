"""/data-quality/audit and /data-quality/reference."""

import logging

import psycopg
from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool

from cnr_api.clinical import reference
from cnr_api.clinical.routes import failure, first_values
from cnr_api.fhir.routes import database
from cnr_api.foods.manage import body_of
from cnr_api.research import quality

log = logging.getLogger(__name__)

router = APIRouter(prefix="/data-quality", tags=["data quality"])


def success(message, data):
    return {"status": "success", "message": message, "data": data}


def run_audit(body):
    quality.read_request(body)  # refuse a bad request before opening the database
    try:
        with database() as conn:
            conn.autocommit = True  # so one failed lookup does not poison the next
            return quality.audit(body, reference.many_fetcher(conn))
    except psycopg.Error:
        log.exception("data quality audit could not reach the database")
        return quality.audit(body, None)


@router.post("/audit")
async def audit_route(request: Request):
    body = await body_of(request)
    if body is None:
        return failure("Invalid JSON body")
    try:
        data = await run_in_threadpool(run_audit, body)
    except quality.Refused as error:
        return failure(str(error))
    return success("Data quality audit", data)


@router.get("/reference")
def reference_route(request: Request):
    section = first_values(request).get("section")
    sections = quality.REFERENCE["sections"]
    if section:
        if section not in sections:
            return failure(f"'section' must be one of: {', '.join(sections)}")
        return success("Data quality reference",
                       {"section": section, section: quality.REFERENCE[section]})
    return success("Data quality reference", quality.REFERENCE)
