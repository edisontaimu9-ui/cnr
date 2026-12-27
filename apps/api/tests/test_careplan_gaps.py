import json
from pathlib import Path

from cnr_api.careplan import gaps

CASES = json.loads((Path(__file__).parent / "fixtures" / "careplan_gaps.json").read_text())


def test_matches_the_javascript():
    for number, case in enumerate(CASES):
        req, ctx = case["req"], case["ctx"]
        missing = gaps.find_missing_information(req, ctx)
        assert missing == case["missing"], number
        warnings = gaps.build_clinical_warnings(req, {**ctx, "missing": missing})
        assert warnings == case["warnings"], number
        assert gaps.data_completeness(missing) == case["completeness"], number
