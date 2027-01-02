"""Nutrition diagnosis (PES) rules, ported from chakudya-api src/pesRules.js. Pure: no I/O.

A medical condition is never used as a cause by itself, every sign says whether it is
confirmed, codes are checked against the terminology edition, and duplicates are merged.
tests/fixtures/pes.json holds the answers the JavaScript gives.
"""

import re

DEFAULT_EDITION = "2020"
TERM_CODE = re.compile(r"N[ICB]-\d{1,2}(?:\.\d{1,2}){1,3}", re.IGNORECASE | re.ASCII)
# 2006 codes that are not in 2020, and what each is now. Others kept their code but changed what it
# means (NI-5.2 was malnutrition and is inadequate protein energy intake), so those can't be caught.
RENUMBERED = {
    "NI-5.5": "NI-5.4", "NI-51.1": "NI-5.5.1", "NI-51.2": "NI-5.5.2", "NI-51.3": "NI-5.5.3",
    "NI-52.1": "NI-5.6.1", "NI-52.2": "NI-5.6.2", "NI-52.3": "NI-5.7.1", "NI-53.1": "NI-5.8.1",
    "NI-53.2": "NI-5.8.2", "NI-53.3": "NI-5.8.3", "NI-53.4": "NI-5.8.4", "NI-53.5": "NI-5.8.5",
    "NI-53.6": "NI-5.8.6", "NI-54.1": "NI-5.9.1", "NI-54.2": "NI-5.9.2", "NI-55.1": "NI-5.10.1",
    "NI-55.2": "NI-5.10.2",
}
NO_ETIOLOGY_TEXT = "cause not stated (to be confirmed by the dietitian)"
ETIOLOGY_STATUS = ("confirmed", "suspected")
INTAKE_ETIOLOGY_CODES = {"NI-1.2", "NI-5.6.1"}
# Appetite is deliberately absent: it is cited as evidence, so as a cause it would be circular.
INTAKE_LIMITING = re.compile(
    r"nausea|vomit|dysphag|swallow|mouth|diarrh|pain|taste|full quickly|early satiety|constipat",
    re.IGNORECASE,
)
PREFIX_DOMAIN = {"NI": "intake", "NC": "clinical", "NB": "behavioral-environmental"}
SEVERITY_RANK = {"mild": 1, "moderate": 2, "severe": 3}


def _norm(text):
    return re.sub(r"\s+", " ", str(text).lower()).strip()


def _unique(items):
    return list(dict.fromkeys(items))


def _bad(error):
    return {"ok": False, "error": error}


def renumbered(code):
    """What to say of a code from the 2006 edition, or None."""
    now = RENUMBERED.get(code)
    return now and (f"{code} is from the 2006 edition of the NCP terminology. In the "
                    f"{DEFAULT_EDITION} edition it is {now}.")


def row_edition(row):
    edition = (row or {}).get("edition")
    if isinstance(edition, str) and edition.strip():
        return edition.strip()
    return DEFAULT_EDITION


def parse_etiologies(raw, conditions=()):
    """Validate clinical.etiologies. Call only when the caller sent the field."""
    if not isinstance(raw, list) or len(raw) > 20:
        return _bad(
            "'clinical.etiologies' must be a list of up to 20 "
            "{diagnosis, text, status?, basis?, condition?}"
        )
    out = []
    for index, item in enumerate(raw):
        at = f"clinical.etiologies[{index}]"
        if not isinstance(item, dict):
            return _bad(f"'{at}' must be an object {{diagnosis, text, status?, basis?, condition?}}")
        given = item.get("diagnosis")
        codes = [
            c.strip().upper() if isinstance(c, str) else c
            for c in (given if isinstance(given, list) else [given])
        ]
        if not 1 <= len(codes) <= 10 or any(
            not isinstance(c, str) or not TERM_CODE.fullmatch(c) for c in codes
        ):
            return _bad(
                f"'{at}.diagnosis' must be an NCP code such as NC-3.2 (or a list of them): "
                "an etiology is always tied to the diagnosis it explains"
            )
        old = next(filter(None, map(renumbered, codes)), None)
        if old:
            return _bad(f"'{at}.diagnosis': {old}")
        text = item.get("text")
        text = text.strip()[:120] if isinstance(text, str) else ""
        if not text:
            return _bad(f"'{at}.text' is required (the \"related to\" wording)")
        status = str(item["status"]).lower() if "status" in item else "suspected"
        if status not in ETIOLOGY_STATUS:
            return _bad(f"'{at}.status' must be one of: {', '.join(ETIOLOGY_STATUS)}")
        condition = None
        if "condition" in item:
            wanted = item["condition"].strip() if isinstance(item["condition"], str) else ""
            condition = next((x for x in conditions if _norm(x) == _norm(wanted)), None)
            if not condition:
                return _bad(f"'{at}.condition' must match one of clinical.conditions")
        basis = item.get("basis")
        basis = basis.strip()[:160] if isinstance(basis, str) and basis.strip() else None
        out.append(
            {"codes": _unique(codes), "text": text, "status": status, "basis": basis,
             "condition": condition}
        )
    return {"ok": True, "data": out}


def resolve_etiology(code, etiologies=(), symptoms=(), conditions=()):
    """The "related to" part: clinician confirmed, then suspected, then intake symptoms."""
    # NC-4.1 also explains NC-4.1.2.1, which is one kind of it
    mine = [e for e in etiologies
            if any(code == c or code.startswith(f"{c}.") for c in e["codes"])]
    confirmed = [e for e in mine if e["status"] == "confirmed"]
    suspected = [e for e in mine if e["status"] == "suspected"]
    suspected_text = "; ".join(e["text"] for e in suspected)

    def from_clinician(status, text, chosen, pending):
        return {
            "status": status,
            "text": text,
            "source": "clinician (clinical.etiologies)",
            "basis": [e["basis"] for e in chosen if e["basis"]],
            "linked_conditions": _unique(e["condition"] for e in chosen if e["condition"]),
            "pending": pending,
        }

    if confirmed:
        text = "; ".join(e["text"] for e in confirmed)
        if suspected:
            text += f"; possibly {suspected_text}"
        return from_clinician("confirmed", text, confirmed, [e["text"] for e in suspected])
    if suspected:
        text = f"{suspected_text} (suspected, to be confirmed)"
        return from_clinician("provisional", text, suspected, [])
    empty = {"basis": [], "linked_conditions": [], "pending": []}
    if code in INTAKE_ETIOLOGY_CODES:
        found = [s for s in symptoms if INTAKE_LIMITING.search(s)]
        if found:
            return {
                "status": "provisional",
                "text": f"{'; '.join(_unique(found))} (reported, to be confirmed)",
                "source": "clinical history (reported, not measured)",
                **empty,
            }
    result = {"status": "not_established", "text": NO_ETIOLOGY_TEXT, "source": None, **empty}
    if conditions:
        result["note"] = (
            f"Medical condition(s) supplied ({'; '.join(conditions)}) are context only and were "
            "not used as the cause. Link one with clinical.etiologies if the dietitian confirms it."
        )
    return result


def sign(text, key, source, basis, provisional=None):
    """One finding. `provisional` says why it leans on an assumption; empty means confirmed."""
    result = {"text": text, "key": key, "source": source, "basis": basis,
              "confirmed": not provisional}
    if provisional:
        result["provisional_reason"] = provisional
    return result


def domain_of_code(code):
    return PREFIX_DOMAIN.get(str(code)[:2].upper(), "behavioral-environmental")


def check_term(code, specify, terms=None, terms_error=None, edition=DEFAULT_EDITION):
    if terms_error or terms is None:
        return {"ok": True, "validated": False}
    row = terms.get(code)

    def refuse(kind, message):
        return {"ok": False, "issue": {"code": code, "kind": kind,
                                       "message": f"{message} The diagnosis was not generated."}}

    if not row and code in RENUMBERED:
        return refuse("unknown_code", renumbered(code))
    if not row:
        return refuse(
            "unknown_code",
            f"{code} is not in the NCP diagnostic terminology loaded for this Worker.",
        )
    got = row_edition(row)
    if got != edition:
        return refuse(
            "edition_mismatch",
            f"{code} is stored as edition {got}, but this Worker is configured for edition "
            f"{edition}.",
        )
    domain = domain_of_code(code)
    if row.get("domain") and row["domain"] != domain:
        return refuse(
            "domain_mismatch",
            f"{code} is a {row['domain']} term but its prefix says {domain}.",
        )
    if row.get("specify_required") and not specify:
        return refuse(
            "specify_missing",
            f"{code} \"{row.get('term')}\" is a \"(specify)\" term and no specific nutrient or "
            "analyte was available.",
        )
    return {"ok": True, "validated": True, "row": row}


def _dedupe_signs(signs):
    seen = {}
    for item in signs:
        seen.setdefault(_norm(item["text"]), item)
    return list(seen.values())


def consolidate(candidates, order):
    """Drop unsupported, merge same codes, suppress redundant and contradicting ones."""

    def rank(code):
        return order.index(code) if code in order else len(order)

    unsupported, merged, by_code = [], [], {}
    for candidate in candidates:
        signs = _dedupe_signs(candidate.get("signs") or [])
        code = candidate["code"]
        if not signs:
            unsupported.append({"code": code, "reason": "no supported finding behind it"})
            continue
        previous = by_code.get(code)
        if previous is None:
            by_code[code] = {**candidate, "signs": signs}
            continue
        merged.append(code)
        previous["signs"] = _dedupe_signs(previous["signs"] + signs)
        severity = candidate.get("severity")
        if SEVERITY_RANK.get(severity, 0) > SEVERITY_RANK.get(previous.get("severity"), 0):
            previous["severity"] = severity
        if candidate.get("specify"):
            old = previous["specify"].split(", ") if previous.get("specify") else []
            previous["specify"] = ", ".join(_unique(old + candidate["specify"].split(", ")))

    kept, suppressed, covered = [], [], {}
    for candidate in sorted(by_code.values(), key=lambda c: rank(c["code"])):
        keys = [s["key"] for s in candidate["signs"] if s["key"]]
        if keys and len(keys) == len(candidate["signs"]) and all(k in covered for k in keys):
            suppressed.append({
                "code": candidate["code"],
                "reason": f"redundant: its findings ({', '.join(_unique(keys))}) are already the "
                f"evidence for {', '.join(_unique(covered[k] for k in keys))}",
            })
            continue
        for key in keys:
            covered.setdefault(key, candidate["code"])
        kept.append(candidate)

    # Underweight and overweight cannot both describe one weight status.
    codes = {c["code"] for c in kept}
    result = []
    for candidate in kept:
        clash = {"NC-3.1": "NC-3.3", "NC-3.3": "NC-3.1"}.get(candidate["code"])
        if clash in codes and rank(clash) < rank(candidate["code"]):
            suppressed.append({
                "code": candidate["code"],
                "reason": f"contradicts {clash}: one weight status cannot be both underweight "
                "and overweight",
            })
            continue
        result.append(candidate)
    return {"kept": result, "suppressed": suppressed, "merged": _unique(merged),
            "unsupported": unsupported}


def pes_text(problem, etiology_text, signs):
    """Confirmed signs lead; provisional ones follow and are labelled."""
    confirmed = "; ".join(s["text"] for s in signs if s["confirmed"])
    provisional = "; ".join(s["text"] for s in signs if not s["confirmed"])
    if confirmed and provisional:
        evidence = f"{confirmed} [provisional, to be confirmed: {provisional}]"
    else:
        evidence = confirmed or f"[provisional, to be confirmed: {provisional}]"
    return f"{problem} related to {etiology_text} as evidenced by {evidence}."
