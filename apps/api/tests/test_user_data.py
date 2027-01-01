"""The old API's answers, replayed in order on a real database when TEST_DATABASE_URL is set."""

import datetime
import json
import os
import re
from pathlib import Path
from types import SimpleNamespace

import psycopg
import pytest
from fastapi.testclient import TestClient

from cnr_api import userdata
from cnr_api.auth import gate
from cnr_api.core.config import settings
from cnr_api.main import app

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "user_data.json").read_text("utf-8"))
DATABASE = os.environ.get("TEST_DATABASE_URL")
SCHEMA = Path(__file__).parents[3] / "infra" / "sql" / "user_data.sql"
client = TestClient(app)


@pytest.fixture(autouse=True)
def signed_in(monkeypatch):
    """Send X-Test-Developer to act as that developer; otherwise this is the root key."""
    def check(request):
        developer = request.headers.get("x-test-developer")
        request.state.caller = SimpleNamespace(is_root=not developer, owner_id=developer,
                                               key_id=None, label="test")

    monkeypatch.setattr(gate, "check", check)


@pytest.fixture
def database(monkeypatch):
    if not DATABASE:
        pytest.skip("TEST_DATABASE_URL is not set")
    monkeypatch.setattr(settings, "database_url", DATABASE)
    with psycopg.connect(DATABASE, autocommit=True) as conn:
        conn.execute("drop table if exists favorites, view_history, food_log_entries")
        for _ in range(2):
            conn.execute(SCHEMA.read_text("utf-8"))
        yield conn


def send(method, path, sent=None, developer=None):
    headers = {"X-Test-Developer": developer} if developer else {}
    return client.request(method, path, json=sent, headers=headers)


def test_refusals_match_the_old_api():
    for case in FIXTURE:
        if case["status"] == 400:
            got = send(case["method"], case["path"].replace("{1}", "1"), case["sent"])
            assert (got.status_code, got.json()) == (400, case["body"]), case


def without_times(value):
    """Times differ. So does the order of keys, which == ignores."""
    if isinstance(value, list):
        return [without_times(v) for v in value]
    if isinstance(value, dict):
        return {k: without_times(v) for k, v in value.items()
                if k not in ("created_at", "viewed_at")}
    return value


def test_answers_match_the_old_api(database):
    ids, first = {}, None  # our row ids: {(table, id): the old API's id}
    for case in FIXTURE:
        table = re.match(r"/\w+", case["path"])[0]
        path = case["path"]
        if first:
            path = path.replace("{1}", str(first))
        for (name, ours), theirs in ids.items():
            if name == table and f"cursor={theirs}" in path:
                path = path.replace(f"cursor={theirs}", f"cursor={ours}")
        got = send(case["method"], path, case["sent"])
        body, want = got.json(), without_times(case["body"])
        data = body.get("data")
        if case["method"] == "POST" and got.status_code == 200:
            ids[table, data["id"]] = want["data"]["id"]
            first = first or (data["id"] if table == "/log" else None)
        for row in data if isinstance(data, list) else [data]:
            if row and "id" in row:
                row["id"] = ids[table, row["id"]]
        if body.get("next_cursor"):
            body["next_cursor"] = ids[table, body["next_cursor"]]
        assert (got.status_code, without_times(body)) == (case["status"], want), case


def test_developers_cannot_reach_each_other(database):
    food = {"user_id": "ann", "resource_type": "food", "resource_id": 1}
    meal = {"user_id": "ann", "meal_type": "lunch", "calories": 400}
    for path, sent in (("/favorites", food), ("/history", food), ("/log", meal)):
        mine = send("POST", path, sent, "dev-a").json()["data"]
        assert mine["user_id"] == "ann"
        assert send("GET", f"{path}?user_id=ann", developer="dev-a").json()["count"] == 1
        assert send("GET", f"{path}?user_id=ann", developer="dev-b").json()["count"] == 0
        assert send("GET", f"{path}?user_id=ann").json()["count"] == 0
    entry = f"/log/{mine['id']}"
    assert send("GET", entry, developer="dev-a").status_code == 200
    assert send("GET", entry, developer="dev-b").status_code == 404
    assert send("GET", entry, developer="dev").status_code == 404
    assert send("DELETE", f"{entry}?user_id=ann", developer="dev-b").status_code == 404
    assert send("DELETE", "/favorites", food, "dev-b").json()["removed"] is False
    summary = send("GET", "/log/summary?user_id=ann", developer="dev-b").json()["data"]
    assert summary["entry_count"] == 0
    stored = database.execute("select user_id from food_log_entries").fetchall()
    assert stored == [("u:dev-a:ann",)]


def test_a_day_starts_at_midnight_in_malawi(database, monkeypatch):
    class Clock(datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 31, 22, 30, tzinfo=datetime.UTC).astimezone(tz)

    monkeypatch.setattr(userdata.datetime, "datetime", Clock)
    meal = {"user_id": "ann", "meal_type": "snack", "calories": 90}
    assert send("POST", "/log", meal).json()["data"]["entry_date"] == "2027-01-01"
    data = send("GET", "/log/summary?user_id=ann").json()["data"]
    assert (data["date"], data["total_calories"]) == ("2027-01-01", 90)


def test_totals_are_exact(database):
    for calories in (0.1, 0.2):
        send("POST", "/log", {"user_id": "a", "meal_type": "snack", "calories": calories,
                              "entry_date": "2027-01-01"})
    data = send("GET", "/log/summary?user_id=a&date=2027-01-01").json()["data"]
    assert data["total_calories"] == 0.3


@pytest.mark.parametrize("path,sent,says", [
    ("/favorites", {"user_id": "a", "resource_type": "food", "resource_id": 1.5}, "whole number"),
    ("/history", {"user_id": "a", "resource_type": "food", "resource_id": "x"}, "whole number"),
    ("/log", {"user_id": "a", "meal_type": "snack", "calories": 1, "entry_date": "2027-02-30"},
     "Invalid 'entry_date'"),
    ("/log", {"user_id": "a", "meal_type": "snack", "calories": " "}, "'calories' is required"),
    ("/log", {"user_id": 5, "meal_type": "snack", "calories": 1}, "'user_id' is required"),
])
def test_bad_values_are_refused_by_name(path, sent, says):
    response = send("POST", path, sent)
    assert response.status_code == 400 and says in response.json()["message"]


def test_impossible_summary_dates_are_refused():
    for date in ("2027-02-30", "0001-01-02"):
        response = send("GET", f"/log/summary?user_id=a&period=weekly&date={date}")
        assert (response.status_code, response.json()["message"]) == (400, "Invalid 'date'")
