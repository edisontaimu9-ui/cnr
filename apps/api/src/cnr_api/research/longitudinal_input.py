"""Reads and checks the /longitudinal request bodies (longitudinal.js)."""

import calendar
import datetime as dt
import json
import math
import re
from pathlib import Path

from cnr_api.clinical import growth
from cnr_api.research import quality

REFERENCE = json.loads(Path(__file__).with_name("longitudinal_reference.json").read_text())
LIMITS = REFERENCE["limits"]
PLAUSIBLE_RANGE = REFERENCE["variables"]["ranges"]["plausible_input"]
DEFAULTS = {"z_change_threshold": 0.5, "recovery_consecutive_visits": 2,
            "implausible": "exclude", "muac_scheme": "impow", "schedule_tolerance_days": 14}
DAYS_PER_MONTH = 30.4375
# Beyond this the arithmetic overflows (the old API answered with nulls).
LARGEST = 1e15
DATE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})")
NAME = re.compile(r"[a-z][a-z0-9_]{0,39}")
FIELDS = {
    "weight": (("weight_kg", 1), ("weight_g", 1000)),
    "height": (("length_cm", 1), ("height_cm", 1), ("length_mm", 10), ("height_mm", 10)),
    "muac": (("muac_cm", 1), ("muac_mm", 10)),
    "hc": (("hc_cm", 1), ("hc_mm", 10)),
}
Refused = quality.Refused
absent = quality.absent
text = quality.text


def rnd(value, places=2):
    return growth.rnd(value, places) + 0 if quality.is_num(value) else value


def num(x):
    """A number or a numeric string; booleans and anything else are nan."""
    if isinstance(x, bool) or not isinstance(x, (int, float, str)):
        return math.nan
    if isinstance(x, str):
        return quality.number(x) if x.strip() and abs_ok(quality.number(x)) else math.nan
    return x if abs_ok(x) else math.nan


def abs_ok(x):
    return -LARGEST <= x <= LARGEST  # False for nan and infinity


def flag(code, message, **extra):
    return {"code": code, "message": message, **extra}


def whole(x):
    return math.isfinite(x) and x == int(x)


def parse_date(raw):
    found = DATE.fullmatch(raw.strip()) if isinstance(raw, str) else None
    if not found:
        return None
    year, month, day = map(int, found.groups())
    if year < 100:  # as the old API, which could not read these
        return None
    try:
        return dt.date(year, month, day)
    except ValueError:
        return None


def completed_months(born, visit):
    """A birth on the 31st counts the month on the last day of a shorter month."""
    months = (visit.year - born.year) * 12 + visit.month - born.month
    last = calendar.monthrange(visit.year, visit.month)[1]
    if visit.day < born.day and not (visit.day == last and born.day > last):
        months -= 1
    return months


def read_field(raw, key, path):
    given = [(f, d) for f, d in FIELDS[key] if not absent(raw.get(f))]
    if not given:
        return None
    if len(given) > 1:
        raise Refused(f"{path}: send only one of {', '.join(f for f, _ in given)}")
    name, divisor = given[0]
    n = num(raw[name])
    if not n > 0:
        raise Refused(f"{path}.{name} must be a positive number")
    return n / divisor


def read_numbers(raw, kind, keys, path):
    if absent(raw):
        return {}
    if not isinstance(raw, dict):
        raise Refused(f"{path}: {kind} must be an object of numbers")
    found = {}
    for given, value in raw.items():
        key = given.strip().lower()
        if not NAME.fullmatch(key):
            raise Refused(f"{path}: {kind}.{given}: names are lower-case letters, digits and "
                          "underscores, starting with a letter (up to 40 characters)")
        if absent(value):
            continue
        n = num(value)
        if not math.isfinite(n):
            raise Refused(f"{path}: {kind}.{given} must be a number")
        keys.add(f"{kind}.{key}")
        if len(keys) > LIMITS["max_custom_variables"]:
            raise Refused(f"{path}: at most {LIMITS['max_custom_variables']} intake and measures "
                          "variables per request")
        found[key] = n
    return found


def read_options(raw):
    o = dict(DEFAULTS)
    if absent(raw):
        return o
    if not isinstance(raw, dict):
        raise Refused("'options' must be an object")

    def bad(message):
        return Refused(f"options.{message}")

    def given(name):
        return not absent(raw.get(name))

    if given("z_change_threshold"):
        n = num(raw["z_change_threshold"])
        if not 0.1 <= n <= 3:
            raise bad("z_change_threshold must be between 0.1 and 3")
        o["z_change_threshold"] = n
    if given("recovery_consecutive_visits"):
        n = num(raw["recovery_consecutive_visits"])
        if not (whole(n) and 1 <= n <= 10):
            raise bad("recovery_consecutive_visits must be a whole number from 1 to 10")
        o["recovery_consecutive_visits"] = int(n)
    for name, choices, words in (
        ("implausible", ("exclude", "keep"), "exclude or keep"),
        ("muac_scheme", ("impow", "cmam", "who_hiv_2008"), "impow, cmam or who_hiv_2008"),
        ("population", ("child", "adult"), "child or adult"),
    ):
        if given(name):
            if raw[name] not in choices:
                raise bad(f"{name} must be {words}")
            o[name] = raw[name]
    if given("schedule_days"):
        days = raw["schedule_days"]
        most = LIMITS["max_schedule_points"]
        if not (isinstance(days, list) and 0 < len(days) <= most
                and all(quality.is_num(d) and whole(d) and 0 <= d <= 14600 for d in days)):
            raise bad(f"schedule_days must be 1 to {most} whole numbers of days since each "
                      "participant's first visit (0 to 14600)")
        o["schedule_days"] = sorted({int(d) for d in days})
    if given("schedule_tolerance_days"):
        n = num(raw["schedule_tolerance_days"])
        if not (whole(n) and 0 <= n <= 180):
            raise bad("schedule_tolerance_days must be a whole number from 0 to 180")
        o["schedule_tolerance_days"] = int(n)
    for name in ("include_visits", "include_table"):
        if given(name):
            if not isinstance(raw[name], bool):
                raise bad(f"{name} must be true or false")
            o[name] = raw[name]
    return o


def apply_ranges(visit, raw):
    """Out of range is flagged and left out, never changed."""
    for key, name in (("weight", "weight_kg"), ("height", "height_cm"), ("muac", "muac_cm"),
                      ("hc", "hc_cm")):
        value = raw[key]
        low, high = PLAUSIBLE_RANGE[name]
        if value is not None and not low <= value <= high:
            visit["flags"].append(flag(
                "out_of_range", f"{name} {text(rnd(value, 3))} is outside {text(low)} to "
                f"{text(high)} (wrong unit?); left out of the analysis", variable=name))
            value = None
        visit[key] = value


def read_visit(rv, index, path, measured, keys):
    if not isinstance(rv, dict):
        raise Refused(f"{path} must be an object")
    date = parse_date(rv.get("date"))
    if not date:
        raise Refused(f"{path}.date must be a real date written YYYY-MM-DD")
    visit = {"input_index": index, "date": date, "age": None, "age_source": None, "flags": [],
             "oedema": None, "pregnant": False, "measured": measured, "explicit_age": None}
    raw = {key: read_field(rv, key, path) for key in FIELDS}
    if not absent(rv.get("measured")):
        visit["measured"] = text(rv["measured"]).lower()
        if visit["measured"] not in ("lying", "standing"):
            raise Refused(f"{path}.measured must be lying or standing")
    for name in ("oedema", "pregnant"):
        if not absent(rv.get(name)):
            if not isinstance(rv[name], bool):
                raise Refused(f"{path}.{name} must be true or false")
            visit[name] = rv[name]
    if not absent(rv.get("age_months")):
        n = num(rv["age_months"])
        if not (whole(n) and 0 <= n <= 1500):
            raise Refused(f"{path}.age_months must be a whole number of completed months")
        visit["explicit_age"] = int(n)
    visit["intake"] = read_numbers(rv.get("intake"), "intake", keys, path)
    visit["measures"] = read_numbers(rv.get("measures"), "measures", keys, path)
    apply_ranges(visit, raw)
    return visit


def read_participant(raw, fallback, single=False):
    if not isinstance(raw, dict):
        raise Refused("each participant must be an object")
    pid = fallback if absent(raw.get("id")) else text(raw["id"]).strip()[:64]
    if not pid:
        raise Refused("'id' must not be empty")
    pre = "" if single else f"participant {pid}: "
    p = {"id": pid, "group": None, "sex": None, "birth": None, "flags": [], "visits": []}
    if not absent(raw.get("group")):
        p["group"] = text(raw["group"]).strip()[:40] or None
    if not absent(raw.get("sex")):
        p["sex"] = growth.SEXES.get(text(raw["sex"]).strip().lower()) if raw["sex"] else None
        if not p["sex"]:
            raise Refused(f"{pre}'sex' must be girls/boys (or female/male)")
    if not absent(raw.get("birth_date")):
        p["birth"] = parse_date(raw["birth_date"])
        if not p["birth"]:
            raise Refused(f"{pre}'birth_date' must be a real date written YYYY-MM-DD")
    baseline = None
    if not absent(raw.get("baseline_age_months")):
        n = num(raw["baseline_age_months"])
        if not (whole(n) and 0 <= n <= 1500):
            raise Refused(f"{pre}'baseline_age_months' must be a whole number of completed months")
        baseline = int(n)
    measured = None
    if not absent(raw.get("measured")):
        measured = text(raw["measured"]).lower()
        if measured not in ("lying", "standing"):
            raise Refused(f"{pre}'measured' must be lying or standing")
    visits = raw.get("visits")
    if not isinstance(visits, list) or not visits:
        raise Refused(f"{pre}'visits' must be an array with at least one visit")
    most = LIMITS["max_visits_per_participant"]
    if len(visits) > most:
        raise Refused(f"{pre}at most {most} visits per participant")
    keys = set()
    p["visits"] = [read_visit(rv, i, f"{pre}visits[{i}]", measured, keys)
                   for i, rv in enumerate(visits)]
    p["visits"].sort(key=lambda v: (v["date"], v["input_index"]))
    dates = [v["date"] for v in p["visits"]]
    for i in range(1, len(dates)):
        if dates[i] == dates[i - 1]:
            raise Refused(f"{pre}two visits share the date {dates[i].isoformat()}. Send one per "
                          "date (average repeat measurements first).")
    if (dates[-1] - dates[0]).days > LIMITS["max_follow_up_years"] * 366:
        raise Refused(f"{pre}follow-up longer than {LIMITS['max_follow_up_years']} years "
                      "(check the dates)")
    set_ages(p, baseline, pre)
    return p


def set_ages(p, baseline, pre):
    """birth_date wins, then the visit's age_months, then the baseline age moved forward."""
    first = p["visits"][0]["date"]
    for v in p["visits"]:
        date = v["date"].isoformat()
        if p["birth"]:
            months = completed_months(p["birth"], v["date"])
            if months < 0:
                raise Refused(f"{pre}visit {date} is before birth_date")
            if months > 1500:
                raise Refused(f"{pre}age at {date} is not plausible (check birth_date)")
            given = v["explicit_age"]
            if given is not None and abs(given - months) > 1:
                v["flags"].append(flag(
                    "age_mismatch", f"age_months {given} differs from the {months} months worked "
                    "out from birth_date; birth_date was used"))
            v["age"], v["age_source"] = months, "birth_date"
        elif v["explicit_age"] is not None:
            v["age"], v["age_source"] = v["explicit_age"], "visit"
        elif baseline is not None:
            v["age"] = baseline + math.floor((v["date"] - first).days / DAYS_PER_MONTH)
            v["age_source"] = "estimated_from_baseline"
    if any(v["age_source"] == "estimated_from_baseline" for v in p["visits"]):
        p["flags"].append(flag(
            "age_estimated", "Age was moved forward from baseline_age_months; send birth_date "
            "for exact ages (a z-score can shift by a month of age)."))


def read_one(body):
    """(participant, options) for /analyse."""
    if not isinstance(body, dict):
        raise Refused("body must be a JSON object")
    options = read_options(body.get("options"))
    return read_participant(body, "participant", single=True), options


def read_cohort(body):
    """(participants, excluded, options) for /cohort."""
    if not isinstance(body, dict):
        raise Refused("body must be a JSON object")
    options = read_options(body.get("options"))
    given = body.get("participants")
    if not isinstance(given, list) or not given:
        raise Refused("'participants' must be an array with at least one participant")
    if len(given) > LIMITS["max_participants"]:
        raise Refused(f"at most {LIMITS['max_participants']} participants per request")
    visits = sum(len(p["visits"]) for p in given
                 if isinstance(p, dict) and isinstance(p.get("visits"), list))
    if visits > LIMITS["max_total_visits"]:
        raise Refused(f"at most {LIMITS['max_total_visits']} visits in all")
    parsed, excluded, seen = [], [], set()
    for i, raw in enumerate(given):
        fallback = f"P{i + 1:03d}"
        try:
            p = read_participant(raw, fallback)
        except Refused as error:
            known = isinstance(raw, dict) and not absent(raw.get("id"))
            excluded.append({"id": text(raw["id"])[:64] if known else fallback,
                             "reason": str(error)})
            continue
        if p["id"] in seen:
            excluded.append({"id": p["id"], "reason": f"duplicate participant id {p['id']}"})
            continue
        seen.add(p["id"])
        parsed.append(p)
    if not parsed:
        raise Refused(f"no participant could be analysed. First problem: {excluded[0]['reason']}")
    if len({p["group"] for p in parsed if p["group"]}) > LIMITS["max_groups"]:
        raise Refused(f"at most {LIMITS['max_groups']} groups")
    return parsed, excluded, options
