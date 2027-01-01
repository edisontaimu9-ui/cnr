"""The old API's own answers, and the webhook, with a made-up lab."""

import json
import time
from pathlib import Path

from fastapi.testclient import TestClient

from cnr_api.core.config import settings
from cnr_api.main import app
from cnr_api.ml import lab, routes

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "ml_lab.json").read_text("utf-8"))
SECRET = "s" * 32
client = TestClient(app)


def configure(monkeypatch):
    monkeypatch.setattr(settings, "ml_lab_url", "https://lab.example")
    monkeypatch.setattr(settings, "ml_lab_key", "made-up")
    monkeypatch.setattr(settings, "ml_lab_webhook_secret", SECRET)


def test_cases_are_checked_as_before():
    for case in FIXTURE["validate"]:
        try:
            out = {"cases": lab.cases_of(case["sent"])}
        except lab.Refused as refusal:
            out = {"error": str(refusal)}
        assert out == case["out"], case["sent"]


def test_lab_replies_are_relayed_as_before(monkeypatch):
    configure(monkeypatch)
    for case in FIXTURE["relay"]:
        result = {"ok": case["status"] < 300, "status": case["status"], "data": case["data"],
                  "retry_after": None}
        monkeypatch.setattr(lab, "call", lambda *args, result=result: result)
        response = client.post("/ml/assess/made-up-model",
                               json={"cases": [{"case_ref": "a", "features": {"muac": 11}}]})
        body, out = response.json(), case["out"]
        assert response.status_code == out["code"], case
        if out["code"] == 200:
            assert body["data"] == out["data"]
        assert body["message"] == out["message"]
        assert response.headers.get("retry-after") == out.get("retry")


def test_off_until_configured(monkeypatch):
    monkeypatch.setattr(settings, "ml_lab_url", "")
    assert client.get("/ml/status").status_code == 503


def test_only_https_unless_local(monkeypatch):
    for url, origin in (("https://lab.example/x", "https://lab.example"),
                        ("http://localhost:9000", "http://localhost:9000"),
                        ("http://lab:8000", "http://lab:8000"),  # the container in compose.yaml
                        ("http://lab.example", None), ("https://u:p@lab.example", None)):
        monkeypatch.setattr(settings, "ml_lab_url", url)
        assert lab.base() == origin, url


def send(raw, secret=SECRET, stamp=None):
    stamp = stamp or str(int(time.time()))
    return client.post("/hooks/ml-lab", content=raw.encode(), headers={
        "x-ml-lab-timestamp": stamp, "x-ml-lab-signature": lab.sign(secret, stamp, raw)})


def test_webhook(monkeypatch):
    configure(monkeypatch)
    seen = []
    monkeypatch.setattr(routes, "remember",
                        lambda e: e["id"] not in seen and not seen.append(e["id"]))
    monkeypatch.setattr(routes, "notify", lambda *args: True)
    assert lab.sign(SECRET, "1798790400", '{"made":"up é"}') == FIXTURE["signature"]
    raw = json.dumps({"event": "model.deployed", "event_id": "abcdef0123",
                      "model": {"slug": "made-up", "version": 2}})
    assert send(raw).json()["data"] == {"received": True}
    assert send(raw).json()["data"] == {"received": True, "duplicate": True}
    assert send(raw, secret="x" * 32).status_code == 401
    assert send(raw, stamp="1000000000").status_code == 401
    assert send("{}").status_code == 400
    assert send("x" * 20000).status_code == 413
