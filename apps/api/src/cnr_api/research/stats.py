"""The chi-square and binomial tests of epidemiologyStats.js that the quality audit needs."""

import math

LANCZOS = (0.99999999999980993, 676.5203681218851, -1259.1392167224028, 771.32342877765313,
           -176.61502916214059, 12.507343278686905, -0.13857109526572012,
           9.9843695780195716e-6, 1.5056327351493116e-7)
TINY = 1e-300


def ln_gamma(x):
    if x < 0.5:
        return math.log(math.pi / math.sin(math.pi * x)) - ln_gamma(1 - x)
    z = x - 1
    a = LANCZOS[0]
    t = z + 7.5
    for i in range(1, 9):
        a += LANCZOS[i] / (z + i)
    return 0.5 * math.log(2 * math.pi) + (z + 0.5) * math.log(t) - t + math.log(a)


def gamma_p(a, x):
    """Regularised lower incomplete gamma."""
    if not x > 0:
        return 0
    if x >= a + 1:
        return 1 - gamma_q(a, x)
    ap, total = a, 1 / a
    term = total
    for _ in range(1000):
        ap += 1
        term *= x / ap
        total += term
        if abs(term) < abs(total) * 1e-16:
            break
    return total * math.exp(-x + a * math.log(x) - ln_gamma(a))


def gamma_q(a, x):
    """Regularised upper incomplete gamma."""
    if not x > 0:
        return 1
    if x < a + 1:
        return 1 - gamma_p(a, x)
    b = x + 1 - a
    c = 1 / TINY
    d = 1 / b
    h = d
    for i in range(1, 1000):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        if abs(d) < TINY:
            d = TINY
        c = b + an / c
        if abs(c) < TINY:
            c = TINY
        d = 1 / d
        step = d * c
        h *= step
        if abs(step - 1) < 1e-16:
            break
    return math.exp(-x + a * math.log(x) - ln_gamma(a)) * h


def chi2_sf(x, df):
    return 1 if x <= 0 else gamma_q(df / 2, x / 2)


def binomial_two_sided(k, n, p0):
    """Exact test: the sum of outcomes no more likely than the observed one."""
    if not (n > 0 and 0 < p0 < 1):
        return None

    def ln_pmf(x):
        return (ln_gamma(n + 1) - ln_gamma(x + 1) - ln_gamma(n - x + 1)
                + x * math.log(p0) + (n - x) * math.log(1 - p0))

    observed = ln_pmf(k)
    total = 0
    for x in range(n + 1):
        value = ln_pmf(x)
        if value <= observed + 1e-9:
            total += math.exp(value)
    return min(1, total)
