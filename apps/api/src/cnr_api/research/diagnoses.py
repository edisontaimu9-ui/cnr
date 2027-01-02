"""Free text, ICD-10 and NCP codes mapped to a fixed concept list, never guessed."""

import re

from cnr_api.careplan.pes import DEFAULT_EDITION, renumbered
from cnr_api.research import variables as v
from cnr_api.research.reference import CONCEPTS

MAX_PER_RECORD = 20
BY_KEY = {c["key"]: c for c in CONCEPTS}
PATTERNS = {c["key"]: re.compile(c["re"], re.ASCII) for c in CONCEPTS}
ICD_PREFIXES = sorted(((p, c["key"]) for c in CONCEPTS for p in c["icd10"]),
                      key=lambda pair: -len(pair[0]))
NEGATION = re.compile(
    r"\b(?:no|not|non|without|negative|nil|absent|denies|excluded|ruled out|rule out|resolved"
    r"|history of|hx of|suspected|possible|probable|query|r/o)\b|\?", re.ASCII)
ICD = re.compile(r"[A-TV-Z][0-9]{2}(?:\.[0-9]{1,4})?")
NCP = re.compile(r"N[IBC]-[0-9]+(?:\.[0-9]+){0,3}")


def _flag(code, message, **extra):
    return {"variable": "diagnosis", "code": code, "message": message, **extra}


def _is_code(text):
    upper = text.strip().upper()
    return bool(ICD.fullmatch(upper) or NCP.fullmatch(upper))


def _ref(code, terms):
    return {"code": code, "term": ((terms or {}).get(code) or {}).get("term")}


def one(item, terms):
    given_text, given_code = item.get("text"), item.get("code")
    text = None if given_text is None else v.clip(given_text)
    code = None if given_code is None else re.sub(r"\s+", "", v.clip(given_code).upper())
    out = {"input": code if text is None else text, "status": "unmapped", "concept": None,
           "flags": []}

    def mapped(key, by):
        c = BY_KEY[key]
        return out | {"status": "mapped", "matched_by": by, "concept": key, "label": c["label"],
                      "category": c["category"], "icd10": c["icd10"],
                      "ncp_candidates": [_ref(x, terms) for x in c["ncp"]]}

    if code:
        if NCP.fullmatch(code):
            if terms is not None and code not in terms:
                return out | {"status": "invalid_code", "code": code, "flags": [_flag(
                    "unknown_ncp_code", renumbered(code) or
                    f"{code} is not in the NCP diagnostic terminology ({DEFAULT_EDITION} edition).")]}
            return out | {"status": "mapped", "matched_by": "ncp_code", "code": code,
                          "ncp": _ref(code, terms),
                          "concepts_listing_this_code": [
                              c["key"] for c in CONCEPTS if code in c["ncp"]]}
        if ICD.fullmatch(code):
            hit = next((key for p, key in ICD_PREFIXES if code.startswith(p)), None)
            if hit:
                return mapped(hit, "icd10") | {"code": code}
            return out | {"code": code, "icd10_input": code, "flags": [_flag(
                "icd10_not_in_concept_list",
                f"{code} is not one of the ICD-10 codes this engine maps; it is kept as given.",
                severity="info")]}
        if not text:
            return out | {"status": "invalid_code", "code": code, "flags": [_flag(
                "unrecognised_code", f"'{code}' is neither an ICD-10 code (for example E43) nor "
                "an NCP code (for example NC-4.1).")]}
    if not text:
        return out | {"flags": [_flag("empty_diagnosis", "No text or code was given.")]}

    norm = " ".join(re.sub(r"[^a-z0-9/&?]+", " ", text.lower()).split())
    hits = [c for c in CONCEPTS if PATTERNS[c["key"]].search(norm)]
    suppressed = {key for c in hits for key in c.get("suppress", [])}
    keys = [c["key"] for c in hits if c["key"] not in suppressed]
    if not keys:
        return out
    if NEGATION.search(text.lower()):
        return out | {"status": "review", "candidates": keys, "flags": [_flag(
            "possible_negation_or_uncertainty",
            f"'{text}' contains negation or uncertainty wording, so it was not mapped. "
            "Review it.")]}
    if len(keys) > 1:
        return out | {"status": "review", "candidates": keys, "flags": [_flag(
            "several_conditions", f"'{text}' names more than one condition. Separate them with "
            "';' or send an array.")]}
    return mapped(keys[0], "text")


def _described(x):
    names = ("text", "label", "display", "description")
    text = next((x[n] for n in names if x.get(n) is not None), None)
    return {"text": text, "code": x.get("code")}


def _item(x):
    if isinstance(x, str):
        return {"code": x} if _is_code(x) else {"text": x}
    return _described(x) if isinstance(x, dict) else {"text": None}


def normalise(raw, terms):
    if isinstance(raw, str):
        items = [_item(s.strip()) for s in re.split(r"[;|\n]", raw) if s.strip()]
    elif isinstance(raw, list):
        items = [_item(x) for x in raw]
    else:
        items = [_described(raw)] if isinstance(raw, dict) else []
    flags = []
    if len(items) > MAX_PER_RECORD:
        flags.append(_flag("too_many_diagnoses",
                           f"Only the first {MAX_PER_RECORD} diagnoses were read."))
        items = items[:MAX_PER_RECORD]
    return [one(i, terms) for i in items], flags
