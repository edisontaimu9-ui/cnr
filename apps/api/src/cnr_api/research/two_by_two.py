"""2x2 tables, Mantel-Haenszel, Woolf and incidence rates, from epidemiology.js."""

import math

from cnr_api.research import intervals, quality
from cnr_api.research.stats import chi2_sf, gamma_p, gamma_q, ln_gamma

# /counts accepts cells up to 1e9; the exact test loops once per possible table
FISHER_MAX_TABLES = 1_000_000

NAMES = {
    "cross_sectional": {"ratio": "prevalence_ratio", "diff": "prevalence_difference",
                        "or": "prevalence_odds_ratio", "risk": "prevalence"},
    "cohort": {"ratio": "risk_ratio", "diff": "risk_difference", "or": "odds_ratio",
               "risk": "risk"},
    "case_control": {"or": "odds_ratio"},
}


def rnd(x, places=4):
    return quality.rnd(x, places) if quality.is_num(x) else None


def exp(x):
    try:
        return math.exp(x)
    except OverflowError:
        return math.inf


def ratio_ci(estimate, se_log, o):
    half = o["z"] * se_log * o["sqrt_deff"]
    return [rnd(exp(math.log(estimate) - half)), rnd(exp(math.log(estimate) + half))]


def chi_p(chi, df, o):
    return rnd(chi2_sf(chi / o["deff"], df), 5)


def fisher_exact(a, b, c, d):
    n1, n0, m1 = a + b, c + d, a + c
    n = n1 + n0
    if 0 in (n, n1, n0, m1) or m1 == n:
        return 1
    low, high = max(0, m1 - n0), min(n1, m1)
    if high - low > FISHER_MAX_TABLES:
        return None

    def ln_c(nn, kk):
        return ln_gamma(nn + 1) - ln_gamma(kk + 1) - ln_gamma(nn - kk + 1)

    denom = ln_c(n, m1)

    def pmf(x):
        return math.exp(ln_c(n1, x) + ln_c(n0, m1 - x) - denom)

    observed = pmf(a)
    p = 0
    for x in range(low, high + 1):
        value = pmf(x)
        if value <= observed * (1 + 1e-7):
            p += value
    return min(1, p)


def poisson_exact(k, alpha):
    """Garwood interval for the expected count."""
    top = k + 10 * math.sqrt(k + 1) + 20
    low = 0 if k <= 0 else intervals.bisect(lambda m: gamma_p(k, m) - alpha / 2, 0, top)
    high = intervals.bisect(lambda m: alpha / 2 - gamma_q(k + 1, m), 0, top * 2)
    return low, high


def measures(cell, design, o):
    """One table: a, b = exposed with and without the outcome; c, d = unexposed."""
    a, b, c, d = (cell[k] for k in "abcd")
    n1, n0 = a + b, c + d
    n = n1 + n0
    names = NAMES[design]
    out = {"table": {"a": a, "b": b, "c": c, "d": d}, "exposed": {"n": n1, "events": a},
           "unexposed": {"n": n0, "events": c}}
    for found, why in ((n1 == 0 or n0 == 0, "one exposure group has no records"),
                       (a + c == 0, "no outcome events in either group"),
                       (b + d == 0, "every record has the outcome")):
        if found:
            return {**out, "measures": None, "not_estimable": why}
    zero = 0 in (a, b, c, d)
    big_a, big_b, big_c, big_d = (float(x) + (0.5 if zero else 0) for x in (a, b, c, d))
    big_n1, big_n0 = big_a + big_b, big_c + big_d
    result = {}
    odds = big_a * big_d / (big_b * big_c)
    se = math.sqrt(1 / big_a + 1 / big_b + 1 / big_c + 1 / big_d)
    result[names["or"]] = {"estimate": rnd(odds), "ci": ratio_ci(odds, se, o),
                           "se_log": rnd(se, 5)}
    if design != "case_control":
        ratio = (big_a / big_n1) / (big_c / big_n0)
        se = math.sqrt(1 / big_a - 1 / big_n1 + 1 / big_c - 1 / big_n0)
        result[names["ratio"]] = {"estimate": rnd(ratio), "ci": ratio_ci(ratio, se, o),
                                  "se_log": rnd(se, 5)}
        p1, p0 = a / n1, c / n0
        se = math.sqrt(p1 * (1 - p1) / n1 + p0 * (1 - p0) / n0) * o["sqrt_deff"]
        difference = {"estimate": intervals.pct(p1 - p0), "ci": None,
                      "unit": "percentage points"}
        if se > 0:
            difference["ci"] = [intervals.pct(p1 - p0 - o["z"] * se),
                                intervals.pct(p1 - p0 + o["z"] * se)]
        else:
            difference["note"] = "zero variance (both groups at 0% or 100%)"
        result[names["diff"]] = difference
        ci = result[names["ratio"]]["ci"]
        result["attributable_fraction_exposed"] = (
            {"estimate": intervals.pct((ratio - 1) / ratio),
             "ci": [intervals.pct((x - 1) / x) if x else None for x in ci],
             "note": "share of the outcome among the exposed that is attributable to the "
                     "exposure, if the association is causal"}
            if ratio > 1 else
            {"estimate": None, "note": "ratio is 1 or below: no attributable fraction"})
        share = n1 / n
        population = {"estimate": None}
        if ratio > 1:
            population = {
                "estimate": intervals.pct(share * (ratio - 1) / (1 + share * (ratio - 1))),
                "note": ("point estimate; assumes the sample is representative and the "
                         "association is causal and unconfounded"
                         if design == "cross_sectional" else
                         "point estimate; valid only if the exposed share of the cohort "
                         "matches the population")}
        result["population_attributable_fraction"] = population
    expected = n1 * (a + c) / n
    chi = n * (float(a) * d - float(b) * c) ** 2 / (float(n1) * n0 * (a + c) * (b + d))
    tests = {"chi_square": rnd(chi, 3), "chi_square_p": chi_p(chi, 1, o),
             "fisher_exact_p": None if o["deff"] > 1 else rnd(fisher_exact(a, b, c, d), 5)}
    if o["deff"] > 1:
        tests["note"] = ("chi-square p-value divided by the design effect; Fisher's exact test "
                         "is not adjusted and is omitted")
    if min(expected, n1 * (b + d) / n, n0 * (a + c) / n, n0 * (b + d) / n) < 5:
        tests["sparse"] = "an expected count is below 5: prefer the Fisher exact p-value"
    flags = {"flags": [
        ("continuity_correction: a cell was zero, so 0.5 was added to every cell "
         "for the ratios")]} if zero else {}
    return {**out, "measures": result, "tests": tests, **flags}


def mantel_haenszel(cells, design, o):
    used = [s for s in cells if sum(s.values()) >= 2]
    if len(used) < 2:
        return {"not_estimable": "needs at least 2 strata with 2 or more records"}
    r = s_sum = pr = psqr = qs = 0
    rr_num = rr_den = rr_var = 0
    rd_num = rd_den = rd_var = 0
    cmh_num = cmh_var = 0
    for cell in used:
        a, b, c, d = (float(cell[k]) for k in "abcd")
        n1, n0, m1, m0 = a + b, c + d, a + c, b + d
        n = n1 + n0
        ri, si, pi, qi = a * d / n, b * c / n, (a + d) / n, (b + c) / n
        r += ri
        s_sum += si
        pr += pi * ri
        psqr += pi * si + qi * ri
        qs += qi * si
        rr_num += a * n0 / n
        rr_den += c * n1 / n
        rr_var += (n1 * n0 * m1 - a * c * n) / (n * n)
        if n1 > 0 and n0 > 0:
            rd_num += n1 * n0 / n * (a / n1 - c / n0)
            rd_den += n1 * n0 / n
            rd_var += (a * b * n0**3 + c * d * n1**3) / (n1 * n0 * n * n)
        cmh_num += a - n1 * m1 / n
        cmh_var += n1 * n0 * m1 * m0 / (n * n * (n - 1))
    names = NAMES[design]
    result = {}
    if r > 0 and s_sum > 0:
        odds = r / s_sum
        var = pr / (2 * r * r) + psqr / (2 * r * s_sum) + qs / (2 * s_sum * s_sum)
        result[names["or"]] = {"estimate": rnd(odds), "ci": ratio_ci(odds, math.sqrt(var), o)}
    else:
        result[names["or"]] = {
            "estimate": None, "note": "not estimable: no stratum has both an exposed case and "
                                      "an unexposed non-case (or the reverse)"}
    if design != "case_control":
        if rr_num > 0 and rr_den > 0:
            ratio = rr_num / rr_den
            se = math.sqrt(rr_var / (rr_num * rr_den))
            result[names["ratio"]] = {"estimate": rnd(ratio), "ci": ratio_ci(ratio, se, o)}
        else:
            result[names["ratio"]] = {
                "estimate": None,
                "note": "not estimable: no events in one exposure group across the strata"}
        if rd_den > 0:
            rd = rd_num / rd_den
            se = math.sqrt(rd_var) / rd_den * o["sqrt_deff"]
            result[names["diff"]] = {
                "estimate": intervals.pct(rd),
                "ci": [intervals.pct(rd - o["z"] * se), intervals.pct(rd + o["z"] * se)]
                if se > 0 else None,
                "unit": "percentage points"}
    out = {"strata_used": len(used), "measures": result}
    if cmh_var > 0:
        chi = cmh_num**2 / cmh_var
        out["cochran_mantel_haenszel"] = {
            "chi_square": rnd(chi, 3), "p": chi_p(chi, 1, o),
            "note": "tests association with the exposure after allowing for the strata; no "
                    "continuity correction"
                    + ("; divided by the design effect" if o["deff"] > 1 else "")}
    return out


def heterogeneity(cells, design, o):
    odds = design == "case_control"
    points = []
    for cell in cells:
        a, b, c, d = (cell[k] for k in "abcd")
        if 0 in (a + b, c + d, a + c, b + d):
            continue
        add = 0.5 if 0 in (a, b, c, d) else 0
        a, b, c, d = (float(x) + add for x in (a, b, c, d))
        if odds:
            estimate = math.log(a * d / (b * c))
            var = 1 / a + 1 / b + 1 / c + 1 / d
        else:
            estimate = math.log(a / (a + b) / (c / (c + d)))
            var = 1 / a - 1 / (a + b) + 1 / c - 1 / (c + d)
        if var > 0:
            points.append((estimate, var))
    if len(points) < 2:
        return {"not_estimable": "needs at least 2 strata with both exposure groups and both "
                                 "outcomes"}
    weights = [1 / var for _, var in points]
    pairs = list(zip(weights, points, strict=True))
    pooled = intervals.total(w * p for w, (p, _) in pairs) / intervals.total(weights)
    chi = intervals.total(w * (p - pooled) ** 2 for w, (p, _) in pairs)
    return {"test": "Woolf", "measure": "odds ratio" if odds else "ratio of proportions",
            "chi_square": rnd(chi, 3), "df": len(points) - 1,
            "p": chi_p(chi, len(points) - 1, o),
            "note": "low power with few records per stratum: a large p-value does not prove the "
                    "effect is the same in every stratum"}


def stratified(levels, design, o):
    """levels: [(label, cell)]."""
    cells = [cell for _, cell in levels]
    crude_cell = {k: sum(cell[k] for cell in cells) for k in "abcd"}
    pooled = mantel_haenszel(cells, design, o)
    crude = measures(crude_cell, design, o)
    out = {"levels": [{"level": level, **measures(cell, design, o)} for level, cell in levels],
           "mantel_haenszel": pooled, "heterogeneity": heterogeneity(cells, design, o)}
    key = "odds_ratio" if design == "case_control" else NAMES[design]["ratio"]
    c = ((crude["measures"] or {}).get(key) or {}).get("estimate")
    m = (pooled.get("measures", {}).get(key) or {}).get("estimate")
    if c is not None and m is not None and m > 0:
        difference = (c - m) / m * 100
        out["crude_vs_adjusted"] = {
            "measure": key, "crude": c, "adjusted": m,
            "percent_difference": rnd(difference, 1),
            "possible_confounding": abs(difference) > 10,
            "rule": "a crude estimate more than 10% from the Mantel-Haenszel estimate suggests "
                    "the stratifier confounds the association (rule of thumb)"}
    return out


def rate(events, time, o):
    if not time > 0:
        return {"events": events, "person_time": time, "rate": None, "ci": None}
    low, high = poisson_exact(events / o["deff"], o["alpha"])
    f = o["rate_per"] / time
    return {"events": events, "person_time": rnd(time, 3), "rate": rnd(events * f),
            "ci": [rnd(low * o["deff"] * f), rnd(high * o["deff"] * f)], "per": o["rate_per"],
            "ci_method": "exact Poisson (Garwood)"}


def rate_measures(e1, t1, e0, t0, o):
    out = {"exposed": rate(e1, t1, o), "unexposed": rate(e0, t0, o)}
    if not (t1 > 0 and t0 > 0):
        return {**out, "measures": None, "not_estimable": "an exposure group has no person-time"}
    if e1 + e0 == 0:
        return {**out, "measures": None, "not_estimable": "no events in either group"}
    zero = e1 == 0 or e0 == 0
    a, c = (e1 + 0.5, e0 + 0.5) if zero else (e1, e0)
    ratio = (a / t1) / (c / t0)
    se = math.sqrt(1 / a + 1 / c)
    f = o["rate_per"]
    difference = (e1 / t1 - e0 / t0) * f
    se_difference = math.sqrt(e1 / t1**2 + e0 / t0**2) * f * o["sqrt_deff"]
    ci = None
    if se_difference > 0:
        ci = [rnd(difference - o["z"] * se_difference), rnd(difference + o["z"] * se_difference)]
    out["measures"] = {
        "rate_ratio": {"estimate": rnd(ratio), "ci": ratio_ci(ratio, se, o)},
        "rate_difference": {"estimate": rnd(difference), "ci": ci, "per": f}}
    if zero:
        out["flags"] = [
            ("continuity_correction: a group had no events, so 0.5 was added to both "
             "counts for the rate ratio")]
    return out


def mh_rate_ratio(groups, o):
    """groups: [(e1, t1, e0, t0)]."""
    num = den = var = used = 0
    for e1, t1, e0, t0 in groups:
        t = t1 + t0
        if not t > 0:
            continue
        used += 1
        num += e1 * t0 / t
        den += e0 * t1 / t
        var += (e1 + e0) * t1 * t0 / (t * t)
    if used < 2:
        return {"not_estimable": "needs at least 2 strata with person-time"}
    if not (num > 0 and den > 0):
        return {"not_estimable": "no events in one exposure group across the strata"}
    estimate = num / den
    return {"strata_used": used,
            "rate_ratio": {"estimate": rnd(estimate),
                           "ci": ratio_ci(estimate, math.sqrt(var / (num * den)), o)}}
