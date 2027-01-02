import logging

from fastapi import FastAPI, Response

from cnr_api.accounts.developer import router as developer_router
from cnr_api.accounts.oauth import router as oauth_router
from cnr_api.accounts.routes import router as accounts_router
from cnr_api.ai.ask import router as ask_router
from cnr_api.ai.routes import router as ai_router
from cnr_api.ai.upload_routes import router as upload_router
from cnr_api.auth.admin_views import router as admin_views_router
from cnr_api.auth.middleware import access_control
from cnr_api.auth.reference import router as reference_router
from cnr_api.auth.routes import router as admin_router
from cnr_api.careplan.routes import router as care_plan_router
from cnr_api.clinical.indicator_routes import router as indicator_router
from cnr_api.clinical.routes import router as clinical_router
from cnr_api.core import checks, health
from cnr_api.core.batch import router as batch_router
from cnr_api.core.cors import cors
from cnr_api.core.summary import router as summary_router
from cnr_api.fhir.audit import router as audit_router
from cnr_api.fhir.openmrs import router as openmrs_router
from cnr_api.fhir.routes import router as fhir_router
from cnr_api.foods.changes import router as foods_changes_router
from cnr_api.foods.compare import router as foods_compare_router
from cnr_api.foods.history import router as food_history_router
from cnr_api.foods.lookup import router as foods_lookup_router
from cnr_api.foods.manage import router as foods_manage_router
from cnr_api.foods.measures_routes import router as measures_router
from cnr_api.foods.packaged import router as packaged_router
from cnr_api.foods.routes import router as foods_router
from cnr_api.foods.scan import router as scan_router
from cnr_api.foods.tables import routers as food_table_routers
from cnr_api.foods.tables import search_router as interaction_search_router
from cnr_api.mcp.connect import router as connect_router
from cnr_api.mcp.server import router as mcp_router
from cnr_api.ml.routes import router as ml_router
from cnr_api.ncp.routes import router as ncp_router
from cnr_api.payments import router as payments_router
from cnr_api.research.epidemiology_routes import router as epidemiology_router
from cnr_api.research.export_routes import router as export_router
from cnr_api.research.longitudinal_routes import router as longitudinal_router
from cnr_api.research.malnutrition_routes import router as malnutrition_router
from cnr_api.research.quality_routes import router as quality_router
from cnr_api.research.routes import router as research_router
from cnr_api.surveillance.dhis2 import router as dhis2_router
from cnr_api.surveillance.report import router as surveillance_report_router
from cnr_api.surveillance.routes import router as surveillance_router
from cnr_api.userdata import router as userdata_router
from cnr_api.website import router as website_router

audit_log = logging.getLogger("cnr_api.fhir.audit")
audit_log.addHandler(logging.StreamHandler())
audit_log.setLevel(logging.INFO)

# The website shows the routes that developers can use, and /admin/routes the others
app = FastAPI(title="Chakudya Nutrition Registry", version="1.83.0", openapi_url=None)
app.include_router(foods_router)
app.include_router(foods_lookup_router)
app.include_router(foods_compare_router)
app.include_router(foods_changes_router)
app.include_router(food_history_router)
app.include_router(foods_manage_router)  # after them: /foods/{id} catches the rest
app.include_router(measures_router)
app.include_router(interaction_search_router)  # before /drug-interactions/{id}
for table_router in food_table_routers:
    app.include_router(table_router)
app.include_router(packaged_router)
app.include_router(scan_router)
app.include_router(clinical_router)
app.include_router(indicator_router)
app.include_router(quality_router)
app.include_router(malnutrition_router)
app.include_router(epidemiology_router)
app.include_router(longitudinal_router)
app.include_router(research_router)
app.include_router(export_router)
app.include_router(ml_router)
app.include_router(ai_router)
app.include_router(ask_router)
app.include_router(upload_router)
app.include_router(userdata_router)
app.include_router(openmrs_router)
app.include_router(dhis2_router)
app.include_router(surveillance_report_router)  # before /surveillance/{name}
app.include_router(surveillance_router)
app.include_router(care_plan_router)
app.include_router(ncp_router)
app.include_router(audit_router)
app.include_router(fhir_router)
app.include_router(admin_router)
app.include_router(admin_views_router)
app.include_router(reference_router)
app.include_router(summary_router)
app.include_router(batch_router)
app.include_router(accounts_router)
app.include_router(oauth_router)
app.include_router(developer_router)
app.include_router(website_router)
app.include_router(payments_router)
app.include_router(mcp_router)
app.include_router(connect_router)


app.middleware("http")(access_control)
app.middleware("http")(cors)  # added last, so it runs first


@app.get("/")
def about():
    """What this is, for whoever opens the address."""
    return {"status": "success", "data": {
        "name": "Chakudya Nutrition Registry (CNR)", "version": app.version,
        "api_key_required": True,
        "auth": "Send 'Authorization: Bearer YOUR_API_KEY'. Make a free key on the website."}}


@app.get("/health")
def health_report(response: Response):
    """Whether everything the API needs is working, for people and uptime monitors."""
    report = health.current()
    if report["status"] != "healthy":
        response.status_code = 503
    return report


@app.get("/ready")
def ready(response: Response) -> dict[str, bool]:
    """The API can reach its database and cache."""
    result = {"database": checks.database_ok(), "cache": checks.cache_ok()}
    if not all(result.values()):
        response.status_code = 503
    return result
