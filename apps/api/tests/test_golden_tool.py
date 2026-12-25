import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))

from golden import CASES, clean, differences


def test_case_ids_are_unique():
    ids = [case[0] for case in CASES]
    assert len(ids) == len(set(ids))


def test_volatile_fields_are_ignored():
    assert clean({"a": [{"timestamp": 1, "v": 2}]}) == {"a": [{"v": 2}]}


def test_differences():
    assert differences({"a": 1.0}, {"a": 1}) == []
    assert differences({"a": 1}, {"a": 2}) == ["$.a: 1 != 2"]
    assert differences({"a": True}, {"a": 1})
    assert differences({"a": 1}, {}) == ["$.a: only in old"]
