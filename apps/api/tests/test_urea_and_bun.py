"""Urea and BUN are two analytes. In mg/dL the same blood gives 2.14 times as much urea as BUN."""

import pytest

from cnr_api.careplan.assessment import lab_flags
from cnr_api.careplan.coding import _assessed
from cnr_api.careplan.monitoring import FAST_LAB
from cnr_api.clinical.biochemistry import index_rows, interpret, lookup
from cnr_api.ncp import mapping


def row(condition, key, low, high, unit):
    """A made-up range."""
    return {"condition": condition, "topic": "t", "item_key": key, "band_min": low, "band_max": high,
            "min_inclusive": True, "max_inclusive": True, "unit": unit, "source": "test", "notes": None,
            "value": {"analyte": "X", "age_label": "All ages"}, "sort_order": 1}


REF = index_rows([row("biochemistry_adult", "urea", 2, 8, "mmol/L"),
                  row("biochemistry_paediatric", "bun_all", 5, 20, "mg/dL")])


def result(name, value, unit, age=30):
    return interpret({"age_years": age, "analyte": name, "value": value, "unit": unit}, REF)["data"]["results"][0]


@pytest.mark.parametrize("name, value, unit, age, analyte, status, compared", [
    # 40 mg/dL of urea is 6.67 mmol/L. Read as BUN it would be 14.3, and high
    ("urea", 40, "mg/dL", 30, "urea", "normal", 6.6729), ("BUN", 40, "mg/dL", 30, "bun", "high", 14.28),
    ("urea", 6.7, "mmol/L", 30, "urea", "normal", 6.7), ("BUN", 6.7, "mmol/L", 30, "bun", "normal", 6.7),
    ("serum urea", 42.8, "mg/dL", 5, "urea", "normal", 20), ("urea nitrogen", 42.8, "mg/dL", 5, "bun", "high", 42.8),
    ("urea", 7.14, "mmol/L", 5, "urea", "normal", 20)])
def test_each_is_compared_as_what_it_is(name, value, unit, age, analyte, status, compared):
    r = result(name, value, unit, age)
    assert (r["analyte"], r["status"]) == (analyte, status)
    assert r["value_in_reference_unit"] == pytest.approx(compared, abs=0.001)
    assert r["input"] == {"value": value, "unit": unit}


def test_the_conversion_is_shown_and_the_result_is_kept():
    r = result("urea", 21.4, "mg/dL", 5)
    assert r["input"] == {"value": 21.4, "unit": "mg/dL"}
    assert r["conversion"]["from"] == {"analyte": "urea", "value": 21.4, "unit": "mg/dL"}
    assert r["conversion"]["to"] == {"analyte": "bun", "value": 10, "unit": "mg/dL"}
    assert r["conversion"]["formula"] == "BUN (mg/dL) = Urea (mg/dL) / 2.14"
    assert r["range_analyte"] == "bun" and r["range"]["display"] == "5 to 20 mg/dL (as BUN)"
    for same in (result("BUN", 10, "mg/dL", 5), result("urea", 5, "mmol/L")):
        assert "conversion" not in same and "range_analyte" not in same


def test_a_range_can_be_asked_for_in_the_units_of_the_result():
    found = lookup(REF, {"analyte": "urea", "age_years": 5, "unit": "mg/dL"})["data"]["ranges"][0]
    assert found["range_analyte"] == "bun"
    assert found["range_in_requested_unit"] == {"unit": "mg/dL", "min": 10.7, "max": 42.8}


@pytest.mark.parametrize("name", ["Urea / blood urea nitrogen", "urea/BUN"])
def test_a_name_that_says_both_is_refused(name):
    r = result(name, 40, "mg/dL")
    assert r["code"] == "unknown_analyte"


def test_only_bun_has_the_code_for_bun():
    for name in ("urea", "Urea", "serum urea", "blood urea"):
        assert mapping.lab(name) is None, name
    for name in ("BUN", "blood urea nitrogen", "urea nitrogen"):
        assert mapping.lab(name) == "BD-1.2.1", name
    assert "urea" not in mapping.LABS


def test_a_care_plan_keeps_the_urea_that_was_sent_and_gives_it_no_code():
    flags = lab_flags({"results": [result("urea", 100, "mg/dL", 5), result("BUN", 100, "mg/dL", 5)]})
    assert [(f["analyte"], f["value"], f["unit"]) for f in flags] == [
        ("urea", 100, "mg/dL"), ("bun", 100, "mg/dL")]
    assessment = {"anthropometric": {}, "weight_history": None, "biochemical": {"outside_range": flags},
                  "client_history": {"symptoms": []}, "dietary": None,
                  "requirements": {"energy": None, "protein": {"g_per_kg": None}}}
    assert _assessed(assessment, 60) == [
        ("biochemical.outside_range[0]", None), ("biochemical.outside_range[1]", "BD-1.2.1")]
    assert FAST_LAB.search("urea") and FAST_LAB.search("bun")
