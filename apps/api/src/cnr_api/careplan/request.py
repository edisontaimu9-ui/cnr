"""Validate and normalise a care plan request, ported from chakudya-api.

parseCarePlanRequest (src/carePlan.js) and inputQualityWarnings (src/carePlanGaps.js).
Pure: no I/O. tests/fixtures/careplan_request.json holds the JavaScript's answers.
"""

import json
import math
import re

from cnr_api.careplan import pes
from cnr_api.clinical.energy import normalize_sex

SETTINGS = ("hospital", "outpatient", "community")
APPETITE = ("good", "fair", "poor")
CONTEXTS = ("acute", "chronic", "social")
GOALS = ("maintenance", "weight_loss", "weight_gain")
NUMBER = re.compile(r"[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?")
KNOWN = {
    "": "patient anthropometry clinical activity biochemistry nfpe diet meal_plan",
    "patient": "name id sex age_years age_months setting pregnancy lactation",
    "anthropometry": "weight_kg height_cm usual_weight_kg weight_loss_pct weight_loss_days "
    "weight_loss_intentional muac_mm waist_cm oedema",
    "clinical": "conditions symptoms appetite context goal stress etiologies author intake "
    "prefeeding_electrolytes_severely_low",
}
BOOLEAN_FIELDS = (
    ("anthropometry", "oedema"),
    ("anthropometry", "weight_loss_intentional"),
    ("clinical", "prefeeding_electrolytes_severely_low"),
)


class Invalid(ValueError):
    pass


def _dict(value):
    return value if isinstance(value, dict) else {}


def _num(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        if not NUMBER.fullmatch(value.strip()):
            return None
        value = float(value.strip())
    if not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return value


def _present(value):
    return value is not None and value != ""


def _round1(value):
    return math.floor((value + 2.220446049250313e-16) * 10 + 0.5) / 10


def _plain(value):
    """Print numbers as the old API does: 5, not 5.0."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    return value


def _text(value, limit):
    return value.strip()[:limit] if isinstance(value, str) else ""


def _bounded(source, key, low, high, message):
    if not _present(source.get(key)):
        return None
    value = _num(source[key])
    if value is None or not low <= value <= high:
        raise Invalid(message)
    return value


def _strings(source, key):
    if key not in source:
        return []
    value = source[key]
    if (
        not isinstance(value, list)
        or len(value) > 20
        or any(not isinstance(x, str) or not x.strip() for x in value)
    ):
        raise Invalid(f"'clinical.{key}' must be a list of up to 20 short strings")
    return [x.strip()[:80] for x in value]


def _choice(source, key, allowed, where):
    if not _present(source.get(key)):
        return None
    value = str(source[key]).lower()
    if value not in allowed:
        raise Invalid(f"'{where}.{key}' must be one of: {', '.join(allowed)}")
    return value


def _parse(body):
    if not isinstance(body, dict):
        raise Invalid("body must be a JSON object")
    p = _dict(body.get("patient"))
    a = body.get("anthropometry")
    if not isinstance(a, dict):
        raise Invalid("'anthropometry' is required: {weight_kg, height_cm, ...}")

    sex = normalize_sex(p.get("sex"))
    if not sex:
        raise Invalid("'patient.sex' is required: male or female")
    if _present(p.get("age_months")):
        age_months = _num(p["age_months"])
    elif _present(p.get("age_years")):
        years = _num(p["age_years"])
        age_months = None if years is None else math.floor(years * 12 + 0.5)
    else:
        raise Invalid("'patient.age_years' (or 'age_months') is required")
    if age_months is None or not 0 <= age_months <= 1440:
        raise Invalid("patient age must be between 0 and 120 years")

    weight = _num(a.get("weight_kg"))
    if weight is None or not 0.5 <= weight <= 500:
        raise Invalid("'anthropometry.weight_kg' is required, 0.5 to 500")
    at = "'anthropometry."
    height = _bounded(a, "height_cm", 30, 260, f"{at}height_cm' must be 30 to 260")
    usual = _bounded(a, "usual_weight_kg", 0.5, 500, f"{at}usual_weight_kg' must be 0.5 to 500")
    loss = _bounded(a, "weight_loss_pct", 0, 80, f"{at}weight_loss_pct' must be 0 to 80")
    days = _bounded(a, "weight_loss_days", 1, 3650, f"{at}weight_loss_days' must be 1 to 3650")
    muac = _bounded(
        a, "muac_mm", 50, 500, f"{at}muac_mm' must be in millimetres, 50 to 500"
    )
    waist = _bounded(a, "waist_cm", 30, 250, f"{at}waist_cm' must be 30 to 250")

    c = _dict(body.get("clinical"))
    conditions = _strings(c, "conditions")
    symptoms = _strings(c, "symptoms")
    appetite = _choice(c, "appetite", APPETITE, "clinical")
    context = _choice(c, "context", CONTEXTS, "clinical")
    goal = _choice(c, "goal", GOALS, "clinical")
    history = None
    if "intake" in c:
        if not isinstance(c["intake"], dict):
            raise Invalid(
                "'clinical.intake' must be an object: "
                "{days_negligible?, days_below_75pct?, days_below_50pct?}"
            )
        history = dict.fromkeys(("days_negligible", "days_below_75pct", "days_below_50pct"))
        for key in history:
            history[key] = _bounded(
                c["intake"], key, 0, 365,
                f"'clinical.intake.{key}' must be a number of days, 0 to 365",
            )
    if "stress" in c and (not isinstance(c["stress"], list) or len(c["stress"]) > 10):
        raise Invalid(
            "'clinical.stress' must be a list of up to 10 {id, ...} stress factors "
            "(see GET /energy/factors)"
        )
    etiologies = []
    if "etiologies" in c:
        parsed = pes.parse_etiologies(c["etiologies"], conditions)
        if not parsed["ok"]:
            raise Invalid(parsed["error"])
        etiologies = parsed["data"]

    setting = str(p["setting"]).lower() if _present(p.get("setting")) else "outpatient"
    if setting not in SETTINGS:
        raise Invalid(f"'patient.setting' must be one of: {', '.join(SETTINGS)}")
    pregnancy, lactation = p.get("pregnancy"), p.get("lactation")
    if (isinstance(pregnancy, dict) or isinstance(lactation, dict)) and sex != "female":
        raise Invalid("pregnancy and lactation apply to female patients only")

    activity = _dict(body.get("activity"))
    biochem = None
    if "biochemistry" in body:
        raw = body["biochemistry"]
        results = raw if isinstance(raw, list) else _dict(raw).get("results")
        if not isinstance(results, list) or not 1 <= len(results) <= 40:
            raise Invalid(
                "'biochemistry' must be a list of 1 to 40 {analyte, value, unit} "
                "(or {results: [...]})"
            )
        biochem = results
    if "nfpe" in body and not isinstance(body["nfpe"], dict):
        raise Invalid("'nfpe' must be an object (see POST /nfpe/interpret)")
    if "diet" in body and not isinstance(body["diet"], dict):
        raise Invalid("'diet' must be an object: {days: [...]} or {energy_kcal, protein_g}")
    intake = None
    diet = body.get("diet")
    if (
        isinstance(diet, dict)
        and not isinstance(diet.get("days"), list)
        and (_present(diet.get("energy_kcal")) or _present(diet.get("protein_g")))
    ):
        message = "'diet.energy_kcal' must be 0 to 10000 and 'diet.protein_g' 0 to 500"
        intake = {
            "energy_kcal": _bounded(diet, "energy_kcal", 0, 10000, message),
            "protein_g": _bounded(diet, "protein_g", 0, 500, message),
        }
    meal_plan = None
    if "meal_plan" in body and body["meal_plan"] is not False:
        if body["meal_plan"] is True:
            meal_plan = {}
        elif isinstance(body["meal_plan"], dict):
            meal_plan = body["meal_plan"]
        else:
            raise Invalid(
                "'meal_plan' must be true or an object of /meal-plan/generate options "
                "(days, meals_per_day, diet, avoid, month, ...)"
            )

    return {
        "patient": {
            "name": _text(p.get("name"), 80) or None,
            "id": _text(p.get("id"), 60) or None,
            "sex": sex,
            "ageMonths": age_months,
            "ageYears": age_months / 12,
            "child": age_months <= 228,
            "setting": setting,
            "pregnancy": pregnancy if isinstance(pregnancy, dict) else None,
            "lactation": lactation if isinstance(lactation, dict) else None,
        },
        "anthro": {
            "weightKg": weight,
            "heightCm": height,
            "usualKg": usual,
            "lossPct": loss,
            "lossDays": days,
            "muacMm": muac,
            "waistCm": waist,
            "oedema": a.get("oedema") is True,
            "intentional": a.get("weight_loss_intentional") is True,
        },
        "clinical": {
            "conditions": conditions,
            "symptoms": symptoms,
            "appetite": appetite,
            "context": context,
            "goal": goal,
            "stress": c.get("stress", []),
            "etiologies": etiologies,
            "author": _text(c.get("author"), 80) or None,
            "intake": history,
            "electrolytesSeverelyLow": c.get("prefeeding_electrolytes_severely_low") is True,
        },
        "activity": {
            k: activity[k]
            for k in (
                "pal_category", "pal", "activity_factor", "activity_position", "activities"
            )
            if k in activity
        },
        "biochem": biochem,
        "nfpe": body.get("nfpe"),
        "diet": diet if isinstance(diet, dict) else None,
        "intake": intake,
        "mealPlan": meal_plan,
        # What the caller sent, so "not provided" differs from "provided and empty".
        "provided": {
            "oedema": _present(a.get("oedema")),
            "intentional": _present(a.get("weight_loss_intentional")),
            "usual": _present(a.get("usual_weight_kg")),
            "lossPct": _present(a.get("weight_loss_pct")),
            "symptoms": "symptoms" in c,
            "conditions": "conditions" in c,
            "appetite": _present(c.get("appetite")),
            "context": _present(c.get("context")),
            "intakeHistory": "intake" in c,
            "diet": "diet" in body,
            "nfpe": "nfpe" in body,
            "biochem": "biochemistry" in body,
            "pregnancyField": "pregnancy" in p or "lactation" in p,
        },
    }


def parse_care_plan_request(body):
    try:
        data = _parse(body)
    except Invalid as error:
        return {"ok": False, "error": str(error)}
    data["inputWarnings"] = input_quality_warnings(body, data)
    return {"ok": True, "data": data}


def input_quality_warnings(body, data):
    """Problems in the request itself. Never rejects the request."""
    out = []
    if not isinstance(body, dict):
        return out

    def warn(key, severity, message, basis, action):
        out.append({"id": key, "severity": severity, "domain": "data_quality",
                    "message": message, "basis": basis, "action": action})

    # A misspelt field would otherwise be ignored silently.
    for section, known in KNOWN.items():
        source = body if not section else body.get(section)
        for key in _dict(source):
            if key in known.split():
                continue
            path = f"{section}.{key}" if section else key
            warn(
                f"unrecognised_field:{path}", "moderate",
                f"The field '{path}' is not used by this endpoint, so it was ignored and "
                "nothing in the plan reflects it.",
                [f"'{path}' was in the request"],
                "Check the spelling against GET /care-plan/reference and resend if it was "
                "meant to be used.",
            )
    # Only `true` counts, so "yes" or "true" as text would read as not reported.
    for section, key in BOOLEAN_FIELDS:
        source = _dict(body.get(section))
        if key in source and not isinstance(source[key], bool):
            sent = json.dumps(_plain(source[key]), separators=(",", ":"), ensure_ascii=False)
            warn(
                f"not_boolean:{section}.{key}", "high",
                f"'{section}.{key}' must be true or false but was sent as {sent}. It was read "
                "as not reported, which could hide a real finding.",
                [f"{section}.{key} = {sent}"],
                "Resend it as a JSON boolean (true or false).",
            )
    labs = body.get("biochemistry")
    if isinstance(labs, dict):
        labs = labs.get("results")
    seen = {}
    for index, row in enumerate(labs if isinstance(labs, list) else []):
        if not isinstance(row, dict):
            continue
        analyte = row.get("analyte")
        name = "" if analyte is None else str(_plain(analyte)).strip().lower()
        if not _present(row.get("unit")):
            label = f"row {index + 1}" if analyte is None else _plain(analyte)
            warn(
                f"lab_unit_missing:{name or index}", "moderate",
                f"The result for '{label}' has no unit, so it may be read against the wrong "
                "reference range.",
                [f"biochemistry[{index}] has no unit"],
                "Send the unit printed on the laboratory report.",
            )
        if name:
            seen[name] = seen.get(name, 0) + 1
    for name, count in seen.items():
        if count > 1:
            warn(
                f"lab_duplicate:{name}", "info",
                f"'{name}' appears {count} times in the biochemistry list. Only one result per "
                "analyte should be sent, or they should carry dates so the latest can be chosen.",
                [f"{count} rows for {name}"],
                "Send the most recent result, or add the collection date to each.",
            )

    a = _dict(body.get("anthropometry"))
    weight, usual, stated, height = (
        _plain(_num(a.get(k)))
        for k in ("weight_kg", "usual_weight_kg", "weight_loss_pct", "height_cm")
    )
    if weight is not None and usual is not None and usual > 0 and stated is not None:
        computed = _plain(_round1((usual - weight) / usual * 100))
        if abs(computed - stated) > 2:
            warn(
                "weight_loss_inconsistent", "moderate",
                f"The stated weight loss ({stated}%) does not match usual and current weight "
                f"({computed}%). The stated figure was used.",
                [f"weight_loss_pct {stated}", f"usual_weight_kg {usual}", f"weight_kg {weight}"],
                "Confirm the usual weight and the current weight (and whether either was "
                "self-reported).",
            )
    if None not in (weight, usual, stated) and stated > 0 and usual <= weight:
        warn(
            "weight_loss_but_usual_not_higher", "moderate",
            "Weight loss was given, but the usual weight is not higher than the current weight.",
            [f"usual_weight_kg {usual}", f"weight_kg {weight}", f"weight_loss_pct {stated}"],
            "Check the usual weight and the direction of change.",
        )
    if not data:
        return out
    patient = data["patient"]
    age = _plain(_round1(patient["ageYears"]))
    if not patient["child"] and height is not None and height < 100:
        warn(
            "adult_height_low", "moderate",
            f"An adult height of {height} cm is unusual. It may be in the wrong unit or a "
            "child's measurement, and it drives BMI and the energy equations.",
            [f"height_cm {height}", f"age {age} years"],
            "Re-measure or confirm the height.",
        )
    if weight is not None and height is not None and height >= 30:
        bmi = weight / (height / 100) ** 2
        if not patient["child"] and (bmi < 10 or bmi > 70):
            warn(
                "bmi_implausible", "high",
                f"BMI works out at {_plain(_round1(bmi))}, which is outside what is plausible "
                "for an adult. Weight or height is probably wrong.",
                [f"weight_kg {weight}", f"height_cm {height}"],
                "Re-check both measurements before relying on anything in this plan.",
            )
    if (patient["pregnancy"] is not None or patient["lactation"] is not None) and not (
        10 <= patient["ageYears"] <= 55
    ):
        warn(
            "pregnancy_age_implausible", "moderate",
            f"Pregnancy or lactation was given for a patient aged {age} years. Please check "
            "the age.",
            [f"age {age} years"],
            "Confirm the age and the pregnancy or lactation status.",
        )
    return out
