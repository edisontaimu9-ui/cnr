"""DHIS2 and OpenMRS pushes: the old API's own requests and answers, with a made-up other side."""

import copy
import datetime
import http.server
import json
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from cnr_api.auth import limits, policy
from cnr_api.core import outbound
from cnr_api.core.config import settings
from cnr_api.main import app
from cnr_api.surveillance import dhis2
from cnr_api.surveillance.registry import MALAWI

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "pushes.json").read_text("utf-8"))
client = TestClient(app)


@pytest.fixture
def other_side(monkeypatch):
    """Answers from `replies` in turn, repeating the last, and keeps what was sent."""
    side = SimpleNamespace(calls=[], replies=[], rows=FIXTURE["rows"])

    def call(method, url, headers, body=None, timeout=20):
        side.calls.append({"method": method, "url": url, "headers": headers, "body": body})
        reply = side.replies[min(len(side.calls), len(side.replies)) - 1]
        return reply and outbound.Reply(reply["status"], reply["headers"], reply["text"])

    monkeypatch.setattr(outbound, "call", call)
    monkeypatch.setattr(dhis2, "with_database", lambda work: work(None))
    monkeypatch.setattr(dhis2, "Store", lambda _: SimpleNamespace(
        counts=lambda *_, **__: side.rows))
    return side


def replay(case, path, other_side, monkeypatch):
    for name, value in case["env"].items():
        flag = {"true": True}.get(value, value)
        monkeypatch.setattr(settings, name.lower(), flag)
    other_side.calls, other_side.replies = [], case["replies"]
    return client.request(case["method"], path + case["path"], json=case.get("sent"))


def ordered(value):
    """DHIS2 does not care about the order of values, and the old one depended on the language."""
    value = copy.deepcopy(value)
    found = value.get("body") or {}
    for values in (found.get("dataValues"), value.get("data", {}).get("dataValueSet", {}).get(
            "dataValues")):
        if values:
            values.sort(key=lambda v: (v["orgUnit"], v["dataElement"]))
    return value


@pytest.mark.parametrize("case", FIXTURE["dhis2"])
def test_dhis2_matches_the_old_api(case, other_side, monkeypatch):
    if case["none"]:
        other_side.rows = []
    got = replay(case, "/surveillance/dhis2", other_side, monkeypatch)
    assert (got.status_code, ordered(got.json())) == (case["status"], ordered(case["body"]))
    assert [ordered(c) for c in other_side.calls] == [ordered(c) for c in case["calls"]]


@pytest.mark.parametrize("case", FIXTURE["openmrs"])
def test_openmrs_matches_the_old_api(case, other_side, monkeypatch):
    got = replay(case, "/openmrs/", other_side, monkeypatch)
    assert (got.status_code, got.json()) == (case["status"], case["body"])
    assert other_side.calls == case["calls"]


def test_only_admins_push():
    assert policy.route_policy("surveillance", "POST", "dhis2").auth == "admin"
    assert policy.route_policy("openmrs", "POST", "push").auth == "admin"


def test_dhis2_needs_https(other_side, monkeypatch):
    case = next(c for c in FIXTURE["dhis2"] if c["calls"])
    case = case | {"env": case["env"] | {"DHIS2_URL": "http://dhis2.example.mw"}}
    got = replay(case, "/surveillance/dhis2", other_side, monkeypatch)
    assert got.status_code == 400 and "address_must_be_https" in got.json()["message"]
    assert not other_side.calls


@pytest.mark.parametrize("odd", [
    {"code": "x"}, {"code": {"coding": "x"}}, {"valueQuantity": []}, {"component": {}},
    {"component": [{"code": {"coding": [{"code": "status"}]}, "valueCodeableConcept": 5}]}])
def test_odd_observations_are_not_a_server_error(odd, other_side, monkeypatch):
    case = FIXTURE["openmrs"][0]
    first = case["sent"]["bundle"]["entry"][0]["resource"]
    sent = {"patient": case["sent"]["patient"], "observation": first | odd}
    got = replay(case | {"sent": sent}, "/openmrs/", other_side, monkeypatch)
    assert got.status_code in (200, 400)


# ── once a month ────────────────────────────────────────────────────────────

DUE = datetime.datetime(2026, 10, 2, 8, 3, tzinfo=MALAWI)


@pytest.fixture
def monthly(other_side, monkeypatch):
    case = next(c for c in FIXTURE["dhis2"] if c["calls"] and c["status"] == 200)
    for name, value in case["env"].items():
        monkeypatch.setattr(settings, name.lower(), {"true": True}.get(value, value))
    other_side.replies, store = case["replies"], {}
    other_side.told = []
    monkeypatch.setattr(settings, "dhis2_push", True)
    monkeypatch.setattr(dhis2, "_sent", set())
    monkeypatch.setattr(dhis2, "notify", lambda *told: other_side.told.append(told))
    monkeypatch.setattr(limits, "client", lambda: SimpleNamespace(
        get=store.get, set=lambda key, value, ex: store.update({key: value})))
    return other_side


def test_last_month_is_sent_once(monthly):
    for when in (DUE - datetime.timedelta(days=1), DUE - datetime.timedelta(hours=1), DUE,
                 DUE + datetime.timedelta(minutes=5)):
        dhis2.push_due(when)
    assert [c["body"]["period"] for c in monthly.calls] == ["202609"] and not monthly.told


def test_a_failed_push_is_told_and_tried_again(monthly):
    good, monthly.replies = monthly.replies, [None]
    dhis2.push_due(DUE)
    assert monthly.told[0][:2] == ("dhis2.push_failed",
                                   {"reason": "network_error", "month": "2026-09"})
    monthly.replies = good
    dhis2.push_due(DUE + datetime.timedelta(minutes=5))
    dhis2.push_due(DUE + datetime.timedelta(minutes=10))
    assert len(monthly.calls) == 2


def test_nothing_is_sent_unless_switched_on(monthly, monkeypatch):
    monkeypatch.setattr(settings, "dhis2_push", False)
    dhis2.push_due(DUE)
    assert not monthly.calls and type(settings).model_fields["dhis2_push"].default is False


# ── the real client ─────────────────────────────────────────────────────────

@pytest.fixture
def server():
    seen = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            size = int(self.headers.get("Content-Length", 0))
            seen.append((self.path, self.headers["Authorization"], self.rfile.read(size)))
            status = int(self.path.strip("/"))
            self.send_response(status)
            if status == 302:
                self.send_header("Location", "/200")
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"id":"a"}')

        def log_message(self, *_):
            pass

    made = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=made.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{made.server_port}", seen
    made.shutdown()
    made.server_close()


@pytest.mark.parametrize("status", [200, 302, 409])
def test_the_login_is_never_carried_to_another_address(server, status):
    base, seen = server
    reply = outbound.call("POST", f"{base}/{status}",
                          {"Authorization": outbound.basic("u", "p")}, {"name": "Chikondi é"})
    assert (reply.status, reply.json(), reply.ok) == (status, {"id": "a"}, status == 200)
    assert reply.headers["content-type"] == "application/json"
    assert [(path, login) for path, login, _ in seen] == [(f"/{status}", "Basic dTpw")]
    assert json.loads(seen[0][2]) == {"name": "Chikondi é"}


def test_no_answer_is_none():
    assert outbound.call("GET", "http://127.0.0.1:1/x", {}, timeout=2) is None


@pytest.mark.parametrize(("address", "problem"), [
    ("https://a.example/x", None), ("http://localhost:8080/x", None),
    ("http://a.example", "must_be_https"), ("ftp://a.example", "must_be_https"),
    ("a.example", "invalid"), ("https://u:p@a.example", "invalid"),
    ("https://a.example:port", "invalid"), ("https://a.example/?x=1", "invalid")])
def test_addresses_are_checked(address, problem):
    assert outbound.problem_with(address) == problem
