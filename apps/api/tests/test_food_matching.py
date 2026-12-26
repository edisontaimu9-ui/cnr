import json
from pathlib import Path

import pytest

from cnr_api.foods import matching

DATA = json.loads((Path(__file__).parent / "fixtures" / "food_matching.json").read_text())
ROWS = DATA["rows"]


def ids(rows):
    return [row["id"] for row in rows]


def contains_all(term, width):
    words = term.lower().split(" ")
    return [r for r in ROWS if all(w in r["food_name"].lower() for w in words)][:width]


@pytest.mark.parametrize("case", DATA["cases"], ids=lambda c: c["query"] or "empty")
def test_matches_the_javascript(case):
    query, aliases, implied = case["query"], case["aliases"], case["implied"]
    scored = matching.score_candidates(ROWS, query, aliases, implied)
    assert [row["id"] for _, _, row in scored] == case["order"]
    for score, reasons, row in scored:
        expected_score, expected_reasons = case["scores"][str(row["id"])]
        assert score == pytest.approx(expected_score, abs=1e-5)
        assert reasons == expected_reasons
    assert ids(matching.prefer_default_staple(ROWS, query)) == case["preferred"]
    assert matching.retrieval_term_for(query) == case["core"]
    found = matching.search_ranked(contains_all, query, aliases=aliases, implied=implied)
    assert ids(found) == case["searched"]
