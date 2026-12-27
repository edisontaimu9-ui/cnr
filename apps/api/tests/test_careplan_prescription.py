import json
from pathlib import Path

import pytest

from cnr_api.careplan.assessment import build_assessment
from cnr_api.careplan.prescription import build_prescription

CASES = json.loads(
    (Path(__file__).parent / "fixtures" / "careplan_prescription.json").read_text()
)


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["name"])
def test_matches_the_javascript(case):
    req, parts = case["req"], case.get("parts")
    assert build_prescription(req, build_assessment(req, parts), parts) == case["out"]
