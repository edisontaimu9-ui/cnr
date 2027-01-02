import json
from pathlib import Path

from edition import in_2020

from cnr_api.careplan import intervention

CASES = in_2020(json.loads(
    (Path(__file__).parent / "fixtures" / "careplan_intervention.json").read_text()
))


def test_matches_the_javascript():
    for number, case in enumerate(CASES):
        assert intervention.build_intervention(case["ctx"]) == case["expected"], number
