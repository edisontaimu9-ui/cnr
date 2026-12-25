from fastapi import FastAPI, Response

from cnr_api.core import checks

app = FastAPI(title="Chakudya Nutrition Registry", version="0.1.0")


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
