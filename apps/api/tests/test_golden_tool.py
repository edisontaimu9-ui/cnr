import hashlib
import json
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


def test_hand_checked_answers_are_unchanged():
    golden = ROOT / "tests" / "golden"
    for case_id, digest in json.loads((golden / "verified.json").read_text()).items():
        data = (golden / "recorded" / f"{case_id}.json").read_bytes()
        assert hashlib.sha256(data).hexdigest() == digest, f"{case_id} changed since it was checked"


def test_ids_and_times_are_ignored():
    value = "urn:uuid:123e4567-e89b-12d3-a456-426614174000 at 2026-10-11T08:00:00.000Z"
    assert clean(value) == "urn:uuid:<uuid> at <datetime>"


def test_care_note_date_is_ignored_but_other_dates_are_not():
    assert clean("Date: 2026-12-27 | born 2025-10-11") == "Date: <date> | born 2025-10-11"
