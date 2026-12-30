"""Activity energy against chakudya-api's own answers, with a made-up activity table."""

import json
from contextlib import nullcontext
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from cnr_api.clinical import reference, sports
from cnr_api.clinical import routes as clinical_routes
from cnr_api.main import app

HERE = Path(__file__).parent / "fixtures"
FIXTURES = json.loads((HERE / "activity.json").read_text("utf-8"))
SPORTS_ROWS = json.loads((HERE / "sports.json").read_text("utf-8"))["rows"]
client = TestClient(app)


def stub(monkeypatch, rows, book_rows=()):
    monkeypatch.setattr(clinical_routes, "database", lambda: nullcontext())
    monkeypatch.setattr(reference, "activity_rows", lambda conn: rows)
    monkeypatch.setattr(reference, "condition_rows", lambda conn, condition: list(book_rows))


def check(response, case):
    assert response.status_code == case["status"], response.json()
    if case["status"] == 200:
        assert response.json()["data"] == case["data"]
    else:
        assert response.json()["message"] == case["message"]


@pytest.mark.parametrize("case", FIXTURES["calculate"],
                         ids=lambda c: json.dumps(c["body"])[:90])
def test_calculate(monkeypatch, case):
    stub(monkeypatch, FIXTURES["rows"])
    check(client.post("/activity-energy/calculate", json=case["body"]), case)


@pytest.mark.parametrize("case", FIXTURES["list"], ids=lambda c: json.dumps(c["query"]))
def test_list(monkeypatch, case):
    stub(monkeypatch, FIXTURES["rows"])
    body = client.get("/activity-energy", params=case["query"]).json()
    assert body["data"] == case["data"]
    assert body["count"] == len(case["data"])


@pytest.mark.parametrize("case", FIXTURES["wired"],
                         ids=lambda c: f"{c['path']}-{json.dumps(c['body'])[-80:]}")
def test_activity_log_becomes_pal(monkeypatch, case):
    stub(monkeypatch, FIXTURES["rows"])
    check(client.post(case["path"], json=case["body"]), case)


@pytest.mark.parametrize("case", FIXTURES["sportsLogs"], ids=range(len(FIXTURES["sportsLogs"])))
@pytest.mark.parametrize("name", ["energy", "plan"])
def test_sports_activity_log(monkeypatch, name, case):
    stub(monkeypatch, FIXTURES["rows"], SPORTS_ROWS)
    body = case["body"] | {"weight_kg": case["body"]["weight_kg"], "body_fat_percent": 25}
    response = client.post(f"/sports/{name}", json=body)
    if case["status"] != 200:
        assert response.status_code == case["status"]
        assert response.json()["message"] == case["message"]
        return
    expected = sports.energy_requirement(body, sports.Reference(SPORTS_ROWS), case["log"])
    data = response.json()["data"]
    assert (data if name == "energy" else data["sections"]["energy"]) == expected


def test_gain_plan_reads_the_log(monkeypatch):
    rows = [{"topic": "booster", "item_key": "a", "sort_order": 1,
             "value": {"tier_kcal": 500, "option": "A", "items": [["made-up", 1, None]],
                       "printed_total": {"kcal": 1, "protein_g": 0}}}]
    stub(monkeypatch, FIXTURES["rows"], rows)
    body = {"sex": "female", "age_years": 30, "weight_kg": 55, "height_cm": 165,
            "activity_log": [{"activity": "Made-up digging", "type": "Fast", "minutes": 60}]}
    response = client.post("/weight-management/gain-plan", json=body)
    assert response.status_code == 200, response.json()
    assert response.json()["data"]["activity_log"]["total_minutes"] == 60


def test_empty_table(monkeypatch):
    stub(monkeypatch, [])
    body = {"weight_kg": 70, "activities": [{"activity": "x", "minutes": 5}]}
    response = client.post("/activity-energy/calculate", json=body)
    assert response.status_code == 503
    assert "activity_energy_expenditure" in response.json()["message"]
    assert client.get("/activity-energy").json()["data"] == []


def test_unreadable_table(monkeypatch):
    def broken():
        raise psycopg.OperationalError

    monkeypatch.setattr(clinical_routes, "database", broken)
    response = client.get("/activity-energy")
    assert response.status_code == 502
    assert response.json()["message"] == "Activity table could not be read"


def test_bad_json():
    response = client.post("/activity-energy/calculate", content=b"{")
    assert response.json()["message"] == "Invalid JSON body"
