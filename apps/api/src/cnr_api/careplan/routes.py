"""POST /care-plan/adime, ported from handleCarePlan (chakudya-api src/index.js).

Reads only. Not authenticated yet, so not for live traffic.
"""

import logging
import math

import psycopg
from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from psycopg.rows import dict_row

from cnr_api.careplan.build import build_care_plan
from cnr_api.careplan.diagnosis import ORDER
from cnr_api.careplan.request import parse_care_plan_request
from cnr_api.clinical import (
    biochemistry,
    dietary,
    growth,
    mealplan,
    muac,
    nfpe,
    refeeding,
    reference,
)
from cnr_api.clinical.routes import (
    build_meal_plan,
    database,
    estimate_energy,
    failure,
    load_biochemistry,
    load_meal_foods,
    load_nfpe,
    load_refeeding,
    suggest_foods,
)

log = logging.getLogger(__name__)
router = APIRouter(tags=["care plan"])

ACTIVITY_KEYS = ("pal_category", "pal", "activity_factor", "activity_position", "activities")
EDITION = "2006"


def diet_days(req):
    days = (req["diet"] or {}).get("days")
    return days if isinstance(days, list) else None


def not_ported(req):
    """Engines still only in the old API. Refused, so that no finding is silently dropped."""
    by_name = any(
        isinstance(day, dict) and (day.get("meals") or day.get("ingredients"))
        for day in diet_days(req) or []
    )
    return ["diet.days with foods by name"] if by_name else []


def energy_body(req):
    patient, anthro = req["patient"], req["anthro"]
    body = {
        "sex": patient["sex"], "age_months": patient["ageMonths"],
        "weight_kg": anthro["weightKg"], "stress": req["clinical"]["stress"],
    }
    if anthro["heightCm"]:
        body["height_cm"] = anthro["heightCm"]
    body |= {k: v for k, v in req["activity"].items() if k in ACTIVITY_KEYS and v is not None}
    chosen = ("pal_category", "pal", "activities", "activity_factor")
    if patient["ageMonths"] >= 36 and not any(k in body for k in chosen):
        body["pal_category"] = "sedentary"
    for key in ("pregnancy", "lactation"):
        if patient[key] is not None:
            body[key] = patient[key]
    return body


def assess_growth(req):
    patient, anthro = req["patient"], req["anthro"]
    params = {
        "sex": "boys" if patient["sex"] == "male" else "girls",
        "age_months": str(patient["ageMonths"]),
        "weight_kg": str(anthro["weightKg"]),
    }
    if anthro["heightCm"]:
        params["height_cm"] = str(anthro["heightCm"])
    if anthro["muacMm"]:
        params["muac_mm"] = str(anthro["muacMm"])
    with database() as conn:
        return growth.assess(params, reference.fetcher(conn))


def interpret_labs(req):
    patient = req["patient"]
    body = {"age_months": patient["ageMonths"], "sex": patient["sex"], "results": req["biochem"]}
    result = biochemistry.interpret(body, load_biochemistry())
    if not result["ok"]:
        raise muac.InputError(result["error"])
    return result["data"]


def interpret_examination(req):
    body = dict(req["nfpe"])
    if not body.get("context") and req["clinical"]["context"]:
        body["context"] = req["clinical"]["context"]
    result = nfpe.interpret(body, load_nfpe())
    if not result["ok"]:
        raise muac.InputError(result["error"])
    return result["data"]


def assess_diet(req, energy):
    patient, anthro = req["patient"], req["anthro"]
    body = dict(req["diet"]) | {
        "age": math.floor(patient["ageYears"] * 10 + 0.5) / 10,
        "sex": patient["sex"], "weight_kg": anthro["weightKg"],
    }
    if anthro["heightCm"]:
        body["height_cm"] = anthro["heightCm"]
    kcal = ((energy or {}).get("recommended") or {}).get("kcal")
    if kcal and "energy_target_kcal" not in body:
        body["energy_target_kcal"] = kcal
    category = ((energy or {}).get("activity") or {}).get("pal_category")
    if category:
        body["pal_category"] = category
    if (patient["pregnancy"] or {}).get("trimester"):
        body["trimester"] = patient["pregnancy"]["trimester"]
    if (patient["lactation"] or {}).get("months_postpartum") is not None:
        body["months_postpartum"] = patient["lactation"]["months_postpartum"]
    result = dietary.assess_request(body, suggest_foods)
    if not result["ok"]:
        raise muac.InputError(result["error"])
    return result["data"]


def load_terminology():
    """The NCP terms the plan can propose. A failed read is reported, never hidden."""
    try:
        with database() as conn, conn.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                "select * from ncp_diagnosis_terms where code = any(%s)", [list(ORDER)]
            )
            rows = cursor.fetchall()
    except psycopg.Error:
        log.exception("could not read ncp_diagnosis_terms")
        return {"edition": EDITION, "error": "query failed"}
    if not rows:
        return {"edition": EDITION, "error": "ncp_diagnosis_terms returned no rows"}
    return {"edition": EDITION, "terms": {r["code"]: r for r in rows}}


def initiation(req):
    patient = req["patient"]
    body = {
        "population": "adult" if patient["ageYears"] >= 18 else "pediatric",
        "weight_kg": req["anthro"]["weightKg"],
        "at_risk_for_rs": True,
    }
    if req["clinical"]["electrolytesSeverelyLow"]:
        body["prefeeding_electrolytes_severely_low"] = True
    return refeeding.CALCULATORS["initiation"](body, load_refeeding())


def meal_plan_block(req, plan):
    """Why no meal plan should be built for this care plan, or None."""
    if req["patient"]["ageMonths"] < 24:
        return "the meal plan generator is for ages 2 and over"
    if not plan["adime"]["intervention"]["prescription"].get("energy_kcal"):
        return ("no energy target to build a plan on (acute malnutrition in children is managed "
                "by protocol)")
    if plan["adime"]["assessment"]["refeeding_risk"]:
        return "refeeding risk: plan meals after the starting phase, advancing stepwise"
    return None


def make_meal_plan(req, prescription):
    """Sized to the care plan's own energy and protein targets."""
    patient = req["patient"]
    body = {"days": 3} | req["mealPlan"] | {"energy_kcal": prescription["energy_kcal"]}
    if prescription.get("protein_g"):
        body["protein_g"] = prescription["protein_g"]
    body |= {"age_years": patient["ageYears"], "sex": patient["sex"]}
    try:
        return build_meal_plan(body, load_meal_foods())
    except mealplan.Refused as error:
        raise muac.InputError(str(error)) from error


def make_plan(req):
    errors = {}
    parts = {"errors": errors}

    def attempt(name, engine, *args):
        """An engine that fails is listed in the plan; the rest is still returned."""
        try:
            parts[name] = engine(*args)
        except (muac.InputError, refeeding.ReferenceError_) as error:
            errors[name] = str(error)
        except psycopg.Error:
            log.exception("care plan: %s could not read the database", name)
            errors[name] = "database read failed"

    attempt("energy", estimate_energy, energy_body(req))
    if req["patient"]["child"]:
        attempt("growth", assess_growth, req)
    if req["biochem"] is not None:
        attempt("biochem", interpret_labs, req)
    if req["nfpe"] is not None:
        attempt("nfpe", interpret_examination, req)
    if diet_days(req) is not None:
        attempt("diet", assess_diet, req, parts.get("energy"))
    terminology = load_terminology()
    plan = build_care_plan(req, parts, terminology)
    status = plan["adime"]["intervention"]["prescription"].get("energy_status")
    at_risk = plan["adime"]["assessment"]["refeeding_risk"]
    if at_risk and not (req["patient"]["child"] and status == "by_protocol"):
        attempt("refeedingInit", initiation, req)
        plan = build_care_plan(req, parts, terminology)
    if req["mealPlan"] is not None:
        blocked = meal_plan_block(req, plan)
        if blocked:
            errors["meal_plan"] = blocked
        else:
            attempt("mealPlan", make_meal_plan, req,
                    plan["adime"]["intervention"]["prescription"])
        plan = build_care_plan(req, parts, terminology)
    return plan


@router.post("/care-plan/adime")
async def care_plan(request: Request):
    try:
        body = await request.json()
    except ValueError:
        body = None
    if body is None:
        return failure("Invalid JSON body")
    parsed = parse_care_plan_request(body)
    if not parsed["ok"]:
        return failure(parsed["error"])
    missing = not_ported(parsed["data"])
    if missing:
        return failure(f"Not ported yet, so remove from the request: {', '.join(missing)}")
    plan = await run_in_threadpool(make_plan, parsed["data"])
    return {"status": "success", "message": "Care plan (ADIME)", "data": plan}
