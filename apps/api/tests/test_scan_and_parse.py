"""Label photos and free-text ingredients: the old API's answers, with made-up model replies."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from cnr_api.ai import prompts, providers
from cnr_api.core.config import settings
from cnr_api.foods import library, notices, packaged, scan
from cnr_api.main import app

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "scan_and_parse.json").read_text("utf-8"))
CASES = FIXTURE["cases"]
PHOTO = {"image": "data:image/png;base64,aGVsbG8="}
client = TestClient(app)


@pytest.fixture
def world(monkeypatch):
    """A made-up model and packaged_foods table. Returns what was asked, saved and sent."""
    seen = {"calls": [], "saved": [], "told": [], "rows": [], "reply": {"text": "{}"}}

    def post(url, key, body, timeout=30):
        seen["calls"].append(json.loads(json.dumps(body).replace(
            json.dumps(prompts.LABEL), '"<<LABEL>>"')))
        reply = seen["reply"]
        if "fail" in reply:
            raise providers.Failed(reply["fail"].get("error", {}).get("message") or reply["code"])
        return {"choices": [{"message": {"content": reply["text"]}, "finish_reason": "stop"}]}

    def keep(row, row_id):
        seen["saved"].append(row)
        return {"id": row_id, **row}

    monkeypatch.setattr(settings, "groq_api_key", "made-up")
    monkeypatch.setattr(settings, "groq_vision_model", "")
    monkeypatch.setattr(providers, "post", post)
    monkeypatch.setattr(scan, "with_database", lambda run: run(None))
    monkeypatch.setattr(packaged, "duplicate_of",
                        lambda conn, barcode: next(iter(seen["rows"]), None))
    monkeypatch.setattr(library, "columns", lambda *args, **kwargs: set(packaged.CLEARED))
    monkeypatch.setattr(library, "insert", lambda conn, rows, table: [keep(rows[0], 50)])
    monkeypatch.setattr(library, "update", lambda conn, row_id, row, table: keep(row, row_id))
    monkeypatch.setattr(notices, "notify", lambda *args: seen["told"].append(args))
    return seen


def timeless(row):
    """Only the time differs, and a new row now names its empty review columns."""
    empty = ("reviewed_at", "reviewed_by", "rejection_reason")
    row = {k: v for k, v in row.items() if k != "submitted_at" and (v or k not in empty)}
    if row["ocr_raw"].get("energy_estimated"):  # the old API put the estimate in here as well
        row["ocr_raw"] = row["ocr_raw"] | {"energy_kcal": None}
    return row


@pytest.mark.parametrize("number", range(len(CASES)))
def test_matches_the_old_api(world, number):
    case = CASES[number]
    world["rows"], world["reply"] = case["rows"], case.get("reply")
    response = client.post(case["path"], json=case["sent"])
    got, want = response.json(), case["body"]
    assert world["calls"] == case["calls"]
    assert [timeless(r) for r in world["saved"]] == (
        [timeless(case["saved"])] if case["saved"] else [])
    for body in (got, want):
        if "ocr_raw" in (body.get("data") or {}):
            body["data"] = timeless(body["data"])
    assert (response.status_code, got) == (case["status"], want)


def test_the_label_prompt_is_unchanged():
    assert prompts.LABEL == FIXTURE["label"]


def label(**extra):
    return {"text": json.dumps({"label_detected": True, "product_name": "Made-up", **extra})}


def test_unusable_values_are_left_empty(world):
    world["reply"] = {"text": label(
        protein_g="3.1", fat_g="about 3", carbs_g=-4, sodium_mg=True, iron_mg=[1], brand=7,
        allergens="a\x00b")["text"].replace('"Made-up"', '"Made-up", "zinc_mg": NaN')}
    assert client.post("/packaged/scan", json=PHOTO).status_code == 200
    row = world["saved"][0]
    assert row["protein_g"] == 3.1
    assert {row[k] for k in ("fat_g", "carbs_g", "sodium_mg", "iron_mg", "zinc_mg")} == {None}
    assert (row["brand"], row["allergens"]) == ("7", "ab")


def test_an_unknown_serving_size_is_flagged(world):
    world["reply"] = label(per="serving", serving_size="1 biscuit", energy_kcal=90)
    body = client.post("/packaged/scan", json=PHOTO).json()
    assert body["needs_review"] is True and "not per 100 g" in body["message"]


def test_scanning_needs_the_key(world, monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "")
    response = client.post("/packaged/scan", json=PHOTO)
    assert (response.status_code, world["calls"]) == (502, [])


def test_large_photos_are_refused(world):
    photo = "A" * (8 * 1024 * 1024 + 4)
    one = client.post("/packaged/scan", json={"image": photo})
    assert one.status_code == 413 and "(~6MB)" in one.json()["message"]
    for share in (7, 9):  # over the total, then over what the route will read at all
        several = client.post("/packaged/scan", json={"images": ["A" * (share * 1024 * 1024)] * 3})
        assert several.status_code == 413 and "too large" in several.json()["message"]
    assert not world["calls"]


def test_the_model_can_be_changed(world, monkeypatch):
    monkeypatch.setattr(settings, "groq_vision_model", "made-up/model")
    world["reply"] = label()
    client.post("/packaged/scan", json=PHOTO)
    assert world["calls"][0]["model"] == "made-up/model"


# ── Telegram ────────────────────────────────────────────────────────────────

def test_a_scan_is_announced_once_saved(world):
    world["reply"] = label(confidence=0.5, barcode="4006381333931")
    client.post("/packaged/scan", json=PHOTO)
    assert world["told"] == [("food.submitted", {
        "id": 50, "product": "Made-up", "barcode": "4006381333931", "via": "scan",
        "review": "needs a careful check (low scan confidence or calories mismatch)",
        "confidence": "50%"}, "food.submitted:50:new", 21600)]
    world["rows"] = [{"id": 7, "status": "pending"}]
    assert client.post("/packaged/scan", json=PHOTO).status_code == 409
    world["reply"] = {"text": "no"}
    client.post("/packaged/scan", json=PHOTO)
    assert len(world["told"]) == 1


def test_submit_and_reviews_are_announced(world, monkeypatch):
    monkeypatch.setattr(packaged, "with_database", lambda run: run(None))
    world["rows"] = [{"id": 7, "status": "rejected"}]
    client.post("/packaged/submit", json={"barcode": "1", "product_name": "A"})
    monkeypatch.setattr(library, "update", lambda conn, row_id, row, replace, table: {
        "id": row_id, "product_name": "A", **row})
    client.post("/packaged/7/approve", json={"reviewed_by": "made-up reviewer"})
    client.post("/packaged/7/reject", json={"reason": "blurred"})
    sent, yes, no = world["told"]
    assert sent[1]["via"] == "submit" and sent[1]["note"] == "resubmitted after an earlier rejection"
    assert sent[2] == "food.submitted:7:resub"
    assert (yes[0], yes[1]["by"]) == ("food.approved", "made-up reviewer")
    assert (no[0], no[1]["reason"]) == ("food.rejected", "blurred")


def test_a_missing_row_is_not_announced(world, monkeypatch):
    monkeypatch.setattr(packaged, "with_database", lambda run: run(None))
    monkeypatch.setattr(library, "update", lambda *args: None)
    assert client.post("/packaged/7/approve", json={}).status_code == 404
    assert world["told"] == []
