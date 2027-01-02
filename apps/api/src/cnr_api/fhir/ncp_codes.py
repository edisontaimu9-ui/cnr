"""NCP codes that a caller sends to $intervene, $monitor and Goal/$evaluate. Pure: no I/O.

`measureCode` may be an assessment or monitoring term, and `ncpCode` says which intervention an activity
or order is. Each is checked against the 2020 edition and gets the term as its display.
"""

from cnr_api.careplan.pes import renumbered
from cnr_api.fhir.growth import Refused
from cnr_api.fhir.screening import _system, _text
from cnr_api.ncp import terms as ncp
from cnr_api.ncp.mapping import MEASUREMENTS

EDITION = "2020"
# What is measured at a visit. Client history is not monitored
MEASURES = tuple(p for p, (steps, _) in ncp.DOMAINS.items() if "monitoring" in steps and p != "EV")
# The part of the request -> what its codes must start with
ACTIVITIES = {"nutritionOrder": ("ND",), "education": ("E",), "counseling": ("C",),
              "coordination": ("RC",), "referral": ("RC",)}
MOST = 200


def normal(code):
    """The code in capitals if it is an NCP code, else None."""
    code = code.strip().upper() if isinstance(code, str) else ""
    return code if ncp.CODE.fullmatch(code) else None


def sent(body):
    """Every NCP code in the request that has to be looked up."""
    found = set()
    for parameter in body.get("parameter") or [] if isinstance(body, dict) else []:
        parts = parameter.get("part") if isinstance(parameter, dict) else None
        parts = [p for p in parts if isinstance(p, dict)] if isinstance(parts, list) else []
        names = {p.get("name") for p in parts}
        for part in parts:
            if part.get("name") == "ncpCode" or (
                    part.get("name") == "measureCode" and "measureSystem" not in names):
                code = normal(next((_text(v) for k, v in part.items() if k.startswith("value")), None))
                if code:
                    found.add(code)
    if len(found) > MOST:
        raise Refused(f"At most {MOST} different NCP codes per request.")
    return found


def problem(code, allowed, terms, label):
    """What is wrong with a code, or None."""
    name = normal(code)
    if not name:
        return f'{label} "{str(code)[:40]}" is not an NCP code. One looks like {allowed[0]}-1.1.'
    old = renumbered(name)
    if old:
        return f"{label}: {old}"
    if ncp.prefix(name) not in allowed:
        return f"{label}: {name} does not belong here. Its code must start with {' or '.join(allowed)}."
    if name not in (terms or {}):
        return f"{label}: {name} is not in the {EDITION} edition of the NCP terminology."
    return None


def coding(base, code, terms, display=None):
    name = normal(code)
    row = (terms or {}).get(name)
    shown = row["term"] if row else display
    return {"system": _system(base, "ncp-terminology"), "version": EDITION, "code": name,
            **({"display": shown} if shown else {})}


def measure(base, code, system, terms, display):
    """The coding of a goal's measure: an NCP term, or the caller's own code as before."""
    if not system and normal(code):
        return coding(base, code, terms, display)
    return {"system": system or _system(base, "ncp-indicator"), "code": code,
            **({"display": display} if display else {})}


def same_measurement(code, items):
    """The other codes under which a follow-up value for an NCP term can arrive."""
    name = normal(code)
    return {c for item, mapped in MEASUREMENTS.items() if mapped == name
            for c in (item, items.get(item, {}).get("loinc")) if c}
