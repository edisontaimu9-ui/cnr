"""/epidemiology/analyse and /counts, ported from epidemiology.js.

Arithmetic on the request body only: nothing is stored and no database is read.
"""

import json
import math
from pathlib import Path

from cnr_api.research import intervals, quality, two_by_two
from cnr_api.research.epidemiology_rules import binary_rule, stringify

REFERENCE = json.loads(Path(__file__).with_name("epidemiology_reference.json").read_text())
LIMITS = REFERENCE["limits"]
DESIGNS = REFERENCE["designs"]
Refused = quality.Refused


def given(body, name):
    return not quality.absent(body.get(name))


def read_design(body):
    design = body.get("design")
    if not isinstance(design, str) or design not in DESIGNS:
        raise Refused(f"'design' must be one of: {', '.join(DESIGNS)}")
    return design


def read_codes(body):
    if not given(body, "missing_codes"):
        return []
    codes = body["missing_codes"]
    if not (isinstance(codes, list) and len(codes) <= 20
            and all(quality.is_num(c) or isinstance(c, str) for c in codes)):
        raise Refused("missing_codes must be a list of up to 20 numbers or strings "
                      "(for example [-99, 999])")
    return codes


def read_exposure(body, design, codes):
    """(yes/no rule or None, grouped exposure or None)."""
    rule = group = None
    if given(body, "exposure"):
        spec = body["exposure"]
        if isinstance(spec, dict) and given(spec, "reference"):
            variable, _, order, level_of = intervals.group_rule(
                {"variable": spec.get("variable"), "cutpoints": spec.get("cutpoints")},
                "exposure", codes)
            if not isinstance(spec["reference"], (str, int, float, bool)):
                raise Refused("exposure.reference must be one level of the exposure variable")
            group = {"variable": variable, "order": order, "level_of": level_of,
                     "reference": quality.text(spec["reference"]).strip()}
        else:
            rule = binary_rule(spec, "exposure", codes)
    if design == "case_control" and not rule and not group:
        raise Refused("a case_control analysis needs an 'exposure': the odds ratio is its only "
                      "estimate")
    return rule, group


def read_strata(body, codes):
    if not given(body, "strata"):
        return []
    sent, most = body["strata"], LIMITS["max_strata_variables"]
    if not isinstance(sent, list) or not 1 <= len(sent) <= most:
        raise Refused(f"'strata' must be a list of 1 to {most} variables")
    strata = []
    for i, spec in enumerate(sent):
        variable, name, order, level_of = intervals.group_rule(spec, f"strata[{i}]", codes)
        strata.append({"variable": variable, "name": name, "order": order, "level_of": level_of})
    if len({s["name"] for s in strata}) != len(strata):
        raise Refused("strata names must be different (give each a 'name' if the same variable "
                      "is cut twice)")
    return strata


def read_plan(body):
    if not isinstance(body, dict):
        raise Refused("Send a JSON object: { design, records, outcome, exposure?, strata?, ... }")
    design = read_design(body)
    records = body.get("records")
    if not isinstance(records, list) or not records:
        raise Refused("'records' must be a non-empty array of objects, one per participant")
    if len(records) > LIMITS["max_records"]:
        raise Refused(f"at most {LIMITS['max_records']} records per request ({len(records)} sent)")
    o = intervals.read_options(body)
    codes = read_codes(body)
    try:
        outcome = binary_rule(body.get("outcome"), "outcome", codes)
    except Refused as error:
        if not given(body, "outcome"):
            raise Refused("'outcome' is required: { variable, positive? | below? | at_or_above? "
                          "... }") from error
        raise
    exposure, group = read_exposure(body, design, codes)
    strata = read_strata(body, codes)

    adjust = []
    if given(body, "adjust_for"):
        sent = body["adjust_for"]
        if not isinstance(sent, list) or not sent:
            raise Refused("adjust_for must be a list of strata names")
        names = [s["name"] for s in strata]
        for name in sent:
            if name not in names:
                raise Refused(f"adjust_for '{quality.text(name)}' is not one of the strata "
                              f"({', '.join(names) or 'none given'})")
        adjust = list(dict.fromkeys(sent))
        if not exposure and not group:
            raise Refused("adjust_for needs an exposure")

    indicators = []
    if given(body, "indicators"):
        if design == "case_control":
            raise Refused("indicators are proportions of the sample and are not estimable in a "
                          "case_control design")
        sent, most = body["indicators"], LIMITS["max_indicators"]
        if not isinstance(sent, list) or not 1 <= len(sent) <= most:
            raise Refused(f"'indicators' must be a list of 1 to {most} binary indicators: "
                          "{ name, variable, below|... }")
        for i, spec in enumerate(sent):
            rule = binary_rule(spec, f"indicators[{i}]", codes)
            name = spec.get("name")
            rule.name = (name.strip()[:60] if isinstance(name, str) and name.strip()
                         else rule.variable)
            indicators.append(rule)
    means = []
    if given(body, "means"):
        sent, most = body["means"], LIMITS["max_means"]
        if not (isinstance(sent, list) and 1 <= len(sent) <= most
                and all(isinstance(m, str) and m.strip() for m in sent)):
            raise Refused(f"'means' must be a list of 1 to {most} numeric column names")
        means = [m.strip() for m in sent]
    time_column = None
    if given(body, "person_time"):
        if design != "cohort":
            raise Refused("person_time is only used in a cohort design (incidence rates need "
                          "follow-up time)")
        time_column = body["person_time"]
        if not isinstance(time_column, str) or not time_column.strip():
            raise Refused("person_time must be the name of a column holding each participant's "
                          "follow-up time")
        time_column = time_column.strip()
    baseline = None
    if given(body, "baseline_outcome"):
        if design != "cohort":
            raise Refused("baseline_outcome is only used in a cohort design (people who already "
                          "have the outcome at baseline are not at risk of a new case)")
        spec = body["baseline_outcome"]
        baseline = binary_rule({"variable": spec} if isinstance(spec, str) else spec,
                               "baseline_outcome", codes)
    return {"design": design, "records": records, "o": o, "codes": codes, "outcome": outcome,
            "exposure": exposure, "group": group, "strata": strata, "adjust": adjust,
            "indicators": indicators, "means": means, "time": time_column, "baseline": baseline}


def code_records(plan):
    """One coded row per usable record, with the reasons for what was left out."""
    excluded, examples, rows = {}, {}, []

    def bump(reason, *example):
        excluded[reason] = excluded.get(reason, 0) + 1
        # like the old API, a falsy first example is replaced by a later one
        if example and examples.get(reason) in (None, 0, ""):
            examples[reason] = example[0]

    codes, outcome, baseline = plan["codes"], plan["outcome"], plan["baseline"]
    exposure, group = plan["exposure"], plan["group"]
    not_objects = 0
    for record in plan["records"]:
        if not isinstance(record, dict):
            not_objects += 1
            continue
        row = {"out": None, "ex": None, "ex_level": None, "strata": {}, "pt": None, "means": {},
               "ind": []}
        c = outcome.code(record)
        if c == "bad":
            bump("outcome_unrecognised", record.get(outcome.variable))
        else:
            row["out"] = c
        if c is None:
            bump("outcome_missing")
        if baseline:
            found = baseline.code(record)
            if found == 1:
                bump("outcome_present_at_baseline")
                continue
            if found == "bad":
                bump("baseline_outcome_unrecognised", record.get(baseline.variable))
        if exposure:
            e = exposure.code(record)
            if e == "bad":
                bump("exposure_unrecognised", record.get(exposure.variable))
            elif e is None:
                bump("exposure_missing")
            else:
                row["ex"] = e
        elif group:
            level = group["level_of"](record)
            if level == "bad":
                bump("exposure_unrecognised", record.get(group["variable"]))
            elif level is None:
                bump("exposure_missing")
            else:
                row["ex_level"] = level
        for s in plan["strata"]:
            name = s["name"]
            level = s["level_of"](record)
            if level == "bad":
                bump(f"stratum_{name}_unrecognised", record.get(s["variable"]))
                level = None
            elif level is None:
                bump(f"stratum_{name}_missing")
            row["strata"][name] = level
        if plan["time"]:
            value = record.get(plan["time"])
            t = intervals.to_number(value)
            if intervals.missing(value, codes):
                bump("person_time_missing")
            elif not t >= 0:
                bump("person_time_invalid", value)
            else:
                row["pt"] = t
        for rule in plan["indicators"]:
            found = rule.code(record)
            if found == "bad":
                bump(f"indicator_{rule.name}_unrecognised", record.get(rule.variable))
                found = None
            row["ind"].append(found)
        for column in plan["means"]:
            value = record.get(column)
            t = intervals.to_number(value)
            ok = math.isfinite(t) and not intervals.missing(value, codes)
            row["means"][column] = t if ok else None
        rows.append(row)
    if not_objects:
        excluded["record_not_an_object"] = not_objects
    return rows, excluded, examples


def proportion_of(values):
    known = [v for v in values if v is not None]
    return sum(1 for v in known if v == 1), len(known)


def describe(rows, o):
    k, n = proportion_of(r["out"] for r in rows)
    return intervals.full_proportion(k, n, o) | {"n": n}


def levels_of(rows, name, order):
    groups = {}
    for r in rows:
        level = r["strata"][name]
        if level is not None:
            groups.setdefault(level, []).append(r)
    return groups, intervals.sort_levels(groups, order)


def cells(exposed, unexposed):
    a = sum(1 for r in exposed if r["out"] == 1)
    c = sum(1 for r in unexposed if r["out"] == 1)
    return {"a": a, "b": len(exposed) - a, "c": c, "d": len(unexposed) - c}


def rate_block(rows):
    """(events, person-time, records with both)."""
    timed = [r for r in rows if r["out"] is not None and r["pt"] is not None]
    return (sum(1 for r in timed if r["out"] == 1),
            intervals.total(r["pt"] for r in timed), len(timed))


def known(rows):
    return [r for r in rows if r["out"] is not None]


def compare(label, exposed, reference, plan, extra=None):
    design, o = plan["design"], plan["o"]
    case_control = design == "case_control"
    cell = cells(known(exposed), known(reference))
    a, b, c, d = (cell[k] for k in "abcd")
    out = {**(extra or {}), "comparison": label, **two_by_two.measures(cell, design, o)}
    if not case_control:
        out["exposed"] = out["exposed"] | intervals.full_proportion(a, a + b, o)
        out["unexposed"] = out["unexposed"] | intervals.full_proportion(c, c + d, o)
    else:
        out["exposure_prevalence"] = {
            "cases": intervals.full_proportion(a, a + c, o),
            "controls": intervals.full_proportion(b, b + d, o),
            "note": "share exposed among cases and among controls"}
    timed = plan["time"] and design == "cohort"
    if timed:
        out["rates"] = two_by_two.rate_measures(*rate_block(exposed)[:2],
                                                *rate_block(reference)[:2], o)
    if not plan["strata"]:
        return out
    out["stratified"] = {}
    for s in plan["strata"]:
        name, order = s["name"], s["order"]
        e, _ = levels_of(known(exposed), name, order)
        r, _ = levels_of(known(reference), name, order)
        levels = intervals.sort_levels(dict.fromkeys([*e, *r]), order)
        block = two_by_two.stratified(
            [(x, cells(e.get(x, []), r.get(x, []))) for x in levels], design, o)
        if timed:
            all_e, _ = levels_of(exposed, name, order)
            all_r, _ = levels_of(reference, name, order)
            groups = [(*rate_block(all_e.get(x, []))[:2], *rate_block(all_r.get(x, []))[:2])
                      for x in levels]
            for entry, group in zip(block["levels"], groups, strict=True):
                entry["rates"] = two_by_two.rate_measures(*group, o)
            block["mantel_haenszel"]["rate_ratio"] = two_by_two.mh_rate_ratio(groups, o)
        out["stratified"][name] = block
    if plan["adjust"]:
        out["adjusted"] = adjusted(exposed, reference, plan)
    return out


def adjusted(exposed, reference, plan):
    combos = {}
    for which, rows in enumerate((exposed, reference)):
        for row in known(rows):
            key = [row["strata"][name] for name in plan["adjust"]]
            if None not in key:
                combos.setdefault(" | ".join(key), ([], []))[which].append(row)
    most = LIMITS["max_adjust_cells"]
    if len(combos) > most:
        return {"not_estimable": f"adjust_for makes {len(combos)} cells (at most {most}): use "
                                 "fewer or wider strata"}
    block = two_by_two.stratified(
        [(k, cells(*v)) for k, v in combos.items()], plan["design"], plan["o"])
    return {"adjusted_for": plan["adjust"], "cells": len(combos),
            **{k: block[k] for k in ("mantel_haenszel", "heterogeneity", "crude_vs_adjusted")
               if k in block}}


def mean_summary(values, o):
    v = [x for x in values if x is not None]
    if not v:
        return {"n": 0, "mean": None}
    if len(v) == 1:
        return {"n": 1, "mean": quality.rnd(v[0], 3), "sd": None, "ci": None}
    s, m = intervals.sd(v), intervals.mean(v)
    se = s / math.sqrt(len(v)) * o["sqrt_deff"]
    t = intervals.t_quantile(1 - o["alpha"] / 2, max(1, len(v) / o["deff"] - 1))
    return {"n": len(v), "mean": quality.rnd(m, 3), "sd": quality.rnd(s, 3),
            "ci": [quality.rnd(m - t * se, 3), quality.rnd(m + t * se, 3)]}


def options_out(o):
    return {"confidence_level": o["level"], "ci_method": o["ci_method"],
            "design_effect": o["deff"]}


def check_rows(plan, rows, excluded, examples):
    if not rows:
        raise Refused("no usable records: every record was excluded")
    if not known(rows):
        why = ", ".join(f"{k}: {v}" for k, v in excluded.items())
        example = ""
        if "outcome_unrecognised" in examples:
            example = (f"; for example {stringify(examples['outcome_unrecognised'])} was not "
                       "recognised: say what counts as positive with outcome.positive or a "
                       "numeric rule")
        raise Refused(f"no record has a usable outcome ({why}{example})")
    most = LIMITS["max_levels"]
    for s in plan["strata"]:
        found, _ = levels_of(rows, s["name"], None)
        if len(found) > most:
            raise Refused(f"stratum '{s['name']}' has {len(found)} levels (at most {most}); "
                          "group it with cutpoints or recode it")


def analyse(body):
    plan = read_plan(body)
    design, o, strata, group = (plan[k] for k in ("design", "o", "strata", "group"))
    exposure, outcome, time = plan["exposure"], plan["outcome"], plan["time"]
    rows, excluded, examples = code_records(plan)
    check_rows(plan, rows, excluded, examples)
    found = list(dict.fromkeys(r["ex_level"] for r in rows if r["ex_level"] is not None))
    if len(found) > LIMITS["max_exposure_levels"] + 1:
        raise Refused(f"exposure has {len(found)} levels (at most "
                      f"{LIMITS['max_exposure_levels']} compared with the reference)")
    if group and group["reference"] not in found:
        raise Refused(f"exposure.reference '{group['reference']}' does not occur in the data "
                      f"(levels found: {', '.join(found[:12]) or 'none'})")

    case_control = design == "case_control"
    warnings = []
    definitions = {"outcome": outcome.text}
    if exposure:
        definitions["exposure"] = exposure.text
    if group:
        definitions["exposure"] = (f"{group['variable']}: each level against "
                                   f"'{group['reference']}'")
    if strata:
        definitions["strata"] = [{"name": s["name"], "variable": s["variable"],
                                  "levels": s["order"] or "as recorded"} for s in strata]
    if outcome.seen_negative:
        definitions["outcome_negative_values_seen"] = dict(outcome.seen_negative)
    data = {"design": design, "design_note": DESIGNS[design],
            "records": {"received": len(plan["records"]), "usable": len(rows),
                        "excluded_reasons": excluded,
                        **({"example_unrecognised_values": examples} if examples else {})},
            "definitions": definitions, "options": options_out(o)}
    if o["deff"] > 1:
        warnings.append(f"Design effect {quality.text(o['deff'])} applied to intervals and "
                        "p-values as supplied. Sampling weights and clustering are not "
                        "modelled: estimates are unweighted.")
    if o["deff"] == 1 and design == "cross_sectional":
        warnings.append("Intervals assume simple random sampling. For a cluster survey, send "
                        "design_effect from your survey software or the intervals will be too "
                        "narrow.")

    if not case_control:
        measure = ("prevalence" if design == "cross_sectional"
                   else "cumulative incidence (risk)")
        data["overall"] = {"measure": measure, **describe(rows, o)}
        if design == "cohort":
            data["overall"]["note"] = (
                "A cumulative incidence is a risk over the whole follow-up. It is only a true "
                "risk if follow-up was complete and the same length for everyone; otherwise use "
                "person-time rates.")
    else:
        cases, n = proportion_of(r["out"] for r in rows)
        data["overall"] = {"cases": cases, "controls": n - cases,
                           "note": "Case and control counts are set by the sampling, so no "
                                   "prevalence or risk is reported."}
    if time:
        events, person_time, n = rate_block(rows)
        data["overall"]["incidence_rate"] = two_by_two.rate(events, person_time, o) | {"n": n}

    comparisons = []
    if exposure:
        comparisons.append(compare("exposed vs unexposed",
                                   [r for r in rows if r["ex"] == 1],
                                   [r for r in rows if r["ex"] == 0], plan))
    elif group:
        base = group["reference"]
        reference = [r for r in rows if r["ex_level"] == base]
        for level in intervals.sort_levels(found, group["order"]):
            if level != base:
                comparisons.append(compare(
                    f"{level} vs {base} (reference)",
                    [r for r in rows if r["ex_level"] == level], reference, plan,
                    {"level": level, "reference": base}))
        if not group["order"] and comparisons:
            warnings.append("Each level is compared with the reference level on its own; with "
                            "several levels the p-values are not adjusted for multiple "
                            "comparisons.")
    if comparisons:
        data["comparisons"] = comparisons
        if case_control:
            warnings.append("Matched case-control studies need conditional analysis, which is "
                            "not provided: for matched data this odds ratio is biased towards "
                            "the null.")
    if (exposure or group) and design == "cross_sectional":
        warnings.append("A cross-sectional study cannot show that the exposure came before the "
                        "outcome: read ratios as associations (prevalence ratios), not risks.")

    if strata:
        data["by_stratum"] = {s["name"]: outcome_by_stratum(rows, s, plan) for s in strata}
    if plan["indicators"]:
        data["indicators"] = [indicator(rows, j, rule, plan)
                              for j, rule in enumerate(plan["indicators"])]
    if plan["means"]:
        data["means"] = [means_of(rows, column, plan) for column in plan["means"]]
    if warnings:
        data["warnings"] = warnings
    data["source"] = REFERENCE["source"]
    data["disclaimer"] = REFERENCE["disclaimer"]
    return data


def outcome_by_stratum(rows, s, plan):
    groups, levels = levels_of(rows, s["name"], s["order"])
    entries = []
    for level in levels:
        members = groups[level]
        if plan["design"] == "case_control":
            cases, n = proportion_of(r["out"] for r in members)
            entries.append({"level": level, "cases": cases, "controls": n - cases})
            continue
        entry = {"level": level, **describe(members, plan["o"])}
        if plan["time"]:
            entry["incidence_rate"] = two_by_two.rate(*rate_block(members)[:2], plan["o"])
        entries.append(entry)
    return {"variable": s["variable"],
            "records_without_a_value": sum(1 for r in rows if r["strata"][s["name"]] is None),
            "levels": entries}


def indicator(rows, j, rule, plan):
    def summary(members):
        k, n = proportion_of(r["ind"][j] for r in members)
        return intervals.full_proportion(k, n, plan["o"]) | {"n": n}

    entry = {"name": rule.name, "definition": rule.text, "overall": summary(rows)}
    if plan["strata"]:
        entry["by_stratum"] = {}
        for s in plan["strata"]:
            groups, levels = levels_of(rows, s["name"], s["order"])
            entry["by_stratum"][s["name"]] = [
                {"level": x, **summary(groups[x])} for x in levels]
    if rule.seen_negative:
        entry["negative_values_seen"] = dict(rule.seen_negative)
    return entry


def means_of(rows, column, plan):
    def summary(members):
        return mean_summary([r["means"][column] for r in members], plan["o"])

    entry = {"variable": column, "overall": summary(rows)}
    if plan["strata"]:
        entry["by_stratum"] = {}
        for s in plan["strata"]:
            groups, levels = levels_of(rows, s["name"], s["order"])
            entry["by_stratum"][s["name"]] = [
                {"level": x, **summary(groups[x])} for x in levels]
    return entry


def count_of(value):
    if quality.is_num(value) and quality.whole(value) and 0 <= value <= 1e9:
        return int(value)
    return None


def cell_of(table, path):
    cell = {k: count_of(table.get(k)) if isinstance(table, dict) else None for k in "abcd"}
    if None in cell.values():
        raise Refused(f"{path} needs whole numbers a, b, c, d: a = exposed with the outcome, "
                      "b = exposed without, c = unexposed with, d = unexposed without")
    return cell


def person_time(rates, name):
    if name not in rates:
        return math.nan
    value = rates[name]
    return 0 if value in (None, "") else quality.number(value)


def counts(body):
    if not isinstance(body, dict):
        raise Refused("Send a JSON object: { design, proportions?, table?, strata?, rates? }")
    design = read_design(body)
    o = intervals.read_options(body)
    if not any(given(body, k) for k in ("proportions", "table", "strata", "rates")):
        raise Refused("send at least one of: proportions, table, strata, rates")
    data = {"design": design, "design_note": DESIGNS[design], "options": options_out(o)}
    most = LIMITS["max_count_tables"]

    if given(body, "proportions"):
        if design == "case_control":
            raise Refused("proportions of the sample are not estimable in a case_control design")
        sent = body["proportions"]
        if not isinstance(sent, list) or not 1 <= len(sent) <= most:
            raise Refused(f"'proportions' must be a list of 1 to {most} items: "
                          "{ label?, events, n }")
        data["proportions"] = []
        for i, item in enumerate(sent):
            item = item if isinstance(item, dict) else {}
            k, n = count_of(item.get("events")), count_of(item.get("n"))
            if k is None or n is None or k > n or n == 0:
                raise Refused(f"proportions[{i}] needs whole numbers with 0 <= events <= n and "
                              "n > 0")
            label = item.get("label")
            data["proportions"].append(
                {"label": label[:80] if isinstance(label, str) else f"#{i + 1}",
                 **intervals.full_proportion(k, n, o)})
    if given(body, "table"):
        cell = cell_of(body["table"], "table")
        table = two_by_two.measures(cell, design, o)
        if design != "case_control":
            a, b, c, d = (cell[k] for k in "abcd")
            table["exposed"] = table["exposed"] | intervals.full_proportion(a, a + b, o)
            table["unexposed"] = table["unexposed"] | intervals.full_proportion(c, c + d, o)
        data["table"] = table
    if given(body, "strata"):
        sent = body["strata"]
        if not isinstance(sent, list) or not 2 <= len(sent) <= most:
            raise Refused(f"'strata' must be 2 to {most} tables: {{ label?, a, b, c, d }}")
        levels = []
        for i, item in enumerate(sent):
            cell = cell_of(item, f"strata[{i}]")
            label = item.get("label")
            levels.append((label[:80] if isinstance(label, str) else f"stratum {i + 1}", cell))
        data["stratified"] = two_by_two.stratified(levels, design, o)
    if given(body, "rates"):
        if design != "cohort":
            raise Refused("rates (events over person-time) are only used in a cohort design")
        rates = body["rates"] if isinstance(body["rates"], dict) else {}
        e1 = count_of(rates.get("events_exposed"))
        e0 = count_of(rates.get("events_unexposed"))
        t1 = person_time(rates, "person_time_exposed")
        t0 = person_time(rates, "person_time_unexposed")
        if e1 is None or e0 is None or not t1 >= 0 or not t0 >= 0:
            raise Refused("rates needs whole numbers events_exposed, events_unexposed and "
                          "non-negative person_time_exposed, person_time_unexposed")
        data["rates"] = two_by_two.rate_measures(e1, t1, e0, t0, o)
    data["source"] = REFERENCE["source"]
    data["disclaimer"] = REFERENCE["disclaimer"]
    return data
