"""How a tool's answer is written, ported from toolResult.ts."""

import json

MOST = 30_000  # characters, so that one answer cannot fill an assistant's memory
CUT = "Result was too large and was cut to fit."
MISSING = object()  # undefined in the JavaScript: the name is left out


class Refused(Exception):
    """Said to the assistant as the tool's error."""


def known(**values):
    return {name: value for name, value in values.items() if value is not MISSING}


def javascript(value):
    """A number or true/false as JavaScript writes it in text: 5, not 5.0."""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(int(value)) if isinstance(value, float) and value == int(value) else str(value)


def written(value):
    return json.dumps(value, indent=2, ensure_ascii=False)


def capped(data, meta=None, limit=MOST):
    """The answer as text. If it is too long, its longest list is cut and that is said."""
    def build(value, extra=None):
        if meta is None and extra is None:
            return written(value)
        return written({**(meta or {}), **(extra or {}), "data": value})

    full = build(data)
    if len(full) <= limit:
        return full
    field, items = None, data if isinstance(data, list) else None
    if isinstance(data, dict):
        for name, value in data.items():
            if isinstance(value, list) and (items is None or len(value) > len(items)):
                field, items = name, value
    if items is None or len(items) < 2:
        return written({"truncated": {"note": f"{CUT} Narrow the query to see more.",
                                      "originalChars": len(full)},
                        "preview": full[:max(0, limit - 300)]})

    def first(count):
        kept = items[:count]
        note = {"field": field} if field else {}
        note |= {"returned": count, "total": len(items),
                 "note": f"{CUT} Narrow the query or lower the limit to see more."}
        return build(kept if field is None else {**data, field: kept}, {"truncated": note})

    low, high = 0, len(items) - 1
    while low < high:
        middle = (low + high + 1) // 2
        low, high = (middle, high) if len(first(middle)) <= limit else (low, middle - 1)
    return first(low)


def with_source(payload):
    """A disclaimer and citation stand beside the data, where these tools have always had them."""
    if isinstance(payload, dict) and ("disclaimer" in payload or "citation" in payload):
        meta = {name: payload[name] for name in ("disclaimer", "citation") if name in payload}
        return capped({k: v for k, v in payload.items() if k not in meta}, meta)
    return capped(payload)
