"""One cell of a dataset, and which variable each column holds."""

import math
import re
from datetime import date

from cnr_api.research import variables as v

LARGEST = 1e15  # beyond this the arithmetic overflows
ID_KEYS = {"id", "record-id", "subject-id", "participant-id", "patient-id", "pid"}
NA_TOKENS = {"", "na", "n/a", "nan", "null", "missing", ".", "-", "--"}
TRUE_WORDS = {"true", "t", "yes", "y", "1", "present", "positive", "pos"}
FALSE_WORDS = {"false", "f", "no", "n", "0", "absent", "negative", "neg"}
PREFIXES = sorted(v.NAMES, key=len, reverse=True)
DATE_LAYOUTS = {
    "ymd": (r"([0-9]{4})[/.-]([0-9]{1,2})[/.-]([0-9]{1,2})", (1, 2, 3)),
    "dmy": (r"([0-9]{1,2})[/.-]([0-9]{1,2})[/.-]([0-9]{4})", (3, 2, 1)),
    "mdy": (r"([0-9]{1,2})[/.-]([0-9]{1,2})[/.-]([0-9]{4})", (3, 1, 2)),
}


def is_number(x):
    return isinstance(x, int | float) and not isinstance(x, bool) and math.isfinite(x)


def same_code(code, value):
    if isinstance(value, str):
        return v.text_of(code) == value.strip()
    if not is_number(value):
        return type(code) is type(value) and code == value
    if isinstance(code, str):
        try:
            return float(code) == value
        except ValueError:
            return False
    return is_number(code) and code == value


def is_missing(value, codes):
    if value is None:
        return True
    if isinstance(value, dict) and "value" in value:
        return is_missing(value["value"], codes)
    if isinstance(value, str) and value.strip().lower() in NA_TOKENS:
        return True
    return any(same_code(c, value) for c in codes)


def parse_date(raw, layout):
    s = v.text_of(raw).strip()
    found = re.fullmatch(r"([0-9]{4})-([0-9]{2})-([0-9]{2})(?:[T ].*)?", s)
    order = (1, 2, 3)
    if not found and layout:
        pattern, order = DATE_LAYOUTS[layout]
        found = re.fullmatch(pattern, s)
    if not found:
        return None
    year, month, day = (int(found[i]) for i in order)
    if not 1900 <= year <= 2100:
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def category_key(value):
    return re.sub(r"[\s_]+", "-", v.text_of(value).strip().lower())


def category_map(variable):
    found = {}
    for option in variable["options"]:
        found[category_key(option["code"])] = option["code"]
        found[category_key(option["display"])] = option["code"]
    for code, words in variable.get("synonyms", {}).items():
        found |= {category_key(word): code for word in words}
    return found


def _inner(value):
    return value.get("value") if isinstance(value, dict) else value


def standardise(variable, raw, *, unit=None, unit_source=None, study_unit=None, target=None,
                value_map=None, date_format=None, null_implausible=False, missing_codes=()):
    """{missing} | {invalid} | {cell, value, ...}, each with its flags."""
    name, kind, flags = variable["name"], variable["kind"], []
    if value_map and raw is not None and not isinstance(raw, dict):
        raw = value_map.get(v.text_of(raw).strip().lower(), raw)
    if is_missing(raw, missing_codes):
        return {"missing": True, "flags": flags}

    def bad(code, message, **extra):
        flags.append(v.flag(variable, code, message))
        return {"invalid": True, "flags": flags, **extra}

    def good(value, cell, **extra):
        return {"value": value, "cell": cell, "flags": flags, **extra}

    original = {"original": raw} if isinstance(raw, str) else {}
    if kind == "boolean":
        if isinstance(raw, bool):
            return good(raw, {"value": raw})
        word = category_key(_inner(raw))
        if word in TRUE_WORDS or word in variable.get("trueWords", ()):
            return good(True, {"value": True} | original)
        if word in FALSE_WORDS or word in variable.get("falseWords", ()):
            return good(False, {"value": False} | original)
        return bad("invalid_value", f"'{v.clip(raw)}' is not a yes/no value for {name}. Send "
                   "true/false, yes/no, 1/0, or map your codes in 'columns'.")
    if kind == "category":
        code = category_map(variable).get(category_key(_inner(raw)))
        if not code:
            accepted = ", ".join(o["code"] for o in variable["options"])
            return bad("unrecognised_category", f"'{v.clip(raw)}' is not a recognised {name} "
                       f"value. Accepted: {accepted}. Map your codes with 'value_map' in "
                       "'columns'.")
        return good(code, {"value": code} | (original if raw != code else {}))
    if kind == "date":
        day = parse_date(raw, date_format)
        if not day:
            return bad("invalid_date", f"'{v.clip(raw)}' is not a valid date for {name}. Use "
                       "YYYY-MM-DD, or set 'date_format' (dmy, mdy, ymd) for other layouts; "
                       "day/month order is never guessed.")
        iso, given = day.isoformat(), v.text_of(raw)
        return good(iso, {"value": iso} | ({"original": given} if given != iso else {}), date=day)

    parsed = v.parse_number(raw)
    if parsed is None or abs(parsed[0]) > LARGEST:
        return bad("not_numeric", f"'{v.clip(_inner(raw))}' is not a number for {name}. Decimal "
                   "commas and thousands separators are not guessed.")
    number, own_unit, censored = parsed
    if kind == "integer":
        if own_unit:
            return bad("unexpected_unit", f"{name} is a count and takes no unit.")
        if number != int(number):
            return bad("not_integer", f"{name} must be a whole number.")
        number = int(number)
        if variable["min"] <= number <= variable["max"]:
            return good(number, {"value": number})
        flags.append(v.flag(variable, "out_of_range", f"{number} is outside {variable['min']} to "
                            f"{variable['max']} for {name}."))
        if null_implausible:
            return good(None, {"value": None, "excluded": "out_of_range"}, out_of_range=True)
        return good(number, {"value": number}, out_of_range=True)

    raw_unit = own_unit if own_unit is not None else unit if unit is not None else study_unit
    if own_unit:
        source = "cell"
    elif unit:
        source = unit_source or "column"
    else:
        source = "study_units" if study_unit else "assumed_canonical"
    code = v.resolve_unit(variable, raw_unit) if raw_unit else variable["canonical"]
    if not code:
        return bad("unrecognised_unit", f"Unit '{v.clip(raw_unit)}' is not accepted for {name}. "
                   f"Accepted: {', '.join(v.accepted_units(variable))}.", unit_source=source)
    canonical = v.into(variable, code, number)
    low, high = variable["min"], variable["max"]
    out_of_range = not low <= canonical <= high
    if out_of_range:
        possible = [v.show(u) for u in variable["units"]
                    if u != code and low <= v.into(variable, u, number) <= high]
        message = (f"{v.text_of(v.sig(number))} {v.show(code)} is outside the plausible range "
                   f"for {name} ({v.text_of(low)} to {v.text_of(high)} "
                   f"{v.show(variable['canonical'])}).")
        if possible:
            message += f" It would be plausible in {' or '.join(possible)}. Nothing was changed."
        flags.append(v.flag(variable, "out_of_range", message,
                            **({"possible_units": possible} if possible else {})))
        if null_implausible:
            return {"out_of_range": True, "unit_source": source, "flags": flags,
                    "cell": {"value": None, "excluded": "out_of_range"}}
    if censored:
        flags.append(v.flag(
            variable, "censored_value", f"Reported as {censored}{v.text_of(v.sig(number))}: the "
            "number is used as stated and marked censored.", severity="info"))
    target = target if target in variable["units"] else variable["canonical"]
    cell = {"value": v.sig(v.out_of(variable, target, canonical)), "unit": v.show(target)}
    if code != target:
        cell["original"] = {"value": v.sig(number), "unit": v.show(code)}
    if censored:
        cell["censored"] = censored
    return good(canonical, cell, converted=code != target, out_of_range=out_of_range,
                unit_source=source)


def resolve_column(key, mapping=None):
    mapped = (mapping or {}).get(key)
    if mapped:
        return {"type": "var", "variable": v.VARIABLES[mapped["variable"]],
                "unit": mapped["unit"], "unit_source": "mapping",
                "value_map": mapped["value_map"], "via": "columns"}
    name = v.slug(key)
    if name in ID_KEYS:
        return {"type": "id"}
    hit = v.NAMES.get(name)
    if hit:
        return {"type": "var", "variable": hit, "via": "name" if hit["name"] == name else "alias"}
    for prefix in PREFIXES:
        if not name.startswith(f"{prefix}-") or v.NAMES[prefix]["kind"] != "quantity":
            continue
        variable, rest = v.NAMES[prefix], name[len(prefix) + 1:]
        unit = (v.resolve_unit(variable, rest.replace("-", "/"))
                or v.resolve_unit(variable, rest.replace("-", "")))
        if unit:
            return {"type": "var", "variable": variable, "unit": unit,
                    "unit_source": "column_name", "via": "unit_suffix"}
    return {"type": "unmapped"}
