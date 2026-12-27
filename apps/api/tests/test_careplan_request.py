import json
from pathlib import Path

from cnr_api.careplan.request import parse_care_plan_request

CASES = json.loads((Path(__file__).parent / "fixtures" / "careplan_request.json").read_text())


def test_matches_the_javascript():
    for case in CASES:
        assert parse_care_plan_request(case["body"]) == case["out"], json.dumps(case["body"])
