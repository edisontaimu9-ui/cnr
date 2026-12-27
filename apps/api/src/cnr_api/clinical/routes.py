"""Calculators. No database. Not authenticated yet, so not for live traffic."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from cnr_api.clinical import muac

router = APIRouter(tags=["calculators"])


@router.get("/muac/classify")
def classify_muac(request: Request):
    query = request.query_params
    params = {name: query.getlist(name)[0] for name in query}
    try:
        age, muac_cm, scheme, maternal = muac.parse(params)
    except muac.InputError as error:
        return JSONResponse({"status": "error", "message": str(error)}, status_code=400)
    result = muac.classify(age, muac_cm, scheme, maternal)
    data = {"age_months": age}
    if maternal:
        data["maternal_status"] = maternal
    data |= result | {"source": muac.SOURCES[result["scheme"]], "note": muac.NOTE}
    return {"status": "success", "message": "MUAC classification", "data": data}
