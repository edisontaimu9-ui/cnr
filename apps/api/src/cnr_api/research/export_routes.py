"""/export/dataset, /verify and /reference."""

from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool

from cnr_api.clinical.routes import failure, first_values
from cnr_api.foods.manage import body_of
from cnr_api.research import export, harmonise
from cnr_api.research.routes import read_terms, success

router = APIRouter(prefix="/export", tags=["export"])


def run_dataset(body, api_version):
    terms, error = read_terms() if harmonise.needs_terms(body) else (None, None)
    return export.export_dataset(body, terms, error, api_version)


async def answer(request, work, message, *extra):
    body = await body_of(request)
    if body is None:
        return failure("Invalid JSON body")
    try:
        data = await run_in_threadpool(work, body, *extra)
    except (export.Refused, harmonise.Refused) as error:
        return failure(str(error))
    return success(message, data)


@router.post("/dataset")
async def dataset_route(request: Request):
    return await answer(request, run_dataset, "Research dataset export", request.app.version)


@router.post("/verify")
async def verify_route(request: Request):
    return await answer(request, export.verify, "Export verification")


@router.get("/reference")
def reference_route(request: Request):
    section = first_values(request).get("section")
    sections = export.REFERENCE["sections"]
    if section and section not in sections:
        return failure(f"'section' must be one of: {', '.join(sections)}")
    answers = export.REFERENCE["answers"]
    return success("Research dataset export reference", answers[section or ""])
