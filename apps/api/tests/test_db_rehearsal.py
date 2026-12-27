import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).parents[3] / "tools" / "db_rehearsal.py"


def load(monkeypatch):
    for name in ("SRC_PSQL", "SRC_DUMP", "DST_PSQL"):
        monkeypatch.setenv(name, "true")
    spec = importlib.util.spec_from_file_location("db_rehearsal", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_sequence_may_move_during_the_copy(monkeypatch):
    matches = load(monkeypatch).matches
    key = ("sequence", "health_checks_id_seq")
    before = {key: (19192, "-")}
    assert matches(key, (19194, "-"), (19193, "-"), before)
    assert not matches(key, (19194, "-"), (1, "-"), before)
    assert not matches(key, (19194, "-"), (19195, "-"), before)
    assert not matches(key, (19194, "-"), None, before)


def test_tables_must_match_exactly(monkeypatch):
    matches = load(monkeypatch).matches
    assert not matches(("table", "foods"), (316, "a"), (316, "b"), {})
