"""The written reference says what the gate does, and no admin route is in the public half."""

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.routing import Match

from cnr_api.ai import providers
from cnr_api.auth import gate, policy, reference
from cnr_api.core import health
from cnr_api.core.config import settings
from cnr_api.main import app

ROOT = Path(__file__).parents[3]
PUBLIC = json.loads((ROOT / "apps" / "web" / "public" / "openapi.json").read_text("utf-8"))
ADMIN = json.loads(reference.WRITTEN.read_text("utf-8"))
client = TestClient(app)
# Developers can call these too, but the reference leaves them out
LEFT_OUT = {
    "GET /fenton-preterm": "only says which routes there are",
    "GET /ready": "for the server's own checks",
    "POST /mcp": "speaks MCP, which the guide for AI assistants explains",
    "POST /rag": "an older name of /rag/retrieve", "DELETE /log": "an older form of /log/{id}",
    "POST /pediatric/{name}": "another spelling", "GET /pediatric/reference": "another spelling",
    "POST /surveillance/records": "for apps we have an agreement with",
    "GET /surveillance/reference": "for apps we have an agreement with"}


def operations(spec):
    return [(method.upper(), path, op) for path, methods in spec["paths"].items()
            for method, op in methods.items()]


def served(method, path):
    scope = {"type": "http", "method": method, "path": re.sub(r"\{[^}]*\}", "1", path),
             "root_path": "", "headers": [], "query_string": b""}
    return any(route.matches(scope)[0] == Match.FULL for route in app.routes)


@pytest.mark.parametrize(("spec", "developers"), [(PUBLIC, True), (ADMIN, False)],
                         ids=["public", "admin"])
def test_each_route_is_in_the_right_half_and_says_the_right_limit(spec, developers):
    for method, path, op in operations(spec):
        where = f"{method} {path}"
        resource, param, action = reference.parts(path)
        assert served(method, path), where
        assert reference.for_developers(method, path) is developers, where
        assert op["x-rate-limit"] == policy.route_policy(
            resource, method, param, action).limit, where
        assert (op.get("security") == []) is policy.is_open(resource, method, param, action), where


def test_the_public_half_says_nothing_of_how_it_is_run():
    text = json.dumps(PUBLIC).lower()
    for word in ("supabase", "cloudflare", "admin_api_key", "/admin/", "sql/"):
        assert word not in text


def test_every_route_is_described_somewhere():
    written = {(m, reference.plain(p)) for spec in (PUBLIC, reference.admin_routes(app))
               for m, p, _ in operations(spec)}
    missing = []
    for method, path, _ in operations(app.openapi()):
        known = (method, reference.plain(path)) in written or f"{method} {path}" in LEFT_OUT
        whole_family = "{name}" in path and any(
            m == method and p.startswith(path.split("{")[0]) for m, p in written)
        if not known and not whole_family and reference.parts(path)[0] not in reference.OWN:
            missing.append(f"{method} {path}")
    assert not missing


def test_an_admin_route_nobody_described_still_shows():
    data = client.get("/admin/routes").json()["data"]
    assert data["paths"]["/admin/routes"]["get"]["x-rate-limit"] == 30
    assert "/foods/{id}" in data["paths"]
    assert "get" not in data["paths"]["/foods/{id}"]
    assert "/foods/{key}" not in data["paths"]  # the same one, as the code calls it


def test_the_api_gives_no_list_of_its_routes():
    for path in ("/openapi.json", "/docs", "/redoc"):
        assert client.get(path).status_code == 404
    assert client.get("/").json()["data"]["version"] == PUBLIC["info"]["version"]


def followed(node):
    while "$ref" in node:
        found = PUBLIC
        for key in node["$ref"][2:].split("/"):
            found = found[key]
        node = found
    return node


@pytest.mark.parametrize("route", [f"{m} {p}" for m, p, _ in operations(PUBLIC)])
def test_the_example_of_each_route_is_one_the_api_takes(route, monkeypatch):
    """"Try it" starts with these. There is no database here, so a 5xx is as far as most get."""
    def unreachable(*args, **more):
        raise providers.Failed("no network in tests")

    monkeypatch.setattr(providers, "post", unreachable)
    monkeypatch.setattr(settings, "database_url", "postgresql://nobody@127.0.0.1:1/nothing")
    monkeypatch.setattr(gate, "check", lambda request: setattr(
        request.state, "caller", reference.ANYBODY))
    method, path = route.split(" ")
    op, query = PUBLIC["paths"][path][method.lower()], {}
    for given in map(followed, op.get("parameters", [])):
        example = given.get("example", followed(given.get("schema", {})).get("example"))
        if given["in"] == "path":
            path = path.replace("{" + given["name"] + "}", str(1 if example is None else example))
        elif example is not None:
            query[given["name"]] = example
        elif given.get("required"):
            query[given["name"]] = (given["schema"].get("enum") or ["1"])[0]
    body = followed(op.get("requestBody", {})).get("content", {}).get("application/json")
    sent = {"json": body["example"]} if body else {}
    answer = client.request(method, path, params=query, **sent)
    assert answer.status_code not in (405, 415, 422), answer.text
    assert answer.status_code != 400 or not body, answer.text


def test_an_unexpected_failure_gives_an_id_and_no_details(monkeypatch):
    def broken():
        raise RuntimeError("a private detail")

    monkeypatch.setattr(health, "current", broken)
    answer = client.get("/health")
    assert answer.status_code == 500
    assert answer.json() == {"status": "error", "message": "Internal server error",
                             "request_id": answer.headers["X-Request-Id"]}
