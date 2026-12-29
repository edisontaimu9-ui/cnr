"""Fenton preterm routes against chakudya-api's own answers, with made-up LMS rows."""

import json
import re
from contextlib import nullcontext
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from cnr_api.clinical import fenton, reference
from cnr_api.clinical import routes as clinical_routes
from cnr_api.main import app

FIXTURES = json.loads((Path(__file__).parent / "fixtures" / "fenton.json").read_text("utf-8"))
client = TestClient(app)
NUMBER = re.compile(r"-?[0-9]+\.[0-9]+")


def stub(monkeypatch, rows):
    def curve(year, sex, metric):
        found = [r for r in rows
                 if (r["reference_year"], r["sex"], r["metric"]) == (year, sex, metric)]
        return sorted(found, key=lambda r: r["time_days"])

    def find(year, sex, metric, days):
        older = [r for r in curve(year, sex, metric) if r["time_days"] <= days]
        return older[-1] if older else None

    monkeypatch.setattr(clinical_routes, "database", lambda: nullcontext())
    monkeypatch.setattr(reference, "fenton_row", lambda conn: find)
    monkeypatch.setattr(reference, "fenton_curve", lambda conn, *key: curve(*key))


def rounded(svg):
    """Unrounded coordinates can differ from JavaScript in the last digit."""
    return NUMBER.sub(lambda m: f"{float(m[0]):.6f}", svg)


def ask(case):
    url = f"/fenton-preterm/{case['name']}"
    if case["method"] == "GET":
        return client.get(url, params=case["query"])
    return client.post(url, content=json.dumps(case["body"]))


def fixed_labels(svg):
    """The old chart wrote a y label at "510.00" + "4" instead of 4 pixels lower."""
    return re.sub(r'y="([0-9]+\.[0-9]{2})4" (font-size="11" text-anchor="end")',
                  lambda m: f'y="{float(m[1]) + 4:.2f}" {m[2]}', svg)


# The old message named a chakudya-api migration file.
CHANGED = {404}


@pytest.mark.parametrize("case", FIXTURES["cases"], ids=lambda c: f"{c['method']}-{c['name']}")
def test_same_answers_as_the_javascript(monkeypatch, case):
    stub(monkeypatch, FIXTURES["rows"])
    response = ask(case)
    assert response.status_code == case["status"], response.text
    if "svg" in case:
        assert response.headers["content-type"].startswith("image/svg+xml")
        assert rounded(response.text) == rounded(fixed_labels(case["svg"]))
    elif case["status"] not in CHANGED:
        assert response.json() == case["answer"]


def test_references():
    data = client.get("/fenton-preterm/references").json()["data"]
    assert data == FIXTURES["references"]


def test_answers_never_hold_reference_values(monkeypatch):
    stub(monkeypatch, FIXTURES["rows"])
    for case in FIXTURES["cases"]:
        if case["status"] == 200 and "answer" in case:
            text = ask(case).text
            assert not re.search(r'"(l|m|s|time_days)":', text)


def test_without_the_private_rows(monkeypatch):
    stub(monkeypatch, [])
    query = {"sex": "boys", "metric": "weight", "gest_age_weeks": 30, "value": 1300}
    assert client.get("/fenton-preterm/classify", params=query).status_code == 404
    assert client.get("/fenton-preterm/chart", params=query).status_code == 404
    assert client.get("/fenton-preterm/references").status_code == 200


def test_without_the_table(monkeypatch):
    def broken():
        raise psycopg.OperationalError("no table")

    monkeypatch.setattr(clinical_routes, "database", broken)
    response = client.get("/fenton-preterm/chart", params={"sex": "boys", "metric": "weight"})
    assert response.status_code == 503


def test_booleans_are_not_measurements(monkeypatch):
    stub(monkeypatch, FIXTURES["rows"])
    body = {"sex": "boys", "gest_age_weeks": 30, "weight": True}
    assert client.post("/fenton-preterm/profile", json=body).status_code == 400


def test_other_paths():
    assert client.get("/fenton-preterm").status_code == 404
    assert client.get("/fenton-preterm/list").status_code == 404
    assert client.post("/fenton-preterm/classify", json={}).status_code == 405


def test_too_many_chart_points(monkeypatch):
    stub(monkeypatch, FIXTURES["rows"])
    points = ",".join(["30w:1000"] * (fenton.MAX_POINTS + 1))
    query = {"sex": "boys", "metric": "weight", "points": points}
    assert client.get("/fenton-preterm/chart", params=query).status_code == 400
