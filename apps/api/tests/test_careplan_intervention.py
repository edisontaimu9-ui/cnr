import json
from pathlib import Path

from cnr_api.careplan import intervention

CASES = json.loads(
    (Path(__file__).parent / "fixtures" / "careplan_intervention.json").read_text()
)


def test_matches_the_javascript():
    for number, case in enumerate(CASES):
        assert intervention.build_intervention(case["ctx"]) == case["expected"], number
