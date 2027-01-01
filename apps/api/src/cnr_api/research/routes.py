"""/research/harmonise, /convert, /variables and /reference."""

import logging

import psycopg
from fastapi import APIRouter, Request
from psycopg.rows import dict_row
from starlette.concurrency import run_in_threadpool

from cnr_api.clinical.routes import failure, first_values
from cnr_api.fhir.routes import database
from cnr_api.foods.manage import body_of
from cnr_api.research import harmonise as h
from cnr_api.research import variables as v
from cnr_api.research.reference import SECTIONS, reference

log = logging.getLogger(__name__)

router = APIRouter(prefix="/research", tags=["research"])
SYSTEMS = ("conventional", "si")


class Refused(ValueError):
    pass


def success(message, data):
    return {"status": "success", "message": message, "data": data}


def convert_one(i, item, default_system):
    where = f"conversions[{i}]"
    if not isinstance(item, dict):
        raise Refused(f"{where} must be an object.")
    name = item.get("variable")
    variable = v.lookup("" if name is None else name)
    if not variable:
        raise Refused(f"{where}: unknown variable '{v.clip('' if name is None else name)}'. "
                      "See GET /research/variables.")
    if variable["kind"] != "quantity":
        raise Refused(f"{where}: {variable['name']} is not a quantity, so it has no units to "
                      "convert.")
    if "from" not in item:
        raise Refused(f"{where}: 'from' (the unit of the value) is required.")
    system = item.get("unit_system") or default_system or "conventional"
    canonical = variable["canonical"]
    target = v.SI_UNITS.get(variable["name"], canonical) if system == "si" else canonical
    if "to" in item:
        target = v.resolve_unit(variable, item["to"])
        if not target:
            raise Refused(f"{where}: 'to' unit '{v.clip(item['to'])}' is not accepted for "
                          f"{variable['name']} (accepted: "
                          f"{', '.join(v.accepted_units(variable))}).")
    given = item.get("value")
    done = v.read_quantity(variable, given, item["from"], target)
    if done.get("missing"):
        raise Refused(f"{where}: 'value' is required.")
    cell = done.get("cell")
    result = {
        "variable": variable["name"],
        "input": {"value": given.get("value") if isinstance(given, dict) else given,
                  "unit": item["from"]},
        "output": {"value": cell["value"], "unit": cell["unit"]} if cell else None,
        "plausible": None if done.get("invalid") else not done["out_of_range"],
    }
    if done["flags"]:
        result["flags"] = done["flags"]
    return result


def convert(body):
    items = None
    if isinstance(body, dict):
        if isinstance(body.get("conversions"), list):
            items = body["conversions"]
        elif "variable" in body:
            items = [body]
    if not items:
        raise Refused("Send {variable, value, from, to?} or {conversions: [...]} (up to 100). "
                      "See GET /research/variables for variable names and units.")
    if len(items) > v.MAX_ITEMS:
        raise Refused(f"'conversions' is limited to {v.MAX_ITEMS} items.")
    system = body.get("unit_system")
    if "unit_system" in body and system not in SYSTEMS:
        raise Refused(f"'unit_system' must be one of: {', '.join(SYSTEMS)}")
    results = [convert_one(i, item, system) for i, item in enumerate(items)]
    return {"count": len(results), "results": results, "source": v.SOURCE}


def row(variable):
    kind = variable["kind"]
    out = {name: variable[name] for name in ("name", "domain", "kind", "label")}
    limits = {"min": variable.get("min"), "max": variable.get("max")}
    if kind == "quantity":
        si = v.SI_UNITS.get(variable["name"])
        out |= {"canonical_unit": v.show(variable["canonical"]),
                "accepted_units": v.accepted_units(variable),
                "si_unit": v.show(si) if si else None, "range": limits}
    if kind == "integer":
        out["range"] = limits
    if kind == "category":
        out["values"] = [o["code"] for o in variable["options"]]
    return out | {name: variable.get(name) for name in ("loinc", "ncp_domain", "aliases")} | {
        "source": variable.get("source") or "registry"}


def listing(query):
    if query.get("name"):
        variable = v.lookup(query["name"])
        if not variable:
            raise Refused(f"Unknown variable '{v.clip(query['name'])}'. Omit 'name' to list all.")
        return {"count": 1, "variables": [row(variable)], "source": v.SOURCE}
    chosen = list(v.VARIABLES.values())
    domains = {}
    for variable in chosen:
        domains[variable["domain"]] = domains.get(variable["domain"], 0) + 1
    if query.get("domain"):
        domain = query["domain"].lower()
        if domain not in domains:
            raise Refused(f"'domain' must be one of: {', '.join(domains)}")
        chosen = [x for x in chosen if x["domain"] == domain]
    if query.get("q"):
        needle = v.slug(query["q"])
        chosen = [x for x in chosen if needle in v.slug(x["label"])
                  or any(needle in v.slug(n) for n in (x["name"], *x["aliases"]))]
    return {"count": len(chosen), "domains": domains, "variables": [row(x) for x in chosen],
            "derived": v.DATA["derived"], "source": v.SOURCE}


@router.post("/convert")
async def convert_route(request: Request):
    body = await body_of(request)
    if body is None:
        return failure("Invalid JSON body")
    try:
        return success("Unit conversion", convert(body))
    except Refused as error:
        return failure(str(error))


@router.get("/variables")
def variables_route(request: Request):
    try:
        return success("Research variable dictionary", listing(first_values(request)))
    except Refused as error:
        return failure(str(error))


def read_terms():
    """The NCP term names. A failed read leaves codes without their text, and says so."""
    try:
        with database() as conn, conn.cursor(row_factory=dict_row) as cursor:
            cursor.execute("select code, term from ncp_diagnosis_terms order by code limit 200")
            return {row["code"]: row for row in cursor.fetchall()}, None
    except psycopg.Error:
        log.exception("could not read ncp_diagnosis_terms")
        return None, "query failed"


def run_harmonise(body):
    terms, error = read_terms() if h.needs_terms(body) else (None, None)
    return h.harmonise(body, terms, error)


@router.post("/harmonise")
async def harmonise_route(request: Request):
    body = await body_of(request)
    if body is None:
        return failure("Invalid JSON body")
    try:
        data = await run_in_threadpool(run_harmonise, body)
    except h.Refused as error:
        return failure(str(error))
    return success("Research data harmonisation", data)


@router.get("/reference")
def reference_route(request: Request):
    section = first_values(request).get("section")
    if section and section not in SECTIONS:
        return failure(f"'section' must be one of: {', '.join(SECTIONS)}")
    return success("Research engine reference", reference(section))
