"""Text exactly as JavaScript writes it, so exported files and their hashes match byte for byte."""

import json
import math
import re

SPACE = ("\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009"
         "\u200a\u2028\u2029\u202f\u205f\u3000\ufeff")
SURROGATE = re.compile("[\ud800-\udfff]")


def trim(text):
    return text.strip(SPACE)


def number(value):
    """Number.prototype.toString for a JSON number."""
    if isinstance(value, int):
        if abs(value) <= 2**53:
            return str(value)
        try:
            value = float(value)
        except OverflowError:
            return "Infinity" if value > 0 else "-Infinity"
    if math.isnan(value):
        return "NaN"
    if math.isinf(value):
        return "Infinity" if value > 0 else "-Infinity"
    if value == 0:
        return "0"
    sign, text = ("-" if value < 0 else ""), repr(abs(value))
    mantissa, _, power = text.partition("e")
    whole, _, part = mantissa.partition(".")
    digits = (whole + part).lstrip("0")
    point = len(whole) + int(power or 0) - (len(whole + part) - len(digits))
    digits = digits.rstrip("0")
    k = len(digits)
    if k <= point <= 21:
        return sign + digits + "0" * (point - k)
    if 0 < point <= 21:
        return f"{sign}{digits[:point]}.{digits[point:]}"
    if -6 < point <= 0:
        return f"{sign}0.{'0' * -point}{digits}"
    head = digits[0] + (f".{digits[1:]}" if k > 1 else "")
    return f"{sign}{head}e{point - 1:+d}"


def string(value):
    """String(value)."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return number(value)
    if isinstance(value, list):
        return ",".join("" if x is None else string(x) for x in value)
    if isinstance(value, dict):
        return "[object Object]"
    return value


def _quoted(text):
    return SURROGATE.sub(lambda m: f"\\u{ord(m.group()):04x}", json.dumps(text, ensure_ascii=False))


def dumps(value, indent=0, sort=False, depth=0):
    """JSON.stringify(value, null, indent); sort=True orders keys as JavaScript's sort does."""
    if isinstance(value, str):
        return _quoted(value)
    if value is None or isinstance(value, bool):
        return "null" if value is None else string(value)
    if isinstance(value, int | float):
        text = number(value)
        return "null" if text.endswith(("Infinity", "NaN")) else text
    pad, end = ("\n" + " " * indent * (depth + 1), "\n" + " " * indent * depth) if indent else (
        "", "")
    if isinstance(value, dict):
        keys = sorted(value, key=lambda k: k.encode("utf-16-be", "surrogatepass")) if sort else value
        gap = ": " if indent else ":"
        items = [_quoted(k) + gap + dumps(value[k], indent, sort, depth + 1) for k in keys]
        left, right = "{", "}"
    else:
        items = [dumps(x, indent, sort, depth + 1) for x in value]
        left, right = "[", "]"
    if not items:
        return left + right
    return left + pad + ("," + pad).join(items) + end + right


def well_formed(text):
    """A lone surrogate becomes U+FFFD, as TextEncoder does."""
    return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
