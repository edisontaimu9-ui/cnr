"""Hotspots, trends, early warnings and exports from counts of screening records.

Ported from surveillance.js. Any group smaller than the minimum cell size is hidden. These are
programme data, not a survey: every answer carries that caveat.
"""

from collections import Counter

from cnr_api.research import jsvalues as js
from cnr_api.surveillance import registry, stats
from cnr_api.surveillance.registry import GROUPS, INDICATORS, rounded

Q = 0.1
MIN_N, RECENT, BASELINE, MIN_RISE = 30, 3, 9, 2
ORDER = ("hotspot", "watch", "typical", "below_national", "insufficient_data", "suppressed")
EXPORT = ("month", "district", "region", "population_group", "indicator", "examined", "cases",
          "severe_cases")
IDENTIFIERS = ("month", "district", "region", "sex", "age_band", "setting")
QUASI = ("month", "district", "sex", "age_band", "setting")
LABEL, LABEL_FROM = "any_undernutrition", ("stunting", "wasting", "underweight")


def tally(counts, indicator):
    """(screened, cases, severe) from {status: people}."""
    about = INDICATORS[indicator]
    return (sum(counts.values()), sum(counts.get(s, 0) for s in about["case"]),
            sum(counts.get(s, 0) for s in about["severe"]))


def figures(found, indicator):
    n, cases, severe = found
    out = {"n": n, "cases": cases, "prevalence_pct": None, "ci95_pct": None}
    if n:
        out["prevalence_pct"] = rounded(cases / n * 100, 1)
        out["ci95_pct"] = [rounded(x * 100, 1) for x in stats.wilson(cases, n)]
    return out | {"severe_cases": severe} if INDICATORS[indicator]["severe"] else out


def shown(count, cell):
    return f"<{cell}" if 0 < count < cell else count


def shown_all(counts, cell):
    return {name: shown(count, cell) for name, count in counts.items()}


def rows_of(rows, group, indicator):
    return [r for r in rows if r["population_group"] == group and r["indicator"] == indicator]


# ── hotspots ────────────────────────────────────────────────────────────────

def compared(district, national, tests, group, indicator, min_n, cell):
    """One district against the national rate."""
    place, found = district
    n, cases, _ = found
    if n < cell:
        return {**place, "classification": "suppressed",
                "note": f"fewer than {cell} records, hidden to protect privacy"}
    out = {**place, **figures(found, indicator)}
    band = registry.who_band(indicator, group, out["prevalence_pct"])
    if band:
        out["who_band"] = band
    if n < min_n:
        return {**out, "classification": "insufficient_data",
                "note": f"fewer than {min_n} records for a reliable comparison"}
    p, q, q_low = tests[place["district"]]
    rate = cases / n
    ratio = rate / national if national > 0 else None
    if ratio is not None:
        out["ratio_to_national"] = rounded(ratio, 2)
    out["p_value"], out["q_value"] = rounded(p, 4), rounded(q, 4)
    if q <= Q and rate > national:
        high = band == "high" or (ratio is not None and ratio >= 1.5)
        return {**out, "classification": "hotspot", "priority": "critical" if band == "very high"
                else "high" if high else "medium"}
    if q_low <= Q and rate <= national:
        return {**out, "classification": "below_national"}
    watch = rate > national and ratio is not None and ratio >= 1.2
    return {**out, "classification": "watch" if watch else "typical"}


def hotspots(rows, group, indicator, min_n=MIN_N, cell=10):
    """`rows` are counts by district."""
    found = [({"district": r["district"], "region": r["region"]}, tally(r["counts"], indicator))
             for r in rows_of(rows, group, indicator) if r["district"]]
    total = tuple(sum(t[i] for _, t in found) for i in range(3))
    national = total[1] / total[0] if total[0] else 0
    able = [(place["district"], t) for place, t in found if t[0] >= max(min_n, cell)]
    high = [stats.binomial_upper_tail(t[1], t[0], national) if national > 0 else 1
            for _, t in able]
    low = [stats.binomial_upper_tail(t[0] - t[1], t[0], 1 - national) if national < 1 else 1
           for _, t in able]
    tests = {name: values for (name, _), *values in zip(
        able, high, stats.adjusted(high), stats.adjusted(low), strict=True)}
    districts = [compared(d, national, tests, group, indicator, min_n, cell) for d in found]
    districts.sort(key=lambda d: (ORDER.index(d["classification"]), -d.get("prevalence_pct", -1)))
    overall = figures(total, indicator)
    band = registry.who_band(indicator, group, overall["prevalence_pct"])
    return {
        "population_group": group, "indicator": indicator, "label": INDICATORS[indicator]["label"],
        "national": overall | ({"who_band": band} if band else {}),
        "districts_reporting": len(found), "districts_compared": len(able),
        "hotspots": [d for d in districts if d["classification"] == "hotspot"],
        "districts": districts}


# ── trends ──────────────────────────────────────────────────────────────────

def year_on_year(by_month, last, cell):
    """The latest month against the same month a year before."""
    before = by_month.get(registry.plus(last, -12))
    if not before or before[0] < cell:
        return None
    (n, k, _), (n0, k0, _) = by_month[last], before
    p = stats.two_proportions(k, n, k0, n0)
    now, then = k / n * 100, k0 / n0 * 100
    return {"month": last[:7], "prevalence_pct": rounded(now, 1),
            "same_month_last_year_pct": rounded(then, 1), "change_pp": rounded(now - then, 1),
            "significant_increase": p < 0.05, "significant_decrease": 1 - p < 0.05}


def trend(rows, group, indicator, first, last, cell=10):
    """`rows` are counts by month."""
    by_month = {r["month"][:10]: tally(r["counts"], indicator)
                for r in rows_of(rows, group, indicator) if r["month"]}
    series, points, latest = [], [], None
    for x, month in enumerate(registry.months(first, last)):
        found = by_month.get(month, (0, 0, 0))
        if not found[0]:
            series.append({"month": month[:7], "n": 0})
        elif found[0] < cell:
            series.append({"month": month[:7], "suppressed": True})
        else:
            series.append({"month": month[:7], **figures(found, indicator)})
            points.append((x, found[1], found[0]))
            latest = month
    if len(points) < 4 or sum(n for _, _, n in points) < 100:
        result = {"direction": "insufficient_data",
                  "note": "Needs at least 4 months with 10+ records each and 100+ records in total"}
    else:
        (z, p), change = stats.trend(points), stats.slope(points)
        moving = p < 0.05 and abs(change) >= 0.1
        result = {"direction": ("increasing" if change > 0 else "decreasing") if moving
                  else "stable", "slope_pp_per_month": rounded(change, 2), "z": rounded(z, 2),
                  "p_value": rounded(p, 4), "months_used": len(points)}
    year = year_on_year(by_month, latest, cell) if latest else None
    return {"population_group": group, "indicator": indicator,
            "label": INDICATORS[indicator]["label"],
            "window": {"from": first[:7], "to": last[:7]}, "series": series, "trend": result,
            **({"vs_same_month_last_year": year} if year else {})}


# ── early warnings ──────────────────────────────────────────────────────────

PRIORITY = {"critical": 0, "high": 1, "medium": 2, "info": 3}


def alerts(recent, baseline, group, min_rise=MIN_RISE, cell=10):
    """(comparisons made, districts where the recent months are higher)."""
    before = {(r["indicator"], r["district"]): r for r in baseline
              if r["population_group"] == group}
    tests = []
    for r in recent:
        b = before.get((r["indicator"], r["district"]))
        if r["population_group"] != group or not b:
            continue
        now, then = tally(r["counts"], r["indicator"]), tally(b["counts"], r["indicator"])
        if now[0] >= max(30, cell) and then[0] >= 30 and now[1] >= 5:
            tests.append((r, now, then, stats.two_proportions(now[1], now[0], then[1], then[0])))
    found = []
    for (r, now, then, p), q in zip(tests, stats.adjusted([t[3] for t in tests]), strict=True):
        rise = now[1] / now[0] * 100 - then[1] / then[0] * 100
        if q <= Q and rise >= min_rise:
            name = r["indicator"]
            found.append({
                "population_group": group, "indicator": name, "label": INDICATORS[name]["label"],
                "district": r["district"], "region": r["region"], "recent": figures(now, name),
                "baseline": figures(then, name), "increase_pp": rounded(rise, 1),
                "p_value": rounded(p, 4), "q_value": rounded(q, 4),
                "priority": "high" if rise >= 5 else "medium"})
    return len(tests), by_urgency(found)


def by_urgency(found):
    return sorted(found, key=lambda a: (PRIORITY[a["priority"]], -a["increase_pp"]))


# ── how good the data are ───────────────────────────────────────────────────

def quality(volume, first, last, cell=10):
    """`volume` is records by district, group and setting."""
    span = registry.apart(first, last) + 1
    groups, settings, people, seen = Counter(), Counter(), Counter(), {}
    for r in volume:
        groups[r["population_group"]] += r["n"]
        settings[r["setting"]] += r["n"]
        people[r["district"]] += r["n"]
        seen[r["district"]] = max(seen.get(r["district"], 0), r["months_reporting"])
    total = sum(people.values())
    without = [d["district"] for d in registry.DISTRICTS if people[d["district"]] < cell]
    sparse = [name for name, months in seen.items()
              if people[name] >= cell and months < -(-span // 2)]
    notes = []
    if without:
        notes.append(f"{len(without)} of 28 districts have fewer than {cell} records in this window "
                     "and are not analysed.")
    if sparse:
        notes.append(f"{len(sparse)} district(s) reported in fewer than half of the months, so "
                     "trends there are weak.")
    if total and settings["facility"] / total >= 0.9:
        notes.append(FACILITIES)
    if not total:
        notes.append("No records in this window.")
    return {
        "records": shown(total, cell), "by_population_group": shown_all(groups, cell),
        "by_setting": shown_all(settings, cell),
        "districts_reporting": len(registry.DISTRICTS) - len(without),
        "districts_total": len(registry.DISTRICTS), "districts_without_enough_data": without,
        "districts_reporting_in_under_half_of_months": sparse, "months_in_window": span,
        "notes": notes}


FACILITIES = ("Over 90% of records come from health facilities, so findings reflect people who "
              "attend facilities and may miss community burden.")


def national(rows, cell):
    """Prevalence of every indicator with enough records."""
    out = []
    for r in rows:
        found = tally(r["counts"], r["indicator"]) if r["indicator"] in INDICATORS else (0, 0, 0)
        if found[0] < cell:
            continue
        name, group = r["indicator"], r["population_group"]
        values = figures(found, name)
        band = registry.who_band(name, group, values["prevalence_pct"])
        out.append({"population_group": group, "indicator": name,
                    "label": INDICATORS[name]["label"], **values,
                    **({"who_band": band} if band else {})})
    return sorted(out, key=lambda r: (r["population_group"], r["indicator"]))


# ── exports ─────────────────────────────────────────────────────────────────

def export_rows(rows, cell):
    """(one row per month, district, group and indicator, how many were too small to show)."""
    out, hidden = [], 0
    for r in rows:
        if r["indicator"] not in INDICATORS:
            continue
        n, cases, severe = tally(r["counts"], r["indicator"])
        if n < cell:
            hidden += 1
            continue
        out.append({
            "month": r["month"][:7], "district": r["district"], "region": r["region"],
            "population_group": r["population_group"], "indicator": r["indicator"],
            "examined": n, "cases": cases,
            "severe_cases": severe if INDICATORS[r["indicator"]]["severe"] else ""})
    keys = ("month", "district", "population_group", "indicator")
    return sorted(out, key=lambda r: [r[k] for k in keys]), hidden


def csv(rows, columns):
    def cell(value):
        text = "" if value is None else js.string(value)
        return '"' + text.replace('"', '""') + '"' if any(c in text for c in '",\r\n') else text

    return "\n".join([",".join(columns), *(",".join(cell(r[c]) for c in columns) for r in rows)]
                     ) + "\n"


def training_columns(group):
    names = registry.indicators_of(group)
    return [*IDENTIFIERS, *names, *([LABEL] if any(n in names for n in LABEL_FROM) else [])]


def undernourished(row):
    known = [(name, row[name]) for name in LABEL_FROM if row.get(name)]
    if any(status in INDICATORS[name]["case"] for name, status in known):
        return "yes"
    return "no" if known else ""


def training(records, group, cell):
    """(columns, rows, rows hidden, groups hidden).

    A row is given only if at least `cell` rows share its month, district, sex, age band and
    setting. They are sorted by what they hold, so the order says nothing about who came when.
    """
    columns, names, rows = training_columns(group), registry.indicators_of(group), []
    for r in records:
        row = {"month": r["observed_month"][:7], "district": r["district"], "region": r["region"],
               "sex": r["sex"] or "unknown", "age_band": r["age_band"] or "",
               "setting": r["setting"] or "unknown"}
        for name in names:
            status = (r["indicators"] or {}).get(name)
            row[name] = status if status in INDICATORS[name]["statuses"] else ""
        if LABEL in columns:
            row[LABEL] = undernourished(row)
        rows.append(row)

    def who(row):
        return tuple(row[c] for c in QUASI)

    sizes = Counter(map(who, rows))
    kept = sorted((r for r in rows if sizes[who(r)] >= cell),
                  key=lambda r: [r[c] for c in columns])
    return columns, kept, len(rows) - len(kept), sum(n < cell for n in sizes.values())


# ── insights ────────────────────────────────────────────────────────────────

ACUTE = ("acute_malnutrition", "wasting", "muac_gam")


def p_text(value):
    return "<0.0001" if value < 0.0001 else js.number(value)


def confidence(n):
    return "good" if n >= 200 else "moderate" if n >= 60 else "low"


def people(group):
    return GROUPS[group]["label"].lower()


def hotspot_insight(h, d):
    group, name = h["population_group"], h["indicator"]
    nation, ratio = h["national"]["prevalence_pct"], d.get("ratio_to_national")
    times = f" ({js.number(ratio)}x the national figure)" if ratio else ""
    band = (f" This is in the WHO \"{d['who_band']}\" range for the indicator (indicative only)."
            if d.get("who_band") else "")
    return {
        "id": f"hotspot:{group}:{name}:{d['district']}", "type": "hotspot",
        "priority": d["priority"], "population_group": group, "indicator": name,
        "district": d["district"], "region": d["region"],
        "title": f"{d['district']}: higher {INDICATORS[name]['short']} among {people(group)}",
        "detail": (f"{d['cases']} of {d['n']} screened ({js.number(d['prevalence_pct'])}%) against "
                   f"{js.number(nation)}% nationally{times}; statistically above the national figure "
                   f"(q {p_text(d['q_value'])}).{band}"),
        "evidence": {**{k: d[k] for k in ("n", "cases", "prevalence_pct", "ci95_pct")},
                     "national_pct": nation, "ratio_to_national": ratio, "q_value": d["q_value"]},
        "confidence": confidence(d["n"]), "suggested_actions": INDICATORS[name]["actions"],
        "research_questions": registry.DATA["research"]["hotspot"]}


def rising_insight(a):
    group, name, now, then = a["population_group"], a["indicator"], a["recent"], a["baseline"]
    return {
        "id": f"rising:{group}:{name}:{a['district']}", "type": "rising",
        "priority": a["priority"], "population_group": group, "indicator": name,
        "district": a["district"], "region": a["region"],
        "title": f"{a['district']} district: {INDICATORS[name]['short']} rising among "
                 f"{people(group)}",
        "detail": (f"Recent months {js.number(now['prevalence_pct'])}% ({now['cases']} of "
                   f"{now['n']}) against {js.number(then['prevalence_pct'])}% in the baseline "
                   f"period: up {js.number(a['increase_pp'])} percentage points "
                   f"(q {p_text(a['q_value'])})."),
        "evidence": {k: a[k] for k in ("recent", "baseline", "increase_pp", "q_value")},
        "confidence": confidence(now["n"]), "suggested_actions": INDICATORS[name]["actions"],
        "research_questions": registry.DATA["research"]["rising"]}


def trend_insight(t):
    group, name, tr = t["population_group"], t["indicator"], t["trend"]
    up, change, year = (tr["direction"] == "increasing", tr["slope_pp_per_month"],
                        t.get("vs_same_month_last_year"))
    ago = (f" Latest month {js.number(year['prevalence_pct'])}% against "
           f"{js.number(year['same_month_last_year_pct'])}% a year earlier.") if year else ""
    return {
        "id": f"trend:{group}:{name}:national", "type": "trend",
        "priority": "medium" if up else "info", "population_group": group, "indicator": name,
        "district": None,
        "title": f"{INDICATORS[name]['short']} is steadily {'rising' if up else 'falling'} among "
                 f"{people(group)}",
        "detail": (f"{'+' if change > 0 else ''}{js.number(change)} percentage points per month "
                   f"across {tr['months_used']} months (p {p_text(tr['p_value'])}).{ago}"),
        "evidence": {"slope_pp_per_month": change, "p_value": tr["p_value"],
                     "months_used": tr["months_used"],
                     **({"vs_same_month_last_year": year} if year else {})},
        "confidence": confidence(sum(s.get("n", 0) for s in t["series"])),
        "suggested_actions": INDICATORS[name]["actions"] if up else [],
        "research_questions": registry.DATA["research"]["trend"]}


def gaps(good, cell):
    out, missing = [], good["districts_without_enough_data"]
    if missing and good["records"] != 0:
        out.append({
            "id": "coverage:districts", "type": "data_gap",
            "priority": "medium" if len(missing) >= 10 else "info",
            "title": f"{len(missing)} district(s) have too little data to analyse",
            "detail": (f"{', '.join(missing)} have fewer than {cell} records in this window. A "
                       "district with no data is not a district with no problem."),
            "evidence": {"districts": missing},
            "suggested_actions": [
                ("Encourage or enable screening data submission from these districts, starting with "
                 "sites that already screen."),
                ("Where submissions exist but are small, check that the app is sending records and "
                 "that district names are valid.")],
            "research_questions": []})
    if FACILITIES in good["notes"]:
        out.append({
            "id": "coverage:setting", "type": "data_gap", "priority": "info",
            "title": "Data come almost entirely from health facilities", "detail": FACILITIES,
            "evidence": {"by_setting": good["by_setting"]},
            "suggested_actions": [("Add community, outreach or school screening to the data flow to "
                                  "reduce facility bias.")],
            "research_questions": []})
    return out


def one_per_problem(found):
    """Wasting, low MUAC and acute malnutrition overlap. Flagged together they are one problem."""
    kept, families = [], {}
    for item in found:
        if item["type"] in ("hotspot", "rising") and item["indicator"] in ACUTE:
            key = item["type"], item["population_group"], item["district"]
            families.setdefault(key, []).append(item)
        else:
            kept.append(item)
    for family in families.values():
        family.sort(key=lambda i: ACUTE.index(i["indicator"]))
        first, others = dict(family[0]), [i["indicator"] for i in family[1:]]
        first["priority"] = min((i["priority"] for i in family), key=PRIORITY.get)
        if others:
            first["also_flagged"] = others
            first["detail"] += (" Related measures also flagged here: "
                                f"{', '.join(INDICATORS[o]['short'] for o in others)}.")
        kept.append(first)
    return kept


def comparison(last, recent=RECENT, baseline=BASELINE):
    """((first, last) of the recent months, (first, last) of those before)."""
    start = registry.plus(last, 1 - recent)
    return (start, last), (registry.plus(start, -baseline), registry.plus(start, -1))


def insights(store, groups, first, last, min_n=MIN_N, cell=10, most=25):
    """Everything above in one list, most urgent first."""
    good = quality(store.volume(first, last), first, last, cell)
    found, flagged = [], {}
    now, then = comparison(last)
    for group in groups:
        rows = store.counts(first, last, group, by_district=True)
        for name in registry.indicators_of(group):
            h = hotspots(rows, group, name, min_n, cell)
            found += [hotspot_insight(h, d) for d in h["hotspots"]]
            if h["hotspots"]:
                flagged[group, name] = True
        _, rising = alerts(store.counts(*now, group, by_district=True),
                           store.counts(*then, group, by_district=True), group, cell=cell)
        for a in rising:
            found.append(rising_insight(a))
            flagged[group, a["indicator"]] = True
    for group, name in list(flagged)[:6]:
        t = trend(store.counts(first, last, group, name, by_month=True), group, name, first, last,
                  cell)
        if t["trend"]["direction"] in ("increasing", "decreasing"):
            found.append(trend_insight(t))
    found = one_per_problem(found) + gaps(good, cell)

    def size(item):
        about = item["evidence"]
        return about.get("ratio_to_national") or about.get("increase_pp") or 0

    found.sort(key=lambda i: (PRIORITY[i["priority"]], -size(i)))
    counts = Counter(i["priority"] for i in found)

    def span(pair):
        return f"{pair[0][:7]} to {pair[1][:7]}"

    return {
        "window": {"from": first[:7], "to": last[:7]},
        "comparison_windows": {"recent": span(now), "baseline": span(then)},
        "population_groups": list(groups),
        "summary": {"insights": len(found), **{p: counts[p] for p in PRIORITY},
                    "shown": min(len(found), most)},
        "insights": found[:most], "data_quality": good, "method": registry.DATA["method"],
        "data_caveat": registry.CAVEAT}
