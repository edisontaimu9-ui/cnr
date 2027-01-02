import hashlib
import json
from pathlib import Path

import psycopg
from conftest import REAL_CHECK
from edition import in_2020
from fastapi.testclient import TestClient

from cnr_api.auth import gate
from cnr_api.core.config import settings
from cnr_api.fhir import conformance, routes
from cnr_api.main import app

# The old API's own answers, as hashes of the key-sorted JSON.
DATA = in_2020(json.loads((Path(__file__).parent / "fixtures" / "fhir_conformance.json").read_text()))
client = TestClient(app)


def digest(value):
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()


def without_ncp_codes(found):
    """The same definition before $intervene and Goal/$evaluate took NCP codes."""
    for parameter in found.get("parameter", []) if isinstance(found, dict) else []:
        if "part" in parameter:
            parameter["part"] = [p for p in parameter["part"] if p["name"] != "ncpCode"]
        for part in parameter.get("part", []):
            if part["name"] == "measureCode":
                part["documentation"] = part["documentation"].split(" An NCP ")[0]
    return found


def test_definitions_match_the_old_api():
    for key, expected in DATA["hashes"].items():
        kind, _, name = key.partition("/")
        found = (conformance.resource(DATA["base"], kind, name) if name
                 else conformance.capability_statement(DATA["base"]))
        as_it_was = json.dumps(found).replace("2020 edition", "2006 edition").replace(
            "such as NC-4.1 are", "such as NI-5.2 are").replace(", which only admins may read", "")
        assert digest(without_ncp_codes(json.loads(as_it_was))) == expected, key


def test_ncp_code_system_matches_the_old_api():
    rows = [*DATA["rows"], {**DATA["rows"][0], "edition": "1999"}]
    assert conformance.ncp_code_system(DATA["base"], rows, "2020") == {
        **DATA["ncp"], "property": [
            {**DATA["ncp"]["property"][0],
             "description": "intake | clinical | behavioral-environmental | other"},
            *DATA["ncp"]["property"][1:]]}


def test_reads_need_no_key(monkeypatch):
    monkeypatch.setattr(gate, "check", REAL_CHECK)
    monkeypatch.setattr(routes, "load_diagnosis_terms", lambda: DATA["rows"])
    assert client.get("/fhir/metadata").json()["resourceType"] == "CapabilityStatement"
    assert client.get("/fhir/CodeSystem/ncp-step").status_code == 200
    assert client.get("/fhir/StructureDefinition/adime-composition").status_code == 200
    assert client.get("/fhir/OperationDefinition/validate").status_code == 200


def test_every_advertised_definition_resolves():
    statement = client.get("/fhir/metadata").json()
    base = settings.fhir_base_url
    rest = statement["rest"][0]
    links = [o["definition"] for o in rest.get("operation", [])]
    for entry in rest["resource"]:
        links += [o["definition"] for o in entry.get("operation", [])]
        links += entry.get("supportedProfile", [])
    for link in links:
        assert link.startswith(base), link
        assert client.get(link.removeprefix(base)).status_code == 200, link


def test_unknown_names_and_database_failure(monkeypatch):
    for kind in ("CodeSystem", "OperationDefinition", "StructureDefinition"):
        response = client.get(f"/fhir/{kind}/nonsense")
        assert response.status_code == 404
        assert response.json()["resourceType"] == "OperationOutcome"

    def fail():
        raise psycopg.OperationalError

    monkeypatch.setattr(routes, "load_diagnosis_terms", fail)
    assert client.get("/fhir/CodeSystem/ncp-diagnosis").status_code == 500
