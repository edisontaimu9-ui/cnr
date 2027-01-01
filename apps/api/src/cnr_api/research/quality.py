"""POST /data-quality/audit, ported from dataQuality.js. Nothing is stored or corrected."""

import calendar
import datetime as dt
import json
import math
import re
from pathlib import Path

from cnr_api.clinical import growth
from cnr_api.research import harmonise as h
from cnr_api.research import variables as v
from cnr_api.research.stats import binomial_two_sided, chi2_sf
from cnr_api.research.zscores import child_z_scores

REFERENCE = json.loads(Path(__file__).with_name("quality_reference.json").read_text())
MAX_RECORDS, MAX_GROUPS, MAX_ISSUE_RECORDS, CHUNK = 2000, 50, 2000, 500
DEFAULTS = {"flag_rule": "who", "flag_range": 3, "z_tolerance": 0.1, "bmi_tolerance": 0.5,
            "sd_range": [0.8, 1.2], "min_n": 30, "age_range": [6, 59], "max_issue_records": 200,
            "include_table": False, "heaping_top_digit_share": 0.2, "age_heaping_ratio": 2,
            "age_ratio_expected": None}
Z_NAMES = ("haz", "waz", "whz", "baz", "hcz", "muacz")
Z_LIMITS = {"waz": (-6, 5), "haz": (-6, 6), "whz": (-5, 5), "baz": (-5, 5), "hcz": (-5, 5),
            "muacz": (-5, 5)}
MUAC_BANDS = ((1.0, "excellent"), (1.5, "good"), (2.0, "acceptable"))
MEASURES = (("weight", "weight"), ("height", "height"), ("length", "length"), ("muac", "muac"),
            ("hc", "head circumference"))
RANK = {"error": 3, "warning": 2, "info": 1}
DIGIT_NOTE = (
    "heaping_index is 0 for evenly spread digits and about 100 when every value ends in one "
    "digit; it is corrected for chance (9 is the chi-square expected from even digits), so "
    "groups of different sizes can be compared. p alone is not enough with large n")


class Refused(ValueError):
    pass


def absent(x):
    return x is None or x == ""


def is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def number(x):
    """Number(x) of the old API, for options and supplied z-scores."""
    if isinstance(x, bool):
        return int(x)
    if is_num(x):
        return x
    if isinstance(x, str) and "_" not in x:
        try:
            found = float(x.strip())
        except ValueError:
            return math.nan
        return found if math.isfinite(found) else math.nan
    return math.nan


def rnd(x, places=2):
    return growth.rnd(x, places) + 0 if is_num(x) else x


def text(x):
    return v.text_of(x)


def whole(x):
    return math.isfinite(x) and x == int(x)


def read_options(raw):
    o = dict(DEFAULTS)
    if absent(raw):
        return o
    if not isinstance(raw, dict):
        raise Refused("'options' must be an object")

    def bad(message):
        raise Refused(f"options.{message}")

    def given(name):
        return not absent(raw.get(name))

    if given("flag_rule"):
        if raw["flag_rule"] not in ("who", "survey_mean", "both"):
            bad("flag_rule must be who, survey_mean or both")
        o["flag_rule"] = raw["flag_rule"]
    for name, low, high, unit in (
            ("flag_range", 1, 6, " (z-score units from the survey mean)"),
            ("z_tolerance", 0.01, 1, ""), ("bmi_tolerance", 0.05, 5, " kg/m2")):
        if given(name):
            n = number(raw[name])
            if not low <= n <= high:
                bad(f"{name} must be between {text(low)} and {text(high)}{unit}")
            o[name] = n
    if given("sd_range"):
        r = raw["sd_range"]
        if not (isinstance(r, list) and len(r) == 2 and all(map(is_num, r))
                and 0 < r[0] < r[1] <= 5):
            bad("sd_range must be [low, high] with 0 < low < high <= 5")
        o["sd_range"] = r
    if given("min_n"):
        n = number(raw["min_n"])
        if not (whole(n) and 10 <= n <= 1000):
            bad("min_n must be a whole number from 10 to 1000")
        o["min_n"] = int(n)
    if given("age_range"):
        r = raw["age_range"]
        if not (isinstance(r, list) and len(r) == 2 and all(is_num(x) and whole(x) for x in r)
                and 0 <= r[0] < r[1] <= 228):
            bad("age_range must be [from, to] in whole months, 0 <= from < to <= 228")
        o["age_range"] = [int(x) for x in r]
    if given("max_issue_records"):
        n = number(raw["max_issue_records"])
        if not (whole(n) and 0 <= n <= MAX_ISSUE_RECORDS):
            bad(f"max_issue_records must be a whole number from 0 to {MAX_ISSUE_RECORDS}")
        o["max_issue_records"] = int(n)
    if given("include_table"):
        if not isinstance(raw["include_table"], bool):
            bad("include_table must be true or false")
        o["include_table"] = raw["include_table"]
    if given("age_ratio_expected"):
        n = number(raw["age_ratio_expected"])
        if not 0 < n < 1:
            bad("age_ratio_expected must be a proportion between 0 and 1")
        o["age_ratio_expected"] = n
    return o


def parse_iso(value):
    found = re.match(r"(\d{4})-(\d{2})-(\d{2})", value, re.ASCII) if isinstance(value, str) else None
    if not found:
        return None
    try:
        return dt.date(*map(int, found.groups()))
    except ValueError:
        return None


def completed_months(born, visit):
    months = (visit.year - born.year) * 12 + visit.month - born.month
    last = calendar.monthrange(visit.year, visit.month)[1]
    if visit.day < born.day and not (visit.day == last and born.day > last):
        months -= 1
    return months


def describe(xs):
    n = len(xs)
    if n == 0:
        return {"n": 0}
    mean = sum(xs) / n
    if n < 3:
        return {"n": n, "mean": rnd(mean, 3)}
    m2, m3, m4 = (sum((x - mean) ** k for x in xs) / n for k in (2, 3, 4))
    return {"n": n, "mean": rnd(mean, 3), "sd": rnd(math.sqrt(m2 * n / (n - 1)), 3),
            "skewness": rnd(m3 / m2 ** 1.5, 2) if m2 > 0 else None,
            "excess_kurtosis": rnd(m4 / (m2 * m2) - 3, 2) if m2 > 0 else None}


def digit_profile(raws, min_n):
    """Terminal-digit counts of the numbers as written, at their finest decimal place (max 2)."""
    numbers, places = [], 0
    for raw in raws:
        written = None
        if is_num(raw):
            x, written = raw, text(raw)
        elif isinstance(raw, str):
            found = re.match(r"\s*(-?\d+(?:\.\d+)?)", raw, re.ASCII)
            if found:
                x, written = float(found[1]), found[1]
        if written is None or not math.isfinite(x):
            continue
        decimals = re.search(r"\.(\d+)", written)
        if decimals:
            places = max(places, min(2, len(decimals[1])))
        numbers.append(x)
    n = len(numbers)
    if n < min_n:
        return {"n": n, "assessed": False,
                "reason": f"needs at least {min_n} values ({n} found)"}
    counts = [0] * 10
    for x in numbers:
        counts[int(abs(math.floor(x * 10 ** places + 0.5)) % 10)] += 1
    expected = n / 10
    chi = sum((c - expected) ** 2 / expected for c in counts)
    top = counts.index(max(counts))
    return {
        "n": n, "assessed": True,
        "resolution": "whole units" if places == 0 else f"{10 ** -places} units",
        "percent_by_digit": [rnd(c / n * 100, 1) for c in counts],
        "top_digit": top, "top_digit_percent": rnd(counts[top] / n * 100, 1),
        "percent_0_or_5": rnd((counts[0] + counts[5]) / n * 100, 1),
        "chi_square": rnd(chi, 2), "p": rnd(chi2_sf(chi, 9), 5),
        "heaping_index": rnd(math.sqrt(max(0, chi - 9) / (n * 9)) * 100, 1),
        "note": DIGIT_NOTE,
    }


def issue(code, severity, variable, message, **extra):
    return ({"code": code, "severity": severity} | ({"variable": variable} if variable else {})
            | {"message": message} | extra)


def standardise(body, records, keep):
    """Step 1: POST /research/harmonise over the records, in chunks."""
    passed = {k: body[k] for k in ("columns", "units", "missing_codes", "date_format")
              if not absent(body.get(k))}
    if keep:
        passed["keep"] = list(dict.fromkeys(keep))
    values, flags = [{}] * len(records), [[]] * len(records)
    mapping, warnings = None, {}
    for start in range(0, len(records), CHUNK):
        try:
            data = h.harmonise(passed | {"records": records[start:start + CHUNK],
                                         "implausible": "flag"})
        except h.Refused as error:
            raise Refused(str(error)) from error
        if mapping is None:
            mapping = data["columns"]
        warnings.update(dict.fromkeys(data.get("warnings") or []))
        for r in data["records"]:
            at = start + r["index"]
            values[at] = r.get("standardised") or {}
            flags[at] = [f for f in r.get("flags") or [] if f.get("severity") != "info"]
    return values, flags, mapping or [], list(warnings)


def check_record(i, record, values, flags, ctx):
    """Step 2: the values and the consistency checks of one record."""
    columns, id_column, group_by, supplied, today, o = ctx
    issues, dropped = [], set()

    def add(*args, **extra):
        issues.append(issue(*args, **extra))

    for f in flags:
        extra = {k: f[k] for k in ("possible_units", "column") if f.get(k)}
        add(f["code"], "error", f.get("variable"), f["message"], **extra)
        if f.get("variable") and f["code"] in ("out_of_range", "not_numeric",
                                                "unrecognised_unit"):
            dropped.add(f["variable"])

    def val(name):
        cell = values.get(name)
        return cell["value"] if cell and is_num(cell.get("value")) and name not in dropped else None

    def date(name):
        return parse_iso(values[name]["value"]) if values.get(name) else None

    group = record.get(group_by) if group_by else None
    record_id = record.get(id_column) if id_column else None
    row = {"index": i, "id": None if absent(record_id) else record_id,
           "group": None if absent(group) else text(group).strip()[:60],
           "issues": issues, "dropped": dropped,
           "raw": lambda name: record.get(columns[name]) if name in columns else None}
    sex = (values.get("sex") or {}).get("value")
    row["sex"] = growth.SEXES.get(text(sex).strip().lower()) if sex else None

    born, visit = date("date-of-birth"), date("assessment-date")
    from_dates = None
    if born and visit:
        from_dates = completed_months(born, visit)
        if from_dates < 0:
            add("visit_before_birth", "error", "assessment-date",
                "The assessment date is before the date of birth; age was not used.")
            from_dates = None
    if born and born > today:
        add("future_date", "error", "date-of-birth", "The date of birth is in the future.")
    if visit and visit > today:
        add("future_date", "error", "assessment-date", "The assessment date is in the future.")
    column_age, in_months = None, False
    years = val("age-years")
    if years is not None:
        original = values["age-years"].get("original")
        in_months = isinstance(original, dict) and original.get("unit") == "mo"
        column_age = (math.floor(original["value"] + 0.5) if in_months
                      else math.floor(years * 12 + 1e-6))
    if from_dates is not None and column_age is not None and abs(from_dates - column_age) > 1:
        add("age_mismatch", "warning", "age-years",
            f"Age column gives {column_age} months but the dates give {from_dates}; the dates "
            "were used.")
    age = from_dates if from_dates is not None else column_age
    source = ("dates" if from_dates is not None else None if column_age is None
              else "months_column" if in_months else "years_column")
    if source == "years_column":
        add("age_from_whole_years", "info", "age-years",
            "Age was given in years, so months are approximate and z-scores can shift.")
    if age is not None and age < 0:
        age, source = None, None
    row["age"], row["age_source"] = age, source

    row["weight"] = val("weight")
    length, height = val("length"), val("height")
    row["measured"] = row["height"] = None
    older = age is not None and age >= 24
    if length is not None and height is not None:
        row["height"] = height if older else length
        row["measured"] = "standing" if row["height"] == height and older else "lying"
    elif length is not None:
        row["height"], row["measured"] = length, "lying"
    elif height is not None:
        row["height"], row["measured"] = height, "standing"
    if row["measured"] == "standing" and age is not None and age < 24:
        add("standing_height_under_24_months", "info", "height",
            "Height (standing) was given for a child under 24 months; the WHO position "
            "adjustment was applied in the z-score.")
    if row["measured"] == "lying" and older:
        add("lying_length_from_24_months", "info", "length",
            "Length (lying) was given for a child of 24 months or more; the WHO position "
            "adjustment was applied in the z-score.")
    row["muac"], row["hc"] = val("muac"), val("hc")
    weight, tall = row["weight"], row["height"]
    if weight is not None and tall is not None and weight > tall:
        add("weight_exceeds_height", "error", "weight",
            f"Weight ({text(rnd(weight))} kg) is more than height ({text(rnd(tall))} cm): the "
            "two columns may be swapped. Both were left out.")
        dropped.update(("weight", "length" if row["measured"] == "lying" else "height"))
        row["weight"] = row["height"] = None
    bmi = (values.get("bmi") or {}).get("value")
    if is_num(bmi) and row["weight"] is not None and row["height"]:
        computed = row["weight"] / (row["height"] / 100) ** 2
        if abs(computed - bmi) > o["bmi_tolerance"]:
            add("bmi_mismatch", "warning", "bmi",
                f"Recorded BMI {text(rnd(bmi))} differs from {text(rnd(computed))} worked out "
                "from weight and height.", recorded=rnd(bmi), computed=rnd(computed))
    row["supplied"] = {}
    for name, column in supplied.items():
        given = record.get(column)
        if is_num(given) or (isinstance(given, str) and given.strip()):
            n = number(given)
            if math.isfinite(n):
                row["supplied"][name] = n
    return row


def same(value):
    """A comparable form, so 12 and 12.0 are one number as they were in the old API."""
    return float(value) if is_num(value) else value


def duplicates(rows, has_visit):
    by_id, by_all = {}, {}
    for r in rows:
        if r["id"] is not None:
            by_id.setdefault(text(r["id"]), []).append(r)
        if any(r[k] is not None for k in ("weight", "height", "muac")):
            key = json.dumps([same(x) for x in (
                r["id"], r["sex"], r["age"], r["weight"], r["height"], r["muac"], r["hc"],
                r["raw"]("assessment-date"))], sort_keys=True)
            by_all.setdefault(key, []).append(r)
    flagged = set()

    def warn(r, code, message, first):
        r["issues"].append({"code": code, "severity": "warning", "message": message,
                            "duplicate_of": first["index"]})

    for group in by_all.values():
        for r in group[1:]:
            warn(r, "duplicate_record", f"Identical to record {group[0]['index']} (same id, date "
                 "and measurements).", group[0])
            flagged.add(r["index"])
    for group in by_id.values():
        if len(group) < 2:
            continue
        if not has_visit:
            for r in group[1:]:
                if r["index"] not in flagged:
                    warn(r, "duplicate_id", f"Id {text(r['id'])} also appears in record "
                         f"{group[0]['index']}; with no visit date they cannot be told apart "
                         "from repeats.", group[0])
            continue
        dates = {}
        for r in group:
            dates.setdefault(json.dumps(same(r["raw"]("assessment-date"))), []).append(r)
        for visit in dates.values():
            for r in visit[1:]:
                if r["index"] not in flagged:
                    warn(r, "duplicate_visit", f"Id {text(r['id'])} has more than one record for "
                         f"the same visit date (record {visit[0]['index']} too).", visit[0])


def add_z_scores(rows, fetch_many, warnings):
    """Step 4. fetch_many is None when the reference tables cannot be reached."""
    items, used, no_sex = [], [], 0
    for r in rows:
        r["z"] = {}
        if r["age"] is None or r["age"] > 228:
            continue
        if r["sex"] and any(r[k] is not None for k in ("weight", "height", "muac", "hc")):
            used.append(r)
            items.append({k: r[k] for k in
                          ("sex", "age", "weight", "height", "hc", "muac", "measured")})
        elif not r["sex"] and (r["weight"] is not None or r["height"] is not None):
            no_sex += 1
    if items and fetch_many is None:
        warnings.append("WHO reference rows could not be read (query failed): z-score checks "
                        "were skipped.")
    elif items:
        results, errors = child_z_scores(items, fetch_many)
        if errors:
            warnings.append(f"{errors} WHO reference lookup(s) failed: some z-scores are missing.")
        for r, found in zip(used, results, strict=True):
            r["z"] = {k: found[k] for k in Z_NAMES if k in found}
    if no_sex:
        warnings.append(f"{no_sex} child record(s) have weight or height but no usable sex, so "
                        "no WHO z-score could be worked out for them.")


def flag_z_scores(rows, o):
    z_all = {k: [r["z"][k] for r in rows if k in r["z"]] for k in Z_NAMES}
    means = {k: sum(xs) / len(xs) for k, xs in z_all.items() if xs}
    for r in rows:
        r["z_flag"] = set()
        for name, z in r["z"].items():
            low, high = Z_LIMITS[name]
            who = o["flag_rule"] != "survey_mean" and (z < low or z > high)
            far = (o["flag_rule"] != "who" and len(z_all[name]) >= o["min_n"]
                   and abs(z - means[name]) > o["flag_range"])
            if not (who or far):
                continue
            r["z_flag"].add(name)
            message = (f"{name} {text(rnd(z))} is outside the WHO limits ({low} to {high})."
                       if who else f"{name} {text(rnd(z))} is more than "
                       f"{text(o['flag_range'])} from the survey mean ({text(rnd(means[name]))}).")
            r["issues"].append(issue("implausible_z", "error", name, message, z=rnd(z),
                                     rule="who" if who else "survey_mean"))
        for name, given in r["supplied"].items():
            z = r["z"].get(name)
            if z is not None and abs(z - given) > o["z_tolerance"]:
                r["issues"].append(issue(
                    "z_mismatch", "warning", name, f"Supplied {name} {text(rnd(given))} differs "
                    f"from the recomputed {text(rnd(z))}.", supplied=rnd(given),
                    recomputed=rnd(z)))


def in_scope(r, o):
    low, high = o["age_range"]
    return r["age"] is not None and low <= r["age"] <= high


def survey(subset, records, columns, o):
    """Step 5: the indicators of the whole survey, or of one team or cluster."""
    low, high = o["age_range"]
    min_n = o["min_n"]
    kids = [r for r in subset if in_scope(r, o)]
    out = {"z_scores": {}}
    for name in Z_NAMES:
        xs = [r["z"][name] for r in subset if name in r["z"] and name not in r["z_flag"]]
        if not xs:
            continue
        d = describe(xs)
        if name == "whz" and is_num(d.get("sd")):
            d["reading"] = (
                "SD below the screening range: values may be too alike (copied or rounded "
                "measurements)" if d["sd"] < o["sd_range"][0] else
                "SD above the screening range: random measurement error or mixed units are likely"
                if d["sd"] > o["sd_range"][1] else "SD within the screening range")
        elif name == "haz" and is_num(d.get("sd")):
            d["reading"] = ("no screening band: height-for-age SD is often wider than 1 where "
                            "stunting is common")
        out["z_scores"][name] = d
    with_z = [r for r in subset if r["z"]]
    flagged = sum(1 for r in with_z if r["z_flag"])
    out["flagged"] = {
        "records_with_a_z_score": len(with_z), "flagged": flagged,
        "percent": rnd(flagged / len(with_z) * 100, 1) if with_z else None,
        "by_indicator": {k: n for k in Z_NAMES
                         if (n := sum(1 for r in subset if k in r["z_flag"]))},
    }
    muac_n = sum(1 for r in subset if "muacz" in r["z"])
    if muac_n >= min_n:
        pc = sum(1 for r in subset if "muacz" in r["z_flag"]) / muac_n * 100
        out["flagged"]["muacz"] = {
            "n": muac_n, "percent": rnd(pc, 1),
            "band": next((label for limit, label in MUAC_BANDS if pc <= limit), "problematic"),
            "bands": "excellent up to 1.0%, good up to 1.5%, acceptable up to 2.0%, problematic "
                     "above (mwana MUAC plausibility checks)"}

    sexed = [r for r in kids if r["sex"]]
    if len(sexed) >= min_n:
        boys = sum(1 for r in sexed if r["sex"] == "boys")
        girls = len(sexed) - boys
        out["sex_ratio"] = {
            "n": len(sexed), "boys": boys, "girls": girls,
            "boys_to_girls": rnd(boys / girls) if girls > 0 else None,
            "p": rnd(binomial_two_sided(boys, len(sexed), 0.5), 5),
            "test": "exact binomial against 50:50",
            "note": "a small p can be real (sampling, migration, a sex-biased census) as well as "
                    "selective measurement"}
    else:
        out["sex_ratio"] = {
            "assessed": False, "reason": f"needs {min_n} children aged {low} to {high} months "
            f"with sex ({len(sexed)} found)"}
    split = 24
    if len(kids) >= min_n and low < split <= high:
        older = sum(1 for r in kids if r["age"] >= split)
        expected = o["age_ratio_expected"]
        if expected is None:
            expected = (high - split + 1) / (high - low + 1)
        out["age_ratio"] = {
            "n": len(kids), "aged_24_months_or_more": older,
            "observed_proportion": rnd(older / len(kids), 3),
            "expected_proportion": rnd(expected, 3),
            "p": rnd(binomial_two_sided(older, len(kids), expected), 5),
            "test": f"exact binomial: share aged {split} to {high} months among {low} to {high} "
                    "months",
            "note": "the expected share assumes equal numbers in every month of age; real "
                    "populations differ, so read this as a screen for younger children being "
                    "missed or ages being recorded older"}
    else:
        out["age_ratio"] = {
            "assessed": False, "reason": f"needs {min_n} children with age spanning {split} "
            f"months within {low} to {high} months"}

    out["digit_preference"] = {}
    for variable, label in MEASURES:
        if variable not in columns:
            continue
        column = columns[variable]
        raws = [x for r in subset if not absent(x := records[r["index"]].get(column))]
        if not raws:
            continue
        found = {"label": label, "column": column, **digit_profile(raws, min_n)}
        if found["assessed"]:
            share = found["top_digit_percent"]
            found["reading"] = (
                f"marked: {text(share)}% of values end in {found['top_digit']} (10% expected)"
                if share >= o["heaping_top_digit_share"] * 100
                else "no marked heaping on one digit")
        out["digit_preference"][variable] = found
    ages = [r["age"] for r in subset
            if r["age_source"] == "months_column" and low <= r["age"] <= high]
    if len(ages) >= min_n:
        youngest, oldest = min(ages), max(ages)
        years = sum(1 for m in range(youngest, oldest + 1) if m > 0 and m % 12 == 0)
        expected = years / (oldest - youngest + 1)
        observed = sum(1 for a in ages if a > 0 and a % 12 == 0)
        if expected > 0:
            share = observed / len(ages)
            out["age_heaping"] = {
                "n": len(ages), "at_whole_years": observed,
                "observed_percent": rnd(share * 100, 1),
                "expected_percent": rnd(expected * 100, 1), "ratio": rnd(share / expected),
                "p": rnd(binomial_two_sided(observed, len(ages), expected), 5),
                "flagged": share / expected >= o["age_heaping_ratio"],
                "note": "ages given as a months column only; ages worked out from dates cannot "
                        "heap. Ratio of 2 or more is the screening convention here"}
    return out


def by_group(rows, overall, records, columns, group_by, o):
    groups = {}
    for r in rows:
        groups.setdefault("(no value)" if r["group"] is None else r["group"], []).append(r)
    if len(groups) > MAX_GROUPS:
        raise Refused(f"group_by '{group_by}' has {len(groups)} groups (at most {MAX_GROUPS})")
    whole_pct = overall["flagged"]["percent"] or 0
    entries = []
    for name in sorted(groups, key=lambda g: (g.casefold(), g.swapcase())):
        members = groups[name]
        found = survey(members, records, columns, o)
        errors = sum(1 for r in members if any(i["severity"] == "error" for i in r["issues"]))
        digits = {k: d for k, d in found["digit_preference"].items() if d["assessed"]}
        pct = found["flagged"]["percent"]
        entry = {"group": name, "records": len(members), "records_with_errors": errors,
                 "percent_with_errors": rnd(errors / len(members) * 100, 1),
                 "z_flagged_percent": pct,
                 "whz_sd": found["z_scores"].get("whz", {}).get("sd"),
                 "heaping_index": {k: d["heaping_index"] for k, d in digits.items()}}
        reasons = []
        enough = len(members) >= 20
        if enough and is_num(pct) and pct >= max(5, whole_pct * 2):
            reasons.append(f"z-score flags ({text(pct)}%) at least double the survey's "
                           f"({text(whole_pct)}%)")
        sd, (low, high) = entry["whz_sd"], o["sd_range"]
        if enough and is_num(sd) and not low <= sd <= high:
            reasons.append(f"WHZ SD {text(sd)} outside {text(low)} to {text(high)}")
        for k, d in digits.items():
            whole_index = overall["digit_preference"].get(k, {}).get("heaping_index", 0)
            if d["p"] < 0.01 and d["heaping_index"] >= max(15, whole_index * 1.5):
                reasons.append(f"{k} digit heaping index {text(d['heaping_index'])} (survey "
                               f"{text(whole_index)}, p {text(d['p'])})")
        if reasons:
            entry["review"] = reasons
        entries.append(entry)
    return entries


def status(r):
    severities = {i["severity"] for i in r["issues"]}
    return ("excluded_values" if "error" in severities
            else "warning" if "warning" in severities else "ok")


def listed(r):
    return [i for i in r["issues"] if i["severity"] != "info"]


def read_request(body):
    if not isinstance(body, dict):
        raise Refused("Send a JSON object: { records, columns?, units?, group_by?, supplied_z?, "
                      "options? }")
    records = body.get("records")
    if not isinstance(records, list) or not records:
        raise Refused("'records' must be a non-empty array of objects, one per measurement")
    if len(records) > MAX_RECORDS:
        raise Refused(f"at most {MAX_RECORDS} records per request ({len(records)} sent)")
    o = read_options(body.get("options"))
    group_by = None
    if not absent(body.get("group_by")):
        group_by = body["group_by"]
        if not isinstance(group_by, str) or not group_by.strip():
            raise Refused("group_by must be the name of a column (a team, cluster or enumerator)")
        group_by = group_by.strip()
    supplied = {}
    if not absent(body.get("supplied_z")):
        if not isinstance(body["supplied_z"], dict):
            raise Refused('supplied_z must be an object such as { "haz": "haz_col", "whz": '
                          '"whz_col" }')
        for name, column in body["supplied_z"].items():
            if name not in Z_NAMES:
                raise Refused(f"supplied_z.{name}: indicators are {', '.join(Z_NAMES)}")
            if not isinstance(column, str) or not column.strip():
                raise Refused(f"supplied_z.{name} must be a column name")
            supplied[name] = column.strip()
    extra = []
    if not absent(body.get("keep")):
        extra = body["keep"]
        if not (isinstance(extra, list) and len(extra) <= 20
                and all(isinstance(k, str) and k.strip() for k in extra)):
            raise Refused("keep must be a list of up to 20 column names to leave unflagged")
        extra = [k.strip() for k in extra]
    return o, group_by, supplied, extra


def audit(body, fetch_many, today=None, with_rows=False):
    """The audit; with_rows also returns the per-record values for the malnutrition engine."""
    o, group_by, supplied, extra = read_request(body)
    records = [r if isinstance(r, dict) else {} for r in body["records"]]
    not_objects = sum(1 for r in body["records"] if not isinstance(r, dict))
    keep = [k for k in (group_by, *supplied.values(), *extra) if k]
    values, flags, mapping, warnings = standardise(body, records, keep)
    columns = {}
    for c in mapping:
        if c.get("variable"):
            columns.setdefault(c["variable"], c["column"])
    id_column = next((c["column"] for c in mapping if c.get("role") == "identifier"), None)
    today = today or dt.datetime.now(dt.UTC).date()
    ctx = (columns, id_column, group_by, supplied, today, o)
    rows = [check_record(i, r, values[i], flags[i], ctx) for i, r in enumerate(records)]
    duplicates(rows, "assessment-date" in columns)
    add_z_scores(rows, fetch_many, warnings)
    flag_z_scores(rows, o)
    overall = survey(rows, records, columns, o)

    present = {"sex": "sex", "age": "age", "weight": "weight", "height_or_length": "height",
               "muac": "muac", "head_circumference": "hc"}
    mapped = {"sex": "sex" in columns,
              "age": "age-years" in columns or {"date-of-birth", "assessment-date"} <= set(columns),
              "weight": "weight" in columns,
              "height_or_length": "height" in columns or "length" in columns,
              "muac": "muac" in columns, "head_circumference": "hc" in columns}
    completeness = {}
    for name, field in present.items():
        if not mapped[name]:
            completeness[name] = {"mapped": False}
            continue
        n = sum(1 for r in rows if r[field] is not None)
        completeness[name] = {"mapped": True, "present": n, "missing": len(rows) - n,
                              "percent_present": rnd(n / len(rows) * 100, 1)}
    groups = by_group(rows, overall, records, columns, group_by, o) if group_by else None

    summary, hints = {}, {}
    for r in rows:
        for i in r["issues"]:
            key = (i["code"], i["severity"], i.get("variable"))
            entry = summary.setdefault(key, {
                "code": i["code"], "severity": i["severity"],
                **({"variable": i["variable"]} if i.get("variable") else {}),
                "count": 0, "example_records": []})
            entry["count"] += 1
            if len(entry["example_records"]) < 5:
                entry["example_records"].append(r["index"])
            if i.get("possible_units"):
                hint = (i.get("variable"), "/".join(i["possible_units"]))
                hints[hint] = hints.get(hint, 0) + 1
    issues = sorted(
        ({**e, "percent_of_records": rnd(e["count"] / len(rows) * 100, 1)}
         for e in summary.values()), key=lambda e: (-RANK[e["severity"]], -e["count"]))
    suspected = sorted((
        {"variable": variable, "would_be_plausible_in": units.split("/"), "count": count,
         "advice": f"Declare the unit of '{columns.get(variable, variable)}' in 'units' or "
                   f"'columns' if these values are {' or '.join(units.split('/'))}; nothing was "
                   "changed."}
        for (variable, units), count in hints.items()), key=lambda s: -s["count"])

    counts = {"ok": 0, "warning": 0, "excluded_values": 0}
    for r in rows:
        counts[status(r)] += 1
    with_issues = [r for r in rows if listed(r)]
    data = {
        "summary": {
            "records": len(records),
            **({"records_not_objects": not_objects} if not_objects else {}),
            "records_ok": counts["ok"], "records_with_warnings": counts["warning"],
            "records_with_excluded_values": counts["excluded_values"],
            "percent_ok": rnd(counts["ok"] / len(rows) * 100, 1),
            "z_scores_computed_for": sum(1 for r in rows if r["z"]),
            "children_in_age_range": sum(1 for r in rows if in_scope(r, o)),
            "age_range_months": o["age_range"], "flag_rule": o["flag_rule"]},
        **({"warnings": warnings} if warnings else {}),
        "columns": mapping, "completeness": completeness, "issues": issues,
        **({"suspected_unit_errors": suspected} if suspected else {}),
        "survey_indicators": overall,
        **({"by_group": groups} if groups is not None else {}),
    }
    shown = with_issues[:o["max_issue_records"]]
    data["records"] = [
        {"index": r["index"], **({"id": r["id"]} if r["id"] is not None else {}),
         **({"group": r["group"]} if r["group"] else {}), "status": status(r),
         "issues": listed(r)} for r in shown]
    if len(with_issues) > len(shown):
        data["records_truncated"] = {
            "listed": len(shown), "with_issues": len(with_issues),
            "note": "raise options.max_issue_records (up to 2000) to list more"}
    if o["include_table"]:
        sexes = {"boys": "male", "girls": "female"}
        data["table"] = {
            "columns": ["index", "id", "group", "sex", "age_months", "age_source", "weight_kg",
                        "height_cm", "measured", "muac_cm", "hc_cm", *Z_NAMES, "qc_status",
                        "qc_codes"],
            "note": "Values removed by an error flag are null; implausible z-scores are null; "
                    "qc_codes lists every issue on the record. Nothing was corrected.",
            "rows": [[
                r["index"], r["id"], r["group"], sexes.get(r["sex"]), r["age"], r["age_source"],
                r["weight"], r["height"], r["measured"], r["muac"], r["hc"],
                *(rnd(r["z"][k]) if k in r["z"] and k not in r["z_flag"] else None
                  for k in Z_NAMES),
                status(r), ";".join(dict.fromkeys(i["code"] for i in listed(r))) or None,
            ] for r in rows]}
    data["source"] = REFERENCE["source"]
    data["disclaimer"] = REFERENCE["disclaimer"]
    return (data, rows) if with_rows else data
