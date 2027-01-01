"""Helpers from epidemiology.js, epidemiologyStats.js and longitudinalStats.js:
means, t quantiles, proportions with intervals, and grouping columns.
"""

import math
from functools import cmp_to_key
from itertools import pairwise

from cnr_api.research import quality
from cnr_api.research.stats import TINY, gamma_p, gamma_q, ln_gamma

MAX_LEVELS = 20
MISSING_WORDS = {"na", "n/a", "nan", "null", "."}


def total(values):
    """Left-to-right addition, as the old API did (sum() rounds floats differently)."""
    result = 0
    for x in values:
        result += x
    return result


def mean(values):
    return total(values) / len(values) if values else None


def sd(values):
    if len(values) < 2:
        return None
    m = mean(values)
    return math.sqrt(total((x - m) ** 2 for x in values) / (len(values) - 1))


def beta_fraction(a, b, x):
    c = 1
    d = 1 - (a + b) * x / (a + 1)
    d = 1 / (TINY if abs(d) < TINY else d)
    h = d
    for m in range(1, 301):
        m2 = 2 * m
        for term in (m * (b - m) * x / ((a + m2 - 1) * (a + m2)),
                     -(a + m) * (a + b + m) * x / ((a + m2) * (a + m2 + 1))):
            d = 1 + term * d
            d = TINY if abs(d) < TINY else d
            c = 1 + term / c
            c = TINY if abs(c) < TINY else c
            d = 1 / d
            delta = d * c
            h *= delta
        if abs(delta - 1) < 1e-14:
            break
    return h


def incomplete_beta(x, a, b):
    if x <= 0:
        return 0
    if x >= 1:
        return 1
    front = math.exp(ln_gamma(a + b) - ln_gamma(a) - ln_gamma(b)
                     + a * math.log(x) + b * math.log(1 - x))
    if x < (a + 1) / (a + b + 2):
        return front * beta_fraction(a, b, x) / a
    return 1 - front * beta_fraction(b, a, 1 - x) / b


def bisect(f, low, high):
    """The root of an increasing function."""
    for _ in range(200):
        mid = (low + high) / 2
        if f(mid) < 0:
            low = mid
        else:
            high = mid
        if high - low < 1e-14 * max(1, abs(high)):
            break
    return (low + high) / 2


def t_cdf(t, df):
    tail = 0.5 * incomplete_beta(df / (df + t * t), df / 2, 0.5)
    return 1 - tail if t >= 0 else tail


def t_quantile(p, df):
    if not (df > 0 and 0 < p < 1):
        return None
    if p == 0.5:
        return 0
    if p < 0.5:
        return -t_quantile(1 - p, df)
    low, high = 0, 1
    while t_cdf(high, df) < p and high < 1e9:
        high *= 2
    for _ in range(200):
        mid = (low + high) / 2
        if t_cdf(mid, df) < p:
            low = mid
        else:
            high = mid
        if high - low < 1e-12 * max(1, high):
            break
    return (low + high) / 2


def normal_quantile(p):
    def cdf(x):
        t = x * x / 2
        return 0.5 + 0.5 * gamma_p(0.5, t) if x >= 0 else 0.5 * gamma_q(0.5, t)

    low, high = -12, 12
    for _ in range(100):
        mid = (low + high) / 2
        if cdf(mid) < p:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def wilson(k, n, z):
    p = k / n
    z2 = z * z
    denom = 1 + z2 / n
    centre = (p + z2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / denom
    return [max(0, centre - half), min(1, centre + half)]


def clopper_pearson(k, n, alpha):
    low = 0 if k <= 0 else bisect(
        lambda x: incomplete_beta(x, k, n - k + 1) - alpha / 2, 0, 1)
    high = 1 if k >= n else bisect(
        lambda x: incomplete_beta(x, k + 1, n - k) - (1 - alpha / 2), 0, 1)
    return [low, high]


def read_options(body):
    """confidence_level, ci_method and design_effect."""
    o = {"level": 0.95, "ci_method": "wilson", "deff": 1, "rate_per": 1000}

    def given(name):
        return not quality.absent(body.get(name))

    if given("confidence_level"):
        n = quality.number(body["confidence_level"])
        if not 0.5 <= n <= 0.999:
            raise quality.Refused("confidence_level must be between 0.5 and 0.999 (default 0.95)")
        o["level"] = n
    if given("ci_method"):
        if body["ci_method"] not in ("wilson", "exact"):
            raise quality.Refused("ci_method must be wilson or exact")
        o["ci_method"] = body["ci_method"]
    if given("design_effect"):
        n = quality.number(body["design_effect"])
        if not 1 <= n <= 20:
            raise quality.Refused("design_effect must be between 1 and 20 "
                                  "(1 = simple random sampling)")
        o["deff"] = n
    if given("rate_per"):
        n = quality.number(body["rate_per"])
        if not 0 < n <= 1e9:
            raise quality.Refused("rate_per must be a positive number "
                                  "(default 1000 person-time units)")
        o["rate_per"] = n
    o["alpha"] = 1 - o["level"]
    o["z"] = normal_quantile(1 - o["alpha"] / 2)
    o["sqrt_deff"] = math.sqrt(o["deff"])
    return o


def pct(x):
    return quality.rnd(x * 100) if quality.is_num(x) else None


def full_proportion(k, n, o):
    """proportion() of epidemiology.js; the design effect shrinks the sample."""
    if not n > 0:
        return {"events": k, "n": n, "proportion": None, "percent": None, "ci_percent": None,
                "ci_method": o["ci_method"]}
    kk, nn = k / o["deff"], n / o["deff"]
    ci = (clopper_pearson(kk, nn, o["alpha"]) if o["ci_method"] == "exact"
          else wilson(kk, nn, o["z"]))
    out = {"events": k, "n": n, "proportion": quality.rnd(k / n, 5), "percent": pct(k / n),
           "ci_percent": [pct(x) for x in ci], "ci_method": o["ci_method"]}
    if n < 30 or min(k, n - k) < 5:
        out["note"] = ("Small denominator or fewer than 5 events or non-events: read the "
                       "interval, not the point estimate")
    return out


def proportion(k, n, o):
    """The shorter {n, cases, percent, ci_percent, note?} of the malnutrition engine."""
    p = full_proportion(k, n, o)
    return {"n": n, "cases": k, "percent": p["percent"], "ci_percent": p["ci_percent"],
            **({"note": p["note"]} if "note" in p else {})}


def compare_levels(a, b):
    """Numbers by value, anything else roughly as JavaScript's localeCompare."""
    x, y = (quality.number(v) if v else math.nan for v in (a, b))
    if not (math.isfinite(x) and math.isfinite(y)):
        x, y = (a.casefold(), a.swapcase()), (b.casefold(), b.swapcase())
    return (x > y) - (x < y)


def sort_levels(levels, order=None):
    if order:
        return [x for x in order if x in levels]
    return sorted(levels, key=cmp_to_key(compare_levels))


def missing(value, codes):
    if value is None:
        return True
    if isinstance(value, str):
        trimmed = value.strip()
        if trimmed == "" or trimmed.lower() in MISSING_WORDS:
            return True
        return any(quality.text(c) == trimmed for c in codes)
    return any(same(c, value) for c in codes)


def same(code, value):
    """JavaScript's === for a missing code against a number or boolean."""
    if isinstance(value, bool) or isinstance(code, bool):
        return code is value
    return isinstance(code, (int, float)) and code == value


def to_number(value):
    if isinstance(value, str):
        return quality.number(value) if value.strip() else math.nan
    return value if quality.is_num(value) else math.nan


def group_rule(spec, path, codes):
    """(variable, name, order or None, level_of(record) -> label, None or "bad")."""
    if isinstance(spec, str):
        spec = {"variable": spec}
    if not (isinstance(spec, dict) and isinstance(spec.get("variable"), str)
            and spec["variable"].strip()):
        raise quality.Refused(f"{path} must be a column name or {{ variable, cutpoints? }}")
    variable = spec["variable"].strip()
    given = spec.get("name")
    name = given.strip()[:60] if isinstance(given, str) and given.strip() else variable
    cuts, order = spec.get("cutpoints"), None
    if not quality.absent(cuts):
        if not (isinstance(cuts, list) and 0 < len(cuts) < MAX_LEVELS
                and all(map(quality.is_num, cuts))
                and all(a < b for a, b in pairwise(cuts))):
            raise quality.Refused(
                f"{path}.cutpoints must be 1 to {MAX_LEVELS - 1} increasing numbers "
                "(a cut-point starts the next band, e.g. [6, 24, 60])")
        order = [f"<{quality.text(cuts[0])}",
                 *(f"{quality.text(a)} to <{quality.text(b)}"
                   for a, b in pairwise(cuts)),
                 f"{quality.text(cuts[-1])}+"]

    def level_of(record):
        value = record.get(variable)
        if missing(value, codes):
            return None
        if order is None:
            if isinstance(value, (dict, list)):
                return "bad"
            return quality.text(value).strip()[:60]
        x = to_number(value)
        if not math.isfinite(x):
            return "bad"
        return order[sum(1 for c in cuts if x >= c)]

    return variable, name, order, level_of
