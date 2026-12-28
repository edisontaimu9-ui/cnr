import json
from pathlib import Path

import pytest

from cnr_api.fhir import screening
from cnr_api.fhir.growth import Refused, outcome

HERE = Path(__file__).parent
CASES = json.loads((HERE / "fixtures" / "fhir_screen.json").read_text())


def run(body, now):
    try:
        return 200, screening.screen(body, "https://example.test", now, lambda: "u")
    except Refused as error:
        return error.status, outcome(error.message, error.code)


def test_matches_the_old_api():
    for case in CASES:
        now = "n" if not (case["body"] or {}) else "2026-01-01T00:00:00.000Z"
        assert run(case["body"], now) == (case["status"], case["out"]), json.dumps(case["body"])


def parameters(*items):
    return {"resourceType": "Parameters", "parameter": list(items)}


def test_zero_usual_weight_is_refused():
    body = parameters(
        {"name": "bmi", "valueDecimal": 22},
        {"name": "weight", "valueQuantity": {"value": 60, "code": "kg"}},
        {"name": "usualWeight", "valueQuantity": {"value": 0, "code": "kg"}},
        {"name": "acuteDiseaseNoIntake", "valueBoolean": False},
    )
    assert run(body, "n")[0] == 400


@pytest.mark.parametrize("name", ["nrs", "mna", "sga", "pgsga", "nacs"])
def test_tool_matches_the_old_api(name):
    for case in json.loads((HERE / "fixtures" / f"fhir_screen_{name}.json").read_text()):
        got = run(case["body"], "2026-01-01T00:00:00.000Z")
        assert got == (case["status"], case["out"]), json.dumps(case["body"])
