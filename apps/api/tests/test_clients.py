"""The JavaScript, Python and Dart clients are made from the API's description, and keep their names."""

import importlib.util
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[3]
CLIENTS = ROOT / "clients"
spec = importlib.util.spec_from_file_location("generate", CLIENTS / "generate.py")
generate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(generate)
PUBLIC = json.loads((ROOT / "apps/web/public/openapi.json").read_text("utf-8"))
ADMIN = json.loads((ROOT / "apps/api/src/cnr_api/auth/admin_openapi.json").read_text("utf-8"))


def routes(described):
    return {f"{method.upper()} {path}" for path, methods in described["paths"].items()
            for method in methods}


def test_the_clients_are_up_to_date():
    assert not list(generate.outdated()), "Run: python3 clients/generate.py"


def test_each_route_for_developers_has_one_name_and_no_route_for_admins_has():
    names = json.loads((CLIENTS / "names.json").read_text())
    assert set(names) == routes(PUBLIC)
    assert len(set(names.values())) == len(names)
    assert not set(names) & routes(ADMIN)
    made = "".join((CLIENTS / f).read_text("utf-8") for f in (
        "javascript/index.js", "python/chakudya/routes.py", "dart/lib/src/generated.dart"))
    assert "/admin/" not in made and "/surveillance/" not in made


def test_the_names_that_programs_use_already_stay():
    """Some from each kind: made from the path, made different from another, and written by hand."""
    names = json.loads((CLIENTS / "names.json").read_text())
    for route, name in (("GET /foods", "foods.list"), ("GET /foods/{id}", "foods.get"),
                        ("GET /bmi-for-age-under-5/classify", "bmiForAgeUnder5.classify"),
                        ("GET /foods/{id}/convert", "foods.getConvertById"),
                        ("POST /rag/retrieve", "rag.retrieve"), ("DELETE /log/{id}", "log.remove")):
        assert names[route] == name


def test_a_new_route_gets_a_name_that_is_free():
    taken = {"foods.convert"}
    assert generate.suggested("get", "/carb-counting/foods", taken) == "carbCounting.foods"
    assert generate.suggested("get", "/foods/{id}", taken) == "foods.get"
    assert generate.suggested("get", "/foods/{id}/convert", taken) == "foods.getConvertById"
    assert generate.suggested("post", "/fhir/Condition/$diagnose", taken) == "fhir.conditionDiagnose"


@pytest.mark.parametrize("page", ["clients/javascript/README.md", "clients/python/README.md",
                                  "clients/dart/README.md", "apps/web/src/docs/guides.tsx"])
def test_the_files_offered_are_there(page):
    offered = re.findall(r"/clients/([\w.-]+\.(?:js|tgz|whl|gz))", (ROOT / page).read_text("utf-8"))
    assert offered
    for name in offered:
        assert (ROOT / "apps/web/public/clients" / name).is_file(), name
