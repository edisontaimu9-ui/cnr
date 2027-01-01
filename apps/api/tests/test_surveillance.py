"""The old API's answers for made-up people and made-up growth rows.

Everything runs on rows in memory, and again on a real database when TEST_DATABASE_URL is set.
"""

import datetime
import json
import os
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb

from cnr_api.auth import limits, policy
from cnr_api.clinical import reference
from cnr_api.core.config import settings
from cnr_api.main import app
from cnr_api.surveillance import analysis, records, registry, report, routes

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "surveillance.json").read_text("utf-8"))
SCHEMA = Path(__file__).parents[3] / "infra" / "sql" / "surveillance.sql"
DATABASE = os.environ.get("TEST_DATABASE_URL")
NOW = datetime.datetime(2026, 10, 22, 9, tzinfo=datetime.UTC)
REGION = {d["district"]: d["region"] for d in registry.DISTRICTS}
NAMES = ("observed_month", "district", "population_group", "sex", "age_band", "setting",
         "indicators")
PEOPLE = [dict(zip(NAMES, person, strict=True)) | {"region": REGION[person[1]]}
          for *person, count in FIXTURE["people"] for _ in range(count)]
client = TestClient(app)


class Memory:
    """What infra/sql/surveillance.sql does, in Python."""

    def __init__(self, people):
        self.people = people

    def within(self, first, last, group):
        return [p for p in self.people if first <= p["observed_month"] <= last
                and group in (None, p["population_group"])]

    def counts(self, first, last, group=None, indicator=None, district=None, by_district=False,
               by_month=False):
        found = defaultdict(Counter)
        for p in self.within(first, last, group):
            if district in (None, p["district"]):
                place = (p["district"], p["region"]) if by_district else (None, None)
                for name, status in p["indicators"].items():
                    if indicator in (None, name):
                        found[p["observed_month"] if by_month else None, *place,
                              p["population_group"], name][status] += 1
        names = ("month", "district", "region", "population_group", "indicator")
        return [dict(zip(names, key, strict=True)) | {"counts": counts}
                for key, counts in sorted(found.items(), key=lambda f: [k or "" for k in f[0]])]

    def volume(self, first, last):
        found = defaultdict(list)
        for p in self.within(first, last, None):
            key = p["district"], p["population_group"], p["setting"] or "unknown", p["region"]
            found[key].append(p["observed_month"])
        names = ("district", "population_group", "setting", "region")
        return [dict(zip(names, key, strict=True)) | {"n": len(m), "months_reporting": len(set(m))}
                for key, m in sorted(found.items())]

    def training(self, first, last, group, most):
        return self.within(first, last, group)[:most]


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(registry, "this_month", lambda now=None: "2026-10-01")
    monkeypatch.setattr(settings, "surveillance_store", True)


@pytest.fixture(params=["memory", "database"])
def people(request, monkeypatch):
    if request.param == "memory":
        monkeypatch.setattr(routes, "with_database", lambda work: work(None))
        monkeypatch.setattr(routes, "Store", lambda _: Memory(PEOPLE))
        yield None
        return
    if not DATABASE:
        pytest.skip("TEST_DATABASE_URL is not set")
    monkeypatch.setattr(settings, "database_url", DATABASE)
    with psycopg.connect(DATABASE, autocommit=True) as conn:
        conn.execute("drop table if exists surveillance_records")
        for _ in range(2):
            conn.execute(SCHEMA.read_text("utf-8"))
        rows = [p | {"submission_id": f"made-up-{i}"} for i, p in enumerate(PEOPLE)]
        assert conn.execute("select surveillance_ingest(%s)", (Jsonb(rows),)).fetchone()[0] \
            == len(rows)
        yield conn
        conn.execute("drop table surveillance_records")


def fetch(table, filters, limit):
    rows = FIXTURE["reference"].get(table, [])
    return [r for r in rows if all(str(r[k]) == str(v) or (k == "length_height_cm"
            and float(r[k]) == float(v)) for k, v in filters.items())][:limit]


def test_reads_match_the_old_api(people):
    for case in FIXTURE["reads"]:
        got = client.get(f"/surveillance/{case['path']}")
        assert got.status_code == case["status"], case["path"]
        if "body" in case:
            assert got.json() == case["body"], case["path"]
            continue
        lines, old = got.text.split("\n"), case["text"].split("\n")
        assert (lines[0], sorted(lines)) == (old[0], sorted(old)), case["path"]
        for name, value in case["headers"].items():
            if name == "Access-Control-Expose-Headers":  # the app's own list covers them
                assert set(value.split(", ")) <= set(got.headers[name].split(", "))
            else:
                assert got.headers[name] == value, name


def test_sends_match_the_old_api(monkeypatch):
    kept = []

    def execute(_, values):
        kept.extend(values[0].obj)
        return SimpleNamespace(fetchone=lambda: (len(kept),))

    monkeypatch.setattr(routes, "with_database",
                        lambda work: work(SimpleNamespace(execute=execute)))
    monkeypatch.setattr(reference, "fetcher", lambda conn: fetch)
    for case in FIXTURE["sends"]:
        kept.clear()
        sent = {"records": [{}] * 101} if case["sent"] == "101" else case["sent"]
        got = client.post("/surveillance/records", json=sent)
        assert (got.status_code, got.json()) == (case["status"], case["body"]), case["sent"]
        # An all-digit token arrives as a number; the column is text either way
        old = [row | {"submission_id": str(row["submission_id"])} for row in case["stored"]]
        assert kept == old, case["sent"]


def test_the_same_submission_is_counted_once(people):
    if not people:
        pytest.skip("needs a database")
    sent = {"submission_id": "twice-sent-1", "consent_confirmed": True, "district": "Zomba",
            "observed_on": "2026-10-14", "age_months": 18, "outcomes": {"recent_diarrhoea": False}}
    answers = [client.post("/surveillance/records", json=sent).json()["data"] for _ in range(2)]
    assert [(a["stored"], a["already_received"]) for a in answers] == [(1, 0), (0, 1)]


def test_measurements_names_and_dates_are_never_stored(people):
    row, work = records.checked({
        "submission_id": "made-up-row", "consent_confirmed": True, "district": "Zomba",
        "observed_on": "2026-10-14", "sex": "f", "age_months": 18,
        "measurements": {"muac_cm": 11.9}}, NOW)
    assert "11.9" not in json.dumps(row) and "2026-10-14" not in json.dumps(row)
    assert row["observed_month"] == "2026-10-01"
    assert records.classified(work, fetch)[0]["muac_gam"] == "moderate"


def test_small_groups_stay_hidden_everywhere(people):
    """Chitipa has five records in the whole window."""
    for path in ("hotspots?indicator=stunting", "export?format=json", "insights",
                 "training-export?format=json"):
        text = json.dumps(client.get(f"/surveillance/{path}").json()["data"])
        assert '"n": 5' not in text and '"examined": 5' not in text


def test_only_admins_read_and_any_key_sends():
    def who(method, name):
        return policy.route_policy("surveillance", method, name).auth

    assert who("POST", "records") == who("GET", "reference") == "key"
    assert {who("GET", name) for name in (*routes.READS, "report")} == {"admin"}


@pytest.mark.parametrize("age", [-1, -0.5, True, [5], 1e400])
def test_an_impossible_age_is_refused(age):
    with pytest.raises(registry.Refused):
        records.checked({"submission_id": "made-up-row", "consent_confirmed": True,
                         "district": "Zomba", "age_months": age,
                         "outcomes": {"recent_diarrhoea": True}}, NOW)


def test_missing_tables_and_a_closed_store_are_explained(monkeypatch):
    def missing(work):
        raise psycopg.errors.UndefinedFunction

    monkeypatch.setattr(routes, "with_database", missing)
    assert client.get("/surveillance/summary").json()["data"]["available"] is False
    sent = {"submission_id": "made-up-row"}
    assert client.post("/surveillance/records", json=sent).status_code == 503
    monkeypatch.setattr(settings, "surveillance_store", False)
    assert "switched off" in client.post("/surveillance/records", json=sent).json()["message"]


# ── the weekly report ───────────────────────────────────────────────────────

@pytest.fixture
def post(monkeypatch):
    sent, store = [], {}
    monkeypatch.setattr(report, "with_database", lambda work: work(None))
    monkeypatch.setattr(report, "Store", lambda _: Memory(PEOPLE))
    monkeypatch.setattr(report.mail, "configured", lambda: True)
    monkeypatch.setattr(report.mail, "send", lambda *letter: sent.append(letter) or True)
    monkeypatch.setattr(settings, "summary_email_to", "office@example.org")
    monkeypatch.setattr(report, "_sent", set())
    monkeypatch.setattr(limits, "client", lambda: SimpleNamespace(
        get=store.get, set=lambda key, value, ex: store.update({key: value})))
    return sent


def test_the_report_matches_the_old_one(monkeypatch):
    for case in FIXTURE["reports"]:
        store = Memory([] if case["empty"] else PEOPLE)
        data = analysis.insights(store, registry.GROUPS, *registry.window({}))
        assert report.subject(data, "2026-10-26") == case["subject"]
        assert report.text(data, "2026-10-26") == case["text"]
    for case in FIXTURE["subjects"]:
        assert report.subject(case, "2026-10-26") == case["subject"]


def test_one_report_goes_out_on_monday_morning(post, monkeypatch):
    monday = datetime.datetime(2026, 10, 26, 7, 2, tzinfo=registry.MALAWI)
    for when in (monday - datetime.timedelta(hours=1), monday - datetime.timedelta(days=1),
                 monday, monday + datetime.timedelta(minutes=5)):
        report.send_due(when)
    assert [(letter[0], letter[3]) for letter in post] == [
        ("office@example.org", "surveillance report")]
    monkeypatch.setattr(settings, "surveillance_report_to", "team@example.org")
    report.send_due(monday + datetime.timedelta(days=7))
    assert post[-1][0] == "team@example.org"


def test_a_failed_report_is_tried_again(post, monkeypatch):
    monday = datetime.datetime(2026, 10, 26, 7, 2, tzinfo=registry.MALAWI)
    monkeypatch.setattr(report.mail, "send", lambda *_: False)
    report.send_due(monday)
    monkeypatch.setattr(report.mail, "send", lambda *letter: post.append(letter) or True)
    report.send_due(monday + datetime.timedelta(minutes=5))
    assert len(post) == 1


def test_the_report_can_be_previewed_and_sent_by_hand(post, monkeypatch):
    assert client.get("/surveillance/report").json()["data"]["text"].startswith("CHAKUDYA")
    assert client.post("/surveillance/report").status_code == 400 and not post
    assert client.post("/surveillance/report?send=true").json()["data"]["sent"] and len(post) == 1
    monkeypatch.setattr(settings, "summary_email_to", "")
    assert client.post("/surveillance/report?send=true").status_code == 400
