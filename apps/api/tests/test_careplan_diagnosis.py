import json
from pathlib import Path

import pytest
from edition import in_2020

from cnr_api.careplan.diagnosis import build_diagnoses

CASES = in_2020(json.loads(
    (Path(__file__).parent / "fixtures" / "careplan_diagnosis.json").read_text()
))


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["name"])
def test_matches_the_javascript(case):
    assert build_diagnoses(case["ctx"]) == case["out"]
