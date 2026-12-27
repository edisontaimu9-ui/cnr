from cnr_api.careplan import classify, impow, ncst, refeeding_screen


def test_ration_and_medicines():
    assert impow.rutf_ration(8) == {"per_day": 3, "per_week": 21}
    assert impow.rutf_ration(2.9) is None
    assert "albendazole" not in impow.medicines(11, 7)


def test_weight_loss_is_graded_against_the_next_longer_period():
    assert classify.weight_loss_significance_bracketed(8, 60)["graded_against"] == "3 months"


def test_ncst_applies_to_hiv_or_tb_only():
    req = {"patient": {"child": False}, "anthro": {}, "clinical": {"conditions": ["diabetes"]}}
    assert ncst.assessment(req, 15, 12) is None
    req["clinical"]["conditions"] = ["advanced HIV"]
    assert ncst.assessment(req, 15, 12)["classification"] == "severe_undernutrition"


def test_missing_data_is_not_read_as_low_risk():
    result = refeeding_screen.screen_adult(appetite="poor", bmi=22)
    assert result["status"] == "cannot_exclude"


def test_an_empty_lactation_record_still_counts_as_breastfeeding():
    req = {"patient": {"child": False, "lactation": {}}, "anthro": {"muacMm": 180},
           "clinical": {"conditions": ["HIV"]}}
    assert ncst.assessment(req, 20, None)["maternal"] is True
