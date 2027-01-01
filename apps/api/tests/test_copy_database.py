"""The move from Supabase, between two throwaway databases with made-up rows."""

import importlib.util
import os
import sys
import uuid
from pathlib import Path

import psycopg
import pytest

ROOT = Path(__file__).parents[3]
SERVER = os.environ.get("TEST_DATABASE_URL")
OWNER = uuid.uuid4()
sys.path.insert(0, str(ROOT / "tools"))
spec = importlib.util.spec_from_file_location("copy_database", ROOT / "tools" / "copy_database.py")
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)

ROWS = """
insert into foods (food_name, kcal, protein_g) values ('Made-up, "odd" \\ food', 1.50, null), (E'Tab\\tfood', 0.1, 2);
insert into food_synonyms (group_key, term) values ('a', 'Chakudya');
insert into external_foods_cache (food_name, source, external_id) values ('Kept', 'usda_fdc', '1'),
  ('Left', 'fatsecret', '2');
insert into clinical_reference_values (condition, topic, item_key, value, source)
  values ('c', 't', 'k', '{"b": 1, "a": [1.50]}', 's');
insert into api_keys (key_hash, label, role) values ('h1', 'one', 'consumer'), ('h2', 'gone', 'admin');
delete from api_keys where key_hash = 'h2';
insert into rag_knowledge_base (content, embedding, metadata)
  values ('Made up', array_fill(0.1234567::real, array[1024])::vector, '{}');
insert into surveillance_records (submission_id, observed_month, district, region, population_group,
  age_band, source) values ('real-0001', '2026-10-01', 'Zomba', 'Southern', 'adult', '19-49y', 'app'),
  ('demo-0001', '2026-10-01', 'Zomba', 'Southern', 'adult', '19-49y', 'demo');
insert into fhir_audit_events (id, recorded, outcome, action, operation, event)
  values ('e1', now(), '0', 'R', 'x', '{}');
insert into food_log_entries (user_id, meal_type, calories) values ('k:1:me', 'lunch', 300);
"""


def address(name):
    return psycopg.conninfo.make_conninfo(SERVER, dbname=name)


@pytest.fixture
def databases(monkeypatch):
    if not SERVER:
        pytest.skip("TEST_DATABASE_URL is not set")
    names = [f"cnr_move_{end}" for end in ("old", "new")]
    with psycopg.connect(SERVER, autocommit=True) as server:
        for name in names:
            server.execute(f"drop database if exists {name} with (force)")
            server.execute(f"create database {name}")
        schema = "".join(p.read_text("utf-8") for p in sorted((ROOT / "infra" / "sql").glob("*.sql")))
        old, new = (psycopg.connect(address(name), autocommit=True) for name in names)
        for conn in (old, new):
            conn.execute(schema)
            conn.execute(schema)
        old.execute(ROWS)
        old.execute("drop table cnr_email_links, cnr_login_codes, cnr_sessions, cnr_users")
        old.execute("create schema auth; create table auth.users (id uuid, email text, "
                    "encrypted_password text, email_confirmed_at timestamptz, created_at timestamptz, "
                    "deleted_at timestamptz)")
        old.execute("insert into auth.users values (%s, 'Me@Example.org', 'x', now(), now(), null)",
                    (OWNER,))
        monkeypatch.setenv("SOURCE_DATABASE_URL", address(names[0]))
        monkeypatch.setenv("DATABASE_URL", address(names[1]))
        yield old, new
        old.close()
        new.close()
        for name in names:
            server.execute(f"drop database {name} with (force)")


def count(conn, table, where="true"):
    return conn.execute(f"select count(*) from {table} where {where}").fetchone()[0]


def test_every_row_arrives_and_a_second_run_changes_nothing(databases, capsys):
    _, new = databases
    for _ in range(2):
        assert tool.main([])
        assert "DIFFERENT" not in capsys.readouterr().out
    assert new.execute("select food_name, kcal::text from foods order by id").fetchall() == [
        ('Made-up, "odd" \\ food', "1.50"), ("Tab\tfood", "0.1")]
    assert count(new, "surveillance_records") == 2 and count(new, "external_foods_cache") == 1
    assert new.execute("select id, email from cnr_users").fetchall() == [(OWNER, "me@example.org")]
    assert tool.main(["--check"])


def test_a_deleted_keys_id_is_never_given_again(databases):
    _, new = databases
    tool.main([])
    new_id = new.execute("insert into api_keys (key_hash, label, role) values ('h3', 'x', 'admin') "
                         "returning id").fetchone()[0]
    assert new_id == 3


def test_check_changes_nothing(databases, capsys):
    _, new = databases
    assert tool.main(["--check"]) is False
    assert "DIFFERENT" in capsys.readouterr().out and count(new, "foods") == 0


def test_demo_records_can_be_left_out(databases):
    _, new = databases
    tool.main([])
    tool.main(["--no-demo"])
    assert count(new, "surveillance_records") == 1


def test_cnrs_own_rows_stop_the_copy(databases):
    _, new = databases
    new.execute("insert into api_keys (key_hash, label, role) values ('mine', 'x', 'admin')")
    with pytest.raises(SystemExit, match="api_keys has 1 row"):
        tool.main([])
    assert count(new, "foods") == 0
    assert tool.main(["--replace"]) and count(new, "api_keys", "key_hash = 'mine'") == 0


def test_private_reference_rows_and_audit_events_stay(databases):
    _, new = databases
    new.execute("insert into clinical_reference_values (condition, topic, item_key, value, source) "
                "values ('private', 't', 'k', '1', 's'), ('c', 't', 'k', '2', 'old')")
    new.execute("insert into fhir_audit_events (id, recorded, outcome, action, operation, event) "
                "values ('ours', now(), '0', 'R', 'x', '{}')")
    assert tool.main([])
    assert count(new, "clinical_reference_values") == 2 and count(new, "fhir_audit_events") == 2
    assert count(new, "clinical_reference_values", "source = 'old'") == 0
    assert tool.main(["--check"])


@pytest.mark.parametrize(("change", "says"), [
    ("create table surprise (id int)", "surprise"),
    ("alter table foods add column surprise int", "columns that cnr lacks: surprise")])
def test_nothing_is_lost_in_silence(databases, change, says):
    old, new = databases
    old.execute(change)
    with pytest.raises(SystemExit, match=says):
        tool.main([])
    assert count(new, "foods") == 0


def test_a_failure_halfway_leaves_cnr_as_it_was(databases):
    _, new = databases
    tool.main([])
    new.execute("alter table view_history add constraint no check (id < 0); "
                "update foods set kcal = 9")
    old = databases[0]
    old.execute("insert into view_history (user_id, resource_type, resource_id) values ('u', 'f', 1)")
    with pytest.raises(SystemExit, match="Nothing was changed: CheckViolation"):
        tool.main([])
    assert count(new, "foods", "kcal = 9") == 2


def test_the_food_searches_work(databases):
    old, _ = databases
    old.execute("insert into packaged_foods (product_name, brand, status) "
                "values ('Madeup crackers', 'Sobo', 'approved')")
    for call in ("fuzzy_food_search('food', 5, 0.3, null)", "fuzzy_packaged_search('sobo', 5, 0.3, 'brand')",
                 "autocomplete_food_names('made', 5)", "autocomplete_packaged_names('mad', 5)"):
        assert old.execute(f"select count(*) from {call}").fetchone()[0] >= 1, call
