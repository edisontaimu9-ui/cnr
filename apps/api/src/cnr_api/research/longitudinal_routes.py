"""/longitudinal/analyse, /cohort and /reference."""

import logging

import psycopg
from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool

from cnr_api.clinical import reference
from cnr_api.clinical.routes import failure, first_values
from cnr_api.fhir.routes import database
from cnr_api.foods.manage import body_of
from cnr_api.research import longitudinal, longitudinal_input

log = logging.getLogger(__name__)

router = APIRouter(prefix="/longitudinal", tags=["longitudinal"])


def success(message, data):
    return {"status": "success", "message": message, "data": data}


def with_database(read, work, body):
    read(body)  # refuse a bad request before opening the database
    try:
        with database() as conn:
            conn.autocommit = True  # so one failed lookup does not poison the next
            return work(body, reference.many_fetcher(conn))
    except psycopg.Error:
        log.exception("longitudinal analysis could not reach the database")
        return work(body, None)


async def answer(request, read, work, message):
    body = await body_of(request)
    if body is None:
        return failure("Invalid JSON body")
    try:
        data = await run_in_threadpool(with_database, read, work, body)
    except longitudinal.Refused as error:
        return failure(str(error))
    return success(message, data)


@router.post("/analyse")
async def analyse_route(request: Request):
    return await answer(request, longitudinal_input.read_one, longitudinal.analyse,
                        "Longitudinal outcomes analysis")


@router.post("/cohort")
async def cohort_route(request: Request):
    return await answer(request, longitudinal_input.read_cohort, longitudinal.cohort,
                        "Longitudinal cohort analysis")


@router.get("/reference")
def reference_route(request: Request):
    section = first_values(request).get("section")
    sections = longitudinal.REFERENCE["sections"]
    if section:
        if section not in sections:
            return failure(f"'section' must be one of: {', '.join(sections)}")
        return success("Longitudinal outcomes reference",
                       {"section": section, section: longitudinal.REFERENCE[section]})
    return success("Longitudinal outcomes reference", longitudinal.REFERENCE)
