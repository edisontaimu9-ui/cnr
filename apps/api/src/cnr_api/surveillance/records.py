"""Checking and classifying the screening records that programmes send.

Measurements are classified with the WHO tables and then dropped. An unknown field is refused, so
a name or phone number cannot be stored by accident. Unlike the old API, a negative age is refused.
"""

import math
import re

from psycopg.types.json import Jsonb

from cnr_api.clinical import growth
from cnr_api.foods.packaged import number
from cnr_api.research import jsvalues as js
from cnr_api.surveillance import registry
from cnr_api.surveillance.registry import GROUPS, INDICATORS, Refused

FIELDS = registry.DATA["reference"]["privacy"]["accepted_fields"]
MEASURED = registry.DATA["reference"]["privacy"]["measurement_fields"]
BATCH = 100
# What each WHO wording means here
STATUS = {
    "stunting": {"severely stunted": "severe", "stunted": "moderate"},
    "underweight": {"severely underweight": "severe", "underweight": "moderate"},
    "wasting": {"severe wasting": "severe", "moderate wasting": "moderate"},
    "thinness": {"severe thinness": "severe", "severe wasting": "severe", "thinness": "moderate",
                 "moderate wasting": "moderate"},
    "overweight": {"obesity": "obese", "overweight": "overweight"},
    "muac_gam": {"severe": "severe", "moderate": "moderate"},
}
CHILD = (("stunting", "length_height_for_age"), ("underweight", "weight_for_age"))
UNDER_5 = (*CHILD, ("wasting", "weight_for_length_height"),
           ("overweight", "weight_for_length_height"), ("muac_gam", "muac_fixed"))
OLDER = (*CHILD, ("thinness", "bmi_for_age"), ("overweight", "bmi_for_age"))


def blank(value):
    return value is None or value == ""


def age_of(raw, name, unit):
    value = raw.get(name)
    if blank(value):
        return None
    if isinstance(value, str) and re.fullmatch(r"\s*\d{1,9}\s*", value, re.ASCII):
        return int(value)
    if isinstance(value, bool) or not isinstance(value, int | float) or value < 0 \
            or not math.isfinite(value) or value != math.floor(value):
        raise Refused(f"'{name}' must be a whole number of completed {unit}")
    return int(value)


def band_of(group, months, years):
    if group == "under5":
        return "0-5m" if months < 6 else "6-23m" if months < 24 else "24-59m"
    if group == "adult":
        return "19-49y" if years < 50 else "50-64y" if years < 65 else "65+y"
    if group == "pregnant_lactating":
        if years is None:
            return "unknown"
        return "10-19y" if years < 20 else "20-34y" if years < 35 else "35+y"
    return GROUPS[group]["bands"][0]


def observed(raw, now):
    """Only the month of the date is kept."""
    given, current = raw.get("observed_on"), registry.this_month(now)
    if blank(given):
        return current
    month = registry.month_of(given) if len(js.string(given)) == 10 else None
    if not month:
        raise Refused("'observed_on' must be a date like 2026-10-14 (only the month is stored)")
    if month > current:
        raise Refused("'observed_on' cannot be in the future")
    if registry.apart(month, current) > registry.MOST_MONTHS:
        raise Refused(f"'observed_on' cannot be more than {registry.MOST_MONTHS} months ago")
    return month


def group_of(raw, months, years, in_months):
    given = raw.get("population_group")
    if blank(given):
        if not in_months:
            group = "adult" if years is not None and years >= 19 else None
        else:
            group = next((name for name, limit in (("under5", 60), ("school_age", 120),
                                                   ("adolescent", 228)) if months < limit), "adult")
        if not group:
            raise Refused("Could not work out the population group from the age; send "
                          "'population_group'")
        given = group
    if given not in GROUPS:
        raise Refused(f"'population_group' must be one of: {', '.join(GROUPS)}")
    for group, value, low, high, says in (
            ("under5", months, 0, 59, "'age_months' 0 to 59"),
            ("school_age", months, 60, 119, "'age_months' 60 to 119"),
            ("adolescent", months, 120, 227, "'age_months' 120 to 227"),
            ("adult", years, 19, 120, "'age_years' 19 or more"),
            ("pregnant_lactating", years, 10, 54, "'age_years' 10 to 54")):
        if given == group and value is not None and not low <= value <= high:
            raise Refused(f"{group} means {says}")
    return given


def outcomes_of(raw, group):
    given, out = raw.get("outcomes"), {}
    if given is None:
        return out
    if not isinstance(given, dict):
        raise Refused("'outcomes' must be an object like "
                      '{"stunting":"severe","anaemia_suspected":true}')
    for name, value in given.items():
        about = INDICATORS.get(name)
        if not about:
            raise Refused(f"Unknown indicator '{name[:40]}'; see GET /surveillance/reference")
        if group not in about["groups"]:
            raise Refused(f"Indicator '{name}' does not apply to {group}")
        if about["kind"] == "risk" and isinstance(value, bool):
            value = "yes" if value else "no"
        if not isinstance(value, str) or value not in about["statuses"]:
            raise Refused(f"Indicator '{name}' must be one of: {', '.join(about['statuses'])}")
        out[name] = value
    return out


def checked(raw, now=None):
    """(the row without indicators, what is needed to classify it). Raises Refused."""
    if not isinstance(raw, dict):
        raise Refused("Each record must be a JSON object")
    unknown = [name for name in raw if name not in FIELDS]
    if unknown:
        raise Refused(f"Unknown field(s): {', '.join(unknown[:5])}. Only anonymous fields are "
                      f"accepted ({', '.join(FIELDS)}); never send names, phone numbers, addresses "
                      "or ids.")
    token = js.string("" if raw.get("submission_id") is None else raw["submission_id"])
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", token):
        raise Refused("'submission_id' is required: a random token of 8-64 letters, digits, - or _ "
                      "made by your app (not an id from a patient record)")
    if raw.get("consent_confirmed") is not True:
        raise Refused("'consent_confirmed' must be true: your programme confirms it has the consent "
                      "or legal and ethical basis to share this anonymised record for surveillance")
    where = registry.place(raw.get("district"))
    if not where:
        raise Refused("'district' is required and must be one of Malawi's 28 districts (a city "
                      "council name rolls up to its district); see GET /surveillance/reference")
    month, sex = observed(raw, now), None
    if not blank(raw.get("sex")):
        sex = growth.SEXES.get(js.string(raw["sex"]).strip().lower())
        if not sex:
            raise Refused("'sex' must be female or male (girls/boys also accepted); leave it out if "
                          "unknown")

    months, years = age_of(raw, "age_months", "months"), age_of(raw, "age_years", "years")
    in_months = months is not None
    if months is None and years is None and raw.get("population_group") != "pregnant_lactating":
        raise Refused("Give 'age_months' (children) or 'age_years' (adults and women)")
    if in_months and months > 1560:
        raise Refused("'age_months' is not plausible")
    if years is not None and years > 120:
        raise Refused("'age_years' must be 0 to 120")
    if months is None and years is not None:
        months = years * 12
    if years is None and months is not None:
        years = months // 12
    group = group_of(raw, months, years, in_months)

    setting, source = (None if blank(raw.get(k)) else raw[k] for k in ("setting", "source"))
    if setting is not None and setting not in registry.DATA["settings"]:
        raise Refused(f"'setting' must be one of: {', '.join(registry.DATA['settings'])}")
    if source is not None:
        source = js.string(source)
        if not re.fullmatch(r"[a-z0-9_-]{1,40}", source):
            raise Refused("'source' is an app label of up to 40 lowercase letters, digits, - or _ "
                          "(for example oasis)")
    sizes = raw.get("measurements")
    if sizes is not None:
        if not isinstance(sizes, dict):
            raise Refused("'measurements' must be an object")
        bad = [name for name in sizes if name not in MEASURED]
        if bad:
            raise Refused(f"Unknown measurement(s): {', '.join(bad[:5])}. Accepted: "
                          f"{', '.join(MEASURED)}")
    outcomes = outcomes_of(raw, group)
    if sizes is None and not outcomes:
        raise Refused("Send 'measurements' to be classified and/or 'outcomes' you have already "
                      "classified")
    row = {"submission_id": token, "observed_month": month, **where, "population_group": group,
           "sex": {"girls": "female", "boys": "male"}.get(sex, "unknown"),
           "age_band": band_of(group, months, years), "setting": setting, "source": source}
    return row, {"sizes": sizes, "outcomes": outcomes, "group": group, "sex": sex,
                 "months": months if in_months else None}


# ── classifying ─────────────────────────────────────────────────────────────

def size_of(sizes, name):
    given = sizes.get(name)
    if name == "height_cm" and given is None:
        given = sizes.get("length_cm")
    if blank(given):
        return None
    value = number(given)
    if value is None or value <= 0:
        raise Refused(f"'measurements.{name}' must be a positive number")
    return value


def adult(weight, height):
    if weight is None or height is None:
        raise Refused("Adults need measurements.weight_kg and measurements.height_cm for BMI")
    bmi = weight / (height / 100) ** 2
    if not 10 <= bmi <= 80:
        raise Refused("Computed BMI is not plausible (check the units)")
    return {"adult_underweight": "severe" if bmi < 16 else "moderate" if bmi < 17
            else "mild" if bmi < 18.5 else "normal",
            "adult_overweight": "obese" if bmi >= 30 else "overweight" if bmi >= 25 else "normal"}


def child(work, sizes, fetch):
    """(indicators, warnings) from the same WHO tables as /growth/assess."""
    weight, height, muac = sizes
    group, how = work["group"], work["sizes"].get("measured")
    if work["months"] is None:
        raise Refused("'age_months' is required to classify children's measurements")
    if not work["sex"]:
        raise Refused("'sex' is required to classify children's measurements")
    given = {"sex": work["sex"], "age_months": str(work["months"]), "weight_kg": weight,
             "height_cm": height, "muac_cm": muac if group == "under5" else None}
    params = {name: value if isinstance(value, str) else js.number(value)
              for name, value in given.items() if value is not None}
    if how:
        params["measured"] = how
    try:
        found = growth.assess(params, fetch)["indicators"]
    except growth.InputError as error:
        raise Refused(str(error)) from None
    out, warnings = {}, []
    for name, key in UNDER_5 if group == "under5" else OLDER:
        result = found.get(key)
        if group not in INDICATORS[name]["groups"] or not result:
            continue
        if "error" in result:
            warnings.append(f"{key}: {result['error']}")
        elif result.get("status"):
            out[name] = STATUS[name].get(result["status"], "normal")
    return out, warnings


def classified(work, fetch):
    """(indicators, warnings). The server's own classification wins over a sent one."""
    sizes, group, found, warnings = work["sizes"], work["group"], {}, []
    if sizes is not None:
        values = [size_of(sizes, name) for name in ("weight_kg", "height_cm", "muac_cm")]
        if "measured" in sizes and sizes["measured"] not in ("lying", "standing"):
            raise Refused("'measurements.measured' must be lying or standing")
        if group == "adult":
            found = adult(*values[:2])
        elif group == "pregnant_lactating":
            raise Refused("For pregnant or breastfeeding women send the programme's classification "
                          "in 'outcomes' (maternal_muac_low); measurements are not classified for "
                          "this group")
        else:
            found, warnings = child(work, values, fetch)
    out = {**work["outcomes"], **found}
    if group == "under5":
        signs = [out.get("wasting"), out.get("muac_gam"),
                 "severe" if out.get("bilateral_oedema") == "yes" else None]
        worst = next((s for s in ("severe", "moderate", "normal") if s in signs), None)
        if worst:
            out["acute_malnutrition"] = worst
    if not out:
        why = f" ({'; '.join(warnings)})" if warnings else ""
        raise Refused(f"No indicator could be classified{why}")
    return out, warnings


def ingest(conn, sent, fetch, now=None):
    """Store what is usable. A bad record is reported by its position, never repeated back."""
    rows, rejected, warned, repeated = {}, [], [], 0
    for i, raw in enumerate(sent):
        try:
            row, work = checked(raw, now)
            if row["submission_id"] in rows:
                repeated += 1
                continue
            indicators, warnings = classified(work, fetch)
        except Refused as refusal:
            rejected.append({"index": i, "error": str(refusal)})
            continue
        if warnings:
            warned.append({"index": i, "warnings": warnings})
        rows[row["submission_id"]] = {**row, "indicators": indicators}
    stored = conn.execute("select public.surveillance_ingest(%s)", (Jsonb(list(rows.values())),)
                          ).fetchone()[0] if rows else 0
    return {"received": len(sent), "stored": stored,
            "already_received": len(rows) - stored + repeated, "rejected": rejected,
            **({"classification_warnings": warned} if warned else {})}
