"""Lookup, substitutes and compare: the old API's answers for made-up foods and outside replies.

What needs the tables runs on a real database, when TEST_DATABASE_URL is set.
"""

import json
import os
import urllib.parse
from pathlib import Path
from types import SimpleNamespace

import psycopg
import pytest
import redis
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb

from cnr_api.ai import registry
from cnr_api.auth import limits
from cnr_api.core import trouble
from cnr_api.core.config import settings
from cnr_api.core.outbound import Reply
from cnr_api.foods import compare, external, lookup
from cnr_api.foods.store import Store
from cnr_api.main import app

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "food_lookup.json").read_text("utf-8"))
TABLES = FIXTURE["tables"]
SQL = Path(__file__).parents[3] / "infra" / "sql"
DATABASE = os.environ.get("TEST_DATABASE_URL")
client = TestClient(app)
FOOD_NUMBERS = ("weight_g", "kcal", "protein_g", "carbs_g", "fat_g", "fiber_g", "iron_mg",
                "calcium_mg", "vitc_mg")


def name_of(url):
    """The fixture's name for an outside request."""
    parts = urllib.parse.urlsplit(url)
    q = {k: v[0] for k, v in urllib.parse.parse_qs(parts.query).items()}
    if "usda" in parts.hostname:
        return f"usda:{q['query']}"
    if "openfood" in parts.hostname:
        return f"off:{urllib.parse.unquote(parts.path.split('/')[-1]).removesuffix('.json')}"
    return {"food.find_id_for_barcode.v2": f"fs:barcode:{q.get('barcode')}",
            "foods.search": f"fs:search:{q.get('search_expression')}",
            "food.get.v2": f"fs:get:{q.get('food_id')}"}[q["method"]]


@pytest.fixture
def outside(monkeypatch):
    side = SimpleNamespace(asked=[], told=[], replies=dict(FIXTURE["outside"]), kept={})

    def call(method, url, headers, body=None, timeout=20):
        name = name_of(url)
        side.asked.append(name)
        found = side.replies.get(name, {"status": 200, "body": {}})
        return found and Reply(found["status"], {}, json.dumps(found["body"]))

    monkeypatch.setattr(external, "call", call)
    monkeypatch.setattr(trouble, "upstream_failed", lambda url, why: side.told.append(why))
    monkeypatch.setattr(limits, "client", lambda: SimpleNamespace(
        get=side.kept.get, set=lambda key, value, ex: side.kept.update({key: value}) or ex == 86400))
    for name in ("usda_fdc_api_key", "fatsecret_consumer_key", "fatsecret_consumer_secret"):
        monkeypatch.setattr(settings, name, "made-up")
    return side


def fuzzy(self, term, limit, min_similarity, category):
    ids = {"rice": 6, "nsma": 7}
    wanted = [i for word, i in ids.items() if word in (term or "").lower()]
    return [f for f in TABLES["foods"] if f["id"] in wanted]


def put(conn, table, row):
    names = ", ".join(row)
    conn.execute(f"insert into {table} ({names}) values ({', '.join(['%s'] * len(row))})",
                 [Jsonb(v) if isinstance(v, dict) else v for v in row.values()])


@pytest.fixture
def database(monkeypatch, outside):
    if not DATABASE:
        pytest.skip("TEST_DATABASE_URL is not set")
    monkeypatch.setattr(settings, "database_url", DATABASE)
    monkeypatch.setattr(Store, "fuzzy", fuzzy)
    tables = "foods, packaged_foods, external_foods_cache, glycaemic_index_data"
    with psycopg.connect(DATABASE, autocommit=True) as conn:
        conn.execute(f"drop table if exists {tables}")
        conn.execute("create table foods (id bigint primary key, food_name text, category text, "
                     f"measure text, {', '.join(f'{n} numeric' for n in FOOD_NUMBERS)})")
        conn.execute("create table packaged_foods (id bigint primary key, product_name text, "
                     "barcode text, status text, energy_kcal numeric, source text)")
        for _ in range(2):
            conn.execute((SQL / "external_foods.sql").read_text("utf-8"))
        conn.execute((SQL / "glycaemic_index.sql").read_text("utf-8"))
        for table in ("foods", "packaged_foods", "external_foods_cache"):
            for row in TABLES[table]:
                put(conn, table, row)
        for row in TABLES["glycaemic_index_data"]:
            put(conn, "glycaemic_index_data", {k: v for k, v in row.items() if k != "id"})
        conn.execute("select setval(pg_get_serial_sequence('external_foods_cache','id'), 49)")
        yield conn
        conn.execute(f"drop table {tables}")


def known(value):
    """Without empty fields and the ones only one side has: the old API left some out."""
    if isinstance(value, dict):
        return {k: known(v) for k, v in value.items()
                if v is not None and k not in ("created_at", "id", "attribution")}
    return [known(v) for v in value] if isinstance(value, list) else value


@pytest.mark.parametrize("case", FIXTURE["cases"], ids=lambda c: c["path"])
def test_matches_the_old_api(case, database):
    got = client.get(f"/foods/{case['path']}")
    assert (got.status_code, known(got.json())) == (case["status"], known(case["body"]))
    if case["saved"] and case["saved"]["source"] != "fatsecret":
        row = database.execute("select to_jsonb(e) from external_foods_cache e where id >= 50 "
                               "order by id desc limit 1").fetchone()[0]
        assert known(row) == known(case["saved"])


def test_fatsecret_is_kept_for_a_day_and_never_in_the_database(database, outside):
    first, again = (client.get("/foods/lookup?q=apple madeup").json() for _ in range(2))
    assert (first["cached"], first["freshly_cached"], again["cached"]) == (False, True, True)
    assert again["data"] == first["data"] and "fatsecret" in again["attribution"]
    assert outside.asked == ["usda:apple madeup", "fs:search:apple madeup", "fs:get:9"]
    assert not database.execute("select 1 from external_foods_cache where source = 'fatsecret'"
                                ).fetchall()


def test_an_old_fatsecret_row_is_ignored(database, outside):
    put(database, "external_foods_cache", {"food_name": "Oldfat madeup", "source": "fatsecret",
                                           "external_id": "1", "barcode": "888"})
    assert client.get("/foods/lookup?q=oldfat madeup").status_code == 404
    assert client.get("/foods/lookup?barcode=888").status_code == 404


def test_a_kept_food_must_have_the_words_asked_for(database, outside):
    put(database, "external_foods_cache", {"food_name": "Eggplant madeup", "source": "usda_fdc",
                                           "external_id": "2"})
    assert client.get("/foods/lookup?q=egg").status_code == 404
    assert client.get("/foods/lookup?q=eggplant").json()["cached"] is True


def test_the_second_time_usda_is_not_asked(database, outside):
    for _ in range(2):
        got = client.get("/foods/lookup?q=hummus madeup").json()
    assert got["cached"] is True and outside.asked == ["usda:hummus madeup"]


def test_a_source_that_is_down_is_named_and_asked_once(database, outside):
    outside.replies = {f"usda:{name}": None for name in ("zza", "zzb")}
    got = client.get("/foods/lookup?q=zza")
    assert got.status_code == 404 and got.json()["not_checked"] == ["usda_fdc"]
    assert outside.told == ["no answer"]
    outside.asked.clear()
    assert client.get("/foods/compare?foods=zza,zzb").status_code == 400
    assert outside.asked == ["usda:zza", "fs:search:zza", "fs:search:zzb"]


def test_substitutes_come_from_the_whole_group(database):
    for row in ({"id": 101, "food_name": "Beans, madeup boiled", "protein_g": 25.4},
                {"id": 102, "food_name": "Goat madeup", "protein_g": 1, "carbs_g": 39.8},
                {"id": 103, "food_name": "Cassava madeup", "carbs_g": 39.5}):
        put(database, "foods", row)

    def names(asked):
        got = client.get(f"/foods/substitutes?food_name={asked}&limit=15").json()["data"]
        return [s["food_name"] for s in got["substitutes"]]

    assert names("chicken, madeup fried")[0] == "Beans, madeup boiled"
    starches = names("rice, soaked")
    assert "Cassava madeup" in starches and "Goat madeup" not in starches


def test_ask_looks_outside_too(database, outside):
    (source, row), = registry.by_barcode(database, "5000")
    assert (source, row["food_name"]) == ("openfoodfacts", "Madeup biscuits")
    (source, row), = registry.by_spelling(database, "hummus madeup")
    assert source == "usda_fdc"


# ── without a database ──────────────────────────────────────────────────────

def test_requests_without_a_food_are_refused():
    for path in ("lookup", "lookup?q=%20", "substitutes", "compare", "compare?foods=a,",
                 "compare?foods=a,b,c,d,e,f,g"):
        assert client.get(f"/foods/{path}").status_code == 400, path


def test_the_signature_is_the_old_one(monkeypatch):
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(FIXTURE["signed"]).query))
    monkeypatch.setattr(settings, "fatsecret_consumer_key", q["oauth_consumer_key"])
    monkeypatch.setattr(settings, "fatsecret_consumer_secret", "s&cret")
    ours = {k: v for k, v in q.items() if not k.startswith("oauth_")}
    url = external.signed(ours, q["oauth_nonce"], int(q["oauth_timestamp"]))
    assert dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query)) == q


def test_nothing_is_asked_without_a_key(outside, monkeypatch):
    for name in ("usda_fdc_api_key", "fatsecret_consumer_key"):
        monkeypatch.setattr(settings, name, "")
    sources = external.Sources()
    assert sources.usda("x") is sources.fatsecret_name("x") is sources.fatsecret_barcode("1") is None
    assert not outside.asked


def test_foundation_foods_have_their_energy(outside):
    outside.replies["usda:oats"] = {"status": 200, "body": {"foods": [{
        "fdcId": 9, "description": "Oats", "foodNutrients": [
            {"nutrientName": "Energy (Atwater General Factors)", "value": 381, "unitName": "KCAL"},
            {"nutrientName": "Energy (Atwater Specific Factors)", "value": 379,
             "unitName": "KCAL"}]}]}}
    assert external.Sources().usda("oats")["energy_kcal"] == 379


@pytest.mark.parametrize("body", [
    [], {}, {"foods": "x"}, {"foods": [None, 5]}, {"foods": [{"description": "zzz"}]},
    {"foods": {"food": [None]}}, {"food": []}, {"food": {"food_id": "1", "servings": []}},
    {"food": {"food_id": "1", "servings": {"serving": [{"metric_serving_unit": "g"}]}}},
    {"error": "x"}, {"status": 1, "product": []}, {"status": 1, "product": {"nutriments": []}}])
def test_odd_replies_are_no_food_or_an_empty_one(body, outside, monkeypatch):
    monkeypatch.setattr(external, "call", lambda *_, **__: Reply(200, {}, json.dumps(body)))
    for ask in ("usda", "open_food_facts", "fatsecret_barcode", "fatsecret_name"):
        food = getattr(external.Sources(), ask)("zzz1")
        assert food is None or food["energy_kcal"] is None


def test_without_valkey_lookups_still_work(monkeypatch):
    def down():
        raise redis.RedisError

    monkeypatch.setattr(limits, "client", down)
    assert external.recent("name", "x") is None and external.keep("name", "x", {}) is False


def test_no_carbohydrate_means_no_glycaemic_guess():
    assert "negligible" in compare.guess(0, 1) and "unknown" in compare.guess(None, 1)
    assert lookup.shaped({"kcal": 0}, "local")["energy_kcal"] == 0
