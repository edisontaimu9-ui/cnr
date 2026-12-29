"""GET /foods/search, as the old API answers it.

Not yet ported: the old API's optional AI ranking hint. Not authenticated yet, so it must not serve live traffic.
"""

import psycopg
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from cnr_api.core.config import settings
from cnr_api.foods import autocomplete, categories, convert, search, store

router = APIRouter(prefix="/foods", tags=["foods"])


def error(message: str, status: int) -> JSONResponse:
    return JSONResponse({"status": "error", "message": message}, status_code=status)


@router.get("/search")
def search_foods(
    q: str = "",
    category: str = "",
    brand: str = "",
    ingredient: str = "",
    max_results: int = 8,
    min_similarity: float = 0.35,
):
    q, category = q.strip(), category.strip()
    brand, ingredient = brand.strip(), ingredient.strip()
    if not (q or category or brand or ingredient):
        return error("At least one of 'q', 'category', 'brand', or 'ingredient' is required", 400)
    max_results = min(max(max_results, 1), 25)
    min_similarity = min(max(min_similarity, 0.0), 1.0)
    with psycopg.connect(settings.database_url, connect_timeout=5) as conn:
        return search.run(
            store.Store(conn), q, category, max_results, min_similarity, brand, ingredient
        )


@router.get("/autocomplete")
def autocomplete_foods(q: str = "", expression: str = "", max_results: int = 4):
    q = (q or expression).strip()
    if not q:
        return error("'q' query param is required", 400)
    max_results = min(max(max_results, 1), 10)
    with psycopg.connect(settings.database_url, connect_timeout=5) as conn:
        return autocomplete.run(store.Store(conn), q, max_results)


def _convert(request: Request, food_id: str | None):
    params = {k: request.query_params.getlist(k)[0] for k in request.query_params}
    with psycopg.connect(settings.database_url, connect_timeout=5) as conn:
        status, body = convert.run(store.Store(conn), params, food_id)
    return JSONResponse(body, status_code=status)


@router.get("/convert")
def convert_food(request: Request):
    return _convert(request, None)


@router.get("/{food_id}/convert")
def convert_food_by_id(request: Request, food_id: str):
    return _convert(request, food_id)


def local_categories():
    with psycopg.connect(settings.database_url, connect_timeout=5) as conn:
        return categories.local(store.Store(conn).category_counts())


@router.get("/local-categories")
def food_local_categories():
    data = local_categories()
    return {"status": "success", "count": len(data), "data": data}


@router.get("/categories")
def food_categories():
    """Same list, in the shape the old /foods/categories used, so existing clients still work."""
    data = [{"id": c["name"], "name": c["name"], "description": None} for c in local_categories()]
    return {"status": "success", "data": data}
