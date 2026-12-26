from cnr_api.foods import categories


def test_blank_names_are_dropped_and_padded_ones_merged():
    rows = [("Staples", 2), (" Staples ", 1), ("fruits", 4), (None, 9), ("  ", 1)]
    assert categories.local(rows) == [{"name": "fruits", "count": 4}, {"name": "Staples", "count": 3}]
