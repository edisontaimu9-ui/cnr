import json
from pathlib import Path

from cnr_api.careplan import monitoring

CASES = json.loads(
    (Path(__file__).parent / "fixtures" / "careplan_monitoring.json").read_text()
)


def test_matches_the_javascript():
    for number, case in enumerate(CASES):
        result = monitoring.build_monitoring(case["ctx"])
        assert result == case["expected"], number
        assert monitoring.monitoring_is_complete(result["indicators"]), number
