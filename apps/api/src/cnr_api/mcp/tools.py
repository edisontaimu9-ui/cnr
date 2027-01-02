"""The tools, ported from chakudya-mcp-server-cloudflare/src/tools.

Most make ordinary requests to this API, in this process, with the key of the person who is
connected. So a tool can do only what its caller can, within the same limits. The others work from
their arguments alone (local/). Their names, descriptions and arguments are in tools.json.
"""

import asyncio
import json
import math
import re
import urllib.parse
from pathlib import Path

from cnr_api.core import batch
from cnr_api.mcp.local import criteria, estimates, growth, nacs, questionnaires, screens
from cnr_api.mcp.results import MISSING, Refused, capped, javascript, known, with_source

LIST = json.loads(Path(__file__).with_name("tools.json").read_text("utf-8"))
SETS = tuple(dict.fromkeys(tool["set"] for tool in LIST.values()))
ESTIMATE = ("Estimate only, derived from IOM/DRI published prediction equations. Individual variation "
            "may be wide; measured indirect calorimetry is preferred when available and clinically "
            "indicated.")
CONFIRM = "Estimate only. Confirm with clinical judgement or indirect calorimetry."
EDUCATIONAL = ("Educational information only, grounded on the CNR knowledge base (not a diagnosis, "
               "prescription, or individualized care plan). Verify against current clinical guidelines "
               "and a licensed clinician/pharmacist before acting on it.")
FENTON = ("Screening aid only, not a diagnosis. From the Chakudya API's licensed Fenton preterm growth "
          "chart endpoints (Dr. Tanis Fenton, University of Calgary) \u2014 2013 (Fenton & Kim, BMC "
          "Pediatrics 2013;13:59) or 2025 (Fenton, Elmrayed & Alshaikh, Paediatric and Perinatal "
          "Epidemiology 2025) reference. SGA/LGA labels are only valid AT BIRTH per Fenton's own "
          "guidance \u2014 'status' here is a generic +/-2SD read usable at any age for interval growth "
          "monitoring, not a birth-specific SGA/LGA call.")
HANDLERS = {}


class ApiError(Exception):
    def __init__(self, message, status, body=None):
        super().__init__(message)
        self.status, self.body = status, body


class Api:
    """Requests to this API as the person who is connected. `session` is the MCP session's id."""

    def __init__(self, request, session=None):
        self.request, self.session = request, session

    async def raw(self, method, path, query=None, body=None):
        pairs = {k: javascript(v) for k, v in (query or {}).items() if v is not None and v != ""}
        sent = b"" if body is None else json.dumps(body).encode()
        status, content = await batch.call(self.request, method, path,
                                           urllib.parse.urlencode(pairs), sent)
        text = content.decode(errors="replace")
        if status < 400:
            return text
        try:
            said = json.loads(text)
        except ValueError:
            said = None
        message = said.get("message") if isinstance(said, dict) else None
        raise ApiError(message or f"Chakudya API returned HTTP {status} for {method} {path}",
                       status, said)

    async def ask(self, method, path, query=None, body=None):
        try:
            said = json.loads(await self.raw(method, path, query, body))
        except ValueError:
            said = None
        return said if isinstance(said, dict) else {}

    async def get(self, path, **query):
        return await self.ask("GET", path, query)

    async def post(self, path, body):
        """Names with no value are left out of the body, as JSON.stringify does."""
        return await self.ask("POST", path, None, {k: v for k, v in body.items() if v is not None})


def content(said):
    return said if said.get("data") is None else said["data"]


def given(args, *names):
    return any(args.get(name) is not None for name in names)


def tool(function):
    HANDLERS[function.__name__] = function
    return function


# ── those that only pass their arguments on ─────────────────────────────────

# name: method, path, how the answer is shown, {argument: the API's name for it}
PLAIN = """
aspen_refeeding_risk_adult POST /refeeding/risk-adult source
aspen_refeeding_risk_pediatric POST /refeeding/risk-pediatric source
aspen_refeeding_syndrome_severity POST /refeeding/severity source
aspen_refeeding_initiation_guidance POST /refeeding/initiation source
burn_fluid_resuscitation_parkland POST /burns/fluid-resuscitation source
burn_energy_requirements POST /burns/energy source
burn_protein_requirements POST /burns/protein source
burn_nitrogen_balance POST /burns/nitrogen-balance source
burn_micronutrient_dosing POST /burns/micronutrients source
burn_glucose_glycemic_targets POST /burns/glycemic-targets source
burn_pediatric_maintenance_fluid_holliday_segar POST /burns/maintenance-fluid source
burn_indirect_calorimetry_ree POST /burns/indirect-calorimetry source
burn_pediatric_predictive_equations_comparison POST /burns/pediatric-equations source
burn_hypermetabolism_pharmacologic_dosing POST /burns/pharmacology source
carbohydrate_content_calculator POST /carb-counting/carbohydrate-content source
carb_containing_foods_reference GET /carb-counting/foods source
handy_carb_measures_reference GET /carb-counting/handy-measures source
mealtime_insulin_dose_calculator POST /carb-counting/insulin-dose source
insulin_types_reference GET /carb-counting/insulin-types source
dose_adjustment_stepwise_reference GET /carb-counting/dose-adjustment source
harris_benedict_bee_calculator POST /stress-factors/harris-benedict source
stress_factor_reference GET /stress-factors/conditions source
twenty_four_hour_energy_adjustment_reference GET /stress-factors/adjustments source
fever_stress_ree_adjustment POST /stress-factors/fever source
atwater_food_energy_calculator POST /energy/food-energy source
pediatric_fluid_requirements POST /paediatric/fluid source
diabetes_exchange_lookup GET /exchange list
renal_exchange_lookup GET /renal list
enteral_formula_lookup GET /formulas list
protein_requirement_by_stress_level POST /critical-care/protein-by-stress data
npe_nitrogen_ratio_calculator POST /critical-care/npe-nitrogen-ratio data
nitrogen_balance_calculator POST /critical-care/nitrogen-balance data
carbohydrate_requirement_reference POST /critical-care/carbohydrate data
fat_requirement_reference GET /critical-care/fat data
propofol_fat_content_calculator POST /critical-care/propofol-fat data
cho_fat_ratio_reference GET /critical-care/cho-fat-ratio data
electrolyte_replacement_reference POST /critical-care/electrolytes data
potassium_deficit_estimator POST /critical-care/potassium-deficit data
icu_fluid_requirement_calculator POST /critical-care/fluid data
dri_life_stages GET /dri/life-stages data
dri_lookup GET /dri data
dri_compare_intake POST /dri/compare data
list_drug_nutrient_interactions GET /drug-interactions data
search_drug_nutrient_interactions GET /drug-interactions/search data
glycaemic_index_reference GET /glycaemic-index data
energy_factors_reference GET /energy/factors data
food_energy_calculate POST /energy/food-energy data
activity_energy_list GET /activity-energy counted
measures_catalog GET /measures data
measures_convert GET /measures/convert data
find_food_substitutes GET /foods/substitutes data
search_baby_foods GET /foods/baby-foods counted query=search max_results=limit
log_food_entry POST /log data
list_food_log GET /log data
get_food_log_summary GET /log/summary data
list_favorites GET /favorites data
save_favorite POST /favorites data
list_view_history GET /history data
log_view POST /history data
submit_packaged_food_photo POST /packaged/scan data
list_pending_packaged_foods GET /packaged/pending data
calculate_recipe_nutrition POST /recipes/calculate data
analyze_meal_clinical POST /meals/analyze data
parse_ingredients_text POST /ingredients/parse data
rag_retrieve POST /rag/retrieve data
ingest_document POST /rag/ingest data
fhir_ncp_diagnosis_codes GET /fhir/CodeSystem/ncp-diagnosis data
fhir_capability_statement GET /fhir/metadata data
"""


def _plain(method, path, shown, renamed):
    async def run(api, args):
        sent = {renamed.get(name, name): value for name, value in args.items()}
        said = await (api.get(path, **sent) if method == "GET" else api.post(path, sent))
        if shown == "source":
            return with_source(content(said))
        if shown == "list":
            return capped(said.get("data"), known(count=said.get("count", MISSING)))
        if shown == "counted":
            return capped(content(said), known(count=said.get("count", MISSING)))
        return capped(content(said))
    return run


for _line in PLAIN.strip().splitlines():
    _name, _method, _path, _shown, *_renamed = _line.split()
    HANDLERS[_name] = _plain(_method, _path, _shown, dict(r.split("=") for r in _renamed))


# ── foods ───────────────────────────────────────────────────────────────────

NUTRIENTS = ("energy_kcal", "protein_g", "fat_g", "carbs_g", "fiber_g", "sodium_mg")


def normal(food):
    energy = food.get("energy_kcal")
    return {**food, "energy_kcal": food.get("kcal") if energy is None else energy}


def rounded(value, places=2):
    """Math.round(value * 10^n) / 10^n."""
    scale = 10 ** places
    return math.floor(value * scale + 0.5) / scale


def named(food):
    return known(food_name=food.get("food_name", MISSING))


def is_number(value):
    return isinstance(value, int | float) and not isinstance(value, bool)


def scaled(food, grams):
    return {name: rounded(food[name] * (grams / 100)) if is_number(food.get(name)) else None
            for name in NUTRIENTS}


def segment(value):
    """One part of an address, which must not become more than one."""
    text = javascript(value)
    if "/" in text:
        raise Refused(f'"{text}" is not an id.')
    return text


async def resolved(api, item):
    """The food an item means, by id or else by the first match for its name."""
    if item.get("food_id") not in (None, ""):
        found = (await api.get(f"/foods/{segment(item['food_id'])}")).get("data")
        if not found:
            raise ApiError("Food id not found", 404)
        return normal(found)
    if item.get("food_name"):
        found = (await api.get("/foods", search=item["food_name"], limit=1)).get("data")
        if not isinstance(found, list) or not found:
            raise ApiError(f"No food matching \"{item['food_name']}\" found in the local database",
                           404)
        return normal(found[0])
    raise ApiError("Provide either food_id or food_name", 400)


@tool
async def search_food(api, args):
    query, limit = args["query"], args["limit"]
    said = await api.get("/foods", search=query, category=args.get("category"), limit=limit)
    found = said.get("data")
    if isinstance(found, list) and found:
        return capped([normal(f) for f in found], {"source": "local_database", "count": len(found)})
    try:
        found = (await api.get("/foods/search", q=query, max_results=limit)).get("data")
        if isinstance(found, list) and found:
            return capped([normal(f) for f in found], {
                "source": "local_database_fuzzy_match", "count": len(found),
                "note": ("No exact match \u2014 these are the closest typo-tolerant matches in the "
                         "local database.")})
    except ApiError:
        pass  # the wider search may still find it
    try:
        found = (await api.get("/foods/lookup", q=query)).get("data")
    except ApiError as problem:
        if problem.status != 404:
            raise
        return capped([], {"source": "none", "message": (
            f'No match for "{query}" anywhere in the Chakudya Nutrition Registry (local or wider '
            "tiers).")})
    found = found if isinstance(found, list) else [found] if found else []
    return capped([normal(f) for f in found], {"source": "cnr_wider_tier", "note": (
        "Not found in the local CNR tables (exact or fuzzy); resolved via the registry's "
        "USDA/OpenFoodFacts/FatSecret tier and cached for next time.")})


@tool
async def get_food_details(api, args):
    found = (await api.get(f"/foods/{segment(args['food_id'])}")).get("data")
    return capped(normal(found) if isinstance(found, dict) else found)


@tool
async def calculate_nutrients(api, args):
    food, grams = await resolved(api, args), args["quantity_grams"]
    return capped({**named(food), "quantity_grams": grams, "nutrients": scaled(food, grams)},
                  {"basis": "per_100g_or_ml_scaled", "source_food_id": food.get("id")})


@tool
async def analyze_meal(api, args):
    """A nutrient that no food has a value for is null in the totals, not 0."""
    sums, eaten, warnings = {}, [], []
    for item in args["items"]:
        try:
            food = await resolved(api, item)
        except ApiError as problem:
            label = item.get("food_name", item.get("food_id", "unknown item"))
            warnings.append(f'Skipped "{javascript(label)}": {problem}')
            continue
        values = scaled(food, item["quantity_grams"])
        eaten.append({**named(food), "quantity_grams": item["quantity_grams"],
                      "nutrients": values})
        for name, value in values.items():
            if value is not None:
                sums[name] = sums.get(name, 0) + value
    totals = {name: rounded(sums[name]) if name in sums else None for name in NUTRIENTS}
    return capped({"totals": totals, "items": eaten},
                  {"basis": "per_100g_or_ml_scaled", **({"warnings": warnings} if warnings else {})})


@tool
async def barcode_lookup(api, args):
    barcode, query = args.get("barcode"), args.get("query")
    if not barcode and not query:
        raise ApiError("Provide at least one of: barcode, query", 400)
    found = (await api.get("/packaged", barcode=barcode, search=query, limit=5)).get("data")
    if isinstance(found, list) and found:
        return capped(found, {"source": "community_packaged_foods"})
    try:
        said = await api.get("/foods/lookup", barcode=barcode, q=query)
    except ApiError as problem:
        if problem.status != 404:
            raise
        what = f"barcode {barcode}" if barcode else f'"{query}"'
        return capped([], {"message": f"No product found for {what}"})
    return capped([] if said.get("data") is None else said["data"], {"source": "cnr_wider_tier"})


@tool
async def packaged_food_search(api, args):
    if not args.get("query") and not args.get("barcode"):
        raise ApiError("Provide at least one of: query, barcode", 400)
    said = await api.get("/packaged", barcode=args.get("barcode"), search=args.get("query"),
                         limit=args["limit"])
    return capped([] if said.get("data") is None else said["data"],
                  {"source": "community_packaged_foods"})


@tool
async def foods_autocomplete(api, args):
    said = await api.get("/foods/autocomplete", q=args["query"], max_results=args["max_results"])
    return capped([] if said.get("data") is None else said["data"])


@tool
async def foods_categories(api, args):
    said = await api.get("/foods/categories")
    return capped([] if said.get("data") is None else said["data"])


@tool
async def foods_local_categories(api, args):
    said = await api.get("/foods/local-categories")
    return capped([] if said.get("data") is None else said["data"],
                  known(count=said.get("count", MISSING)))


@tool
async def foods_by_category(api, args):
    said = await api.get("/foods/by-category", **args)
    return capped(content(said), known(count=said.get("count", MISSING), category=args["category"]))


@tool
async def find_food(api, args):
    if not args.get("query") and not args.get("barcode"):
        raise Refused("Provide query or barcode.")
    said = await api.get("/foods/lookup", q=args.get("query"), barcode=args.get("barcode"),
                         tier=args.get("tier"),
                         with_servings="true" if args.get("with_servings") else None)
    meta = known(source=said.get("source", MISSING))
    meta["ambiguous"] = False if said.get("ambiguous") is None else said["ambiguous"]
    if said.get("alternates"):
        meta |= known(alternates=said["alternates"], note=said.get("note", MISSING))
    return capped(said.get("data"), meta)


@tool
async def search_foods_advanced(api, args):
    if not any(args.get(n) for n in ("query", "category", "brand", "ingredient")):
        raise Refused("Provide at least one of query, category, brand or ingredient.")
    said = await api.get("/foods/search", **{"q" if k == "query" else k: v
                                             for k, v in args.items()})
    meta = known(count=said.get("count", MISSING))
    if said.get("expanded_terms"):
        meta["expanded_terms"] = said["expanded_terms"]
    return capped(content(said), meta)


@tool
async def get_food_serving_sizes(api, args):
    food = (await api.get(f"/foods/{segment(args['food_id'])}", with_servings=True)).get("data")
    if not isinstance(food, dict):
        return capped({"serving_sizes": []})
    return capped({"food_id": args["food_id"] if food.get("id") is None else food["id"],
                   **named(food), "serving_sizes": food.get("serving_sizes") or []})


@tool
async def generate_nutrition_label(api, args):
    said = await api.get(f"/foods/{segment(args['food_id'])}/label", serving=args.get("serving"))
    return capped(content(said), known(**{name: said.get(name, MISSING) for name in (
        "food_id", "food_name", "serving_source", "alternate_servings")}))


@tool
async def compare_foods_nutrients(api, args):
    return capped(content(await api.get("/foods/compare", foods=",".join(args["food_names"]))))


@tool
async def food_convert(api, args):
    if args.get("food_id") is None and not args.get("food_name"):
        raise Refused("Provide food_name or food_id.")
    asked = {"amount": args["amount"], "unit": args["unit"]}
    if args.get("food_id") is not None:
        said = await api.get(f"/foods/{segment(args['food_id'])}/convert", **asked)
    else:
        said = await api.get("/foods/convert", q=args["food_name"], **asked)
    return capped(content(said))


@tool
async def submit_packaged_food(api, args):
    extra = args.get("extra_fields") or {}
    said = await api.post("/packaged/submit", {
        **{k: v for k, v in args.items() if k != "extra_fields"}, **extra})
    return capped(content(said), {"already_exists": said.get("already_exists") or False})


# ── a person's own things ───────────────────────────────────────────────────

@tool
async def delete_food_log_entry(api, args):
    said = await api.ask("DELETE", f"/log/{segment(args['entry_id'])}", {"user_id": args["user_id"]})
    if said.get("data") is not None:
        return capped(said["data"])
    return capped({"message": "Deleted" if said.get("message") is None else said["message"]})


@tool
async def remove_favorite(api, args):
    return capped(content(await api.ask("DELETE", "/favorites", None, args)))


def session_of(api, args):
    session = args.get("session_id") or api.session
    if not session:
        raise Refused("No session_id was given, and this connection has none. Pass session_id, or "
                      "send back the Mcp-Session-Id header that came with the answer to initialize.")
    return session


@tool
async def memory_recall(api, args):
    return capped(content(await api.post("/memory/recall", {
        **args, "session_id": session_of(api, args)})))


@tool
async def memory_write(api, args):
    return capped(content(await api.post("/memory/write", {
        **args, "session_id": session_of(api, args)})))


@tool
async def memory_consolidate(api, args):
    return capped(content(await api.post("/memory/consolidate", {
        "session_id": session_of(api, args)})))


# ── questions answered from sources ─────────────────────────────────────────

@tool
async def search_guidelines(api, args):
    return capped((await api.post("/rag/ask", {**args, "context": "clinical"})).get("data"))


@tool
async def retrieve_evidence(api, args):
    return capped((await api.post("/rag/ask", {**args, "context": "both"})).get("data"))


async def _lesson(api, question, most):
    said = await api.post("/rag/ask", {"query": question, "context": "clinical", "top_k": most})
    return said.get("data") if isinstance(said.get("data"), dict) else {}


@tool
async def disease_information(api, args):
    condition, focus = args["condition"], args.get("focus")
    about = (f", focusing on {focus}" if focus
             else ", including nutritional/dietary management considerations")
    found = await _lesson(api, (
        f"Provide a general educational overview of {condition}{about}. This is for educational "
        "purposes for a nutrition/dietetics learner \u2014 do not present it as a diagnosis or "
        "individualized treatment plan for a specific patient."), 8)
    return capped({"condition": condition, **found}, {"disclaimer": EDUCATIONAL})


@tool
async def medicine_information(api, args):
    medicine = args["medicine"]
    found = await _lesson(api, (
        f"Provide general educational information about {medicine} relevant to nutrition and "
        "dietetics: known food-drug interactions, effects on nutrient absorption/depletion, and "
        "general dietary considerations. Do NOT include dosing, administration schedules, or "
        "prescribing instructions \u2014 this is educational background only, for a "
        "nutrition/dietetics learner, not a prescribing reference."), 6)
    return capped({"medicine": medicine, **found}, {"disclaimer": (
        f"{EDUCATIONAL} Does not include and must not be used for dosing or prescribing "
        "decisions.")})


# ── energy ──────────────────────────────────────────────────────────────────

@tool
async def energy_requirements(api, args):
    if not given(args, "age_years", "age_months"):
        raise Refused("Provide age_years or age_months.")
    return capped(content(await api.post("/energy/requirements", args)), {"disclaimer": CONFIRM})


@tool
async def activity_energy_calculate(api, args):
    for one in args["activities"]:
        if not given(one, "minutes", "hours"):
            raise Refused(f"Activity '{one['activity']}' needs minutes or hours.")
    return capped(content(await api.post("/activity-energy/calculate", args)))


@tool
async def alcohol_kcal_calculator(api, args):
    return with_source(content(await api.post("/energy/food-energy", {"alcohol": args})))


@tool
async def iom_dri_eer_calculator(api, args):
    stage, sent = args["life_stage"], dict(args)
    infant = stage == "infant_0_2y"
    pregnant, lactating = stage.startswith("pregnant_"), stage.startswith("lactating_")
    trimester, months = args.get("trimester"), args.get("months_postpartum")
    if infant and not given(args, "age_months", "age_years"):
        raise Refused("age_months (or age_years) is required for infant_0_2y.")
    if pregnant and not trimester:
        raise Refused("trimester (first/second/third) is required for pregnancy life stages.")
    if lactating and not months:
        raise Refused("months_postpartum (first_6_months/second_6_months) is required for lactation "
                      "life stages.")
    female = re.search("girl|female|pregnant|lactating", stage)
    sent = {name: args.get(name) for name in ("weight_kg", "height_cm", "age_years", "age_months")}
    sent["sex"] = (args.get("sex") or "male") if infant else "female" if female else "male"
    sent["pal_category"] = None if infant else args.get("physical_activity_level")
    if pregnant:
        sent["pregnancy"] = {"trimester": ("first", "second", "third").index(trimester) + 1}
    if lactating:  # each half year is sent as its middle month
        sent["lactation"] = {"months_postpartum": 3 if months == "first_6_months" else 9}
    return with_source(content(await api.post("/energy/requirements", sent)))


async def _factors(api):
    found = (await api.get("/energy/factors")).get("data")
    return found if isinstance(found, dict) else {}


MET_NAMES = {"mowing_lawn_power": "mowing_lawn_power_mower", "skiing_downhill_or_water": "skiing",
             "jogging_10min_mile": "jogging_10_min_mile"}


@tool
async def met_activity_energy_calculator(api, args):
    mets, name = args.get("met_value"), "custom"
    activity = args.get("activity")
    if activity:
        table = (await _factors(api)).get("activities") or []
        row = next((a for a in table if a["id"] == MET_NAMES.get(activity, activity)), None)
        if not row:
            ids = ", ".join(a["id"] for a in table) or "(none returned by the API)"
            raise Refused(f'Unknown activity "{activity}". Valid ids: {ids}.')
        mets, name = row["mets"], row["id"]
    if mets is None:
        raise Refused("Provide either `activity` or `met_value`.")
    weight, minutes = args["weight_kg"], args["duration_minutes"]
    return capped({"activity": name, "met_value": mets, "weight_kg": weight,
                   "duration_minutes": minutes,
                   "kcal_expended": rounded(mets * weight * (minutes / 60), 1),
                   "disclaimer": ESTIMATE})


@tool
async def tee_activity_band_estimator(api, args):
    level, ree = args["activity_level"], args["ree_kcal_per_day"]
    bands = (await _factors(api)).get("activity_factors") or []
    band = next((f for f in bands if f["id"] == level), None)
    if not band:
        raise Refused(f'The API returned no activity band for "{level}".')
    low, high = 1 + band["min"], 1 + band["max"]
    return capped({
        "ree_kcal_per_day": ree, "activity_level": level,
        "multiplier_range": [rounded(low), rounded(high)],
        "tee_kcal_per_day_estimate": {"low": rounded(ree * low, 0), "high": rounded(ree * high, 0)},
        "note": ("Ranges are expert opinion rather than evidence-based (Nelms/Ireton-Jones "
                 "Ch.2)."),
        "disclaimer": ESTIMATE})


@tool
async def dri_eer_reference_lookup(api, args):
    table, wanted = (await _factors(api)).get("dri_reference_eer") or [], args.get("life_stage_search")
    found = [r for r in table if not wanted or wanted.lower() in r["group"].lower()]
    if not found:
        raise Refused(f'No life stage matched "{wanted or "undefined"}". Omit life_stage_search to see '
                      "the full table.")
    return capped({"source": ("IOM/DRI (2002/2005) Table 2.2 \u2014 reference EER for active "
                              "individuals at reference height/weight"),
                   "results": found, "disclaimer": ESTIMATE})


# ── children ────────────────────────────────────────────────────────────────

async def _paediatric(api, section):
    found = (await api.get("/paediatric/reference", section=section)).get("data")
    return found.get(section) if isinstance(found, dict) else None


async def _reference(api, section):
    found = await _paediatric(api, section)
    return {} if found is None else {"reference": found}


def grams(kilograms):
    return None if kilograms is None else kilograms * 1000


@tool
async def growth_assess(api, args):
    if not given(args, "weight_kg", "length_cm", "height_cm", "hc_cm", "muac_cm"):
        raise Refused("Provide at least one measurement: weight_kg, length_cm/height_cm, hc_cm or "
                      "muac_cm.")
    return capped(content(await api.get("/growth/assess", **args)), {"disclaimer": (
        "Screening aid only, not a diagnosis. Interpret with the child's history, clinical signs and "
        "growth trend.")})


@tool
async def bmi_for_age_classify(api, args):
    both = args.get("weight_kg") is not None and args.get("height_cm") is not None
    if not both and args.get("bmi") is None:
        raise Refused("Provide bmi, or both weight_kg and height_cm.")
    # Weight and height win, so that the API compares the BMI before rounding
    sent = {n: args[n] for n in (("weight_kg", "height_cm") if both else ("bmi",))}
    found = (await api.get("/bmi-for-age/classify", age_months=args["age_months"], **sent,
                           sex="girls" if args["sex"] == "female" else "boys")).get("data")
    if not isinstance(found, dict) or found.get("status") not in (
            "severe thinness", "thinness", "normal", "overweight", "obesity"):
        raise Refused("Unexpected response from /bmi-for-age/classify (missing or unknown status).")
    return capped(found, {"disclaimer": (
        "Screening aid only, not a diagnosis. Classification from the Chakudya API "
        "/bmi-for-age/classify (WHO 2007 BMI-for-age, as printed in Malawi MoH 'Eat Well to Live "
        "Well' 2021, Annex 2).")})


@tool
async def pediatric_energy_requirements(api, args):
    sent = {k: v for k, v in args.items() if k not in ("method", "physical_activity_level")}
    sent["pal_category"] = args.get("physical_activity_level")
    return with_source(content(await api.post("/paediatric/energy", sent)))


@tool
async def preterm_fluid_energy_requirements(api, args):
    return with_source(content(await api.post("/paediatric/preterm",
                                              {"weight_g": grams(args["weight_kg"])})))


@tool
async def pediatric_protein_requirements(api, args):
    if args["source"] == "preterm":
        return await preterm_fluid_energy_requirements(api, args)
    if not given(args, "age_years", "age_months"):
        raise Refused("age_years or age_months is required for this source.")
    return with_source(content(await api.post("/paediatric/protein", {
        "weight_kg": args["weight_kg"], "age_years": args.get("age_years"),
        "age_months": args.get("age_months"),
        "clinical_status": "sick" if args["source"] == "aspen_sick" else "healthy"})))


def asked_for(args, *names):
    return {name: args[name] for name in names if args.get(name) is not None}


@tool
async def pediatric_growth_velocity(api, args):
    section = "preterm" if args.get("preterm") else "growth_velocity"
    found = {"section": section}
    if not args.get("preterm"):
        found["requested"] = asked_for(args, "sex", "age_months", "age_years")
    return with_source({**found, **await _reference(api, section)})


@tool
async def pediatric_enteral_feed_advancement(api, args):
    if args.get("weight_kg") is not None:
        return with_source(content(await api.post("/paediatric/enteral-feeds", {
            "age_years": args.get("age_years"), "weight_kg": args["weight_kg"],
            "route": args.get("feed_type")})))
    return with_source({"section": "enteral_feeds",
                        "requested": asked_for(args, "age_years", "feed_type"),
                        **await _reference(api, "enteral_feeds")})


@tool
async def pediatric_enteral_feed_plan(api, args):
    if not given(args, "age_years", "age_months"):
        raise Refused("age_years or age_months is required.")
    if args.get("weight_kg") is None:
        raise Refused("weight_kg is required.")
    return with_source(content(await api.post("/paediatric/enteral-feeds", {
        "route" if k == "feed_type" else k: v for k, v in args.items()})))


@tool
async def macronutrient_distribution_check(api, args):
    months = args.get("age_months")
    if months is None and args.get("age_years") is not None:
        months = args["age_years"] * 12
    if months is None:
        raise Refused("age_months or age_years is required.")
    section = await _paediatric(api, "macronutrient_distribution")
    section = section if isinstance(section, dict) else {}
    ranges, place = section.get("ranges") or [], 0 if months < 12 else 1 if months < 48 else 2
    if place >= len(ranges):
        raise Refused("The API did not return macronutrient distribution ranges.")
    row, made = ranges[place], {}
    for name, short in (("carbohydrate", "carb"), ("fat", "fat"), ("protein", "protein")):
        value, (low, high) = args.get(f"proposed_{short}_percent"), row[name]
        made[f"{name}_in_range"] = None if value is None else low <= value <= high
    return with_source({
        **known(source=section.get("source", MISSING)), "age_bracket": row["age"],
        "carbohydrate_percent_range": row["carbohydrate"], "fat_percent_range": row["fat"],
        "protein_percent_range": row["protein"],
        "proposed_check": made if any(v is not None for v in made.values()) else None})


@tool
async def pediatric_growth_velocity_assessment(api, args):
    get = args.get
    if get("population") != "preterm":
        return with_source(content(await api.post("/paediatric/growth-velocity", {
            "sex": get("sex"), "age_months": get("age_months"), "age_years": get("age_years"),
            "days": get("interval_days"), "weight_kg_start": get("weight_start_kg"),
            "weight_kg_end": get("weight_end_kg"), "length_cm_start": get("length_start_cm"),
            "length_cm_end": get("length_end_cm")})))
    weight = next((get(n) for n in ("weight_end_kg", "weight_start_kg", "birth_weight_kg")
                   if get(n) is not None), None)
    if weight is None:
        raise Refused("Give at least one weight (weight_end_kg, weight_start_kg or birth_weight_kg) "
                      "for a preterm assessment.")
    watched = {
        "birth_weight_g": grams(get("birth_weight_kg")), "nadir_weight_g": grams(get("lowest_weight_kg")),
        "days_to_regain_birth_weight": get("days_to_regain_birth_weight"),
        "weight_g_start": grams(get("weight_start_kg")), "weight_g_end": grams(get("weight_end_kg")),
        "days": get("interval_days"), "length_cm_start": get("length_start_cm"),
        "length_cm_end": get("length_end_cm"), "hc_cm_start": get("head_circumference_start_cm"),
        "hc_cm_end": get("head_circumference_end_cm")}
    return with_source(content(await api.post("/paediatric/preterm", {
        "weight_g": grams(weight),
        "monitoring": {k: v for k, v in watched.items() if v is not None}})))


@tool
async def pediatric_activity_stress_factor_reference(api, args):
    activities, stresses = await asyncio.gather(_paediatric(api, "activity_factors"),
                                                _paediatric(api, "stress_factors"))
    bmr, level = args.get("bmr_kcal_per_day"), args.get("activity_level")
    level = "vigorous" if level == "high_or_vigorous" else level
    activity, stress = (activities or {}).get(level), (stresses or {}).get(
        args.get("metabolic_condition"))
    if bmr is None:
        if not activity and not stress:
            return with_source({"activity_factors": activities, "stress_factors": stresses, "usage": (
                "Estimated TEE = BMR x activity factor x stress factor (use only the factors that "
                "apply).")})
        return with_source({"activity": activity, "stress": stress,
                            "note": "Add bmr_kcal_per_day to calculate a TEE range."})
    if not activity and not stress:
        raise Refused("Give an activity_level and/or a metabolic_condition together with "
                      "bmr_kcal_per_day.")
    (a, b), (c, d) = (((f["min"], f["max"]) if f else (1, 1)) for f in (activity, stress))
    total = {"low": bmr * a * c, "mid": bmr * ((a + b) / 2) * ((c + d) / 2), "high": bmr * b * d}
    found = {
        "activity": activity and {"level": activity["label"], **known(
            definition=activity.get("definition", MISSING))},
        "stress": stress and {"condition": stress["label"]}, "bmr_kcal_per_day": bmr,
        "activity_factor_range": activity and {"low": a, "high": b},
        "stress_factor_range": stress and {"low": c, "high": d},
        "tee_kcal_per_day": {k: rounded(v, 0) for k, v in total.items()}}
    if args.get("weight_kg"):
        found["tee_kcal_per_kg_per_day"] = {k: rounded(v / args["weight_kg"], 1)
                                            for k, v in total.items()}
    return with_source({**found, "note": (
        "Factors are multiplied together, as in pediatric_energy_requirements. Low uses the lowest "
        "factors, high the highest.")})


# ── preterm growth. The API never gives the licensed numbers, and nothing here may ──

def _sexed(args):
    return {**args, "sex": "boys" if args["sex"] == "male" else "girls"}


@tool
async def fenton_preterm_classify(api, args):
    said = await api.get("/fenton-preterm/classify", **_sexed(args))
    return capped(said.get("data"), {"disclaimer": FENTON})


@tool
async def fenton_preterm_profile(api, args):
    if not given(args, "weight_g", "length_cm", "hc_cm"):
        raise Refused("Provide at least one of weight_g, length_cm, hc_cm.")
    short = {"weight_g": "weight", "length_cm": "length", "hc_cm": "hc"}
    said = await api.post("/fenton-preterm/profile",
                          {short.get(k, k): v for k, v in _sexed(args).items()})
    return capped(said.get("data"), {"disclaimer": FENTON})


@tool
async def fenton_preterm_growth(api, args):
    said = await api.post("/fenton-preterm/growth", _sexed(args))
    return capped(said.get("data"), {"disclaimer": FENTON})


@tool
async def fenton_preterm_velocity(api, args):
    said = await api.post("/fenton-preterm/velocity", _sexed(args))
    return capped(said.get("data"), {"disclaimer": FENTON})


@tool
async def fenton_preterm_references(api, args):
    return capped((await api.get("/fenton-preterm/references")).get("data"))


@tool
async def fenton_preterm_chart(api, args):
    points = ",".join(f"{javascript(p['gest_age_weeks'])}w{p.get('day', 0)}d:{javascript(p['value'])}"
                      for p in args.get("points") or [])
    drawn = await api.raw("GET", "/fenton-preterm/chart", {**_sexed(args), "points": points})
    if "<svg" not in drawn[:200]:
        raise Refused("Expected an SVG image from /fenton-preterm/chart.")
    return (f"{FENTON}\n\nSVG chart ({args['sex']} {args['metric']}, "
            f"{args.get('reference_year') or 2025} reference):\n\n{drawn}")


# ── FHIR ────────────────────────────────────────────────────────────────────

OPERATIONS = {
    "screen": "Observation/$screen", "assess_nutrition": "Observation/$assess-nutrition",
    "diagnose": "Condition/$diagnose", "intervene": "CarePlan/$intervene",
    "monitor": "CarePlan/$monitor", "evaluate_goals": "Goal/$evaluate",
    "ncp_document": "Bundle/$ncp-document", "validate_document": "Bundle/$validate-document",
    "care_context": "Bundle/$care-context", "nutrition_assessment": "Bundle/$nutrition-assessment",
    "validate_questionnaire_response": "QuestionnaireResponse/$validate",
    "translate_concept": "ConceptMap/$translate"}


def parameters(flat):
    """A FHIR Parameters resource, from one or from plain names and values."""
    if flat.get("resourceType") == "Parameters":
        return flat
    made = []
    for name, value in flat.items():
        if value is None:
            continue
        if isinstance(value, bool):
            kind = "valueBoolean"
        elif isinstance(value, int | float):
            kind = "valueInteger" if value == int(value) else "valueDecimal"
        elif isinstance(value, str):
            kind = "valueString"
        elif isinstance(value, dict) and "value" in value:
            kind = "valueQuantity"
        else:
            raise Refused(f"Invalid parameters: Parameter '{name}' has an unsupported type; pass a "
                          "full FHIR Parameters resource instead.")
        made.append({"name": name, kind: value})
    return {"resourceType": "Parameters", "parameter": made}


@tool
async def fhir_ncp_operation(api, args):
    try:
        said = await api.post(f"/fhir/{OPERATIONS[args['operation']]}", parameters(args["parameters"]))
    except ApiError as problem:
        issues = problem.body.get("issue") if isinstance(problem.body, dict) else None
        found = [i.get("diagnostics") or (i.get("details") or {}).get("text")
                 for i in issues or [] if isinstance(i, dict)]
        raise Refused(f"Chakudya FHIR error ({problem.status}): "
                      f"{'; '.join(filter(None, found)) or problem}") from None
    return capped(content(said), {"disclaimer": (
        "Screening/decision aid only; confirm with clinical judgement.")})


@tool
async def fhir_questionnaire(api, args):
    path = f"/fhir/Questionnaire/{segment(args['id'])}" if args.get("id") else "/fhir/Questionnaire"
    return capped(content(await api.get(path)))


# ── those that ask nobody: they work from the arguments and our own tables ───

LOCAL = {**nacs.TOOLS, **questionnaires.TOOLS}
for _module in (criteria, estimates, growth, screens):
    LOCAL |= {name: getattr(_module, name) for name in LIST if hasattr(_module, name)}


def tidy(value):
    """5, not 5.0, as everywhere else."""
    if isinstance(value, dict):
        return {name: tidy(v) for name, v in value.items()}
    if isinstance(value, list):
        return [tidy(v) for v in value]
    return int(value) if isinstance(value, float) and value.is_integer() else value


def _local(work):
    async def call(api, args):
        return capped(*map(tidy, await asyncio.to_thread(work, args)))
    return call


HANDLERS |= {name: _local(work) for name, work in LOCAL.items()}


@tool
async def school_age_integrated_screen(api, args):
    """BMI-for-age comes from the API. Without it our own sum stands in, so the screen goes on."""
    question, said, problem = screens.school_age_question(args), None, None
    if question:
        try:
            said = (await api.get("/bmi-for-age/classify", **question)).get("data")
            if not isinstance(said, dict) or said.get("status") not in screens.SEVERITY:
                said, problem = None, ("Unexpected response from /bmi-for-age/classify (missing or "
                                       "unknown status).")
        except ApiError as error:
            problem = str(error)
    return capped(*map(tidy, await asyncio.to_thread(screens.school_age, args, said, problem)))


# ── calling one ─────────────────────────────────────────────────────────────

async def run(name, api, args):
    """(the answer, whether it is an error). What went wrong is said, never raised."""
    try:
        return await HANDLERS[name](api, args), False
    except Refused as refusal:
        return str(refusal), True
    except ApiError as problem:
        if problem.status == 404:
            return f"No matching data found. ({problem})", True
        if problem.status == 429:
            return ("The Chakudya API rate-limited this request. Please wait a moment and try "
                    "again."), True
        return f"Chakudya API error ({problem.status}): {problem}", True
