"""The old API's own answers for made-up records: files and hashes must match byte for byte."""

import hashlib
import json
from pathlib import Path

from edition import in_2020
from fastapi.testclient import TestClient

from cnr_api.main import app
from cnr_api.research import export, export_routes
from cnr_api.research import jsvalues as js

RECORDED = json.loads(
    (Path(__file__).parent / "fixtures" / "research_export.json").read_text(encoding="utf-8"))
FIXTURE = in_2020(RECORDED)
client = TestClient(app)


def sha256(text):
    return hashlib.sha256(text.encode()).hexdigest()


def hashed_again(case, recorded):
    """The recorded answer with the hashes that its words have in the 2020 edition."""
    if not case["out"]["ok"]:
        return case["out"]
    def records(sent):
        return sha256(js.dumps(sent.get("records", sent.get("studies")), sort=True))
    text = json.dumps(case["out"])
    text = text.replace(records(recorded["sent"]), records(case["sent"]))
    for i in range(len(case["out"]["data"]["files"])):
        file = json.loads(text)["data"]["files"][i]
        text = text.replace(file["sha256"], sha256(file["content"]))
    return json.loads(text)


def check(response, out, what):
    body = response.json()
    if out["ok"]:
        assert response.status_code == 200, (what, body)
        assert body["data"] == out["data"], what
    else:
        assert (response.status_code, body["message"]) == (400, out["error"]), what


def test_exports_match_the_old_api(monkeypatch):
    monkeypatch.setattr(client.app, "version", "0.1.0")
    monkeypatch.setattr(export_routes, "read_terms", lambda: (FIXTURE["terms"], None))
    real = export.export_dataset
    monkeypatch.setattr(export, "export_dataset",
                        lambda *args: real(*args, now=FIXTURE["now"]))
    for case, recorded in zip(FIXTURE["dataset"], RECORDED["dataset"], strict=True):
        check(client.post("/export/dataset", json=case["sent"]), hashed_again(case, recorded),
              case["sent"])


def test_verify_matches_the_old_api():
    for case in FIXTURE["verify"]:
        check(client.post("/export/verify", json=case["sent"]), case["out"], case["sent"])


def test_reference():
    body = client.get("/export/reference", params={"section": "limits"}).json()
    assert body["data"]["limits"] == export.LIMITS
    assert client.get("/export/reference", params={"section": "x"}).status_code == 400


def test_a_random_salt_gives_new_pseudonyms_each_time():
    body = {"records": [{"id": "made-up-1", "age": 30}]}
    first, second = (client.post("/export/dataset", json=body).json()["data"] for _ in range(2))
    assert first["files"][0]["content"] != second["files"][0]["content"]
    assert "made-up-1" not in json.dumps(first)


def test_numbers_are_written_as_javascript_writes_them():
    given = [1.0, -0.0, 1e-7, 0.000001, 1e21, 1e20, 123.456, 2**60]
    assert [js.number(x) for x in given] == [
        "1", "0", "1e-7", "0.000001", "1e+21", "100000000000000000000", "123.456",
        "1152921504606847000"]
