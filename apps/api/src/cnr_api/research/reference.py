"""GET /research/reference. reference.json is the old engine's own output."""

import json
from pathlib import Path

DATA = json.loads((Path(__file__).parent / "reference.json").read_text(encoding="utf-8"))
REFERENCE, CONCEPTS = DATA["reference"], DATA["concepts"]
SECTIONS = ("rules", "units", "diagnoses", "outcomes", "limits")


def reference(section):
    if section:
        return {name: REFERENCE[name] for name in (section, "disclaimer", "source")}
    return REFERENCE
