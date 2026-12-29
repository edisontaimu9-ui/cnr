"""GET /measures and /measures/convert. No database."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from cnr_api.clinical import measure_catalog

router = APIRouter(prefix="/measures", tags=["measures"])


def _first(request: Request) -> dict[str, str]:
    return {k: request.query_params.getlist(k)[0] for k in request.query_params}


@router.get("")
def list_measures(request: Request):
    status, body = measure_catalog.catalog(_first(request).get("section"))
    return JSONResponse(body, status_code=status)


@router.get("/convert")
def convert_measures(request: Request):
    status, body = measure_catalog.convert_units(_first(request))
    return JSONResponse(body, status_code=status)
