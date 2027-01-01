"""longitudinal.js: nutrition outcomes over repeated visits, for one person or a cohort.

Screening and research aid, not a diagnosis. Nothing is stored.
`fetch_many(table, sex, column, values, measured)` returns WHO reference rows as dicts.
"""

import math
from decimal import ROUND_HALF_UP, Decimal
from itertools import pairwise

from cnr_api.careplan.classify import adult_bmi_class, weight_loss_significance
from cnr_api.clinical import growth, muac
from cnr_api.research import zscores
from cnr_api.research.intervals import mean
from cnr_api.research.longitudinal_input import (
    DAYS_PER_MONTH,
    REFERENCE,
    Refused,
    flag,
    read_cohort,
    read_one,
    rnd,
    text,
)
from cnr_api.research.longitudinal_stats import (
    mean_summary,
    median,
    ols,
    quantile,
    welch_difference,
)

ADULT_FROM_MONTHS = 229  # the WHO references end at 228 months
SOURCE = REFERENCE["source"]
DISCLAIMER = REFERENCE["disclaimer"]
MEASUREMENT_VARS = REFERENCE["variables"]["measurements"]
Z_VARS = REFERENCE["variables"]["z_scores"]
IMPLAUSIBLE_Z = REFERENCE["variables"]["ranges"]["biologically_implausible_z"]
CONDITIONS = REFERENCE["conditions"]["conditions"]
COND_NAMES = list(CONDITIONS)
TABLE_BASE = ["participant_id", "group", "sex", "visit", "date", "days_since_baseline",
              "age_months"]
PREFERRED = [*MEASUREMENT_VARS, *Z_VARS]

__all__ = ["REFERENCE", "Refused", "analyse", "cohort"]


def sig(value, digits=4):
    """Number(value.toPrecision(digits))."""
    if not value or not math.isfinite(value):
        return value
    exact = Decimal(value)
    step = Decimal(1).scaleb(exact.adjusted() - digits + 1)
    return float(exact.quantize(step, rounding=ROUND_HALF_UP)) + 0


# ── WHO indicators ───────────────────────────────────────────────────────────

def plan_visit(p, v, o):
    plan = {"child": False, "adult": False, "wanted": {}, "adjusted": set(), "skipped": []}
    age, sex = v["age"], p["sex"]
    adult_only = o.get("population") == "adult"
    plan["adult"] = age >= ADULT_FROM_MONTHS if age is not None else adult_only
    plan["child"] = age is not None and age < ADULT_FROM_MONTHS and not adult_only

    def skip(indicator, reason):
        plan["skipped"].append({"indicator": indicator, "reason": reason})

    if age is None and not adult_only:
        skip("who_growth", "needs birth_date, age_months or baseline_age_months (or "
             "options.population: adult for adults)")
    if not plan["child"]:
        return plan
    if not sex:
        skip("who_growth", "needs sex for the WHO reference")
        plan["child"] = False
        return plan
    weight, height, wanted = v["weight"], v["height"], plan["wanted"]
    measured = v["measured"] or ("lying" if age < 24 else "standing")
    if weight is not None and age <= 120:
        wanted["waz"] = ("wfa", sex, age, None, weight)
    if height is not None:
        wanted["haz"] = ("lhfa", sex, age, None, height)
    if weight is not None and height is not None:
        if age <= 60:
            table, cm, delta = growth.to_table_position(height, measured, age)
            looked = growth.rnd(cm, 1)
            low, high = (45, 110) if table == "lying" else (65, 120)
            if low <= looked <= high:
                wanted["whz"] = ("wflh", sex, f"{looked:.1f}", table, weight)
                if delta:
                    plan["adjusted"].add("whz")
            else:
                skip("whz", f"length/height {text(looked)} cm is outside the WHO table "
                     f"({low} to {high} cm) for this age")
            bmi = weight / (cm / 100) ** 2
            if 5 <= bmi <= 40:
                wanted["baz"] = ("bmi5", sex, age, table, bmi)
                if delta:
                    plan["adjusted"].add("baz")
            else:
                skip("baz", "computed BMI is not plausible (check the units)")
        else:
            lying = measured == "lying"
            cm = height - growth.LYING_STANDING_DIFF_CM if lying else height
            wanted["baz"] = ("bmi519", sex, age, None, weight / (cm / 100) ** 2)
            if lying:
                plan["adjusted"].add("baz")
    if v["hc"] is not None and age <= 60:
        wanted["hcz"] = ("hc", sex, age, None, v["hc"])
    if v["muac"] is not None and 3 <= age <= 60:
        wanted["muacz"] = ("muac", sex, age, None, v["muac"])
    return plan


def classify(name, kind, row, x, measured):
    """(status, z or None, percentile or None, position adjusted) from one reference row."""
    adjusted = False
    if name == "haz":
        found = next((r for r in row if r["measured"] == measured), None)
        if found is None:
            found, adjusted = row[0], True
            step = growth.LYING_STANDING_DIFF_CM
            x = growth.rnd(x + (-step if measured == "lying" else step), 3)
        row = found
    c = growth.cutoffs_of(row)
    if name == "waz":
        status = growth.band(x, c, ("severely underweight", "underweight"), ("+2SD", "normal"),
                             (("+3SD", "high weight-for-age"),
                              (None, "very high weight-for-age")))
    elif name == "haz":
        status = growth.band(x, c, ("severely stunted", "stunted"), ("+2SD", "normal"),
                             (("+3SD", "tall"), (None, "very tall")))
    elif name == "hcz":
        status = growth.band(x, c, ("severe microcephaly", "microcephaly"), ("+2SD", "normal"),
                             (("+3SD", "macrocephaly"), (None, "severe macrocephaly")))
    elif name == "muacz":
        status = growth.band(x, c, ("very low", "low"), ("+2SD", "within expected range"),
                             (("+3SD", "high"), (None, "very high")))
    elif kind == "bmi519":
        status = growth.classify_bmi_for_age(row, x)["status"]
        z = zscores.between_cutoffs(row, x)
        if z is None:
            return status, None, None, adjusted
        return status, growth.rnd(z, 2) + 0, growth.rnd(growth.normal_cdf(z) * 1000, 0) / 10, False
    else:
        status = growth.band(x, c, ("severe wasting", "moderate wasting"), ("+1SD", "normal"),
                             growth.HEAVY)
    found = growth.scored(row, x, name not in ("haz", "hcz"))
    return status, found["z_score"], found["percentile"], adjusted


def indicators_of(v, plan, refs, o):
    store, failed = refs
    found, skipped = {}, list(plan["skipped"])

    def skip(indicator, reason):
        skipped.append({"indicator": indicator, "reason": reason})

    age = v["age"]
    measured = v["measured"]
    if not measured and age is not None:
        measured = "lying" if age < 24 else "standing"
    if plan["child"]:
        if v["weight"] is not None and age > 120:
            skip("waz", "WHO weight-for-age ends at 120 months; see baz")
        for name in Z_VARS:
            if name == "hcz" and v["hc"] is not None and age > 60:
                skip("hcz", "WHO head circumference-for-age covers birth to 5 years")
            if name == "muacz" and v["muac"] is not None and not 3 <= age <= 60:
                skip("muacz", "WHO arm circumference-for-age covers 3 to 60 months; "
                     "see muac_class")
            if name not in plan["wanted"]:
                continue
            kind, sex, value, table, x = plan["wanted"][name]
            key = zscores.key_of(kind, sex, value, table)
            row = store.get(key)
            if not row:
                skip(name, "reference lookup failed" if key in failed
                     else "reference row not found (is the table seeded?)")
                continue
            status, z, percentile, adjusted = classify(name, kind, row, x, measured)
            out = {"status": status}
            if z is not None:
                out["z"] = z
            if percentile is not None:
                out["percentile"] = percentile
            if kind == "bmi519":
                out["z_method"] = "interpolated between the WHO -3 to +3 SD cut-offs"
            if adjusted or name in plan["adjusted"]:
                out["position_adjusted"] = True
            low, high = IMPLAUSIBLE_Z[name]
            if z is not None and not low <= z <= high:
                out["implausible"] = True
            found[name] = out
    # Fixed cut-offs. With no age but population = adult, the adult group applies.
    muac_age = age if age is not None else 360 if plan["adult"] else None
    if v["muac"] is not None and muac_age is not None and muac_age >= 6:
        scheme = "impow" if o["muac_scheme"] == "cmam" and muac_age > 59 else o["muac_scheme"]
        c = muac.classify(muac_age, v["muac"], scheme)
        found["muac_class"] = {k: c[k] for k in ("status", "scheme", "age_group")}
    if plan["adult"] and v["weight"] is not None and v["height"] is not None:
        bmi = v["weight"] / (v["height"] / 100) ** 2
        if v["pregnant"]:
            skip("bmi_class", "adult BMI classes do not apply in pregnancy")
        else:
            found["bmi_class"] = {"status": adult_bmi_class(bmi)["code"], "bmi": rnd(bmi, 1)}
    if age is None and not plan["adult"] and v["muac"] is not None:
        skip("muac_class", "needs age (fixed MUAC cut-offs depend on age group)")
    return found, skipped


def deficit(z):
    return 2 if z < -3 else 1 if z < -2 else 0


def conditions_of(v, ind):
    states = dict.fromkeys(COND_NAMES)

    def usable(key):
        return key in ind and "excluded" not in ind[key] and "z" in ind[key]

    hidden = v["oedema"] is True
    if usable("haz"):
        states["stunting"] = deficit(ind["haz"]["z"])
    if usable("waz") and not hidden:
        states["underweight"] = deficit(ind["waz"]["z"])
    if usable("whz") and not hidden:
        states["wasting"] = deficit(ind["whz"]["z"])
    if usable("baz") and not hidden:
        states["thinness"] = deficit(ind["baz"]["z"])
        states["overweight_obesity"] = {"obesity": 2, "overweight": 1}.get(ind["baz"]["status"], 0)
    if usable("muacz"):
        states["low_muac_for_age"] = deficit(ind["muacz"]["z"])
    if "muac_class" in ind:
        states["low_muac"] = {"severe": 2, "moderate": 1}.get(ind["muac_class"]["status"], 0)
    if v["oedema"] is not None:
        states["nutritional_oedema"] = int(v["oedema"])
    if "bmi_class" in ind and "excluded" not in ind["bmi_class"] and not hidden:
        s = ind["bmi_class"]["status"]  # the class, not the rounded BMI shown beside it
        states["adult_undernutrition"] = (2 if s == "severe-thinness"
                                          else 1 if s.endswith("thinness") else 0)
        states["adult_overweight_obesity"] = (2 if s.startswith("obesity")
                                              else int(s == "overweight"))
    return states


# ── one participant ──────────────────────────────────────────────────────────

def visit_values(v, plan, refs, o, excluded_counts):
    ind, skipped = indicators_of(v, plan, refs, o)
    flags, weight, height = v["flags"], v["weight"], v["height"]
    bmi = weight / (height / 100) ** 2 if weight is not None and height is not None else None
    plausible = bmi
    if bmi is not None and not 8 <= bmi <= 100:
        flags.append(flag("bmi_implausible", f"BMI {text(rnd(bmi, 1))} is not plausible; weight "
                          "or height may be wrong", variable="bmi"))
        plausible = None
    oedema = v["oedema"] is True
    if oedema:
        flags.append(flag("oedema_weight_unreliable", "Oedema is recorded: weight, BMI and the "
                          "weight-based z-scores are shown but left out of the trends and "
                          "conditions", variable="weight_kg"))
        excluded_counts["oedema_weight"] += 1
        for k in ("waz", "whz", "baz"):
            if k in ind:
                ind[k]["excluded"] = "oedema"
    for k, r in ind.items():
        if r.get("implausible"):
            flags.append(flag("biologically_implausible", f"{k} z-score {text(r['z'])} is outside "
                              "the WHO plausible range; usually a measurement or recording error",
                              variable=k))
            if o["implausible"] == "exclude" and "excluded" not in r:
                r["excluded"] = "implausible"
                excluded_counts["implausible"] += 1
    if "bmi_class" in ind and (plausible is None or oedema):
        ind["bmi_class"]["excluded"] = "implausible" if plausible is None else "oedema"
    values = {"weight_kg": None if oedema else weight, "height_cm": height,
              "bmi": None if oedema else plausible, "muac_cm": v["muac"], "hc_cm": v["hc"]}
    for k in Z_VARS:
        values[k] = ind[k].get("z") if k in ind and "excluded" not in ind[k] else None
    for kind in ("intake", "measures"):
        for k, x in v[kind].items():
            values[f"{kind}.{k}"] = x
    return {"v": v, "ind": ind, "skipped": skipped, "values": values,
            "states": conditions_of(v, ind), "bmi": bmi}


def change_of(to, start, is_z):
    days = (to["date"] - start["date"]).days
    difference = to["value"] - start["value"]
    c = {"from_date": start["date"].isoformat(), "days": days, "change": rnd(difference, 3)}
    if not is_z and start["value"] != 0:
        c["percent_change"] = rnd(difference / abs(start["value"]) * 100)
    if days >= 1:
        c["per_30d"] = sig(difference / days * DAYS_PER_MONTH)
    return c


def add_weight_loss(rows, since_prev, since_base, o):
    """Adults only, standard intervals only."""
    for i, r in enumerate(rows):
        age = r["v"]["age"]
        adult = age >= ADULT_FROM_MONTHS if age is not None else o.get("population") == "adult"
        if not adult or "weight_kg" not in since_prev[i]:
            continue
        for target in (since_prev[i], since_base[i]):
            ch = target["weight_kg"]
            if not ch["change"] < 0 or "percent_change" not in ch:
                continue
            earlier = since_prev[i].get("weight_loss_significance", {})
            if target is since_base[i] and earlier.get("from_date") == ch["from_date"]:
                continue  # the same pair of visits as since_previous
            found = weight_loss_significance(-ch["percent_change"], ch["days"])
            if found and found["interval"]:
                target["weight_loss_significance"] = {
                    **found, "loss_percent": rnd(-ch["percent_change"]), "days": ch["days"],
                    "from_date": ch["from_date"]}


def add_series_flags(rows, series):
    for name in Z_VARS:
        s = series.get(name, [])
        for before, now in pairwise(s):
            difference = now["value"] - before["value"]
            if abs(difference) >= 3:
                rows[now["i"]]["v"]["flags"].append(flag(
                    "large_z_change", f"{name} changed by {text(rnd(difference))} z since "
                    f"{before['date'].isoformat()}; check both measurements", variable=name))
    s = series.get("height_cm", [])
    for before, now in pairwise(s):
        age = rows[now["i"]]["v"]["age"]
        limit = 1 if age is not None and age < ADULT_FROM_MONTHS else 2
        fall = before["value"] - now["value"]
        if fall > limit:
            rows[now["i"]]["v"]["flags"].append(flag(
                "height_decreased", f"height fell by {text(rnd(fall, 1))} cm since "
                f"{before['date'].isoformat()} (more than {limit} cm); check the measurement",
                variable="height_cm"))
    s = series.get("weight_kg", [])
    for before, now in pairwise(s):
        days = (now["date"] - before["date"]).days
        age = rows[now["i"]]["v"]["age"]
        if (age is not None and age >= ADULT_FROM_MONTHS and days <= 30
                and abs(now["value"] - before["value"]) / before["value"] > 0.2):
            rows[now["i"]]["v"]["flags"].append(flag(
                "weight_change_large", f"weight changed by more than 20% in {days} days; check "
                "for a recording error (or fluid shifts)", variable="weight_kg"))


def trajectory_of(name, s, o):
    is_z = name in Z_VARS
    values = [x["value"] for x in s]
    first, last = s[0], s[-1]
    t = {"n": len(s),
         "first": {"date": first["date"].isoformat(), "value": rnd(first["value"], 3)},
         "last": {"date": last["date"].isoformat(), "value": rnd(last["value"], 3)}}
    if name in MEASUREMENT_VARS:
        t["unit"] = MEASUREMENT_VARS[name]
    t |= {"min": rnd(min(values), 3), "max": rnd(max(values), 3), "mean": rnd(mean(values), 3)}
    if len(s) < 2:
        return t
    change = last["value"] - first["value"]
    t["span_days"] = (last["date"] - first["date"]).days
    t["change"] = rnd(change, 3)
    if not is_z and first["value"] != 0:
        t["percent_change"] = rnd(change / abs(first["value"]) * 100)
    fit = ols([x["date"].toordinal() - 719163 for x in s], values)  # days since 1970
    if fit:
        t["slope_per_30d"] = sig(fit["slope"] * DAYS_PER_MONTH)
        if fit["ci95"]:
            t["slope_se_per_30d"] = sig(fit["se"] * DAYS_PER_MONTH)
            t["slope_ci95_per_30d"] = [sig(x * DAYS_PER_MONTH) for x in fit["ci95"]]
        if fit["r2"] is not None:
            t["r2"] = rnd(fit["r2"], 3)
    if is_z:
        if abs(change) < o["z_change_threshold"]:
            t["direction"] = "stable"
        else:
            t["direction"] = "rising" if change > 0 else "falling"
            if first["value"] * last["value"] < 0:
                t["moving"] = "crossed_median"
            else:
                closer = abs(last["value"]) < abs(first["value"])
                t["moving"] = "toward_median" if closer else "away_from_median"
    return t


def condition_over_time(name, rows, o):
    seq = [(r["states"][name], r["v"]["date"]) for r in rows if r["states"][name] is not None]
    if not seq:
        return None
    labels = CONDITIONS[name]["labels"]
    (first, start), (last, _) = seq[0], seq[-1]
    c = {"assessed_visits": len(seq), "baseline": labels[first], "last": labels[last],
         "worst": labels[max(state for state, _ in seq)]}
    later = seq[1:]
    if not later:
        c["pattern"] = "single_assessment"
    elif first > 0:
        if last == 0:
            c["pattern"] = "recovered"
            recovered = next(date for state, date in later if state == 0)
            c["first_recovery_date"] = recovered.isoformat()
            c["days_to_first_recovery"] = (recovered - start).days
            run = 0
            for state, _ in reversed(seq):
                if state != 0:
                    break
                run += 1
            c["sustained_recovery"] = run >= o["recovery_consecutive_visits"]
        else:
            relapsed = any(state == 0 for state, _ in later)
            c["pattern"] = "relapsed" if relapsed else "persistent"
    else:
        onset = next((date for state, date in later if state > 0), None)
        if onset:
            c |= {"pattern": "incident", "first_onset_date": onset.isoformat(),
                  "days_to_onset": (onset - start).days, "resolved": last == 0}
        else:
            c["pattern"] = "never"
    return c


def visit_out(i, r, baseline, since_prev, since_base):
    v = r["v"]
    out = {"index": i + 1, "date": v["date"].isoformat(),
           "days_since_baseline": (v["date"] - baseline).days}
    if v["age"] is not None:
        out |= {"age_months": v["age"], "age_source": v["age_source"]}
    measurements = {}
    for name, value, places in (("weight_kg", v["weight"], 3), ("height_cm", v["height"], 2),
                                ("bmi", r["bmi"], 2), ("muac_cm", v["muac"], 2),
                                ("hc_cm", v["hc"], 2)):
        if value is not None:
            measurements[name] = rnd(value, places)
    out["measurements"] = measurements
    if v["oedema"] is not None:
        out["oedema"] = v["oedema"]
    if v["pregnant"]:
        out["pregnant"] = True
    states = {n: CONDITIONS[n]["labels"][s] for n, s in r["states"].items() if s is not None}
    for key, value in (("indicators", r["ind"]), ("conditions", states), ("intake", v["intake"]),
                       ("measures", v["measures"]), ("since_previous", since_prev),
                       ("since_baseline", since_base), ("not_assessed", r["skipped"]),
                       ("flags", v["flags"])):
        if value:
            out[key] = value
    return out


def analyse_participant(p, plans, refs, o):
    visits = p["visits"]
    baseline = visits[0]["date"]
    excluded = {"implausible": 0, "oedema_weight": 0, "out_of_range": sum(
        f["code"] == "out_of_range" for v in visits for f in v["flags"])}
    rows = [visit_values(v, plan, refs, o, excluded)
            for v, plan in zip(visits, plans, strict=True)]
    names = {k for r in rows for k, x in r["values"].items() if x is not None}
    order = [n for n in [*PREFERRED, *sorted(n for n in names if "." in n)] if n in names]
    series = {name: [{"i": i, "date": r["v"]["date"], "value": r["values"][name]}
                     for i, r in enumerate(rows) if r["values"].get(name) is not None]
              for name in order}
    since_prev = [{} for _ in rows]
    since_base = [{} for _ in rows]
    for name, s in series.items():
        for before, now in pairwise(s):
            since_prev[now["i"]][name] = change_of(now, before, name in Z_VARS)
            since_base[now["i"]][name] = change_of(now, s[0], name in Z_VARS)
    add_weight_loss(rows, since_prev, since_base, o)
    add_series_flags(rows, series)
    trajectory = {name: trajectory_of(name, s, o) for name, s in series.items()}
    conditions = {n: c for n in COND_NAMES if (c := condition_over_time(n, rows, o))}

    gaps = [(b["date"] - a["date"]).days for a, b in pairwise(visits)]
    usable = sum(any(x is not None for x in r["values"].values()) for r in rows)
    for r in rows:
        if all(x is None for x in r["values"].values()) and r["v"]["oedema"] is None:
            r["v"]["flags"].append(flag("no_measurements", "no usable measurement on this visit"))
    flags = list(p["flags"])
    if len(visits) == 1:
        flags.append(flag("single_visit", "One visit only: indicators are shown, but change over "
                          "time cannot be read"))
    if len(gaps) >= 3 and max(gaps) > 3 * median(gaps):
        flags.append(flag("irregular_spacing", f"The longest gap ({max(gaps)} days) is more than "
                          f"3 times the median gap ({text(rnd(median(gaps), 0))} days)"))
    flags += [{**f, "visit": i + 1, "date": r["v"]["date"].isoformat()}
              for i, r in enumerate(rows) for f in r["v"]["flags"]]
    warnings = []
    if all(v["age"] is None for v in visits) and o.get("population") != "adult":
        warnings.append("No age was given (birth_date, age_months or baseline_age_months): WHO "
                        "z-scores, BMI classes and MUAC cut-offs were not computed. Measurement "
                        "changes and trends were.")
    result = {"id": p["id"]}
    if p["group"]:
        result["group"] = p["group"]
    if p["sex"]:
        result["sex"] = p["sex"]
    if p["birth"]:
        result["birth_date"] = p["birth"].isoformat()
    result |= {
        "summary": {
            "visits": len(visits), "visits_with_usable_measurements": usable,
            "first_date": baseline.isoformat(), "last_date": visits[-1]["date"].isoformat(),
            "follow_up_days": (visits[-1]["date"] - baseline).days,
            "median_interval_days": rnd(median(gaps), 1) if gaps else None,
            "max_gap_days": max(gaps) if gaps else None,
            "excluded_values": excluded,
        },
        "trajectory": trajectory,
        "conditions": conditions,
        "visits": [visit_out(i, r, baseline, since_prev[i], since_base[i])
                   for i, r in enumerate(rows)],
        "flags": flags,
    }
    return {"out": result, "warnings": warnings, "rows": rows}


# ── entry points ─────────────────────────────────────────────────────────────

def run(participants, o, fetch_many):
    plans = [[plan_visit(p, v, o) for v in p["visits"]] for p in participants]
    failed = set()
    store, errors = zscores.load([x["wanted"] for one in plans for x in one], fetch_many, failed)
    results = [analyse_participant(p, plan, (store, failed), o)
               for p, plan in zip(participants, plans, strict=True)]
    return results, errors


def public_options(o):
    return {k: v for k, v in o.items() if k not in ("include_visits", "include_table")}


def analyse(body, fetch_many):
    participant, o = read_one(body)
    (result,), errors = run([participant], o, fetch_many)
    warnings = result["warnings"]
    if errors:
        warnings.append(f"{errors} WHO reference lookup(s) failed; the affected indicators are "
                        "listed under not_assessed.")
    return {"participant": result["out"], "warnings": warnings, "options": public_options(o),
            "source": SOURCE, "disclaimer": DISCLAIMER}


# ── cohort ───────────────────────────────────────────────────────────────────

def percent(a, b):
    return rnd(a / b * 100, 1) if b > 0 else None


def interval_out(values, places=3):
    s = mean_summary(values)
    return {"n": s["n"], "mean": rnd(s["mean"], places), "sd": rnd(s["sd"], places),
            "se": rnd(s["se"], places),
            "ci95": [rnd(x, places) for x in s["ci95"]] if s["ci95"] else None}


def spread(values):
    return {"n": len(values), "median": rnd(median(values), 1),
            "q1": rnd(quantile(values, 0.25), 1), "q3": rnd(quantile(values, 0.75), 1),
            "min": min(values), "max": max(values)}


def outcome_summary(outs, name):
    found = [r["trajectory"][name] for r in outs if name in r["trajectory"]]
    changed = [t for t in found if t["n"] >= 2]
    changes = [t["change"] for t in changed]
    slopes = [t["slope_per_30d"] for t in changed if "slope_per_30d" in t]
    o = {"participants_with_value": len(found), "participants_with_change": len(changed),
         "baseline": interval_out([t["first"]["value"] for t in found]),
         "last": interval_out([t["last"]["value"] for t in found]),
         "change": interval_out(changes)}
    if changes:
        o["change_median"] = rnd(median(changes), 3)
        o["change_iqr"] = [rnd(quantile(changes, 0.25), 3), rnd(quantile(changes, 0.75), 3)]
    if slopes:
        o["mean_slope_per_30d"] = interval_out(slopes, 4)
    if name in Z_VARS:
        o["direction"] = {d: sum(t["direction"] == d for t in changed)
                          for d in ("rising", "stable", "falling")}
    return o


def condition_summary(outs, name):
    definition = CONDITIONS[name]
    cs = [r["conditions"][name] for r in outs if name in r["conditions"]]
    if not cs:
        return None
    labels, n = definition["labels"], len(cs)
    two = [c for c in cs if c["pattern"] != "single_assessment"]
    matrix = [[0] * len(labels) for _ in labels]
    for c in two:
        matrix[labels.index(c["baseline"])][labels.index(c["last"])] += 1
    at_risk = [c for c in two if c["baseline"] == "none"]
    affected = [c for c in two if c["baseline"] != "none"]
    incident = [c for c in at_risk if c["pattern"] == "incident"]
    recovered = [c for c in affected if c["pattern"] == "recovered"]
    to_onset = [c["days_to_onset"] for c in incident]
    to_recover = [c["days_to_first_recovery"] for c in recovered]
    at_baseline = sum(c["baseline"] != "none" for c in cs)
    at_last = sum(c["last"] != "none" for c in cs)
    return {
        "label": definition["definition"],
        "assessed_participants": n,
        "baseline_prevalence": {"n": at_baseline, "percent": percent(at_baseline, n)},
        "last_prevalence": {"n": at_last, "percent": percent(at_last, n)},
        "followed_participants": len(two),
        "incidence": {
            "at_risk": len(at_risk), "new_cases": len(incident),
            "percent": percent(len(incident), len(at_risk)),
            "resolved_by_last_visit": sum(c["resolved"] for c in incident),
            "median_days_to_onset": rnd(median(to_onset), 0) if to_onset else None},
        "recovery": {
            "affected_at_baseline": len(affected), "recovered": len(recovered),
            "percent": percent(len(recovered), len(affected)),
            "sustained": sum(c["sustained_recovery"] for c in recovered),
            "relapsed": sum(c["pattern"] == "relapsed" for c in affected),
            "persistent": sum(c["pattern"] == "persistent" for c in affected),
            "median_days_to_first_recovery":
                rnd(median(to_recover), 0) if to_recover else None},
        "transitions": {"labels": labels, "baseline_by_last": matrix},
    }


def condition_summaries(outs):
    return {n: s for n in COND_NAMES if (s := condition_summary(outs, n))}


def retention(results, o):
    tolerance, n = o["schedule_tolerance_days"], len(results)
    follow = [[(r["v"]["date"] - res["rows"][0]["v"]["date"]).days for r in res["rows"]]
              for res in results]
    points = []
    for day in o["schedule_days"]:
        seen = sum(any(abs(d - day) <= tolerance for d in days) for days in follow)
        still = sum(days[-1] >= day - tolerance for days in follow)
        points.append({"day": day, "seen": seen, "percent_seen": percent(seen, n),
                       "still_in_follow_up": still,
                       "percent_still_in_follow_up": percent(still, n)})
    return {"tolerance_days": tolerance,
            "note": "Every analysed participant is counted as due at every scheduled day; "
                    "participants whose follow-up legitimately ended earlier (or who joined "
                    "late) lower the percentages.",
            "points": points}


def compare_groups(outs, groups, names):
    a, b = groups
    found = {}
    for name in names:
        x, y = ([r["trajectory"][name]["change"] for r in outs
                 if r.get("group") == g and r["trajectory"].get(name, {}).get("n", 0) >= 2]
                for g in groups)
        w = welch_difference(x, y)
        if w:
            found[name] = {"n": [len(x), len(y)], "mean_change": [rnd(mean(x), 3), rnd(mean(y), 3)],
                           "difference": rnd(w["difference"], 3), "se": rnd(w["se"], 3),
                           "df": None if w["df"] is None else rnd(w["df"], 1),
                           "ci95": [rnd(v, 3) for v in w["ci95"]]}
    return {"groups": [a, b],
            "note": f"Difference in mean change ({a} minus {b}) with a Welch 95% interval. "
                    "Unadjusted and descriptive: no allowance for baseline differences, "
                    "follow-up length, clustering or missing visits.",
            "outcomes": found}


def column_order(name):
    """Measurements and z-scores first, the rest roughly as JavaScript's localeCompare."""
    if name in PREFERRED:
        return PREFERRED.index(name), ""
    return len(PREFERRED), name.replace("_", "\x01").replace(".", "\x02")


def flat_table(results):
    columns, lines = set(), []
    for res in results:
        out, start = res["out"], res["rows"][0]["v"]["date"]
        for i, r in enumerate(res["rows"]):
            v = r["v"]
            record = {"participant_id": out["id"], "group": out.get("group"),
                      "sex": out.get("sex"), "visit": i + 1, "date": v["date"].isoformat(),
                      "days_since_baseline": (v["date"] - start).days, "age_months": v["age"]}
            for k, x in r["values"].items():
                record[k] = rnd(x, 3)
                columns.add(k)
            for n, state in r["states"].items():
                if state is not None:
                    record[f"cond_{n}"] = state
                    columns.add(f"cond_{n}")
            lines.append(record)
    used = [c for c in sorted(columns, key=column_order)
            if any(line.get(c) is not None for line in lines)]
    header = [*TABLE_BASE, *used]
    return {"columns": header,
            "note": "One row per participant-visit. Values left out of the analysis "
                    "(implausible, out of range, oedema) are null. cond_* columns are condition "
                    "states: 0 none, 1 present, 2 severe (or obesity); see "
                    "GET /longitudinal/reference?section=conditions.",
            "rows": [[line.get(c) for c in header] for line in lines]}


def brief(out):
    t = out["trajectory"]
    return {
        "id": out["id"],
        **{k: out[k] for k in ("group", "sex") if k in out},
        "visits": out["summary"]["visits"],
        "follow_up_days": out["summary"]["follow_up_days"],
        "z_scores": {k: {"baseline": t[k]["first"]["value"], "last": t[k]["last"]["value"],
                         "direction": t[k].get("direction")} for k in Z_VARS if k in t},
        "conditions": {k: c["pattern"] for k, c in out["conditions"].items()},
        "flags": len(out["flags"]),
    }


def cohort_warnings(results, excluded, errors, o):
    warnings = []
    if errors:
        warnings.append(f"{errors} WHO reference lookup(s) failed; the affected indicators are "
                        "listed under not_assessed in each participant's visits.")
    ageless = sum(all(r["v"]["age"] is None for r in res["rows"]) for res in results)
    if ageless and o.get("population") != "adult":
        warnings.append(f"{ageless} participant(s) had no age (birth_date, age_months or "
                        "baseline_age_months): no WHO z-scores or BMI classes for them.")
    sexless = sum("sex" not in res["out"] and any(
        r["v"]["age"] is not None and r["v"]["age"] < ADULT_FROM_MONTHS for r in res["rows"])
        for res in results)
    if sexless:
        warnings.append(f"{sexless} child participant(s) had no sex: no WHO z-scores for them.")
    if excluded:
        warnings.append(f"{len(excluded)} participant(s) were left out; see excluded.")
    once = sum(res["out"]["summary"]["visits"] < 2 for res in results)
    if once:
        warnings.append(f"{once} participant(s) have one visit only and contribute no change.")
    return warnings


def cohort(body, fetch_many):
    participants, excluded, o = read_cohort(body)
    results, errors = run(participants, o, fetch_many)
    outs = [r["out"] for r in results]
    warnings = cohort_warnings(results, excluded, errors, o)
    names = [n for n in PREFERRED if any(n in r["trajectory"] for r in outs)]
    names += sorted({n for r in outs for n in r["trajectory"] if "." in n})
    follow = [r["summary"]["follow_up_days"] for r in outs]
    per = [r["summary"]["visits"] for r in outs]
    flag_counts = {}
    for r in outs:
        for f in r["flags"]:
            flag_counts[f["code"]] = flag_counts.get(f["code"], 0) + 1
    summary = {
        "participants": {"submitted": len(body["participants"]), "analysed": len(outs),
                         "with_two_or_more_visits": sum(x >= 2 for x in per),
                         "excluded": len(excluded)},
        "visits": {"total": sum(per), "per_participant": spread(per), "excluded_values": {
            k: sum(r["summary"]["excluded_values"][k] for r in outs)
            for k in ("implausible", "out_of_range", "oedema_weight")}},
        "follow_up": {"days": spread(follow), **(
            {"retention": retention(results, o)} if "schedule_days" in o else {})},
        "data_quality_flags": flag_counts,
        "outcomes": {n: outcome_summary(outs, n) for n in names},
        "conditions": condition_summaries(outs),
    }
    groups = list(dict.fromkeys(r["group"] for r in outs if "group" in r))
    if groups:
        summary["groups"] = []
        for g in groups:
            members = [r for r in outs if r.get("group") == g]
            summary["groups"].append({
                "group": g, "n": len(members),
                "outcomes": {n: outcome_summary(members, n) for n in names},
                "conditions": condition_summaries(members)})
        ungrouped = sum("group" not in r for r in outs)
        if ungrouped:
            warnings.append(f"{ungrouped} participant(s) have no group and are left out of "
                            "by-group results.")
        if len(groups) == 2:
            summary["comparison"] = compare_groups(outs, groups, names)
    if o.get("include_visits"):
        listed = [{**res["out"], "warnings": res["warnings"]} for res in results]
    else:
        listed = [brief(r) for r in outs]
    data = {"cohort": summary, "participants": listed, "excluded": excluded,
            "warnings": warnings, "options": public_options(o), "source": SOURCE,
            "disclaimer": DISCLAIMER}
    if o.get("include_table"):
        data["table"] = flat_table(results)
    return data
