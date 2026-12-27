"""Calculators. No database. Not authenticated yet, so not for live traffic."""

import psycopg
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from cnr_api.clinical import growth, muac, paediatric, reference
from cnr_api.core.config import settings

router = APIRouter(tags=["calculators"])


def first_values(request):
    query = request.query_params
    return {name: query.getlist(name)[0] for name in query}


def failure(message, status=400):
    return JSONResponse({"status": "error", "message": message}, status_code=status)


def database():
    return psycopg.connect(settings.database_url, connect_timeout=5, autocommit=True)


@router.get("/muac/classify")
def classify_muac(request: Request):
    try:
        age, muac_cm, scheme, maternal = muac.parse(first_values(request))
    except muac.InputError as error:
        return failure(str(error))
    result = muac.classify(age, muac_cm, scheme, maternal)
    data = {"age_months": age}
    if maternal:
        data["maternal_status"] = maternal
    data |= result | {"source": muac.SOURCES[result["scheme"]], "note": muac.NOTE}
    return {"status": "success", "message": "MUAC classification", "data": data}


@router.get("/growth/assess")
def assess_growth(request: Request):
    params = first_values(request)
    try:
        sex, age, _ = growth.parse_assess(params)
        with database() as conn:
            result = growth.assess(params, reference.fetcher(conn))
    except growth.InputError as error:
        return failure(str(error))
    data = {"sex": sex, "age_months": age, **result, "note": growth.ASSESS_NOTE}
    return {"status": "success", "message": "Growth assessment", "data": data}


@router.get("/bmi-for-age/classify")
def classify_bmi_for_age(request: Request):
    try:
        sex, age, bmi = growth.parse_bmi_for_age(first_values(request))
    except growth.InputError as error:
        return failure(str(error))
    with database() as conn:
        rows = reference.fetcher(conn)("bmi_for_age", {"sex": sex, "age_months": age}, 1)
    if not rows:
        return failure("BMI-for-age reference row (has sql/012 been run and the table seeded?) "
                       "not found", 404)
    data = {
        "sex": sex,
        "age_months": age,
        **growth.classify_bmi_for_age(rows[0], bmi),
        "source": rows[0].get("source"),
        "note": growth.BMI_NOTE,
    }
    return {"status": "success", "message": "BMI-for-age classification", "data": data}


PAEDIATRIC = {"protein": paediatric.protein, "fluid": paediatric.fluid}


@router.post("/paediatric/{name}")
@router.post("/pediatric/{name}")
async def paediatric_calculator(name: str, request: Request):
    if name not in PAEDIATRIC:
        return failure("Not found", 404)
    try:
        body = await request.json()
    except ValueError:
        body = None
    if body is None:
        return failure("Invalid JSON body")
    try:
        data = PAEDIATRIC[name](body)
    except paediatric.InputError as error:
        return failure(str(error))
    return {"status": "success", "message": f"Paediatric nutrition: {name}", "data": data}
