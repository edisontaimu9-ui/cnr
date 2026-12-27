import json
from pathlib import Path

import pytest

from cnr_api.careplan import pes

CASES = json.loads((Path(__file__).parent / "fixtures" / "pes.json").read_text())


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["fn"])
def test_matches_the_javascript(case):
    assert getattr(pes, case["fn"])(*case["args"]) == case["out"]
