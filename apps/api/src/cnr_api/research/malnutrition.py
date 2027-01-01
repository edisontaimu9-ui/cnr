"""POST /malnutrition/analyse, ported from malnutrition.js. Nothing is stored or corrected.

Measurement checks and z-scores come from the data quality engine.
"""

import json
import math
from pathlib import Path

from cnr_api.research import intervals, quality

REFERENCE = json.loads(Path(__file__).with_name("malnutrition_reference.json").read_text())

MAX_RECORDS = 2000
MAX_STRATA = 3
Z_KEYS = ("haz", "waz", "whz", "baz")
MUAC_SEVERE_CM = 11.5
MUAC_MODERATE_CM = 12.5
MUAC_MIN_MONTHS = 6
DEFAULTS = {"age_range": [0, 59], "flag_rule": "who", "z_source": "auto", "z_tolerance": 0.1,
            "include_table": False}
JME = REFERENCE["thresholds"]["public_health_significance"]
AGE_BANDS = ((0, 5), (6, 11), (12, 23), (24, 35), (36, 47), (48, 59), (60, 119), (120, 228))
TRUE_WORDS = {"true", "yes", "y", "1", "present", "positive"}
FALSE_WORDS = {"false", "no", "n", "0", "absent", "negative", "none"}
MISSING_WORDS = {"", "na", "n/a", "nan", "null", "."}


def state_below(z):
    return 2 if z < -3 else 1 if z < -2 else 0


# id -> the rule giving 0 none, 1 moderate (or overweight), 2 severe (or obesity)
STATES = {
    "stunting": state_below, "underweight": state_below, "wasting": state_below,
    "overweight_whz": lambda z: 2 if z > 3 else 1 if z > 2 else 0,
    "thinness": state_below,
    "overweight_baz": lambda z: 2 if z > 2 else 1 if z > 1 else 0,
}
SPECS = [{"id": key, **spec, "state": STATES[key]}
         for key, spec in REFERENCE["indicators"]["indicators"].items()]
CORE = [s["id"] for s in SPECS]
CIAF_GROUPS = REFERENCE["anthropometric_failure"]["groups"]
ACUTE_STRATA = ("gam_whz", "sam_whz", "gam_muac", "sam_muac")


def band_label(months):
    low, high = next((a, b) for a, b in AGE_BANDS if a <= months <= b or b == 228)
    return "120 months or more" if high == 228 else f"{low} to {high} months"


def parse_oedema(value, codes):
    """True, False, None (missing) or "bad"."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        if any(intervals.same(c, value) for c in codes):
            return None
        return value > 0 if math.isfinite(value) else "bad"
    if isinstance(value, str):
        word = value.strip().lower()
        if word in MISSING_WORDS or any(quality.text(c) == word for c in codes):
            return None
        if word in TRUE_WORDS:
            return True
        if word in FALSE_WORDS:
            return False
        n = quality.number(word)
        if math.isfinite(n):
            return n > 0
    return "bad"


def read_options(raw):
    o = dict(DEFAULTS)
    if quality.absent(raw):
        return o
    if not isinstance(raw, dict):
        raise quality.Refused("'options' must be an object")

    def bad(message):
        raise quality.Refused(f"options.{message}")

    def given(name):
        return not quality.absent(raw.get(name))

    if given("age_range"):
        r = raw["age_range"]
        if not (isinstance(r, list) and len(r) == 2
                and all(quality.is_num(x) and quality.whole(x) for x in r)
                and 0 <= r[0] <= r[1] <= 228):
            bad("age_range must be [from, to] in whole months, 0 <= from <= to <= 228")
        o["age_range"] = [int(x) for x in r]
    if given("flag_rule"):
        if raw["flag_rule"] not in ("who", "survey_mean", "both"):
            bad("flag_rule must be who, survey_mean or both")
        o["flag_rule"] = raw["flag_rule"]
    if given("z_source"):
        if raw["z_source"] not in ("auto", "supplied", "recomputed"):
            bad("z_source must be auto, supplied or recomputed")
        o["z_source"] = raw["z_source"]
    if given("z_tolerance"):
        n = quality.number(raw["z_tolerance"])
        if not 0.01 <= n <= 1:
            bad("z_tolerance must be between 0.01 and 1")
        o["z_tolerance"] = n
    if given("include_table"):
        if not isinstance(raw["include_table"], bool):
            bad("include_table must be true or false")
        o["include_table"] = raw["include_table"]
    return o


def read_request(body):
    if not isinstance(body, dict):
        raise quality.Refused("Send a JSON object: { records, columns?, z_columns?, oedema?, "
                              "strata?, options? }")
    records = body.get("records")
    if not isinstance(records, list) or not records:
        raise quality.Refused("'records' must be a non-empty array of objects, one per child")
    if len(records) > MAX_RECORDS:
        raise quality.Refused(f"at most {MAX_RECORDS} records per request ({len(records)} sent)")
    o = read_options(body.get("options"))
    o.update(intervals.read_options(body))
    codes = body.get("missing_codes")
    codes = codes if isinstance(codes, list) else []

    z_columns = {}
    if not quality.absent(body.get("z_columns")):
        if not isinstance(body["z_columns"], dict):
            raise quality.Refused('z_columns must be an object such as { "haz": "hc70", '
                                  '"whz": "hc72" }')
        for key, column in body["z_columns"].items():
            if key not in Z_KEYS:
                raise quality.Refused(f"z_columns.{key}: indicators are {', '.join(Z_KEYS)}")
            if not isinstance(column, str) or not column.strip():
                raise quality.Refused(f"z_columns.{key} must be a column name")
            z_columns[key] = column.strip()
    z_scale = 1
    if not quality.absent(body.get("z_scale")):
        z_scale = quality.number(body["z_scale"])
        if not 0 < z_scale <= 1000:
            raise quality.Refused("z_scale must be a positive number (1 for z-scores as they "
                                  "are, 100 for hundredths as in DHS files)")
    if o["z_source"] == "supplied" and not z_columns:
        raise quality.Refused("options.z_source 'supplied' needs z_columns")
    oedema = None
    if not quality.absent(body.get("oedema")):
        if not isinstance(body["oedema"], str) or not body["oedema"].strip():
            raise quality.Refused("oedema must be the name of a column (yes/no, true/false, "
                                  "1/0 or a grade)")
        oedema = body["oedema"].strip()
    strata = []
    if not quality.absent(body.get("strata")):
        given = body["strata"]
        if not isinstance(given, list) or not 1 <= len(given) <= MAX_STRATA:
            raise quality.Refused(f"'strata' must be a list of 1 to {MAX_STRATA} columns")
        strata = [intervals.group_rule(s, f"strata[{i}]", codes) for i, s in enumerate(given)]
        if len({name for _, name, _, _ in strata}) != len(strata):
            raise quality.Refused("strata names must be different (give each a 'name')")
    population = None
    if not quality.absent(body.get("population")):
        given = body["population"]
        if isinstance(given, dict) and given.get("children") is not None:
            given = given["children"]
        n = quality.number(given)
        if not (quality.whole(n) and 0 < n <= 2e9):
            raise quality.Refused("population must be { children: N }: the number of children "
                                  "in the age range in the population you are generalising to")
        population = int(n)
    return o, codes, z_columns, z_scale, oedema, strata, population


def z_summary(values, o):
    n = len(values)
    if n == 0:
        return {"n": 0}
    m = intervals.mean(values)
    if n < 2:
        return {"n": n, "mean": quality.rnd(m, 3)}
    s = intervals.sd(values)
    se = s / math.sqrt(n) * o["sqrt_deff"]
    t = intervals.t_quantile(1 - o["alpha"] / 2, max(1, n / o["deff"] - 1))
    return {"n": n, "mean": quality.rnd(m, 3), "sd": quality.rnd(s, 3),
            "ci": [quality.rnd(m - t * se, 3), quality.rnd(m + t * se, 3)]}


def count(kids, test):
    return sum(1 for k in kids if test(k))


def indicator_block(spec, kids, o, scope):
    z, (youngest, oldest) = spec["z_score"], spec["ages_months"]
    eligible = [k for k in kids if z in k["z"] and youngest <= k["age"] <= oldest]
    states = [spec["state"](k["z"][z]) for k in eligible]
    n = len(eligible)
    out = {"id": spec["id"], "label": spec["label"], "definition": spec["definition"],
           "ages_months": [max(youngest, scope[0]), min(oldest, scope[1])],
           **intervals.proportion(sum(1 for x in states if x > 0), n, o)}
    out["parts"] = {spec["parts"][i]: intervals.proportion(states.count(i + 1), n, o)
                    for i in (0, 1)}
    cuts = JME["thresholds_percent"].get(spec["id"])
    if cuts and scope[1] <= 59 and n > 0:
        out["public_health_significance"] = {
            "level": JME["levels"][sum(1 for c in cuts if out["percent"] >= c)],
            "thresholds_percent": cuts,
            "basis": "point estimate, children under 5 (UNICEF/WHO/World Bank)",
            **({"note": "your age range starts after birth: the thresholds are defined for "
                        "0 to 59 months"} if scope[0] > 0 else {})}
    out["mean_z"] = z_summary([k["z"][z] for k in eligible], o)
    return out


def below(k, key, cut):
    value = k["muac"] if key == "muac" else k["z"].get(key)
    return value is not None and value < cut


def has_oedema(k):
    return k["oedema"] is True


def both(k):
    return "whz" in k["z"] and k["muac"] is not None


def acute_blocks(kids, o):
    under5 = [k for k in kids if k["age"] <= 59]
    muac_kids = [k for k in under5 if k["age"] >= MUAC_MIN_MONTHS]
    out = {}

    def add(key, label, definition, group, assessed, is_case):
        eligible = [k for k in group if assessed(k)]
        out[key] = {"id": key, "label": label, "definition": definition,
                    **intervals.proportion(count(eligible, is_case), len(eligible), o)}

    for prefix, word, z, muac in (("gam", "Global", -2, MUAC_MODERATE_CM),
                                  ("sam", "Severe", -3, MUAC_SEVERE_CM)):
        mm = quality.text(muac * 10)
        add(f"{prefix}_whz", f"{word} acute malnutrition by WHZ",
            f"weight-for-height z < {z} or bilateral oedema", under5,
            lambda k: "whz" in k["z"] or has_oedema(k),
            lambda k, z=z: has_oedema(k) or below(k, "whz", z))
        add(f"{prefix}_muac", f"{word} acute malnutrition by MUAC",
            f"MUAC < {mm} mm or bilateral oedema; 6 to 59 months", muac_kids,
            lambda k: k["muac"] is not None or has_oedema(k),
            lambda k, muac=muac: has_oedema(k) or below(k, "muac", muac))
        add(f"{prefix}_combined", f"{word} acute malnutrition, WHZ or MUAC",
            f"weight-for-height z < {z}, or MUAC < {mm} mm, or bilateral oedema; 6 to 59 "
            "months, children with both measurements (or with oedema)", muac_kids,
            lambda k, z=z, muac=muac: (both(k) or has_oedema(k) or below(k, "whz", z)
                                       or below(k, "muac", muac)),
            lambda k, z=z, muac=muac: (has_oedema(k) or below(k, "whz", z)
                                       or below(k, "muac", muac)))
    # the old API lists all the global blocks first
    order = [f"{p}_{m}" for m in ("whz", "muac", "combined") for p in ("gam", "sam")]
    out = {key: out[key] for key in order}

    measured = [k for k in muac_kids if both(k)]
    n = len(measured)

    def part(c):
        return {"n": c, "percent": quality.rnd(c / n * 100, 1) if n else None}

    def overlap(z, muac):
        w = count(measured, lambda k: below(k, "whz", z))
        m = count(measured, lambda k: below(k, "muac", muac))
        wm = count(measured, lambda k: below(k, "whz", z) and below(k, "muac", muac))
        return {"children_with_both_measures": n, "whz_only": part(w - wm),
                "muac_only": part(m - wm), "both": part(wm), "neither": part(n - w - m + wm)}

    out["overlap"] = {
        "global": {"whz_cut": "z < -2", "muac_cut": "< 125 mm",
                   **overlap(-2, MUAC_MODERATE_CM)},
        "severe": {"whz_cut": "z < -3", "muac_cut": "< 115 mm", **overlap(-3, MUAC_SEVERE_CM)},
        "note": "WHZ and MUAC identify overlapping but different children; a programme or "
                "survey that uses only one will miss the others"}
    return out


def ciaf_group(z):
    wasted, stunted, light = (z[k] < -2 for k in ("whz", "haz", "waz"))
    if wasted:
        return "D" if stunted else "C" if light else "B"
    if stunted:
        return "E" if light else "F"
    return "Y" if light else "A"


def ciaf_block(kids, o):
    group = [k for k in kids if k["age"] <= 59 and k["ciaf"]]
    n = len(group)
    wasted = [k for k in group if k["z"]["whz"] < -2]
    stunted = count(wasted, lambda k: k["z"]["haz"] < -2)
    return {
        "children_with_all_three_z_scores": n,
        "ciaf": {"definition": "any of wasting (WHZ < -2), stunting (HAZ < -2) or underweight "
                               "(WAZ < -2): groups B to F and Y",
                 **intervals.proportion(count(group, lambda k: k["ciaf"] != "A"), n, o)},
        "concurrent_wasting_and_stunting": {
            "definition": "WHZ < -2 and HAZ < -2",
            **intervals.proportion(count(wasted, lambda k: k["z"]["haz"] < -2), n, o)},
        "among_wasted_children_also_stunted": {
            "n": len(wasted),
            **(intervals.proportion(stunted, len(wasted), o) if wasted else {})},
        "groups": {key: {"description": words,
                         **intervals.proportion(count(group, lambda k, key=key: k["ciaf"] == key), n, o)}
                   for key, words in CIAF_GROUPS.items()},
        "note": "Svedberg's groups A to F plus Y (underweight only, Nandy et al.). Children are "
                "counted only when all three z-scores are valid."}


def homogeneity(levels, o):
    usable = [x for x in levels if x["n"] > 0]
    total = sum(x["n"] for x in usable)
    cases = sum(x["cases"] for x in usable)
    if len(usable) < 2 or cases in (0, total):
        return None
    chi, small = 0, False
    for x in usable:
        e1 = x["n"] * cases / total
        e0 = x["n"] - e1
        chi += (x["cases"] - e1) ** 2 / e1 + (x["n"] - x["cases"] - e0) ** 2 / e0
        small = small or e1 < 5 or e0 < 5
    df = len(usable) - 1
    return {"test": "chi-square test of equal prevalence across groups",
            "chi_square": quality.rnd(chi, 3), "df": df,
            "p": quality.rnd(quality.chi2_sf(chi / o["deff"], df), 5),
            **({"note": "an expected count is below 5: treat the p-value as approximate"}
               if small else {})}


def stratum_block(kids, o, specs, acute):
    found = {}
    for spec in specs:
        b = indicator_block(spec, kids, o, [0, 228])
        if b["n"] > 0:
            found[spec["id"]] = {
                "n": b["n"], "cases": b["cases"], "percent": b["percent"],
                "ci_percent": b["ci_percent"],
                "severe_percent": b["parts"][spec["parts"][1]]["percent"],
                "mean_z": b["mean_z"].get("mean")}
    if acute:
        blocks = acute_blocks(kids, o)
        for key in ACUTE_STRATA:
            b = blocks[key]
            if b["n"] > 0:
                found[key] = {k: b[k] for k in ("n", "cases", "percent", "ci_percent")}
    return {"n": len(kids), "indicators": found}


def strata_summary(name, groups, order, o, specs, acute):
    levels = [{"level": level, **stratum_block(groups[level], o, specs, acute)}
              for level in order if groups.get(level)]
    tests = {}
    for key in [s["id"] for s in specs] + (["gam_whz", "gam_muac"] if acute else []):
        found = homogeneity([x["indicators"][key] for x in levels if key in x["indicators"]], o)
        if found:
            tests[key] = found
    return {"name": name, "levels": levels,
            **({"difference_between_groups": tests} if tests else {})}


def group_by(kids, key_of):
    groups = {}
    for k in kids:
        key = key_of(k)
        if key is not None:
            groups.setdefault(key, []).append(k)
    return groups


def level_order(levels):
    numbers = {x: quality.number(x) for x in levels}
    if all(math.isfinite(n) for n in numbers.values()):
        return sorted(levels, key=numbers.get)
    return sorted(levels, key=lambda x: (x.casefold(), x.swapcase()))


def supplied_z(record, column, codes, scale):
    raw = record.get(column)
    if isinstance(raw, str):
        trimmed = raw.strip()
        if trimmed.lower() in MISSING_WORDS or any(quality.text(c) == trimmed for c in codes):
            return None
        n = quality.number(trimmed)
        return n / scale if math.isfinite(n) else None
    if quality.is_num(raw) and not any(intervals.same(c, raw) for c in codes):
        return raw / scale
    return None


def analyse(body, fetch_many, today=None):
    o, codes, z_columns, z_scale, oedema, strata, population = read_request(body)
    records = [r if isinstance(r, dict) else {} for r in body["records"]]

    keep = [*z_columns.values(), *([oedema] if oedema else []), *(s[0] for s in strata)]
    sent = {"records": body["records"],
            **{k: body[k] for k in ("columns", "units", "missing_codes", "date_format")
               if not quality.absent(body.get(k))},
            **({"keep": list(dict.fromkeys(keep))[:20]} if keep else {}),
            "options": {"flag_rule": o["flag_rule"], "max_issue_records": 0}}
    audit, rows = quality.audit(sent, fetch_many, today, with_rows=True)
    warnings = list(audit.get("warnings", []))

    excluded = {"no_age": 0, "outside_age_range": 0, "no_valid_z_score": 0}
    flagged, bad_oedema, kids = {}, [], []
    compared = mismatching = 0
    difference = 0
    young, old = o["age_range"]
    for r in rows:
        if r["age"] is None:
            excluded["no_age"] += 1
            continue
        if not young <= r["age"] <= old:
            excluded["outside_age_range"] += 1
            continue
        record = records[r["index"]]
        k = {"index": r["index"], "id": r["id"], "sex": r["sex"], "age": r["age"], "z": {},
             "muac": r["muac"], "oedema": None, "strata": {}}
        for key in Z_KEYS:
            own = r["z"].get(key)
            own_flag = key in r["z_flag"]
            given = (supplied_z(record, z_columns[key], codes, z_scale)
                     if key in z_columns else None)
            low, high = quality.Z_LIMITS[key]
            given_flag = given is not None and not low <= given <= high
            if given is not None and own is not None and not given_flag and not own_flag:
                compared += 1
                difference += given - own
                mismatching += abs(given - own) > o["z_tolerance"]
            use_given = o["z_source"] == "supplied" or (
                o["z_source"] == "auto" and given is not None)
            value, flag = (given, given_flag) if use_given else (own, own_flag)
            if value is None:
                continue
            if flag:
                flagged[key] = flagged.get(key, 0) + 1
            else:
                k["z"][key] = value
        if oedema:
            found = parse_oedema(record.get(oedema), codes)
            if found == "bad":
                bad_oedema.append(record.get(oedema))
            else:
                k["oedema"] = found
        for _, name, _, level_of in strata:
            level = level_of(record)
            k["strata"][name] = None if level == "bad" else level
        if not k["z"] and k["muac"] is None and k["oedema"] is not True:
            excluded["no_valid_z_score"] += 1
            continue
        k["ciaf"] = ciaf_group(k["z"]) if {"haz", "waz", "whz"} <= set(k["z"]) else None
        kids.append(k)
    if not kids:
        counts = ", ".join(f"{a}: {b}" for a, b in excluded.items())
        raise quality.Refused(
            f"no child could be analysed ({counts}). Check that age and sex are mapped "
            "(columns) or that z_columns are given, and the age range (options.age_range, "
            f"{young} to {old} months)")
    if bad_oedema:
        example = json.dumps(bad_oedema[0], separators=(",", ":"), ensure_ascii=False)
        warnings.append(f"{len(bad_oedema)} oedema value(s) were not recognised and treated as "
                        f"missing (for example {example}): use yes/no, true/false, 1/0 or a "
                        "grade.")
    if not oedema:
        warnings.append("No oedema column was given: acute malnutrition by WHZ or MUAC counts "
                        "children without oedema, so SAM and GAM can be under-estimated where "
                        "kwashiorkor occurs.")
    if o["deff"] == 1:
        warnings.append("Intervals assume simple random sampling. For a cluster survey send "
                        "design_effect from your survey software; sampling weights are not "
                        "applied.")

    scope = o["age_range"]
    specs = [s for s in SPECS
             if s["ages_months"][1] >= young and s["ages_months"][0] <= old]
    under5 = young <= 59
    sample = {
        "records_received": len(records), "children_analysed": len(kids),
        "age_range_months": scope,
        "excluded": {**excluded, "implausible_z_scores_removed": flagged},
        "sex": {"boys": count(kids, lambda k: k["sex"] == "boys"),
                "girls": count(kids, lambda k: k["sex"] == "girls"),
                "unknown": count(kids, lambda k: not k["sex"])},
        **({"z_source": o["z_source"], "z_columns": z_columns, "z_scale": z_scale}
           if z_columns else {"z_source": "recomputed from measurements"})}
    if compared:
        share = mismatching / compared
        sample["supplied_vs_recomputed"] = {
            "compared": compared, "mismatching": mismatching,
            "percent_mismatching": quality.rnd(share * 100, 1),
            "mean_difference": quality.rnd(difference / compared, 3),
            "tolerance": o["z_tolerance"],
            "note": ("many supplied z-scores differ from the WHO standards recomputed here: a "
                     "different reference, an age or unit problem, or the wrong z_scale"
                     if share > 0.1 else
                     "supplied z-scores agree with the WHO standards recomputed here")}
    data = {"sample": sample,
            "options": {"confidence_level": o["level"], "ci_method": o["ci_method"],
                        "design_effect": o["deff"], "flag_rule": o["flag_rule"]}}
    blocks = {s["id"]: indicator_block(s, kids, o, scope) for s in specs}
    data["indicators"] = {key: b for key, b in blocks.items() if b["n"] > 0}
    if under5:
        data["acute_malnutrition"] = acute_blocks(kids, o)
        data["anthropometric_failure"] = ciaf_block(kids, o)
    summaries = {z: z_summary([k["z"][z] for k in kids if z in k["z"]], o) for z in Z_KEYS}
    data["z_scores"] = {z: s for z, s in summaries.items() if s["n"] > 0}
    for summary in data["z_scores"].values():
        if "sd" in summary:
            summary["note"] = ("the WHO standard has a mean of 0 and an SD of 1; an SD far from "
                               "1 can mean measurement error or a mixed population")

    labels = [band_label(a) for a, b in AGE_BANDS if b >= young and a <= old]
    data["by_stratum"] = [strata_summary(
        "age group", group_by(kids, lambda k: band_label(k["age"])), labels, o, specs, under5)]
    if any(k["sex"] for k in kids):
        data["by_stratum"].append(strata_summary(
            "sex", group_by(kids, lambda k: k["sex"]), ["boys", "girls"], o, specs, under5))
    for _, name, order, _ in strata:
        groups = group_by(kids, lambda k, name=name: k["strata"][name])
        if len(groups) > intervals.MAX_LEVELS:
            raise quality.Refused(
                f"stratum '{name}' has {len(groups)} levels (at most {intervals.MAX_LEVELS}): "
                "group it with cutpoints or recode it")
        order = [x for x in order if x in groups] if order else level_order(groups)
        entry = strata_summary(name, groups, order, o, specs, under5)
        without = count(kids, lambda k, name=name: k["strata"][name] is None)
        if without:
            entry["children_without_a_value"] = without
        data["by_stratum"].append(entry)

    if population:
        pick = [b for b in data["indicators"].values() if b["id"] in CORE]
        if under5:
            pick += [data["acute_malnutrition"][key]
                     for key in (*ACUTE_STRATA, "gam_combined", "sam_combined")]

        def cases(percent):
            return math.floor(percent / 100 * population + 0.5)

        data["expected_cases"] = {
            "population_children": population,
            "indicators": [{"id": b["id"], "expected": cases(b["percent"]),
                            "ci": [cases(p) for p in b["ci_percent"]]}
                           for b in pick if b["n"] > 0],
            "note": "prevalent cases at the time of the survey (prevalence x population), not "
                    "new cases over a year; only as representative as the sample"}

    if o["include_table"]:
        data["table"] = table(kids, [name for _, name, _, _ in strata])
    data["data_quality"] = {
        "records_with_excluded_values": audit["summary"]["records_with_excluded_values"],
        "records_with_warnings": audit["summary"]["records_with_warnings"],
        "z_scores_flagged_percent": audit["survey_indicators"]["flagged"]["percent"],
        **({"suspected_unit_errors": audit["suspected_unit_errors"]}
           if "suspected_unit_errors" in audit else {}),
        "note": "for the full audit (digit preference, age heaping, sex and age ratios, by "
                "team) send the same records to POST /data-quality/audit"}
    if warnings:
        data["warnings"] = warnings
    data["source"] = REFERENCE["source"]
    data["disclaimer"] = REFERENCE["disclaimer"]
    return data


def table(kids, strata_names):
    def state(spec, k):
        z, (youngest, oldest) = spec["z_score"], spec["ages_months"]
        if z in k["z"] and youngest <= k["age"] <= oldest:
            return spec["state"](k["z"][z])
        return None

    def low_muac(k):
        if k["muac"] is None or not MUAC_MIN_MONTHS <= k["age"] <= 59:
            return None
        return 2 if k["muac"] < MUAC_SEVERE_CM else 1 if k["muac"] < MUAC_MODERATE_CM else 0

    sexes = {"boys": "male", "girls": "female"}
    return {
        "columns": ["index", "id", "sex", "age_months", "age_group", *Z_KEYS, "muac_mm",
                    "oedema", *CORE, "low_muac", "ciaf_group", *strata_names],
        "note": "State columns: 0 = not present, 1 = moderate (or overweight), 2 = severe (or "
                "obesity); null = not assessable. low_muac: 0 normal, 1 moderate (< 125 mm), "
                "2 severe (< 115 mm).",
        "rows": [[
            k["index"], k["id"], sexes.get(k["sex"]), k["age"], band_label(k["age"]),
            *(quality.rnd(k["z"][z]) if z in k["z"] else None for z in Z_KEYS),
            quality.rnd(k["muac"] * 10, 0) if k["muac"] is not None else None, k["oedema"],
            *(state(s, k) for s in SPECS), low_muac(k), k["ciaf"],
            *(k["strata"][name] for name in strata_names),
        ] for k in kids]}
