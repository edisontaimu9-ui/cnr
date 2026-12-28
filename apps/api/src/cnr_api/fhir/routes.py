"""FHIR endpoints. Not authenticated yet, so not for live traffic."""

import datetime
import json
import logging

import psycopg
from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from psycopg.rows import dict_row

from cnr_api.clinical import reference
from cnr_api.clinical.routes import database
from cnr_api.core.config import settings
from cnr_api.fhir import (
    assessment,
    diagnosis,
    diagnosis_structured,
    growth,
    intervention,
    screening,
)

log = logging.getLogger(__name__)
router = APIRouter(prefix="/fhir", tags=["fhir"])


def answer(content, status=200):
    headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
    return JSONResponse(content, status_code=status, headers=headers,
                        media_type="application/fhir+json; charset=utf-8")


def _not_json(constant):
    raise ValueError(constant)


def evaluate_growth_now(body):
    now = datetime.datetime.now(datetime.UTC)
    with database() as conn:
        return growth.evaluate(body, settings.fhir_base_url, reference.fetcher(conn),
                               reference.fenton_row(conn), now)


@router.post("/Observation/$evaluate-growth")
async def evaluate_growth(request: Request):
    try:
        body = json.loads(await request.body(), parse_constant=_not_json)
    except ValueError:
        return answer(growth.outcome("Invalid JSON body."), 400)
    try:
        return answer(await run_in_threadpool(evaluate_growth_now, body))
    except growth.Refused as error:
        return answer(growth.outcome(error.message, error.code), error.status)
    except psycopg.Error:
        log.exception("growth lookup failed")
        return answer(growth.outcome("Growth lookup failed", "exception"), 502)


@router.post("/Observation/$screen")
async def screen(request: Request):
    try:
        body = json.loads(await request.body(), parse_constant=_not_json)
    except ValueError:
        return answer(growth.outcome("Invalid JSON body."), 400)
    now = datetime.datetime.now(datetime.UTC).isoformat(timespec="milliseconds")
    try:
        return answer(screening.screen(body, settings.fhir_base_url, now.replace("+00:00", "Z")))
    except growth.Refused as error:
        return answer(growth.outcome(error.message, error.code), error.status)


@router.post("/Observation/$assess-nutrition")
async def assess_nutrition(request: Request):
    try:
        body = json.loads(await request.body(), parse_constant=_not_json)
    except ValueError:
        return answer(growth.outcome("Invalid JSON body."), 400)
    now = datetime.datetime.now(datetime.UTC).isoformat(timespec="milliseconds")
    try:
        return answer(assessment.assess(body, settings.fhir_base_url, now.replace("+00:00", "Z")))
    except growth.Refused as error:
        return answer(growth.outcome(error.message, error.code), error.status)


def diagnose_now(body, now):
    codes = diagnosis.codes_requested(body)
    terms, error = {}, None
    if codes:
        try:
            with database() as conn, conn.cursor(row_factory=dict_row) as cursor:
                cursor.execute("select * from ncp_diagnosis_terms where code = any(%s)", [codes])
                terms = {row["code"]: row for row in cursor.fetchall()}
        except psycopg.Error:
            log.exception("could not read ncp_diagnosis_terms")
            error = "query failed"
    return diagnosis_structured.diagnose_structured(body, settings.fhir_base_url, now, terms,
                                                    error)


@router.post("/Condition/$diagnose")
async def diagnose(request: Request):
    try:
        body = json.loads(await request.body(), parse_constant=_not_json)
    except ValueError:
        return answer(growth.outcome("Invalid JSON body."), 400)
    now = datetime.datetime.now(datetime.UTC).isoformat(timespec="milliseconds")
    try:
        return answer(await run_in_threadpool(diagnose_now, body, now.replace("+00:00", "Z")))
    except intervention.RefusedAll as error:
        return answer(error.outcome, error.status)
    except growth.Refused as error:
        return answer(growth.outcome(error.message, error.code), error.status)


@router.post("/CarePlan/$intervene")
async def intervene(request: Request):
    try:
        body = json.loads(await request.body(), parse_constant=_not_json)
    except ValueError:
        return answer(growth.outcome("Invalid JSON body."), 400)
    now = datetime.datetime.now(datetime.UTC).isoformat(timespec="milliseconds")
    try:
        return answer(intervention.intervene(body, settings.fhir_base_url,
                                             now.replace("+00:00", "Z")))
    except intervention.RefusedAll as error:
        return answer(error.outcome, error.status)
    except growth.Refused as error:
        return answer(growth.outcome(error.message, error.code), error.status)
