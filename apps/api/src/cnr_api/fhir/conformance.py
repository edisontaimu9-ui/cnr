"""The FHIR conformance reads: CapabilityStatement, CodeSystem, OperationDefinition and
StructureDefinition.

conformance.json holds the old API's own output (src/fhir.js, src/fhirTerminology.js,
src/fhirGovernance.js) with __BASE__ where the server's address goes. The NCP diagnosis
CodeSystem is built from the database rows, so the terminology is not in this repository.
"""

import json
from pathlib import Path

TEMPLATE = (Path(__file__).parent / "conformance.json").read_text()


def _all(base):
    return json.loads(TEMPLATE.replace("__BASE__", json.dumps(base)[1:-1]))


def capability_statement(base):
    return _all(base)["metadata"]


def resource(base, kind, name):
    """A CodeSystem, OperationDefinition or StructureDefinition, or None."""
    return _all(base)[kind].get(name)


def ncp_code_system(base, rows, edition):
    def prop(code, description, kind):
        return {"code": code, "description": description, "type": kind}

    rows = [row for row in rows if (row.get("edition") or "2020") == edition]
    return {
        "resourceType": "CodeSystem",
        "id": "ncp-diagnosis",
        "url": f"{base}/fhir/CodeSystem/ncp-diagnosis",
        "version": edition,
        "name": "NcpDiagnosisTerminology",
        "title": f"Nutrition Care Process nutrition diagnostic terminology ({edition} edition)",
        "status": "active",
        "date": "2026-10-10",
        "publisher": "Chakudya Nutrition Registry",
        "description": (
            "Nutrition diagnostic terms (Intake NI, Clinical NC, Behavioral-Environmental NB), "
            f"{edition} edition. The terminology belongs to the Academy of Nutrition and "
            "Dietetics; it is served here as reference data for coding PES statements."),
        "caseSensitive": True,
        "content": "complete",
        "count": len(rows),
        "property": [
            prop("domain", "intake | clinical | behavioral-environmental | other", "code"),
            prop("class", "Terminology class name", "string"),
            prop("specify-required", "The term is marked (specify) in the terminology",
                 "boolean"),
            prop("use-with-caution", "The term is marked (use with caution) in the terminology",
                 "boolean"),
        ],
        "concept": [{
            "code": row["code"],
            "display": row["term"],
            "property": [
                {"code": "domain", "valueCode": row["domain"]},
                {"code": "class", "valueString": row["class_name"]},
                {"code": "specify-required", "valueBoolean": bool(row.get("specify_required"))},
                {"code": "use-with-caution", "valueBoolean": bool(row.get("use_with_caution"))},
            ],
        } for row in rows],
    }
