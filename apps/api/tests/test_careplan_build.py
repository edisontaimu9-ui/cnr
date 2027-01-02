import json
from pathlib import Path

import pytest
from edition import in_2020

from cnr_api.careplan.build import build_care_plan
from cnr_api.careplan.request import parse_care_plan_request

CASES = in_2020(json.loads((Path(__file__).parent / "fixtures" / "careplan_build.json").read_text()))


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["name"])
def test_matches_the_javascript(case):
    req = parse_care_plan_request(case["body"])["data"]
    plan = build_care_plan(req, case.get("parts"), case.get("terminology"), case["now"])
    assert plan["note"]["text"] == case["out"]["note"]["text"]
    assert plan == case["out"]
