"""Calculators. No database. Not authenticated yet, so not for live traffic."""

import datetime
import json
import logging
from pathlib import Path

import psycopg
from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response

from cnr_api.ai import ingredients
from cnr_api.clinical import (
    activity,
    biochemistry,
    burns,
    carb_counting,
    critical_care,
    diabetes,
    dietary,
    dri,
    energy,
    enteral,
    fenton,
    food_energy,
    growth,
    mealplan,
    meals,
    micronutrients,
    muac,
    nfpe,
    paediatric,
    pregnancy,
    refeeding,
    reference,
    renal,
    renal_food_link,
    resolve,
    sports,
    stress_factors,
    weight,
)
from cnr_api.core.config import settings
from cnr_api.foods import store

log = logging.getLogger(__name__)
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


PAEDIATRIC = {
    "energy": paediatric.energy,
    "protein": paediatric.protein,
    "fluid": paediatric.fluid,
    "preterm": paediatric.preterm,
    "catch-up": paediatric.catch_up,
    "plan": paediatric.plan,
    "growth-velocity": paediatric.growth_velocity,
    "enteral-feeds": paediatric.enteral_feeds,
}
USES_TABLES = {"catch-up", "plan", "growth-velocity", "enteral-feeds"}


def paediatric_tables():
    """The private handbook tables. Empty when they cannot be read."""
    try:
        with database() as conn:
            return paediatric.handbook_tables(reference.paediatric_rows(conn))
    except psycopg.Error:
        log.warning("could not read the paediatric reference rows", exc_info=True)
        return {}


@router.get("/paediatric/reference")
@router.get("/pediatric/reference")
def paediatric_reference(request: Request):
    try:
        data = paediatric.reference_catalog(
            first_values(request).get("section"), paediatric_tables())
    except paediatric.InputError as error:
        return failure(str(error))
    return {"status": "success", "message": "Paediatric nutrition reference tables", "data": data}


def lookup_ideal_weight(query):
    """The WHO median weight at this length/height, as (kg, source)."""
    age = query["age_months"]
    default = "lying" if age < 24 else "standing"
    table, cm, _ = growth.to_table_position(
        query["height_cm"], query["measured"] or default, age)
    cm = growth.rnd(cm, 1)
    low, high = (45, 110) if table == "lying" else (65, 120)
    if not low <= cm <= high:
        raise paediatric.InputError(
            f"Length/height {cm:g} cm is outside the WHO table ({low} to {high} cm) for this age.")
    with database() as conn:
        rows = reference.fetcher(conn)(
            "who_weight_for_length_height",
            {"sex": query["sex"], "measured": table, "length_height_cm": f"{cm:.1f}"}, 1)
    median = float(rows[0].get("lms_m") or 0) if rows else 0
    if median <= 0:
        raise paediatric.InputError(
            "The WHO weight-for-length/height row was not found (has sql/025 been run and all "
            "five seed parts loaded?).")
    name = "length" if table == "lying" else "height"
    origin = rows[0].get("source") or "WHO Child Growth Standards 2006"
    return median, f"WHO median weight-for-{name} at {cm:g} cm ({origin})"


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
    extra = ()
    wanted = name == "catch-up" or (
        name == "plan" and isinstance(body, dict) and body.get("catch_up") is True
        and not paediatric.given(body, "ideal_weight_kg"))
    if wanted and (query := paediatric.ideal_weight_lookup(body)):
        try:
            found = await run_in_threadpool(lookup_ideal_weight, query)
        except paediatric.InputError as error:
            return failure(f"{error} Send 'ideal_weight_kg' instead.", 422)
        if name == "plan":
            body = {**body, "ideal_weight_kg": found[0]}
        else:
            extra = (found,)
    keywords = {}
    if name in USES_TABLES:
        keywords["tables"] = await run_in_threadpool(paediatric_tables)
    try:
        data = PAEDIATRIC[name](body, *extra, **keywords)
    except paediatric.InputError as error:
        return failure(str(error))
    except paediatric.TablesMissing as error:
        return failure(f"Not available: {error}", 503)
    return {"status": "success", "message": f"Paediatric nutrition: {name}", "data": data}


ACTIVITY_MISSING = "Load the private activity seed into activity_energy_expenditure."


def activity_table():
    try:
        with database() as conn:
            return reference.activity_rows(conn)
    except psycopg.Error:
        log.warning("could not read the activity table", exc_info=True)
        raise activity.Unavailable("Activity table could not be read", 502) from None


def filled_activity_table():
    rows = activity_table()
    if not rows:
        raise activity.Unavailable(f"Activity table is empty. {ACTIVITY_MISSING}", 503)
    return rows


def add_activity_log(body):
    """activity_log added to the request's activities as PAL entries, and the report of it."""
    if not isinstance(body, dict) or not energy.present(body.get("activity_log")):
        return body, None
    activity.check_log(body)
    existing = body.get("activities")
    if energy.present(existing) and not isinstance(existing, list):
        raise muac.InputError("activities must be an array")
    entries, report = activity.pal_entries(body, filled_activity_table())
    return body | {"activities": [*(existing or []), *entries]}, report


def activity_log_energy(body):
    """The kcal of a request's activity_log, for the sports calculators."""
    if not isinstance(body, dict) or not energy.present(body.get("activity_log")):
        return None
    activity.check_log(body)
    return activity.energy_of_log(body, filled_activity_table())


def estimate_energy(body):
    body, report = add_activity_log(body)
    if energy.needs_percentile(body):
        with database() as conn:
            body = energy.enrich_percentile(body, reference.fetcher(conn))
    data = energy.requirements(body)
    if report:
        data["activity_log"] = report
        data["warnings"] += [w for w in report["warnings"] if w not in data["warnings"]]
    return data


@router.post("/energy/requirements")
async def energy_requirements(request: Request):
    try:
        body = await request.json()
    except ValueError:
        body = None
    if body is None:
        return failure("Invalid JSON body")
    try:
        data = await run_in_threadpool(estimate_energy, body)
    except muac.InputError as error:
        return failure(str(error))
    except activity.Unavailable as error:
        return failure(str(error), error.status)
    return {"status": "success", "message": "Energy requirement estimate", "data": data}


@router.get("/activity-energy")
def activity_list(request: Request):
    query = first_values(request)
    try:
        pounds = None
        if query.get("weight_kg") or query.get("weight_lb"):
            pounds = activity.parse_weight(query)[1]
        rows = activity.list_activities(activity_table(), query.get("q"), query.get("activity"),
                                        pounds)
    except muac.InputError as error:
        return failure(str(error))
    except activity.Unavailable as error:
        return failure(str(error), error.status)
    return success(f"{len(rows)} activities", rows) | {"count": len(rows)}


@router.post("/activity-energy/calculate")
async def activity_calculate(request: Request):
    try:
        body = await request.json()
    except ValueError:
        body = None
    if body is None:
        return failure("Invalid JSON body")
    return await run_in_threadpool(
        answer, "Activity energy estimate",
        lambda: activity.compute(body, filled_activity_table()))


REFERENCE_TEXT = json.loads(Path(__file__).with_name("reference_text.json").read_text("utf-8"))


def success(message, data):
    return {"status": "success", "message": message, "data": data}


@router.get("/energy/factors")
def energy_factors():
    return {"status": "success", "message": "Energy engine factors, equations and reference tables",
            "data": energy.factor_catalog()}


@router.post("/energy/food-energy")
async def calculate_food_energy(request: Request):
    try:
        body = await request.json()
    except ValueError:
        body = None
    if body is None:
        return failure("Invalid JSON body")
    try:
        data = food_energy.compute(body)
    except muac.InputError as error:
        return failure(str(error))
    return {"status": "success", "message": "Food energy", "data": data}


def renal_tables():
    """The private book tables. Empty when they cannot be read."""
    try:
        with database() as conn:
            return renal.handbook_tables(reference.renal_rows(conn))
    except psycopg.Error:
        log.warning("could not read the renal reference rows", exc_info=True)
        return {}


def renal_answer(message, build):
    try:
        data = build()
    except muac.InputError as error:
        return failure(str(error))
    except renal.TablesMissing as error:
        return failure(str(error), 503)
    return success(message, data)


@router.get("/renal-nutrition/reference")
def renal_reference(request: Request):
    section = first_values(request).get("section")
    return renal_answer("Renal nutrition reference tables",
                        lambda: renal.reference_catalog(section, renal_tables()))


@router.get("/renal-nutrition/emergency-diet")
def renal_emergency_diet():
    return renal_answer("Emergency dialysis diet plan (Box 35.3)",
                        lambda: renal.emergency_diet(renal_tables()))


def food_list(read, name, unread):
    """A food list for the renal food plan. A failed read is reported, not fatal."""
    try:
        with database() as conn:
            return read(conn)
    except psycopg.Error:
        log.warning("could not read %s", name, exc_info=True)
        unread.append(f"{name} could not be read.")
        return []


def renal_food_plan(body):
    unread = []
    exchange = food_list(reference.exchange_rows, "exchange_lists", unread)
    foods = food_list(reference.renal_food_rows, "renal_foods", unread)
    data = renal_food_link.link(body, exchange, foods, renal_tables())
    data["warnings"] += unread
    return data


RENAL = {
    "stage": renal.stage,
    "requirements": lambda body: renal.requirements(body, renal_tables()),
    "labs": lambda body: renal.labs(body, renal_tables()),
    "adequacy": renal.adequacy,
    "plan": lambda body: renal.plan(body, renal_tables()),
}


@router.post("/renal-nutrition/{name}")
async def renal_calculator(name: str, request: Request):
    if name != "food-plan" and name not in RENAL:
        return failure("Not found", 404)
    try:
        body = await request.json()
    except ValueError:
        body = None
    if body is None:
        return failure("Invalid JSON body")
    if name == "food-plan":
        message, build = "Renal targets linked to the food exchange list", renal_food_plan
    else:
        message, build = f"Renal nutrition: {name}", RENAL[name]
    return await run_in_threadpool(renal_answer, message, lambda: build(body))


def diabetes_tables():
    """The private book tables. Empty when they cannot be read."""
    try:
        with database() as conn:
            return diabetes.handbook_tables(reference.diabetes_rows(conn))
    except psycopg.Error:
        log.warning("could not read the diabetes reference rows", exc_info=True)
        return {}


def diabetes_answer(message, build):
    try:
        data = build()
    except muac.InputError as error:
        return failure(str(error))
    except diabetes.TablesMissing as error:
        return failure(str(error), 503)
    return success(message, data)


@router.get("/diabetes/reference")
def diabetes_reference(request: Request):
    section = first_values(request).get("section")
    return diabetes_answer("Diabetes nutrition reference tables",
                           lambda: diabetes.reference_catalog(section, diabetes_tables()))


def diabetes_exchange_plan(body):
    try:
        with database() as conn:
            rows = reference.exchange_rows(conn)
    except psycopg.Error:
        log.warning("could not read exchange_lists", exc_info=True)
        return failure("exchange_lists could not be read", 502)
    return diabetes_answer("Diabetes nutrition: exchange-plan",
                           lambda: diabetes.exchange_plan(body, rows))


def diabetes_glycemic_load(body):
    unread = False
    try:
        with database() as conn:
            rows = reference.glycaemic_rows(conn)
    except psycopg.Error:
        log.warning("could not read glycaemic_index_data", exc_info=True)
        rows, unread = [], True

    def build():
        data = diabetes.glycemic_load(body, rows)
        if unread:
            data["warnings"].append("glycaemic_index_data could not be read, so only gi values "
                                    "you sent were used.")
        return data

    return diabetes_answer("Diabetes nutrition: glycemic-load", build)


DIABETES = {
    "status": diabetes.status,
    "glucose-targets": diabetes.glucose_targets,
    "carb-plan": diabetes.carb_plan,
    "carb-count": diabetes.carb_count,
    "insulin": diabetes.insulin,
    "hypoglycemia": lambda body: diabetes.hypoglycemia(body, diabetes_tables()),
    "exercise": diabetes.exercise,
    "plan": diabetes.plan,
}
DIABETES_READS = {"exchange-plan": diabetes_exchange_plan, "glycemic-load": diabetes_glycemic_load}


@router.post("/diabetes/{name}")
async def diabetes_calculator(name: str, request: Request):
    if name not in DIABETES and name not in DIABETES_READS:
        return failure("Not found", 404)
    try:
        body = await request.json()
    except ValueError:
        body = None
    if body is None:
        return failure("Invalid JSON body")
    if name in DIABETES_READS:
        return await run_in_threadpool(DIABETES_READS[name], body)
    return await run_in_threadpool(diabetes_answer, f"Diabetes nutrition: {name}",
                                   lambda: DIABETES[name](body))


def carb_answer(name, build, argument):
    """Loads the rows, then runs one carb counting calculator or lookup."""
    try:
        with database() as conn:
            rows = reference.carb_counting_rows(conn)
    except psycopg.Error:
        log.warning("could not read the carb counting rows", exc_info=True)
        return failure("Could not read clinical_reference_values.", 503)
    try:
        data = build(argument, carb_counting.Reference(rows))
    except carb_counting.RefError as error:
        return failure(str(error), 503)
    except muac.InputError as error:
        return failure(str(error))
    if name == "reference":
        return success("Carb counting reference values (stored in clinical_reference_values)", data)
    return success(f"Carb counting: {name}", data)


@router.get("/carb-counting/{name}")
def carb_counting_lookup(name: str, request: Request):
    if name not in carb_counting.LOOKUPS:
        return failure("Not found", 404)
    return carb_answer(name, carb_counting.LOOKUPS[name], first_values(request))


@router.post("/carb-counting/{name}")
async def carb_counting_calculator(name: str, request: Request):
    if name not in carb_counting.CALCULATORS:
        return failure("Not found", 404)
    try:
        body = await request.json()
    except ValueError:
        body = None
    if body is None:
        return failure("Invalid JSON body")
    return await run_in_threadpool(carb_answer, name, carb_counting.CALCULATORS[name], body)


@router.get("/enteral-nutrition/reference")
def enteral_reference(request: Request):
    try:
        data = enteral.reference_catalog(first_values(request).get("section"))
    except muac.InputError as error:
        return failure(str(error))
    return success("Enteral nutrition reference", data)


def enteral_answer(body):
    """Reads enteral_formulas only when formula_id or formula_name is sent."""
    if not isinstance(body, dict):
        return failure("Body must be a JSON object")
    has_id, has_name = enteral.wants_row(body)
    notes = []
    try:
        if has_id or has_name:
            try:
                with database() as conn:
                    if has_id:
                        row = reference.enteral_formula(conn, str(body["formula_id"]))
                    else:
                        rows = reference.enteral_formulas(conn)
            except psycopg.Error:
                log.warning("could not read enteral_formulas", exc_info=True)
                return failure("Could not read enteral_formulas", 502)
            if not has_id:
                row = enteral.pick_by_name(rows, body["formula_name"])
            elif row is None:
                return failure(f"No enteral formula with id '{body['formula_id']}'", 404)
            body, notes = enteral.with_row(body, row)
        data = enteral.compute(body)
    except enteral.NotFound as error:
        return failure(str(error), error.status)
    except muac.InputError as error:
        return failure(str(error))
    data["notes"] = notes + data["notes"]
    return success("Enteral nutrition: calculate", data)


@router.post("/enteral-nutrition/calculate")
async def calculate_enteral(request: Request):
    try:
        body = await request.json()
    except ValueError:
        body = None
    if body is None:
        return failure("Invalid JSON body")
    return await run_in_threadpool(enteral_answer, body)


@router.get("/critical-care/{name}")
def critical_care_lookup(name: str, request: Request):
    if name == "reference":
        try:
            data = critical_care.reference_catalog(first_values(request).get("section"))
        except muac.InputError as error:
            return failure(str(error))
        return success("Critical care nutrition reference tables", data)
    if name not in critical_care.LOOKUPS:
        return failure("Not found", 404)
    return success(f"Critical care nutrition: {name}", critical_care.LOOKUPS[name]())


@router.post("/critical-care/{name}")
async def critical_care_calculator(name: str, request: Request):
    if name not in critical_care.CALCULATORS:
        return failure("Not found", 404)
    try:
        body = await request.json()
    except ValueError:
        body = None
    if body is None:
        return failure("Invalid JSON body")
    try:
        data = critical_care.CALCULATORS[name](body)
    except muac.InputError as error:
        return failure(str(error))
    return success(f"Critical care nutrition: {name}", data)


def burn_reference_rows():
    try:
        with database() as conn:
            rows = reference.burn_rows(conn)
    except psycopg.Error as error:
        log.warning("could not read the burn reference rows", exc_info=True)
        raise burns.RefError("Could not read clinical_reference_values.") from error
    return burns.Reference(rows)


def burn_answer(message, build):
    try:
        data = build(burn_reference_rows())
    except burns.RefError as error:
        return failure(str(error), 503)
    except muac.InputError as error:
        return failure(str(error))
    return success(message, data)


@router.get("/burns/reference")
def burns_reference(request: Request):
    section = first_values(request).get("section")
    return burn_answer("Burn nutrition reference values (stored in clinical_reference_values)",
                       lambda ref: burns.reference_catalog(ref, section))


@router.post("/burns/{name}")
async def burns_calculator(name: str, request: Request):
    if name not in burns.CALCULATORS:
        return failure("Not found", 404)
    try:
        body = await request.json()
    except ValueError:
        body = None
    if body is None:
        return failure("Invalid JSON body")
    return await run_in_threadpool(burn_answer, f"Burn nutrition: {name}",
                                   lambda ref: burns.CALCULATORS[name](body, ref))


def stress_answer(message, build):
    try:
        try:
            with database() as conn:
                rows = reference.stress_factor_rows(conn)
        except psycopg.Error as error:
            log.warning("could not read the stress factor reference rows", exc_info=True)
            raise stress_factors.RefError("Could not read clinical_reference_values.") from error
        data = build(stress_factors.Reference(rows))
    except stress_factors.RefError as error:
        return failure(str(error), 503)
    except muac.InputError as error:
        return failure(str(error))
    return success(message, data)


@router.get("/stress-factors/{name}")
def stress_factors_lookup(name: str, request: Request):
    query = first_values(request)
    if name == "reference":
        return stress_answer(
            "Stress factor reference values (stored in clinical_reference_values)",
            lambda ref: stress_factors.reference_catalog(ref, query.get("section")))
    if name not in stress_factors.LOOKUPS:
        return failure("Not found", 404)
    return stress_answer(f"Stress factors: {name}",
                         lambda ref: stress_factors.LOOKUPS[name](query, ref))


@router.post("/stress-factors/{name}")
async def stress_factors_calculator(name: str, request: Request):
    if name not in stress_factors.CALCULATORS:
        return failure("Not found", 404)
    try:
        body = await request.json()
    except ValueError:
        body = None
    if body is None:
        return failure("Invalid JSON body")
    return await run_in_threadpool(stress_answer, f"Stress factors: {name}",
                                   lambda ref: stress_factors.CALCULATORS[name](body, ref))


@router.get("/micronutrients/reference")
def micronutrients_reference():
    return success("Micronutrient assessment reference", micronutrients.reference_catalog())


@router.get("/micronutrients/requirements")
def micronutrients_requirements(request: Request):
    try:
        data = micronutrients.requirements(first_values(request))
    except muac.InputError as error:
        return failure(str(error))
    return success("Micronutrient requirements", data)


@router.post("/micronutrients/assess")
async def micronutrients_assess(request: Request):
    try:
        body = await request.json()
    except ValueError:
        body = None
    if body is None:
        return failure("Invalid JSON body")
    try:
        data = micronutrients.assess(body)
    except muac.InputError as error:
        return failure(str(error))
    return success("Micronutrient assessment", data)


def dri_answer(build):
    try:
        data = build()
    except muac.InputError as error:
        return failure(str(error))
    return {"status": "success", "data": data}


@router.get("/dri")
def dri_lookup(request: Request):
    return dri_answer(lambda: dri.lookup(first_values(request)))


@router.get("/dri/life-stages")
def dri_life_stages():
    return dri_answer(dri.life_stages)


@router.post("/dri/compare")
async def dri_compare(request: Request):
    try:
        body = await request.json()
    except ValueError:
        body = None
    return dri_answer(lambda: dri.compare(body))


@router.get("/care-plan/reference")
def care_plan_reference():
    return success("Care plan reference", REFERENCE_TEXT["care-plan"])


@router.get("/dietary-assessment/reference")
def dietary_assessment_reference():
    return success("Dietary assessment reference", REFERENCE_TEXT["dietary-assessment"])


def load_refeeding():
    try:
        with database() as conn:
            rows = reference.refeeding_rows(conn)
    except psycopg.Error as error:
        raise refeeding.ReferenceError_(
            "Could not read clinical_reference_values. Run sql/039 and sql/040 in Supabase if the "
            "table or the refeeding rows do not exist yet.") from error
    return refeeding.Reference(rows)


@router.get("/refeeding/reference")
def refeeding_reference(request: Request):
    try:
        data = refeeding.reference_catalog(load_refeeding(), first_values(request).get("section"))
    except refeeding.ReferenceError_ as error:
        return failure(str(error), 503)
    except muac.InputError as error:
        return failure(str(error))
    return success("ASPEN refeeding reference values (stored in clinical_reference_values)", data)


@router.post("/refeeding/{name}")
async def refeeding_calculator(name: str, request: Request):
    if name not in refeeding.CALCULATORS:
        return failure("Not found", 404)
    try:
        body = await request.json()
    except ValueError:
        body = None
    if body is None:
        return failure("Invalid JSON body")
    try:
        loaded = await run_in_threadpool(load_refeeding)
        data = refeeding.CALCULATORS[name](body, loaded)
    except refeeding.ReferenceError_ as error:
        return failure(str(error), 503)
    except muac.InputError as error:
        return failure(str(error))
    return {"status": "success", "message": f"ASPEN refeeding: {name}", "data": data}


def load_biochemistry():
    try:
        with database() as conn:
            rows = reference.biochemistry_rows(conn)
    except psycopg.Error as error:
        raise refeeding.ReferenceError_(
            "Could not read clinical_reference_values. Run sql/039, sql/045 and sql/046 in "
            "Supabase if the table or the biochemistry rows do not exist yet.") from error
    loaded = biochemistry.index_rows(rows)
    if not any(loaded["sets"].values()):
        raise refeeding.ReferenceError_(
            "clinical_reference_values has no biochemistry rows. Run sql/045 (adult) and sql/046 "
            "(paediatric) in Supabase to seed them.")
    return loaded


@router.get("/biochemistry/reference")
def biochemistry_reference(request: Request):
    try:
        loaded = load_biochemistry()
    except refeeding.ReferenceError_ as error:
        return failure(str(error), 503)
    result = biochemistry.reference_catalog(loaded, first_values(request))
    if not result["ok"]:
        return failure(result["error"])
    return success("Biochemistry reference values (stored in clinical_reference_values)",
                   result["data"])


BIOCHEMISTRY_LISTS = {"lookup": biochemistry.lookup, "analytes": biochemistry.analyte_list}


@router.get("/biochemistry/{name}")
def biochemistry_list(name: str, request: Request):
    if name not in BIOCHEMISTRY_LISTS:
        return failure("Not found", 404)
    try:
        loaded = load_biochemistry()
    except refeeding.ReferenceError_ as error:
        return failure(str(error), 503)
    result = BIOCHEMISTRY_LISTS[name](loaded, dict(request.query_params))
    if not result["ok"]:
        return failure(result["error"])
    return success(f"Biochemistry: {name}", result["data"])


@router.post("/biochemistry/interpret")
async def interpret_biochemistry(request: Request):
    try:
        body = await request.json()
    except ValueError:
        body = None
    if body is None:
        return failure("Invalid JSON body")
    try:
        loaded = await run_in_threadpool(load_biochemistry)
    except refeeding.ReferenceError_ as error:
        return failure(str(error), 503)
    result = biochemistry.interpret(body, loaded)
    if not result["ok"]:
        return failure(result["error"], result["status"])
    return {"status": "success", "message": "Biochemistry: interpret", "data": result["data"]}


def load_nfpe():
    try:
        with database() as conn:
            rows = reference.nfpe_rows(conn)
    except psycopg.Error as error:
        raise refeeding.ReferenceError_(
            "Could not read clinical_reference_values. Run sql/039 and sql/048 in Supabase if the "
            "table or the NFPE rows do not exist yet.") from error
    loaded = nfpe.index_rows(rows)
    if not loaded["findings"] and not loaded["sites"]:
        raise refeeding.ReferenceError_(
            "clinical_reference_values has no NFPE rows. Run sql/048 in Supabase to seed them.")
    return loaded


@router.get("/nfpe/reference")
def nfpe_reference():
    try:
        loaded = load_nfpe()
    except refeeding.ReferenceError_ as error:
        return failure(str(error), 503)
    return success("NFPE reference values (stored in clinical_reference_values)",
                   nfpe.reference_catalog(loaded))


@router.get("/nfpe/{name}")
def nfpe_list(name: str, request: Request):
    if name not in nfpe.LISTS:
        return failure("Not found", 404)
    try:
        loaded = load_nfpe()
    except refeeding.ReferenceError_ as error:
        return failure(str(error), 503)
    result = nfpe.LISTS[name](loaded, dict(request.query_params))
    if not result["ok"]:
        return failure(result["error"])
    return success(f"NFPE: {name}", result["data"])


@router.post("/nfpe/interpret")
async def interpret_nfpe(request: Request):
    try:
        body = await request.json()
    except ValueError:
        body = None
    if body is None:
        return failure("Invalid JSON body")
    try:
        loaded = await run_in_threadpool(load_nfpe)
    except refeeding.ReferenceError_ as error:
        return failure(str(error), 503)
    result = nfpe.interpret(body, loaded)
    if not result["ok"]:
        return failure(result["error"], result["status"])
    return {"status": "success", "message": "NFPE: interpret", "data": result["data"]}


def suggest_foods(column):
    """Best effort, as before: a failed read only leaves the suggestions out."""
    try:
        with database() as conn:
            return reference.richest_foods(conn, column)
    except psycopg.Error:
        log.warning("could not read foods rich in %s", column, exc_info=True)
        return []


def resolve_foods(items):
    try:
        with database() as conn:
            return resolve.ingredients(items, store.Store(conn))
    except psycopg.Error as error:
        log.exception("could not look up foods by name")
        raise refeeding.ReferenceError_("The foods table could not be read") from error


@router.post("/dietary-assessment")
async def dietary_assessment(request: Request):
    try:
        body = await request.json()
    except ValueError:
        body = None
    if body is None:
        return failure("Invalid JSON body")
    try:
        result = await run_in_threadpool(
            dietary.assess_request, body, suggest_foods, resolve_foods)
    except refeeding.ReferenceError_ as error:
        return failure(str(error), 502)
    if "unresolved" in result:
        return JSONResponse(
            {"status": "error", "message": result["error"],
             "unresolved_ingredients": result["unresolved"]}, status_code=422)
    if not result["ok"]:
        return failure(result["error"], result["status"])
    return {"status": "success", "message": "Dietary assessment", "data": result["data"]}


def load_meal_foods():
    try:
        with database() as conn:
            return reference.meal_foods(conn)
    except psycopg.Error as error:
        log.exception("could not read the foods table")
        raise refeeding.ReferenceError_("The foods table could not be read") from error


def build_meal_plan(body, rows):
    return mealplan.generate(body, rows, datetime.datetime.now(datetime.UTC))


@router.get("/meal-plan/reference")
def meal_plan_reference():
    return {"status": "success", "message": "Meal plan generator reference",
            "data": mealplan.reference()}


@router.post("/meal-plan/generate")
async def generate_meal_plan(request: Request):
    try:
        body = await request.json()
    except ValueError:
        body = None
    if body is None:
        return failure("Invalid JSON body")
    try:
        rows = await run_in_threadpool(load_meal_foods)
        data = await run_in_threadpool(build_meal_plan, body, rows)
    except refeeding.ReferenceError_ as error:
        return failure(str(error), 502)
    except mealplan.Refused as error:
        return failure(str(error))
    return {"status": "success", "message": "Meal plan generated", "data": data}


FENTON_MISSING = "Load the private Fenton seed into fenton_preterm_lms."
FENTON_ROUTES = ("Fenton preterm route. Available: GET /fenton-preterm/classify, POST .../profile, "
                 "POST .../growth, POST .../velocity, GET .../chart, GET .../references. "
                 "not found")
FENTON_POSTS = {
    "profile": ("Fenton preterm growth profile", fenton.profile),
    "growth": ("Fenton preterm growth trajectory", fenton.series),
    "velocity": ("Fenton preterm growth velocity", lambda body, find: fenton.velocity(body)),
}


def fenton_answer(build):
    """Runs build(conn) and turns its errors into answers."""
    try:
        with database() as conn:
            return build(conn)
    except muac.InputError as error:
        return failure(str(error))
    except fenton.NoRows:
        return failure(f"No Fenton reference row for this age. {FENTON_MISSING}", 404)
    except psycopg.Error:
        log.warning("could not read fenton_preterm_lms", exc_info=True)
        return failure("Could not read fenton_preterm_lms.", 503)


def fenton_chart_image(conn, query):
    sex, metric, year, points = fenton.parse_chart(query)
    rows = reference.fenton_curve(conn, year, sex, metric)
    if not rows:
        raise fenton.NoRows
    return Response(fenton.chart_svg(rows, sex, metric, year, points),
                    media_type="image/svg+xml",
                    headers={"Cache-Control": "public, max-age=3600"})


@router.get("/fenton-preterm")
def fenton_index():
    return failure(FENTON_ROUTES, 404)


@router.get("/fenton-preterm/{name}")
def fenton_lookup(name: str, request: Request):
    query = first_values(request)
    if name == "references":
        return success("Fenton preterm growth chart reference metadata", fenton.REFERENCES)
    if name == "chart":
        return fenton_answer(lambda conn: fenton_chart_image(conn, query))
    if name != "classify":
        return failure(FENTON_ROUTES, 404)
    return fenton_answer(lambda conn: success(
        "Fenton preterm growth chart classification",
        fenton.classify_query(query, reference.fenton_row(conn))))


@router.post("/fenton-preterm/{name}")
async def fenton_calculator(name: str, request: Request):
    if name not in FENTON_POSTS:
        return failure("Method not allowed", 405)
    try:
        body = await request.json()
    except ValueError:
        return failure("Invalid JSON body")
    message, calculate = FENTON_POSTS[name]
    return await run_in_threadpool(fenton_answer, lambda conn: success(
        message, calculate(body, reference.fenton_row(conn))))


def pregnancy_tables():
    """The private book tables, read only if a calculator asks."""
    try:
        with database() as conn:
            return pregnancy.Reference(reference.pregnancy_rows(conn))
    except psycopg.Error:
        log.warning("could not read the pregnancy reference rows", exc_info=True)
        return pregnancy.Reference([])


def pregnancy_answer(message, build):
    try:
        data = build()
    except muac.InputError as error:
        return failure(str(error))
    except pregnancy.TablesMissing as error:
        return failure(str(error), 503)
    return success(message, data)


PREGNANCY = {
    "gestational-age": lambda body, today: pregnancy.gestational_age(body, today),
    "weight-gain": lambda body, today: pregnancy.weight_gain(body, pregnancy_tables(), today),
    "plan": lambda body, today: pregnancy.plan(body, pregnancy_tables(), today),
    "assess": lambda body, today: pregnancy.assess(body, pregnancy_tables(), today),
}


@router.get("/pregnancy/reference")
def pregnancy_reference(request: Request):
    section = first_values(request).get("section")
    return pregnancy_answer("Pregnancy and lactation reference tables",
                            lambda: pregnancy.reference_catalog(section, pregnancy_tables()))


@router.post("/pregnancy/{name}")
async def pregnancy_calculator(name: str, request: Request):
    if name not in PREGNANCY:
        return failure("Not found", 404)
    try:
        body = await request.json()
    except ValueError:
        body = None
    if body is None:
        return failure("Invalid JSON body")
    # Gestational age is counted to reference_date, by default today's date (UTC).
    today = datetime.datetime.now(datetime.UTC).date().isoformat()
    return await run_in_threadpool(pregnancy_answer, f"Pregnancy: {name}",
                                   lambda: PREGNANCY[name](body, today))


def lazy_tables(kind):
    """Private book rows of one condition, read only if a calculator asks."""

    class Lazy(kind):
        loaded = False

        def table(self, topic):
            if not self.loaded:
                self.loaded = True
                try:
                    with database() as conn:
                        super().__init__(reference.condition_rows(conn, kind.condition))
                except psycopg.Error:
                    log.warning("could not read the %s rows", kind.condition, exc_info=True)
            return super().table(topic)

    return Lazy([])


def weight_tables():
    return lazy_tables(weight.Reference)


def answer(message, build):
    try:
        data = build()
    except muac.InputError as error:
        return failure(str(error))
    except pregnancy.TablesMissing as error:
        return failure(str(error), 503)
    except activity.Unavailable as error:
        return failure(str(error), error.status)
    return success(message, data)


def weight_assess(body):
    if energy.needs_percentile(body):
        with database() as conn:
            body = energy.enrich_percentile(body, reference.fetcher(conn))
    try:
        return weight.assess(body, weight_tables())
    except muac.InputError as error:
        lookup = body.get("bmi_percentile_lookup_error") if isinstance(body, dict) else None
        if lookup and not body.get("bmi_for_age_percentile"):
            raise muac.InputError(f"{error} (lookup: {lookup})") from None
        raise


def weight_plan(calculate, body, *extra):
    body, report = add_activity_log(body)
    data = calculate(body, *extra)
    if report:
        data["activity_log"] = report
    return data


WEIGHT = {
    "assess": weight_assess,
    "loss-plan": lambda body: weight_plan(weight.loss_plan, body),
    "gain-plan": lambda body: weight_plan(weight.gain_plan, body, weight_tables()),
    "progress": weight.progress,
    "diet-pattern": lambda body: weight.diet_pattern(body, weight_tables()),
}


@router.get("/weight-management/reference")
def weight_reference(request: Request):
    section = first_values(request).get("section")
    return answer("Weight management reference tables",
                         lambda: weight.reference_catalog(section, weight_tables()))


@router.get("/weight-management/bariatric")
def weight_bariatric(request: Request):
    query = first_values(request)
    return answer("Bariatric surgery diet stages and supplementation",
                         lambda: weight.bariatric(query, weight_tables()))


@router.post("/weight-management/{name}")
async def weight_calculator(name: str, request: Request):
    if name not in WEIGHT:
        return failure("Not found", 404)
    try:
        body = await request.json()
    except ValueError:
        body = None
    if body is None:
        return failure("Invalid JSON body")
    return await run_in_threadpool(answer, f"Weight management: {name}",
                                   lambda: WEIGHT[name](body))


SPORTS = {
    "energy": lambda body: sports.energy_requirement(body, sports_tables(),
                                                    activity_log_energy(body)),
    "macros": sports.macronutrients,
    "fuel-timing": lambda body: sports.fuel_timing(body, sports_tables()),
    "hydration": lambda body: sports.hydration(body, sports_tables()),
    "body-composition": lambda body: sports.body_composition(body, sports_tables()),
    "supplement-dose": lambda body: sports.supplement_doses(body, sports_tables()),
    "plan": lambda body: sports.plan(body, sports_tables(), activity_log_energy(body)),
}


def sports_tables():
    return lazy_tables(sports.Reference)


@router.get("/sports/reference")
def sports_reference():
    return answer("Sports nutrition reference tables, factors and known chapter issues",
                         lambda: sports.reference_catalog(sports_tables()))


@router.post("/sports/{name}")
async def sports_calculator(name: str, request: Request):
    if name not in SPORTS:
        return failure("Not found", 404)
    try:
        body = await request.json()
    except ValueError:
        body = None
    if body is None:
        return failure("Invalid JSON body")
    message = "Sports nutrition plan" if name == "plan" else f"Sports nutrition: {name}"
    return await run_in_threadpool(answer, message, lambda: SPORTS[name](body))


def meal_resolve(items):
    with database() as conn:
        return resolve.ingredients(items, store.Store(conn), fields=meals.FIELDS, detail=True)


async def meal_body(request):
    try:
        return await request.json()
    except ValueError:
        return None


async def meal_answer(request, calculate):
    body = await meal_body(request)
    try:
        data = await run_in_threadpool(calculate, body, meal_resolve)
    except muac.InputError as error:
        return failure(str(error))
    except psycopg.Error:
        log.exception("could not look up foods by name")
        return failure("The foods table could not be read", 502)
    return {"status": "success", "data": data}


@router.post("/recipes/calculate")
async def recipes_calculate(request: Request):
    return await meal_answer(request, meals.recipe)


@router.post("/meals/analyze")
async def meals_analyze(request: Request):
    return await meal_answer(request, meals.analyze)


@router.post("/ingredients/parse")
async def ingredients_parse(request: Request):
    body = await meal_body(request)
    try:
        message, data = await run_in_threadpool(meals.parse, body, ingredients.read)
    except muac.InputError as error:
        return failure(str(error))
    return {"status": "success", **({"message": message} if message else {}), "data": data}
