"""Checks a tool's arguments against its JSON Schema, for the few words that ours use."""

import math
import re

KINDS = {"string": str, "boolean": bool, "array": list, "object": dict,
         "number": (int, float), "integer": (int, float)}


class Wrong(ValueError):
    pass


def _is(value, kind):
    if kind in ("number", "integer"):
        return (isinstance(value, int | float) and not isinstance(value, bool)
                and math.isfinite(value)
                and (kind == "number" or value == int(value)))
    return isinstance(value, KINDS[kind])


def checked(value, schema, where="arguments"):
    """The value with defaults filled in and unknown names left out. Raises Wrong."""
    choices = schema.get("anyOf")
    if isinstance(schema.get("type"), list):
        choices = [{**schema, "type": kind} for kind in schema["type"]]
    if choices:
        for choice in choices:
            try:
                return checked(value, choice, where)
            except Wrong as problem:
                last = problem
        raise last
    kind = schema.get("type")
    if kind and not _is(value, kind):
        raise Wrong(f"{where} must be {'an' if kind[0] in 'aoi' else 'a'} {kind}")
    if "enum" in schema and value not in schema["enum"]:
        raise Wrong(f"{where} must be one of: {', '.join(map(str, schema['enum']))}")
    if kind in ("number", "integer"):
        _in_range(value, schema, where)
        return int(value) if value == int(value) else value
    if kind == "string":
        size = len(value)
        if size < schema.get("minLength", 0) or size > schema.get("maxLength", size):
            raise Wrong(f"{where} is too {'short' if size < schema.get('minLength', 0) else 'long'}")
        if "pattern" in schema and not re.search(schema["pattern"], value, re.ASCII):
            raise Wrong(f"{where} is not written as it should be ({schema['pattern']})")
    if kind == "array":
        if not schema.get("minItems", 0) <= len(value) <= schema.get("maxItems", len(value)):
            raise Wrong(f"{where} has too {'few' if len(value) < schema.get('minItems', 0) else 'many'}"
                        " items")
        return [checked(v, schema.get("items", {}), f"{where}[{i}]") for i, v in enumerate(value)]
    if kind == "object" and "properties" in schema:
        return _object(value, schema, where)
    return value


def _in_range(value, schema, where):
    for word, wrong, says in (("minimum", lambda a, b: a < b, "at least"),
                              ("maximum", lambda a, b: a > b, "at most"),
                              ("exclusiveMinimum", lambda a, b: a <= b, "more than"),
                              ("exclusiveMaximum", lambda a, b: a >= b, "less than")):
        if word in schema and wrong(value, schema[word]):
            raise Wrong(f"{where} must be {says} {schema[word]}")


def _object(value, schema, where):
    made, required = {}, schema.get("required", ())
    for name, part in schema["properties"].items():
        given = value.get(name)
        if given is None:  # assistants often send null for what they leave out
            if "default" in part:
                made[name] = part["default"]
            elif name in required:
                raise Wrong(f"{name if where == 'arguments' else f'{where}.{name}'} is required")
            continue
        made[name] = checked(given, part, name if where == "arguments" else f"{where}.{name}")
    return made
