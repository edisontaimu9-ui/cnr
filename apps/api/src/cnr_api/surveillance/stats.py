"""The tests behind hotspots, alerts and trends, ported from surveillance.js."""

import math


def normal_cdf(z):
    x = abs(z / math.sqrt(2))
    t = 1 / (1 + 0.3275911 * x)
    y = 1 - ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t
             + 0.254829592) * t * math.exp(-x * x)
    return 0.5 * (1 + (y if z >= 0 else -y))


def wilson(k, n, z=1.96):
    """(low, high) of the 95% interval, as proportions."""
    p, z2 = k / n, z * z
    d = 1 + z2 / n
    centre = (p + z2 / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / d
    return max(0, centre - half), min(1, centre + half)


def binomial_upper_tail(k, n, p0):
    """The chance of k or more out of n when the true rate is p0."""
    if k <= 0 or p0 >= 1:
        return 1
    if k > n or p0 <= 0:
        return 0
    mean = n * p0
    if k <= mean:  # not above what is expected, so an approximation is enough
        return 1 - normal_cdf((k - 0.5 - mean) / math.sqrt(mean * (1 - p0)))
    term = math.exp(math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)
                    + k * math.log(p0) + (n - k) * math.log(1 - p0))
    total, odds = term, p0 / (1 - p0)
    for i in range(k, n):
        term *= (n - i) / (i + 1) * odds
        total += term
        if term < 1e-17 * total:
            break
    return min(1, total)


def two_proportions(k1, n1, k2, n2):
    """One-sided p-value that the first rate is higher than the second."""
    pooled = (k1 + k2) / (n1 + n2)
    error = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    return 1 - normal_cdf((k1 / n1 - k2 / n2) / error) if error else 1


def adjusted(ps):
    """Benjamini-Hochberg q-values, in the same order."""
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    out, lowest = [1] * len(ps), 1
    for rank in range(len(ps), 0, -1):
        i = order[rank - 1]
        lowest = min(lowest, ps[i] * len(ps) / rank)
        out[i] = min(1, lowest)
    return out


def trend(points):
    """(z, p) of the Cochran-Armitage test. `points` is [(x, cases, n)]."""
    people, cases = sum(n for _, _, n in points), sum(k for _, k, _ in points)
    if len(points) < 2 or cases in (0, people):
        return 0, 1
    rate = cases / people
    sx = sum(n * x for x, _, n in points)
    sxx = sum(n * x * x for x, _, n in points)
    spread = rate * (1 - rate) * (sxx - sx * sx / people)
    if spread <= 0:
        return 0, 1
    z = sum(x * (k - n * rate) for x, k, n in points) / math.sqrt(spread)
    return z, 2 * (1 - normal_cdf(abs(z)))


def slope(points):
    """Change in percentage points per month, weighted by how many were screened."""
    people = sum(n for _, _, n in points)
    mid = sum(n * x for x, _, n in points) / people
    level = sum(100 * k for _, k, _ in points) / people
    across = sum(n * (x - mid) ** 2 for x, _, n in points)
    return sum(n * (x - mid) * (k / n * 100 - level) for x, k, n in points) / across \
        if across else 0
