import json
from pathlib import Path

import pytest

from cnr_api.clinical.nfpe import index_rows, interpret

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "nfpe.json").read_text())
REFERENCE = index_rows(FIXTURES["rows"])


@pytest.mark.parametrize("case", FIXTURES["cases"])
def test_matches_the_javascript(case):
    answer = interpret(case["body"], REFERENCE)
    assert json.dumps(answer, sort_keys=True) == json.dumps(case["out"], sort_keys=True)
