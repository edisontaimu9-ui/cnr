"""/epidemiology/analyse, /counts and /reference."""

from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool

from cnr_api.clinical.routes import failure, first_values
from cnr_api.foods.manage import body_of
from cnr_api.research import epidemiology

router = APIRouter(prefix="/epidemiology", tags=["epidemiology"])


def success(message, data):
    return {"status": "success", "message": message, "data": data}


async def answer(request, work, message):
    body = await body_of(request)
    if body is None:
        return failure("Invalid JSON body")
    try:
        data = await run_in_threadpool(work, body)
    except epidemiology.Refused as error:
        return failure(str(error))
    return success(message, data)


@router.post("/analyse")
async def analyse_route(request: Request):
    return await answer(request, epidemiology.analyse, "Nutrition epidemiology analysis")


@router.post("/counts")
async def counts_route(request: Request):
    return await answer(request, epidemiology.counts, "Nutrition epidemiology from counts")


@router.get("/reference")
def reference_route(request: Request):
    section = first_values(request).get("section")
    sections = epidemiology.REFERENCE["sections"]
    if section:
        if section not in sections:
            return failure(f"'section' must be one of: {', '.join(sections)}")
        return success("Nutrition epidemiology reference",
                       {"section": section, section: epidemiology.REFERENCE[section]})
    return success("Nutrition epidemiology reference", epidemiology.REFERENCE)
