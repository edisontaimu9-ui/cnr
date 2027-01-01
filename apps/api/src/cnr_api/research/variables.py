"""The research variable registry, unit conversion and reading one value.

Ported from researchEngine.js. variables.json is the old registry written out from the code
itself: every unit is a straight line into the canonical unit (canonical = a * value + b).
"""

import json
import math
import re
from decimal import ROUND_HALF_UP, Context, Decimal
from pathlib import Path

DATA = json.loads((Path(__file__).parent / "variables.json").read_text(encoding="utf-8"))
SOURCE, UNIT_WORDS, SI_UNITS = DATA["source"], DATA["unit_words"], DATA["si_units"]
VARIABLES = {v["name"]: v for v in DATA["variables"]}
MAX_ITEMS, MAX_TEXT = 100, 200
MISSING = {"", "na", "n/a", "nan", "null", "missing", ".", "-", "--"}
NUMERIC = re.compile(
    r"(<=|>=|<|>|≤|≥)?\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*(.*)", re.ASCII | re.DOTALL)


def text_of(value):
    """A value as the old API would have printed it."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer() and abs(value) < 1e21:
        return str(int(value))
    return str(value)


def clip(value):
    return text_of(value).strip()[:MAX_TEXT]


def slug(value):
    return re.sub(r"[^a-z0-9]+", "-", text_of(value).strip().lower()).strip("-")


NAMES = {slug(name): v for v in VARIABLES.values() for name in (v["name"], *v["aliases"])}


def lookup(name):
    return NAMES.get(slug(name))


def show(unit):
    return DATA["display"].get(unit, unit)


def accepted_units(variable):
    return [show(u) for u in variable["units"]]


def resolve_unit(variable, raw):
    """The unit code for a spelling, or None. Units are never guessed."""
    unit = re.sub(r"\s+", "", text_of(raw).strip().lower().replace("µ", "u").replace("μ", "u"))
    unit = unit.replace("mcg", "ug")
    direct = UNIT_WORDS.get(unit)
    for code in (direct, f"{direct}/d" if direct else None, unit):
        if code and code in variable["units"]:
            return code
    return next((u for u in variable["units"] if u.lower() == unit), None)


def into(variable, unit, value):
    a, b = variable["units"][unit]
    return a * value + b


def out_of(variable, unit, value):
    a, b = variable["units"][unit]
    return (value - b) / a


def sig(value, digits=5):
    # Ties round away from zero, as JavaScript's toPrecision does
    context = Context(prec=digits, rounding=ROUND_HALF_UP)
    found = float(context.plus(Decimal(value)))
    return int(found) if found.is_integer() else found


def flag(variable, code, message, **extra):
    return {"variable": variable["name"], "code": code, "message": message, **extra}


def parse_number(given):
    """(value, unit, censored) or None when it is not a number. Decimal commas are not guessed."""
    value, unit = given, None
    if isinstance(given, dict):
        value = given.get("value")
        unit = given.get("unit") if given.get("unit") is not None else given.get("code")
    if isinstance(value, int | float) and not isinstance(value, bool):
        return (value, unit, None) if math.isfinite(value) else None
    if not isinstance(value, str):
        return None
    found = NUMERIC.fullmatch(value.strip())
    if not found or re.match(r"[,\d]", found[3]):
        return None
    censored = {"≤": "<=", "≥": ">="}.get(found[1], found[1])
    number = float(found[2])
    if not math.isfinite(number):
        return None
    return number, unit if unit is not None else (found[3] or None), censored


def is_missing(value):
    if value is None:
        return True
    if isinstance(value, dict) and "value" in value:
        return is_missing(value["value"])
    return isinstance(value, str) and value.strip().lower() in MISSING


def read_quantity(variable, given, unit, target):
    """One quantity in the target unit: {missing} | {invalid, flags} | {cell, flags, ...}."""
    if is_missing(given):
        return {"missing": True, "flags": []}
    parsed = parse_number(given)
    if parsed is None:
        shown = given.get("value") if isinstance(given, dict) else given
        message = (f"'{clip(shown)}' is not a number for {variable['name']}. Decimal commas and "
                   "thousands separators are not guessed.")
        return {"invalid": True, "cell": None, "flags": [flag(variable, "not_numeric", message)]}
    value, own_unit, censored = parsed
    raw_unit = own_unit if own_unit is not None else unit
    code = resolve_unit(variable, raw_unit) if raw_unit else variable["canonical"]
    if not code:
        message = (f"Unit '{clip(raw_unit)}' is not accepted for {variable['name']}. Accepted: "
                   f"{', '.join(accepted_units(variable))}.")
        return {"invalid": True, "cell": None,
                "flags": [flag(variable, "unrecognised_unit", message)]}
    canonical = into(variable, code, value)
    low, high = variable["min"], variable["max"]
    flags = []
    out_of_range = not low <= canonical <= high
    if out_of_range:
        possible = [show(u) for u in variable["units"]
                    if u != code and low <= into(variable, u, value) <= high]
        message = (f"{text_of(sig(value))} {show(code)} is outside the plausible range for "
                   f"{variable['name']} ({text_of(low)} to {text_of(high)} "
                   f"{show(variable['canonical'])}).")
        if possible:
            message += f" It would be plausible in {' or '.join(possible)}. Nothing was changed."
        flags.append(flag(variable, "out_of_range", message,
                          **({"possible_units": possible} if possible else {})))
    if censored:
        flags.append(flag(
            variable, "censored_value", f"Reported as {censored}{text_of(sig(value))}: the number "
            "is used as stated and marked censored.", severity="info"))
    target = target if target in variable["units"] else variable["canonical"]
    cell = {"value": sig(out_of(variable, target, canonical)), "unit": show(target)}
    if code != target:
        cell["original"] = {"value": sig(value), "unit": show(code)}
    if censored:
        cell["censored"] = censored
    return {"cell": cell, "flags": flags, "out_of_range": out_of_range}
