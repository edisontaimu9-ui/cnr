import json
from pathlib import Path

import pytest

from cnr_api.clinical.biochemistry import _sig, index_rows, interpret

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "biochemistry.json").read_text())
REFERENCES = {
    "full": index_rows(FIXTURES["rows"]),
    "adult": index_rows([r for r in FIXTURES["rows"] if r["condition"] == "biochemistry_adult"]),
}


@pytest.mark.parametrize("case", FIXTURES["cases"], ids=lambda c: c["name"])
def test_matches_the_javascript(case):
    answer = interpret(case["body"], REFERENCES[case["rows"]])
    assert answer == case["out"]
    # Also catches 5.0 where the old API printed 5.
    assert json.dumps(answer, sort_keys=True) == json.dumps(case["out"], sort_keys=True)


def test_ties_round_up_like_the_javascript():
    assert _sig(99.53125) == 99.5313
