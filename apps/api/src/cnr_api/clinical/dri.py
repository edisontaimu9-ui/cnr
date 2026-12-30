"""Dietary Reference Intake lookups, ported from chakudya-api (the /dri handlers in src/index.js).

Pure: no I/O. The tables are dri.json, read through dietary.py.

Two deliberate differences from the JavaScript:
- /dri/compare ignores intake values that are null, blank or boolean. JavaScript read them as
  0 or 1, so a nutrient with no data was reported as none eaten.
- A blank age counts as missing. JavaScript's /dri/compare read it as 0 and answered for an infant.
"""

from cnr_api.clinical import dietary
from cnr_api.clinical.biochemistry import _number, _plain
from cnr_api.clinical.muac import InputError

AS_LOW = "As low as possible while consuming a nutritionally adequate diet"
ADDITIONAL_MACRO_RECOMMENDATIONS = [
    {"nutrient": "dietary_cholesterol", "recommendation": AS_LOW},
    {"nutrient": "trans_fatty_acids", "recommendation": AS_LOW},
    {"nutrient": "saturated_fatty_acids", "recommendation": AS_LOW},
    {"nutrient": "added_sugars", "recommendation": (
        "Limit to no more than 25% of total energy (not a recommended intake — no healthful "
        "target was set)")},
]


def _blank(value):
    return value is None or (isinstance(value, str) and not value.strip())


def life_stages():
    return _plain({"life_stages": [
        {"code": s["code"], "label": s["label"], "sex": s["sex"],
         "life_stage_type": s["life_stage_type"], "age_min_years": s["age_min"],
         "age_max_years": s["age_max"]}
        for s in dietary.LIFE_STAGES]})


def _by_code(code):
    stage = next((s for s in dietary.LIFE_STAGES if s["code"] == code), None)
    if not stage:
        raise InputError(f"Unknown life_stage '{code}' — see GET /dri/life-stages for valid codes")
    return stage


def _by_age(age, sex, kind, unresolved):
    if kind not in ("normal", "pregnancy", "lactation"):
        raise InputError("'life_stage_type' must be one of: normal, pregnancy, lactation")
    number = _number(age)
    stage = None
    if number is not None and number >= 0:
        stage = dietary.life_stage(number, sex, kind)
    if not stage:
        raise InputError(f"{unresolved} — check 'age' is a valid number, 'sex' is 'male' or "
                         "'female' for age >= 9, and pregnancy/lactation are only defined from "
                         "age 14 up")
    return stage


def _entry(key, values):
    meta = dietary.NUTRIENTS.get(key, {})
    rda, ai = values.get("rda"), values.get("ai")
    return {
        "nutrient": key, "label": meta.get("label") or key, "unit": meta.get("unit"),
        "trackable": bool(meta.get("trackable")), "ear": values.get("ear"), "rda": rda, "ai": ai,
        "ul": values.get("ul"),
        "target_type": "rda" if rda is not None else "ai" if ai is not None else None,
        "target": rda if rda is not None else ai,
    }


def lookup(query):
    code, nutrient = query.get("life_stage"), query.get("nutrient")
    if code:
        stage = _by_code(code)
    else:
        if not query.get("age"):
            raise InputError("Provide either 'life_stage' (a code from GET /dri/life-stages) or "
                             "'age' (years, plus 'sex' if age >= 9)")
        stage = _by_age(query["age"], query.get("sex"),
                        query.get("life_stage_type") or "normal",
                        "Could not resolve a life stage for that age/sex/life_stage_type "
                        "combination")

    values = dietary.VALUES.get(stage["code"], {})
    head = {"life_stage": stage["code"], "life_stage_label": stage["label"]}
    if nutrient:
        if nutrient not in dietary.NUTRIENTS:
            raise InputError(f"Unknown nutrient '{nutrient}' — see the 'nutrients' list on any "
                             "/dri response for valid keys")
        found = values.get(nutrient)
        out = {**head, "nutrient": _entry(nutrient, found or {})}
        if not found:
            out["note"] = f"No DRI value established for '{nutrient}' at this life stage"
        return _plain(out)

    nutrients = sorted((_entry(k, v) for k, v in values.items()),
                       key=lambda e: e["label"].lower())
    age = stage["age_min"]
    return _plain({
        **head, "nutrient_count": len(nutrients), "nutrients": nutrients,
        "amdr": dietary.AMDR.get(dietary._amdr_bucket(age)),
        "sodium_chronic_disease_risk_reduction_mg": dietary._sodium_cdrr(age),
        "additional_macronutrient_recommendations": ADDITIONAL_MACRO_RECOMMENDATIONS,
    })


def compare(body):
    body = body if isinstance(body, dict) else {}
    intake = body.get("intake")
    if not isinstance(intake, dict):
        raise InputError("'intake' is required — an object like {\"calcium_mg\": 850, "
                         "\"iron_mg\": 12}, e.g. the total_nutrients from /meals/analyze")
    if body.get("life_stage"):
        stage = _by_code(body["life_stage"])
    else:
        if _blank(body.get("age")):
            raise InputError("Provide either 'life_stage' or 'age' (plus 'sex' if age >= 9)")
        stage = _by_age(body["age"], body.get("sex"), body.get("life_stage_type") or "normal",
                        "Could not resolve a life stage for that age/sex/life_stage_type")

    values = dietary.VALUES.get(stage["code"], {})
    results, skipped = [], []
    for key, raw in intake.items():
        if _blank(raw) or isinstance(raw, bool):
            continue
        amount = _number(raw)
        if amount is None:
            continue
        meta = dietary.NUTRIENTS.get(key)
        if not meta:
            skipped.append({"nutrient": key, "reason": "not a recognized DRI nutrient key"})
            continue
        found = values.get(key) or {}
        rda, ai, ul = found.get("rda"), found.get("ai"), found.get("ul")
        if rda is None and ai is None:
            skipped.append({"nutrient": key, "reason": (
                "no RDA/AI established for this nutrient at this life stage")})
            continue
        target = rda if rda is not None else ai
        results.append({
            "nutrient": key, "label": meta["label"], "unit": meta["unit"], "intake": amount,
            "target": target, "target_type": "rda" if rda is not None else "ai",
            "percent_of_target": dietary._round(amount / target * 100, 1) if target > 0 else None,
            "ul": ul, "exceeds_ul": ul is not None and amount > ul,
        })
    results.sort(key=lambda e: e["label"].lower())
    out = {"life_stage": stage["code"], "life_stage_label": stage["label"],
           "nutrients_compared": len(results), "results": results}
    if skipped:
        out["skipped"] = skipped
    return _plain(out)
