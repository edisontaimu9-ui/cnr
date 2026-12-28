from fastapi import FastAPI, Response

from cnr_api.careplan.routes import router as care_plan_router
from cnr_api.clinical.routes import router as clinical_router
from cnr_api.core import checks
from cnr_api.fhir.routes import router as fhir_router
from cnr_api.foods.routes import router as foods_router

app = FastAPI(title="Chakudya Nutrition Registry", version="0.1.0")
app.include_router(foods_router)
app.include_router(clinical_router)
app.include_router(care_plan_router)
app.include_router(fhir_router)


@app.get("/health")
def health() -> dict[str, str]:
    """The process is running."""
    return {"status": "ok"}


@app.get("/ready")
def ready(response: Response) -> dict[str, bool]:
    """The API can reach its database and cache."""
    result = {"database": checks.database_ok(), "cache": checks.cache_ok()}
    if not all(result.values()):
        response.status_code = 503
    return result
