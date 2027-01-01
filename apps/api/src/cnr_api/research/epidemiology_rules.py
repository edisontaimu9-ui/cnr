"""The yes/no rules on a column (binaryRule of epidemiology.js)."""

import json
import math

from cnr_api.research import intervals, quality

RULE_KEYS = ("positive", "below", "at_or_below", "above", "at_or_above", "between")
TRUE_WORDS = {"true", "yes", "y", "1", "positive", "case", "exposed", "present"}
FALSE_WORDS = {"false", "no", "n", "0", "negative", "control", "unexposed", "absent"}
SCALAR = (str, int, float, bool)
TESTS = {
    "below": ("< {}", lambda x, v: x < v),
    "at_or_below": ("<= {}", lambda x, v: x <= v),
    "above": ("> {}", lambda x, v: x > v),
    "at_or_above": (">= {}", lambda x, v: x >= v),
}


def stringify(value):
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def norm(value):
    return quality.text(value).strip().lower()


class Rule:
    """code(record) -> 1, 0, None (missing) or "bad"."""

    def __init__(self, variable, text, decide, codes):
        self.variable, self.text, self.decide, self.codes = variable, text, decide, codes
        self.seen_negative = {}

    def code(self, record):
        value = record.get(self.variable)
        if intervals.missing(value, self.codes):
            return None
        return self.decide(value, self)


def yes_no(value, rule):
    if isinstance(value, str):
        word = norm(value)
        return 1 if word in TRUE_WORDS else 0 if word in FALSE_WORDS else "bad"
    return int(value) if isinstance(value, (int, float)) and value in (0, 1) else "bad"


def binary_rule(spec, path, codes):
    if not isinstance(spec, dict):
        raise quality.Refused(f"{path} must be an object: {{ variable, positive? | below? | "
                              "at_or_below? | above? | at_or_above? | between? }")
    if not isinstance(spec.get("variable"), str) or not spec["variable"].strip():
        raise quality.Refused(f"{path}.variable is required (a column name)")
    given = [k for k in RULE_KEYS if not quality.absent(spec.get(k))]
    if len(given) > 1:
        raise quality.Refused(f"{path}: send only one of {', '.join(RULE_KEYS)}")
    variable = spec["variable"].strip()
    if not given:
        return Rule(variable, f"{variable}: yes/no, true/false or 1/0", yes_no, codes)
    kind = given[0]
    value = spec[kind]
    if kind == "positive":
        return listed_rule(spec, path, variable, codes)
    if kind == "between":
        if not (isinstance(value, list) and len(value) == 2 and all(map(quality.is_num, value))
                and value[0] < value[1]):
            raise quality.Refused(f"{path}.between must be [low, high] with low < high (low is "
                                  "included, high is not)")
        words = f">= {quality.text(value[0])} and < {quality.text(value[1])}"

        def test(x):
            return value[0] <= x < value[1]
    else:
        if not quality.is_num(value):
            raise quality.Refused(f"{path}.{kind} must be a number")
        form, compare = TESTS[kind]
        words = form.format(quality.text(value))

        def test(x):
            return compare(x, value)

    def decide(found, rule):
        x = intervals.to_number(found)
        return int(test(x)) if math.isfinite(x) else "bad"

    return Rule(variable, f"{variable} {words}", decide, codes)


def listed_rule(spec, path, variable, codes):
    positive = spec["positive"] if isinstance(spec["positive"], list) else [spec["positive"]]
    if not (0 < len(positive) <= 50 and all(isinstance(x, SCALAR) for x in positive)):
        raise quality.Refused(f"{path}.positive must be a value or a list of up to 50 values")
    yes, no = {norm(x) for x in positive}, None
    if not quality.absent(spec.get("negative")):
        listed = spec["negative"] if isinstance(spec["negative"], list) else [spec["negative"]]
        if not all(isinstance(x, SCALAR) for x in listed):
            raise quality.Refused(f"{path}.negative must be a value or a list of values")
        no = dict.fromkeys(norm(x) for x in listed)
        if yes & set(no):
            raise quality.Refused(f"{path}: a value cannot be both positive and negative")
    words = " or ".join(stringify(x) for x in positive)
    tail = f"; negative: {', '.join(no)}" if no is not None else (
        "; every other recorded value is negative")

    def decide(value, rule):
        word = norm(value)
        if word in yes:
            return 1
        if no is not None:
            return 0 if word in no else "bad"
        if len(rule.seen_negative) < 12 or word in rule.seen_negative:
            rule.seen_negative[word] = rule.seen_negative.get(word, 0) + 1
        return 0

    return Rule(variable, f"{variable} is {words}{tail}", decide, codes)
