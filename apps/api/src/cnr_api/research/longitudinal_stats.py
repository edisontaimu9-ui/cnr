"""longitudinalStats.js: descriptive statistics for follow-up data."""

import math
from functools import lru_cache

from cnr_api.research.intervals import mean, sd, t_quantile, total


def quantile(values, p):
    """Linear interpolation between order statistics (R type 7)."""
    ordered = sorted(values)
    if not ordered:
        return None
    h = (len(ordered) - 1) * p
    low, high = math.floor(h), math.ceil(h)
    return ordered[low] + (h - low) * (ordered[high] - ordered[low])


def median(values):
    return quantile(values, 0.5)


@lru_cache(maxsize=4096)
def t975(df):
    return t_quantile(0.975, df)


def mean_summary(values):
    n = len(values)
    if n < 2:
        return {"n": n, "mean": mean(values), "sd": None, "se": None, "ci95": None}
    m, s = mean(values), sd(values)
    se = s / math.sqrt(n)
    t = t975(n - 1)
    return {"n": n, "mean": m, "sd": s, "se": se, "ci95": [m - t * se, m + t * se]}


def ols(xs, ys):
    """Least-squares line. The slope has an interval from 3 points."""
    n = len(xs)
    if n < 2:
        return None
    mx, my = total(xs) / n, total(ys) / n
    sxx = total((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return None
    sxy = total((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True))
    syy = total((y - my) ** 2 for y in ys)
    slope = sxy / sxx
    out = {"slope": slope, "se": None, "ci95": None,
           "r2": None if syy == 0 else (sxy * sxy) / (sxx * syy)}
    if n >= 3:
        se = math.sqrt(max(0, syy - slope * sxy) / (n - 2) / sxx)
        t = t975(n - 2)
        out["se"] = se
        out["ci95"] = [slope - t * se, slope + t * se]
    return out


def welch_difference(a, b):
    """Difference in means (a - b) with a Welch 95% interval. Needs 2+ per group."""
    if len(a) < 2 or len(b) < 2:
        return None
    va, vb = sd(a) ** 2 / len(a), sd(b) ** 2 / len(b)
    se = math.sqrt(va + vb)
    diff = mean(a) - mean(b)
    if se == 0:
        return {"difference": diff, "se": 0, "df": None, "ci95": [diff, diff]}
    df = (va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1))
    t = t_quantile(0.975, df)
    return {"difference": diff, "se": se, "df": df, "ci95": [diff - t * se, diff + t * se]}
