"""FHIR endpoints. Keys and audit are applied by auth/middleware.py."""

import datetime
import json
import logging

import psycopg
from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from psycopg.rows import dict_row

from cnr_api.clinical import refeeding, reference
from cnr_api.clinical.routes import database, load_nfpe
from cnr_api.core.config import settings
from cnr_api.fhir import (
    assessment,
    conformance,
    context,
    diagnosis,
    diagnosis_structured,
    document,
    growth,
    intervention,
    monitoring,
    ncp_codes,
    nutrition_assessment,
    questionnaire,
    r4,
    screening,
    terminology,
)
from cnr_api.ncp import terms as ncp_terms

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
                if not terms and not cursor.execute(
                        "select 1 from ncp_diagnosis_terms limit 1").fetchone():
                    error = "no terms are loaded"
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
    def run(body, now):
        return intervention.intervene(body, settings.fhir_base_url, now, terms=ncp_rows(body))

    return await operation(request, run)


def assessment_bundle_now(body, now):
    ref, error = None, None
    parameters = body.get("parameter") if isinstance(body, dict) else None
    wanted = any(isinstance(p, dict) and p.get("name") == "interpretNfpe"
                 and p.get("valueBoolean") is True
                 for p in (parameters if isinstance(parameters, list) else []))
    if wanted:
        try:
            ref = load_nfpe()
        except refeeding.ReferenceError_ as failed:
            error = str(failed)
    return nutrition_assessment.assess(body, settings.fhir_base_url, now, ref, error)


def ncp_rows(body):
    """{code: row} for the NCP codes in the request, or None when it has none."""
    codes = ncp_codes.sent(body)
    if not codes:
        return None
    try:
        with database() as conn, conn.cursor(row_factory=dict_row) as cursor:
            rows = ncp_terms.get(cursor, codes)
            if not rows and not ncp_terms.loaded(cursor):
                raise growth.Refused("The NCP terms are not loaded on this server, so the codes in this "
                                     "request cannot be checked.", 503, "not-supported")
            return rows
    except psycopg.Error as error:
        log.exception("could not read the NCP terms")
        raise growth.Refused("The NCP terms could not be read.", 503, "exception") from error


async def operation(request, run):
    """Parse the body, run a pure FHIR operation and map what it refuses."""
    try:
        body = json.loads(await request.body(), parse_constant=_not_json)
    except ValueError:
        return answer(growth.outcome("Invalid JSON body."), 400)
    now = datetime.datetime.now(datetime.UTC).isoformat(timespec="milliseconds")
    try:
        return answer(await run_in_threadpool(run, body, now.replace("+00:00", "Z")))
    except (nutrition_assessment.Failed, intervention.RefusedAll) as error:
        return answer(error.outcome, error.status)
    except growth.Refused as error:
        return answer(growth.outcome(error.message, error.code), error.status)


@router.post("/Bundle/$nutrition-assessment")
async def bundle_assessment(request: Request):
    return await operation(request, assessment_bundle_now)


@router.post("/QuestionnaireResponse/$validate")
async def validate_questionnaire_response(request: Request):
    def run(body, now):
        return nutrition_assessment.validate_response(body, settings.fhir_base_url, now)

    return await operation(request, run)


@router.get("/Questionnaire")
def questionnaires():
    return answer(questionnaire.search_bundle(settings.fhir_base_url))


@router.get("/Questionnaire/{form}")
def one_questionnaire(form: str):
    found = questionnaire.resource(settings.fhir_base_url, form)
    if not found:
        return answer(growth.outcome(f"Questionnaire/{form} not found.", "not-found"), 404)
    return answer(found)


@router.post("/Goal/$evaluate")
async def evaluate_goals(request: Request):
    def run(body, now):
        return monitoring.evaluate_goals(body, settings.fhir_base_url, now, terms=ncp_rows(body))

    return await operation(request, run)


@router.post("/CarePlan/$monitor")
async def monitor(request: Request):
    def run(body, now):
        return monitoring.monitor(body, settings.fhir_base_url, now, terms=ncp_rows(body))

    return await operation(request, run)


@router.post("/Bundle/$ncp-document")
async def ncp_document(request: Request):
    def run(body, now):
        return document.document(body, settings.fhir_base_url, now)

    return await operation(request, run)


@router.post("/Bundle/$validate-document")
async def validate_document(request: Request):
    def run(body, now):
        return document.validate_document(body, settings.fhir_base_url)

    return await operation(request, run)


@router.post("/$validate")
async def validate_resource(request: Request):
    def run(body, now):
        return r4.validate(body, settings.fhir_base_url)

    return await operation(request, run)


@router.post("/Bundle/$care-context")
async def care_context(request: Request):
    def run(body, now):
        return context.care_context(body, settings.fhir_base_url, now)

    return await operation(request, run)


@router.post("/ConceptMap/$translate")
async def translate(request: Request):
    def run(body, now):
        return terminology.translate(body, settings.fhir_base_url)

    return await operation(request, run)


@router.get("/ConceptMap/{name}")
def one_concept_map(name: str):
    found = terminology.concept_map(settings.fhir_base_url, name)
    if not found:
        return answer(growth.outcome(f"ConceptMap/{name} not found.", "not-found"), 404)
    return answer(found)


@router.get("/metadata")
def metadata():
    return answer(conformance.capability_statement(settings.fhir_base_url))


def load_diagnosis_terms():
    with database() as conn, conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute("select * from ncp_diagnosis_terms order by code limit 200")
        return cursor.fetchall()


# Before /CodeSystem/{name}, which would otherwise catch it.
@router.get("/CodeSystem/ncp-diagnosis")
def ncp_diagnosis_code_system():
    try:
        rows = load_diagnosis_terms()
    except psycopg.Error:
        log.exception("could not read ncp_diagnosis_terms")
        return answer(growth.outcome("Terminology query failed", "exception"), 500)
    return answer(conformance.ncp_code_system(
        settings.fhir_base_url, rows, diagnosis_structured.DEFAULT_EDITION))


def definition(kind, name):
    found = conformance.resource(settings.fhir_base_url, kind, name)
    if found is None:
        return answer(growth.outcome(f"{kind}/{name} not found.", "not-found"), 404)
    return answer(found)


@router.get("/CodeSystem/{name}")
def code_system(name: str):
    return definition("CodeSystem", name)


@router.get("/OperationDefinition/{name}")
def operation_definition(name: str):
    return definition("OperationDefinition", name)


@router.get("/StructureDefinition/{name}")
def structure_definition(name: str):
    return definition("StructureDefinition", name)
