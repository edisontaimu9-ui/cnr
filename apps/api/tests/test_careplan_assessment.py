import json
from pathlib import Path

import pytest

from cnr_api.careplan.assessment import build_assessment

CASES = json.loads(
    (Path(__file__).parent / "fixtures" / "careplan_assessment.json").read_text()
)


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["name"])
def test_matches_the_javascript(case):
    assert build_assessment(case["req"], case.get("parts")) == case["out"]
