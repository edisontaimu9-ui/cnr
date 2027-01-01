"""/surveillance: send anonymised screening records, and read what they show.

Any key may send records and read /reference. The gate lets only admins read the analyses.
"""

import logging

import psycopg
from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response

from cnr_api.auth.routes import with_database
from cnr_api.clinical import reference
from cnr_api.core.config import settings
from cnr_api.foods.manage import body_of, error
from cnr_api.surveillance import analysis, records, registry
from cnr_api.surveillance.registry import GROUPS, INDICATORS, Refused
from cnr_api.surveillance.store import Store

log = logging.getLogger(__name__)
router = APIRouter(prefix="/surveillance", tags=["surveillance"])
NOT_MADE = (psycopg.errors.UndefinedTable, psycopg.errors.UndefinedFunction)
NOTE = "Surveillance data is not readable. Run `make tables` on the server."
MOST_TRAINING = 54_000


def success(data, message):
    return {"status": "success", "message": message, "data": data}


def answer(work, params):
    """Run one analysis on the database."""
    try:
        return with_database(lambda conn: work(Store(conn), params))
    except Refused as refusal:
        return error(str(refusal))
    except NOT_MADE:
        return success({"available": False, "note": NOTE}, "Surveillance data not available")
    except psycopg.Error:
        log.exception("surveillance query failed")
        return error("Could not read surveillance data", 502)


def dated(first, last):
    return {"from": first[:7], "to": last[:7]}


def chosen_indicator(params, required=False):
    given = params.get("indicator")
    if given and given not in INDICATORS:
        raise Refused(f"Unknown indicator '{given[:40]}'. One of: {', '.join(INDICATORS)}")
    if required and not given:
        raise Refused(f"'indicator' is required: one of {', '.join(INDICATORS)}")
    return given or None


def chosen_groups(params, indicator=None):
    given = params.get("population_group")
    if given:
        if given not in GROUPS:
            raise Refused(f"'population_group' must be one of: {', '.join(GROUPS)}")
        return [given]
    return INDICATORS[indicator]["groups"] if indicator else list(GROUPS)


def chosen_format(params):
    given = (params.get("format") or "csv").lower()
    if given not in ("csv", "json"):
        raise Refused("'format' must be csv or json")
    return given


def min_n(params, cell):
    given = registry.whole(params.get("min_n"))
    return analysis.MIN_N if given is None else max(cell, min(given, 1000))


def between(params, name, low, high, default):
    given = registry.whole(params.get(name))
    return default if given is None else min(max(given, low), high)


def file(text, name, **headers):
    return Response(text, media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store",
        **headers})


# ── sending ─────────────────────────────────────────────────────────────────

@router.get("/reference")
def reference_route():
    return success(registry.reference(), "Surveillance engine reference")


def store_records(sent):
    try:
        data = with_database(lambda conn: records.ingest(conn, sent, reference.fetcher(conn)))
    except NOT_MADE:
        return error("Surveillance storage is not set up. Run `make tables` on the server.", 503)
    except psycopg.Error:
        log.exception("surveillance records could not be stored")
        return error("Could not store the records", 502)
    if not data["stored"] and len(data["rejected"]) == len(sent):
        return JSONResponse({"status": "error", "message": "No record was accepted",
                             "data": data}, 422)
    return success(data, f"Stored {data['stored']} record(s)")


@router.post("/records")
async def records_route(request: Request):
    if not settings.surveillance_store:
        return error("Surveillance storage is switched off (set SURVEILLANCE_STORE=true)", 503)
    body = await body_of(request)
    if not isinstance(body, dict):
        return error("Invalid JSON body")
    sent = [body]
    if isinstance(body.get("records"), list):
        sent = body["records"]
        if len(body) > 1:
            return error("When sending 'records', send nothing else at the top level")
        if not sent:
            return error("'records' is empty")
        if len(sent) > records.BATCH:
            return error(f"Send at most {records.BATCH} records per request")
    return await run_in_threadpool(store_records, sent)


# ── reading ─────────────────────────────────────────────────────────────────

def summary(store, params):
    first, last = registry.window(params)
    cell, volume, regions = registry.min_cell(), store.volume(first, last), {}
    for r in volume:
        regions[r["region"]] = regions.get(r["region"], 0) + r["n"]
    return success({
        "available": True, "window": dated(first, last),
        "data_quality": analysis.quality(volume, first, last, cell),
        "records_by_region": analysis.shown_all(regions, cell),
        "national": analysis.national(store.counts(first, last), cell),
        "data_caveat": registry.CAVEAT}, "Surveillance summary")


def hotspots(store, params):
    first, last = registry.window(params)
    indicator, cell = chosen_indicator(params), registry.min_cell()
    least, results = min_n(params, cell), []
    for group in chosen_groups(params, indicator):
        rows = store.counts(first, last, group, indicator, by_district=True)
        for name in registry.indicators_of(group):
            if indicator and name != indicator:
                continue
            found = analysis.hotspots(rows, group, name, least, cell)
            if not found["national"]["n"]:
                continue
            if not indicator:
                del found["districts"]
                found["districts_listed"] = "pass ?indicator= to list every district"
            results.append(found)
    return success({"available": True, "window": dated(first, last),
                    "minimum_records_to_compare": least, "results": results,
                    "data_caveat": registry.CAVEAT}, "Hotspot analysis")


def trends(store, params):
    first, last = registry.window(params)
    indicator, district = chosen_indicator(params, required=True), None
    groups = chosen_groups(params, indicator)
    if params.get("district"):
        where = registry.place(params["district"])
        if not where:
            raise Refused("'district' must be one of Malawi's 28 districts; see GET "
                          "/surveillance/reference")
        district = where["district"]
    return success({"available": True, "results": [
        {**analysis.trend(store.counts(first, last, group, indicator, district, by_month=True),
                          group, indicator, first, last, registry.min_cell()),
         "district": district or "all districts"} for group in groups],
        "data_caveat": registry.CAVEAT}, "Trend analysis")


def alerts(store, params):
    _, last = registry.window(params)
    groups = chosen_groups(params)
    now, then = analysis.comparison(
        last, between(params, "recent_months", 1, 6, analysis.RECENT),
        between(params, "baseline_months", 3, 24, analysis.BASELINE))
    given = analysis.js.string(params.get("min_increase_pp") or "")
    rise = records.number(given) if given else None
    rise = analysis.MIN_RISE if rise is None else min(max(rise, 0.5), 50)
    tested, found = 0, []
    for group in groups:
        made, rising = analysis.alerts(
            store.counts(*now, group, by_district=True),
            store.counts(*then, group, by_district=True), group, rise, registry.min_cell())
        tested, found = tested + made, found + rising
    return success({
        "available": True, "recent": f"{now[0][:7]} to {now[1][:7]}",
        "baseline": f"{then[0][:7]} to {then[1][:7]}", "min_increase_pp": rise,
        "comparisons_tested": tested, "alerts": analysis.by_urgency(found),
        "data_caveat": registry.CAVEAT,
        "note": "The current month may be incomplete; proportions are compared, not counts."},
        "Early-warning alerts")


def insights(store, params):
    first, last = registry.window(params)
    cell = registry.min_cell()
    return success({"available": True, **analysis.insights(
        store, chosen_groups(params), first, last, min_n(params, cell), cell)},
        "Surveillance insights")


def export(store, params):
    first, last = registry.window(params)
    indicator, cell = chosen_indicator(params), registry.min_cell()
    groups, form, rows = chosen_groups(params, indicator), chosen_format(params), []
    for group in groups:
        rows += store.counts(first, last, group, indicator, by_district=True, by_month=True)
    flat, hidden = analysis.export_rows(rows, cell)
    if form == "json":
        return success({"available": True, "window": dated(first, last),
                        "minimum_cell_size": cell, "columns": analysis.EXPORT, "rows": flat,
                        "rows_hidden_for_privacy": hidden, "data_caveat": registry.CAVEAT},
                       "District-by-month counts")
    return file(analysis.csv(flat, analysis.EXPORT),
                f"surveillance_district_month_{first[:7]}_{last[:7]}.csv",
                **{"X-Rows-Hidden-For-Privacy": str(hidden)})


def training_export(store, params):
    """One row per person, without anyone who stands out, for the ML laboratory."""
    first, last = registry.window(params)
    group, cell = params.get("population_group") or "under5", registry.min_cell()
    chosen_groups({"population_group": group})
    form = chosen_format(params)
    found = store.training(first, last, group, MOST_TRAINING + 1)
    if len(found) > MOST_TRAINING:
        raise Refused("That export is too large for one request. Narrow it with a shorter "
                      "?months= or ?from=&to=")
    columns, rows, hidden, hidden_groups = analysis.training(found, group, cell)
    label = analysis.LABEL if analysis.LABEL in columns else None
    if form == "json":
        return success({
            "available": True, "window": dated(first, last), "minimum_group_size": cell,
            "population_group": group, "label_column": label, "quasi_identifiers": analysis.QUASI,
            "columns": columns, "rows": rows, "rows_hidden_for_privacy": hidden,
            "groups_hidden_for_privacy": hidden_groups, "data_caveat": registry.CAVEAT},
            "Record-level training rows")
    return file(analysis.csv(rows, columns),
                f"surveillance_training_{group}_{first[:7]}_{last[:7]}.csv",
                **{"X-Rows-Hidden-For-Privacy": str(hidden), "X-Minimum-Group-Size": str(cell),
                   "X-Label-Column": label or ""})


READS = {"summary": summary, "hotspots": hotspots, "trends": trends, "alerts": alerts,
         "insights": insights, "export": export, "training-export": training_export}


@router.get("/{name}")
def read(name: str, request: Request):
    if name not in READS:
        return error("Surveillance route (use /surveillance/records, reference, summary, hotspots, "
                     "trends, alerts, insights, export or training-export) not found", 404)
    return answer(READS[name], request.query_params)
