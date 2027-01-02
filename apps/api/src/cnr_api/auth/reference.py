"""GET /admin/routes: the routes that an ordinary key can't use, for the admin pages.

What is known about them is in admin_openapi.json. The website's public/openapi.json has the
others. tests/test_reference.py checks both against policy.py, so that a route can't be in the
wrong one.
"""

import json
import re
from functools import cache
from pathlib import Path

from fastapi import APIRouter, Request

from cnr_api.auth import keys, policy
from cnr_api.auth.routes import reply

router = APIRouter()
WRITTEN = Path(__file__).with_name("admin_openapi.json")
OWN = ("auth", "p", "connect", ".well-known")  # for the website's pages and for assistants
ANYBODY = keys.Caller("app", "consumer", 1)


def parts(path):
    return ([p for p in path.split("/") if p] + ["", "", ""])[:3]


def plain(path):
    """The address whatever its parts are called: {id} here can be {key} in the code."""
    return re.sub(r"\{[^}]*\}", "{}", path)


def for_developers(method, path):
    """Whether an ordinary key, or nobody at all, may call this route."""
    resource, param, action = parts(path)
    if policy.is_open(resource, method, param, action):
        return True
    return (policy.route_policy(resource, method, param, action).auth == "key"
            and not (resource == "fhir" and policy.fhir_refusal(method, param, action, ANYBODY)))


@cache
def admin_routes(app):
    """The written ones, and any that nobody has described yet, with what the code says of them."""
    spec = json.loads(WRITTEN.read_text("utf-8"))
    written = {(name, plain(path)) for path, ops in spec["paths"].items() for name in ops}
    for path, methods in app.openapi()["paths"].items():
        resource, param, action = parts(path)
        for name, found in methods.items():
            method = name.upper()
            if (resource in OWN or "{name}" in path or for_developers(method, path)
                    or (name, plain(path)) in written):
                continue
            spec["paths"].setdefault(path, {})[name] = {
                "tags": [f"Not described yet: {resource}"], "summary": found["summary"],
                "description": found.get("description", ""), "responses": {},
                "parameters": found.get("parameters", []),
                "x-rate-limit": policy.route_policy(resource, method, param, action).limit}
    return spec


@router.get("/admin/routes")
def routes(request: Request):
    return reply(admin_routes(request.app))
