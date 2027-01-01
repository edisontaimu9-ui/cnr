"""The old API's own answers for made-up reference rows. Stored rows and bulk loading run when
TEST_DATABASE_URL is set."""

import contextlib
import json
import os
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from cnr_api.clinical import indicator_routes
from cnr_api.core.config import settings
from cnr_api.main import app

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "indicators.json").read_text())
DATABASE = os.environ.get("TEST_DATABASE_URL")
SCHEMA = Path(__file__).parents[3] / "infra" / "sql" / "who_growth.sql"
client = TestClient(app)


def made_up(conn):
    def fetch(table, filters, limit):
        return [row for row in FIXTURE["rows"][table]
                if all(str(row[k]) == str(v) or (k == "length_height_cm" and row[k] == float(v))
                       for k, v in filters.items())][:limit]

    return fetch


def test_answers_match_the_old_api(monkeypatch):
    monkeypatch.setattr(indicator_routes, "database", contextlib.nullcontext)
    monkeypatch.setattr(indicator_routes.reference, "fetcher", made_up)
    for case in FIXTURE["cases"]:
        got = client.get(case["path"])
        assert got.status_code == case["status"], (case["path"], got.json(), case["body"])
        expected = case["body"]
        assert got.json() == expected, case["path"]


@pytest.mark.skipif(not DATABASE, reason="TEST_DATABASE_URL is not set")
def test_loading_and_reading_rows(monkeypatch):
    with psycopg.connect(DATABASE, autocommit=True) as conn:
        names = ", ".join(f"public.{name}" for name in FIXTURE["rows"])
        conn.execute(f"drop table if exists {names}, public.bmi_for_age")
        conn.execute(SCHEMA.read_text())
    monkeypatch.setattr(settings, "database_url", DATABASE)
    for path, table, *_ in indicator_routes.LISTS:
        if table not in FIXTURE["rows"]:
            continue
        rows = FIXTURE["rows"][table]
        made = client.post(f"/{path}/bulk", json={"items": rows})
        assert made.json().get("count") == len(rows), (path, made.json())
        assert client.get(f"/{path}?sex=f").json()["count"] == len(rows), path
    assert client.get("/weight-for-length-height?length_height_cm=75.7").json()["count"] == 1
    assert client.post("/hc-for-age/bulk", json={"items": [{}]}).status_code == 400
    for case in FIXTURE["cases"]:
        if "/classify" in case["path"] and case["status"] == 200:
            got = client.get(case["path"])
            assert got.status_code == 200, (case["path"], got.json())
            assert got.json()["data"]["status"] == case["body"]["data"]["status"], case["path"]
