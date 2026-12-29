"""Energy requirements. A straight port of the old API's energyEngine.js and BMI-percentile lookup.

Source: Krause and Mahan, 16th ed., ch. 2 (IOM 2002/2005; Mifflin et al. 1990). Estimates only.
Not ported yet: activity_log (database activity table).
/energy/factors leaves out the tables printed in the book (this repo is public): the DRI
reference EER table, the REE measurement protocol and the walking miles per PAL category.
"""

import logging
import math
import re
import sys

from cnr_api.clinical import food_energy, growth, muac
from cnr_api.clinical.muac import InputError

log = logging.getLogger(__name__)

SOURCE = ("Krause and Mahan's Food and the Nutrition Care Process, 16th ed., ch. 2 "
          "(IOM 2002/2005; Mifflin et al. 1990)")
PAL_LEVELS = ("sedentary", "low_active", "active", "very_active")

# id: (label, METs, delta PAL per hour), Table 2.4
ACTIVITIES = {
    "lying_quietly": ("Lying quietly", 1, 0),
    "riding_in_car": ("Riding in a car", 1, 0),
    "light_activity_sitting": ("Light activity while sitting", 1.5, 0.03),
    "vacuuming": ("Vacuuming", 3.5, 0.14),
    "household_tasks_moderate": ("Doing household tasks (moderate effort)", 3.5, 0.14),
    "gardening_no_lifting": ("Gardening (no lifting)", 4.4, 0.19),
    "mowing_lawn_power_mower": ("Mowing lawn (power mower)", 4.5, 0.2),
    "walking_2mph": ("Walking (2 mph)", 2.5, 0.09),
    "paddling_leisurely": ("Paddling (leisurely)", 2.5, 0.09),
    "golfing_with_cart": ("Golfing (with cart)", 2.5, 0.09),
    "dancing": ("Dancing", 2.9, 0.11),
    "walking_3mph": ("Walking (3 mph)", 3.3, 0.13),
    "cycling_leisurely": ("Cycling (leisurely)", 3.5, 0.14),
    "walking_4mph": ("Walking (4 mph)", 4.5, 0.2),
    "chopping_wood": ("Chopping wood", 4.9, 0.22),
    "tennis_doubles": ("Playing tennis (doubles)", 5, 0.23),
    "ice_skating": ("Ice skating", 5.5, 0.26),
    "cycling_moderate": ("Cycling (moderate)", 5.7, 0.27),
    "skiing": ("Skiing (downhill or water)", 6.8, 0.33),
    "swimming": ("Swimming", 7, 0.34),
    "climbing_hills_5kg_load": ("Climbing hills (5-kg load)", 7.4, 0.37),
    "walking_5mph": ("Walking (5 mph)", 8, 0.4),
    "jogging_10_min_mile": ("Jogging (10-min mile)", 10.2, 0.53),
    "skipping_rope": ("Skipping rope", 12, 0.63),
}

_EQUATION_KEYS = ("id", "label", "kind", "sex", "from", "to", "status", "low", "high",
                  "a", "b", "w", "h", "dep", "pa")
# IOM equations: a + b*age + PA*(w*kg + h*m) + dep
EQUATIONS = [dict(zip(_EQUATION_KEYS, row, strict=True)) for row in (
    ("eer_boys_3_8", "EER, boys 3-8 y (BMI 5th-85th percentile)", "EER", "male", 3, 9, "normal",
     None, None, 88.5, -61.9, 26.7, 903, 20, (1, 1.13, 1.26, 1.42)),
    ("eer_boys_9_18", "EER, boys 9-18 y (BMI 5th-85th percentile)", "EER", "male", 9, 19,
     "normal", None, None, 88.5, -61.9, 26.7, 903, 25, (1, 1.13, 1.26, 1.42)),
    ("eer_girls_3_8", "EER, girls 3-8 y (BMI 5th-85th percentile)", "EER", "female", 3, 9,
     "normal", None, None, 135.3, -30.8, 10, 934, 20, (1, 1.16, 1.31, 1.56)),
    ("eer_girls_9_18", "EER, girls 9-18 y (BMI 5th-85th percentile)", "EER", "female", 9, 19,
     "normal", None, None, 135.3, -30.8, 10, 934, 25, (1, 1.16, 1.31, 1.56)),
    ("eer_men_19", "EER, men 19 y and older (BMI 18.5-25)", "EER", "male", 19, 200, None,
     18.5, 25, 662, -9.53, 15.91, 539.6, 0, (1, 1.11, 1.25, 1.48)),
    ("eer_women_19", "EER, women 19 y and older (BMI 18.5-25)", "EER", "female", 19, 200, None,
     18.5, 25, 354, -6.91, 9.36, 726, 0, (1, 1.12, 1.27, 1.45)),
    ("tee_boys_overweight_3_18",
     "Weight-maintenance TEE, overweight boys 3-18 y (BMI above 85th percentile)", "TEE", "male",
     3, 19, "overweight", None, None, 114, -50.9, 19.5, 1161.4, 0, (1, 1.12, 1.24, 1.45)),
    ("tee_girls_overweight_3_18",
     "Weight-maintenance TEE, overweight girls 3-18 y (BMI above 85th percentile)", "TEE",
     "female", 3, 19, "overweight", None, None, 389, -41.2, 15, 701.6, 0, (1, 1.18, 1.35, 1.6)),
    ("tee_men_overweight_19", "TEE, overweight and obese men 19 y and older (BMI 25 or more)",
     "TEE", "male", 19, 200, None, 25, None, 1086, -10.1, 13.7, 416, 0, (1, 1.12, 1.29, 1.59)),
    ("tee_women_overweight_19",
     "TEE, overweight and obese women 19 y and older (BMI 25 or more)", "TEE", "female", 19, 200,
     None, 25, None, 448, -7.95, 11.4, 619, 0, (1, 1.16, 1.27, 1.44)),
    ("tee_men_all_19",
     "TEE, normal, overweight or obese men 19 y and older (BMI 18.5 or more)", "TEE", "male", 19,
     200, None, 18.5, None, 864, -9.72, 14.2, 503, 0, (1, 1.12, 1.27, 1.54)),
    ("tee_women_all_19",
     "TEE, normal, overweight or obese women 19 y and older (BMI 18.5 or more)", "TEE", "female",
     19, 200, None, 18.5, None, 387, -7.31, 10.9, 660.7, 0, (1, 1.14, 1.27, 1.45)),
)]
# (from month, to month, kcal)
INFANT_DEPOSITION = ((0, 3, 175), (4, 6, 56), (7, 12, 22), (13, 35, 20))
PREGNANCY_ADD = {1: 0, 2: 340, 3: 452}
LACTATION_ADD = {"first_6_months": 330, "second_6_months": 400}
RQ_REFERENCE = ((1, "carbohydrate"), (0.85, "mixed diet"), (0.82, "protein"), (0.7, "fat"),
                (0.65, "ketone production (0.65 or lower)"))
ACTIVITY_SOURCE = "Krause ch. 2, Determining Total Energy Expenditure"
ACTIVITY_EVIDENCE = ("expert opinion (the chapter says these are ranges used in practice, not "
                     "evidence-based)")
ACTIVITY_FACTORS = {"minimal": ("Minimal activity", 0.1, 0.2),
                    "moderate": ("Moderate activity", 0.25, 0.4),
                    "strenuous": ("Strenuous activity", 0.45, 0.6)}
STRESS = {
    "fever": ("Fever", "Hardy and DuBois 1937, cited in Krause ch. 2 (Temperature)",
              "classic study"),
    "custom": ("Clinician-set factor", "Supplied by the caller. Not from the chapter.",
               "caller-supplied"),
}


def present(value):
    return value is not None and value != ""


def num(value):
    if value is None or value == "":
        return math.nan
    if isinstance(value, (bool, int, float)):
        return float(value)
    return muac._number(value) if isinstance(value, str) else math.nan


def finite(value):
    return math.isfinite(value)


def js(value):
    """A number written the way the old API wrote it inside text."""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def round_to(value, places=0):
    factor = 10**places
    return math.floor((value + sys.float_info.epsilon) * factor + 0.5) / factor


def whole(value):
    return math.floor(value + 0.5)


def normalize_sex(raw):
    text = "" if raw is None else str(raw).strip().lower()
    if text in ("male", "m", "man", "men", "boy", "boys"):
        return "male"
    return "female" if text in ("female", "f", "woman", "women", "girl", "girls") else None


def pal_category_for(pal):
    if not 1 <= pal <= 2.5:
        return None
    if pal < 1.4:
        return "sedentary"
    if pal < 1.6:
        return "low_active"
    return "active" if pal < 1.9 else "very_active"


def position(raw, name):
    """low, mid, high or 0-1 as (fraction, label)."""
    if not present(raw):
        return 0.5, "mid"
    named = {"low": 0, "mid": 0.5, "high": 1}
    if isinstance(raw, str) and raw in named:
        return named[raw], raw
    value = num(raw)
    if not 0 <= value <= 1:
        raise InputError(f"'{name}' must be low, mid, high, or a number 0-1")
    return value, js(value)


def pal_from_activities(items, weight):
    if not isinstance(items, list) or not items:
        raise InputError("activities must be a non-empty array")
    if len(items) > 50:
        raise InputError("at most 50 activities")
    delta = total = 0
    rows = []
    for i, item in enumerate(items):
        if not isinstance(item, (dict, list)):
            raise InputError(f"activities[{i}] must be an object")
        item = item if isinstance(item, dict) else {}
        hours = num(item.get("hours"))
        if not finite(hours):
            hours = num(item.get("minutes")) / 60
        if not 0 <= hours <= 24:
            raise InputError(f"activities[{i}] needs hours (or minutes) between 0 and 24")
        if present(item.get("id")):
            key = str(item["id"])
            if key not in ACTIVITIES:
                raise InputError(f"activities[{i}]: unknown activity '{key[:40]}'. "
                                 "See GET /energy/factors")
            label, mets, per_hour = ACTIVITIES[key]
        else:
            per_hour = num(item.get("delta_pal_per_hour"))
            if not 0 <= per_hour <= 2:
                raise InputError(f"activities[{i}] needs an id from Table 2.4 or "
                                 "delta_pal_per_hour between 0 and 2")
            mets = num(item.get("mets"))
            mets = mets if finite(mets) else None
            label = str(item["label"])[:60] if item.get("label") else "Custom activity"
        total += hours
        if total > 24.001:
            raise InputError("activities add up to more than 24 hours")
        delta += per_hour * hours
        rows.append({
            "label": label, "hours": round_to(hours, 2),
            "delta_pal": round_to(per_hour * hours, 3), "mets": mets,
            "kcal_estimate": round_to(mets * weight * hours) if mets else None,
        })
    return {"pal": round_to(1 + 0.1 + delta, 3), "delta_pal_total": round_to(delta, 3),
            "activities": rows}


def interpret_rq(vco2, vo2):
    top, bottom = num(vco2), num(vo2)
    if not (0 < top < math.inf and 0 < bottom < math.inf):
        raise InputError("rq needs positive vco2 and vo2")
    rq = round_to(top / bottom, 3)
    flags = []
    if rq > 1:
        flags.append("Above 1: net fat synthesis, glucose intake, or excessive total calorie "
                     "intake.")
    if rq <= 0.65:
        flags.append("0.65 or lower: ketone production, or inadequate nutrient intake.")
    closest = min(RQ_REFERENCE, key=lambda r: abs(r[0] - rq))
    return {
        "rq": rq,
        "closest_reference": {"rq": closest[0], "fuel": closest[1]},
        "flags": flags,
        "caution": "RQ is a marker of test validity and fuel mix. It is not a reliable guide to "
        "overfeeding or underfeeding (McClave 2003).",
    }


def fever(factor):
    celsius, fahrenheit = num(factor.get("temperature_c")), num(factor.get("temperature_f"))
    if finite(celsius) and finite(fahrenheit):
        return "give temperature_c or temperature_f, not both"
    if not finite(celsius) and not finite(fahrenheit):
        return "fever needs temperature_c or temperature_f"
    if finite(celsius):
        if not 30 <= celsius <= 44:
            return "temperature_c must be between 30 and 44"
        rise = max(0, celsius - 37)
        detail = (f"{js(round_to(rise, 2))} C above 37 x 13% per degree" if rise > 0
                  else "no rise above 37 C, no adjustment")
        return 1 + 0.13 * rise, detail
    if not 86 <= fahrenheit <= 111:
        return "temperature_f must be between 86 and 111"
    rise = max(0, fahrenheit - 98.6)
    detail = (f"{js(round_to(rise, 2))} F above 98.6 x 7% per degree" if rise > 0
              else "no rise above 98.6 F, no adjustment")
    return 1 + 0.07 * rise, detail


def custom_stress(factor):
    multiplier = num(factor.get("multiplier"))
    if not 0.5 <= multiplier <= 3:
        return "custom stress factor needs 'multiplier' between 0.5 and 3"
    label = f"{str(factor['label'])[:80]}: " if factor.get("label") else ""
    source = f" (source: {str(factor['source'])[:120]})" if factor.get("source") else ""
    return multiplier, f"{label}x{js(multiplier)}{source}"


def stress_factors(raw):
    if raw is None:
        raw = []
    if not isinstance(raw, list):
        raise InputError("'stress' must be an array of { id, ...params }")
    if len(raw) > 10:
        raise InputError("at most 10 stress factors")
    factors, total, seen = [], 1, set()
    for i, item in enumerate(raw):
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise InputError(f"stress[{i}] needs an 'id'. See GET /energy/factors")
        key = item["id"]
        if key not in STRESS:
            raise InputError(f"stress[{i}]: unknown factor '{key[:40]}'. Known: "
                             f"{', '.join(STRESS)}")
        if key != "custom":
            if key in seen:
                raise InputError(f"stress factor '{key}' given twice")
            seen.add(key)
        result = (fever if key == "fever" else custom_stress)(item)
        if isinstance(result, str):
            raise InputError(f"stress[{i}] ({key}): {result}")
        multiplier, detail = result
        total *= multiplier
        label, source, evidence = STRESS[key]
        if key == "custom" and item.get("label"):
            label = str(item["label"])[:80]
        factors.append({"id": key, "label": label, "multiplier": round_to(multiplier, 4),
                        "detail": detail, "source": source, "evidence": evidence})
    return factors, total


def activity_factor(data):
    if not present(data.get("activity_factor")):
        return None
    key = str(data["activity_factor"])
    if key not in ACTIVITY_FACTORS:
        raise InputError(f"unknown activity_factor '{key[:40]}'. Known: "
                         f"{', '.join(ACTIVITY_FACTORS)}")
    label, low, high = ACTIVITY_FACTORS[key]
    fraction_of_range, where = position(data.get("activity_position"), "activity_position")
    fraction = low + fraction_of_range * (high - low)
    return {"id": key, "label": label, "range": {"min": low, "max": high}, "position": where,
            "fraction": round_to(fraction, 4), "multiplier": round_to(1 + fraction, 4),
            "source": ACTIVITY_SOURCE, "evidence": ACTIVITY_EVIDENCE}


def estimate(fields):
    raw = fields["kcal_unrounded"]
    return fields | {"kcal": whole(raw), "kcal_unrounded": round_to(raw, 1)}


def ages(data):
    """Returns (age_months, age_years)."""
    if present(data.get("age_months")):
        months = num(data["age_months"])
        if not 0 <= months <= 1440:
            raise InputError("'age_months' must be between 0 and 1440")
        return months, months / 12
    if present(data.get("age_years")):
        years = num(data["age_years"])
        if not 0 <= years <= 120:
            raise InputError("'age_years' must be between 0 and 120")
        return math.floor(years * 12), years
    raise InputError("'age_years' (or 'age_months') is required")


def infant_estimate(age_months, weight, notes):
    band = next((b for b in INFANT_DEPOSITION if b[0] <= age_months <= b[1]), None)
    if not band:
        if age_months <= 35:
            notes.append("Age outside the infant and young-child equation (0-35 months).")
        return None
    start, end, deposit = band
    return estimate({
        "id": "eer_infant_0_35m",
        "label": "EER, infants and young children 0-35 months (weight-for-height 3rd-97th "
        "percentile)",
        "kcal_unrounded": 89 * weight - 100 + deposit, "basis": "IOM EER", "kind": "EER",
        "pa_coefficient": None, "energy_deposition_kcal": deposit,
        "steps": [(f"89 x {js(weight)} kg - 100 + {deposit} (energy deposition, {start}-{end} "
                  "months)")],
        "source": SOURCE, "evidence": "IOM DRI",
    })


def add_on_for(data, age_years, warnings, notes):
    if data.get("pregnancy") is not None:
        pregnancy = data["pregnancy"]
        raw = pregnancy.get("trimester") if isinstance(pregnancy, dict) else None
        trimester = num(raw)
        if trimester not in (1, 2, 3):
            raise InputError("pregnancy needs trimester 1, 2 or 3")
        trimester = int(trimester)
        return {"type": "pregnancy", "trimester": trimester, "kcal": PREGNANCY_ADD[trimester],
                "note": "Pre-pregnancy EER plus the change in TEE and pregnancy energy "
                "deposition (Box 2.1). Use pre-pregnancy weight."}
    lactation = data["lactation"]
    months = num(lactation.get("months_postpartum") if isinstance(lactation, dict) else None)
    if not 0 <= months <= 24:
        raise InputError("lactation needs months_postpartum (0-24)")
    if months > 12:
        warnings.append("The DRI lactation values cover the first 12 months. The second-6-months "
                        "add-on was used.")
    period = "first_6_months" if months <= 6 else "second_6_months"
    if period == "first_6_months":
        notes.append("Lactation, first 6 months: +330 kcal (500 milk energy - 170 weight loss), "
                     "the value that matches Table 2.2. Box 2.1 prints 500 - 70 for adults, "
                     "which looks like a typographical error because it does not reproduce "
                     "Table 2.2's 2733.")
    return {"type": "lactation", "period": period, "kcal": LACTATION_ADD[period],
            "note": "Milk energy output minus weight loss (Box 2.1)."}


def requirements(data):
    if not isinstance(data, dict):
        raise InputError("body must be a JSON object")
    warnings, notes = [], []
    sex = normalize_sex(data.get("sex"))
    if not sex:
        raise InputError("'sex' is required: male or female")
    age_months, age_years = ages(data)
    weight = num(data.get("weight_kg"))
    if not 0.5 <= weight <= 500:
        raise InputError("'weight_kg' is required, in kilograms (0.5-500)")
    height_m = math.nan
    if present(data.get("height_cm")):
        height_m = num(data["height_cm"]) / 100
    elif present(data.get("height_m")):
        height_m = num(data["height_m"])
    has_height = finite(height_m)
    if has_height and not 0.3 <= height_m <= 2.6:
        raise InputError("height must be 30-260 cm (use height_cm, or height_m in metres)")
    height_cm = height_m * 100 if has_height else None
    bmi = weight / (height_m * height_m) if has_height else None

    percentile = num(data.get("bmi_for_age_percentile"))
    has_percentile = present(data.get("bmi_for_age_percentile"))
    if has_percentile and not 0 < percentile < 100:
        raise InputError("'bmi_for_age_percentile' must be between 0 and 100")
    percentile_source = None
    if has_percentile:
        source = data.get("bmi_percentile_source")
        percentile_source = str(source)[:200] if source else "supplied by the caller"

    pregnant = data.get("pregnancy") is not None
    lactating = data.get("lactation") is not None
    if pregnant and lactating:
        raise InputError("pregnancy and lactation cannot both be set")
    if (pregnant or lactating) and sex != "female":
        raise InputError("pregnancy and lactation apply to female only")

    ree = None
    if present(data.get("measured_ree_kcal")):
        measured = num(data["measured_ree_kcal"])
        if not 200 <= measured <= 6000:
            raise InputError("'measured_ree_kcal' must be 200-6000")
        ree = {"kcal": measured, "method": "measured",
               "label": "Measured REE (indirect calorimetry)",
               "note": "The chapter says measurement is best, even in non-acute care."}
    elif age_years >= 18 and has_height:
        base = 10 * weight + 6.25 * height_cm - 5 * age_years
        kcal = base + 5 if sex == "male" else base - 161
        ree = {"kcal": round_to(kcal, 1), "method": "mifflin_st_jeor", "label": "Mifflin-St Jeor",
               "formula": "10 x kg + 6.25 x cm - 5 x age " + ("+ 5" if sex == "male" else "- 161")}
        if kcal < 500:
            warnings.append("Predicted REE is unusually low. Check the weight, height and age "
                            "entered.")
    elif age_years < 18:
        notes.append("Mifflin-St Jeor was built on and applied to adults, so no REE is predicted "
                     "under 18. Use the IOM EER below, or supply measured_ree_kcal.")
    else:
        notes.append("height_cm is needed for Mifflin-St Jeor, so only equations that need no "
                     "height are shown.")
    if ree and ree["method"] == "mifflin_st_jeor":
        notes.append("The chapter does not recommend Harris-Benedict, so it is not offered. "
                     "Mifflin-St Jeor was the most accurate in normal weight and obese adults "
                     "(Frankenfield 2003).")

    rq = None
    if data.get("rq") is not None:
        raw = data["rq"]
        if finite(num(raw)):
            rq = interpret_rq(num(raw), 1)
        else:
            pair = raw if isinstance(raw, dict) else {}
            rq = interpret_rq(pair.get("vco2"), pair.get("vo2"))

    stress, multiplier = stress_factors(data.get("stress"))
    if stress and not ree:
        warnings.append("Stress factors apply to REE, and no REE could be calculated, so they "
                        "were not used. Supply measured_ree_kcal, or height_cm for an adult.")
    stressed = ree["kcal"] * multiplier if ree else None

    pal = pal_info = None
    if data.get("activities") is not None:
        found = pal_from_activities(data["activities"], weight)
        pal, pal_info = found["pal"], {"source": "activities", **found}
    elif present(data.get("pal")):
        pal = num(data["pal"])
        if not 1 <= pal <= 2.5:
            raise InputError("'pal' must be 1-2.5")
        pal_info = {"source": "pal", "pal": pal}
    category = None
    if present(data.get("pal_category")):
        category = re.sub(r"[\s-]+", "_", str(data["pal_category"]).strip().lower())
        if category not in PAL_LEVELS:
            raise InputError(f"'pal_category' must be one of {', '.join(PAL_LEVELS)}")
        if pal is not None and pal_category_for(pal) != category:
            warnings.append(f"pal_category '{category}' disagrees with the PAL of {js(pal)} "
                            f"({pal_category_for(pal)}). The category you gave was used.")
    elif pal is not None:
        category = pal_category_for(pal)

    activity = activity_factor(data)
    estimates = []
    stress_steps = [f"x {js(s['multiplier'])} ({s['label']})" for s in stress]
    if ree and activity:
        low, high = activity["range"]["min"], activity["range"]["max"]
        estimates.append(estimate({
            "id": "ree_x_activity",
            "label": f"{'Measured' if ree['method'] == 'measured' else 'Predicted'} REE"
            f"{' x stress' if stress else ''} x {activity['label'].lower()}",
            "kcal_unrounded": stressed * activity["multiplier"], "basis": "REE method",
            "source": activity["source"], "evidence": activity["evidence"],
            "steps": [f"REE {js(round_to(ree['kcal'], 1))}", *stress_steps,
                      (f"x {js(activity['multiplier'])} ({activity['label']}, "
                      f"{activity['position']} of {whole(low * 100)}-{whole(high * 100)}%)")],
        }))
    elif ree and stress and not category:
        estimates.append(estimate({
            "id": "ree_stressed", "label": "REE x stress (no activity added)",
            "kcal_unrounded": stressed, "basis": "REE method", "source": SOURCE,
            "evidence": "see stress factors",
            "steps": [f"REE {js(round_to(ree['kcal'], 1))}", *stress_steps],
        }))

    iom = None
    if age_years < 3:
        iom = infant_estimate(age_months, weight, notes)
    elif category is None:
        notes.append("No PAL given, so the IOM equations are not calculated. Send pal, "
                     "pal_category or activities.")
    elif not has_height:
        notes.append("height_cm is needed for the IOM equations.")
    else:
        child = age_years < 19
        results = []
        for eq in EQUATIONS:
            if eq["sex"] != sex or not eq["from"] <= age_years < eq["to"]:
                continue
            if child:
                status = "overweight" if has_percentile and percentile > 85 else "normal"
                if eq["status"] != status:
                    continue
            elif (eq["low"] is not None and bmi < eq["low"]) or (
                    eq["high"] is not None and bmi >= eq["high"]):
                continue
            pa = eq["pa"][PAL_LEVELS.index(category)]
            kcal = eq["a"] + eq["b"] * age_years + pa * (
                eq["w"] * weight + eq["h"] * height_m) + eq["dep"]
            sign = "-" if eq["b"] < 0 else "+"
            deposit = f" + {eq['dep']}" if eq["dep"] else ""
            results.append(estimate({
                "id": eq["id"], "label": eq["label"], "kcal_unrounded": kcal,
                "basis": "IOM " + ("EER" if eq["kind"] == "EER" else "weight-maintenance TEE"),
                "kind": eq["kind"], "pa_coefficient": pa, "energy_deposition_kcal": eq["dep"],
                "steps": [(f"{js(eq['a'])} {sign} {js(abs(eq['b']))} x {js(round_to(age_years, 2))}"
                          f" y + {js(pa)} x ({js(eq['w'])} x {js(weight)} kg + {js(eq['h'])} x "
                          f"{js(round_to(height_m, 3))} m){deposit}")],
                "source": SOURCE, "evidence": "IOM DRI",
            }))
        if child and not has_percentile:
            error = data.get("bmi_percentile_lookup_error")
            if error:
                why = f" It could not be looked up ({str(error)[:160]})."
            else:
                why = " It needs height and weight to be looked up from the WHO tables."
            warnings.append("No BMI-for-age percentile, so the normal-weight child equation was "
                            f"used.{why} Send bmi_for_age_percentile (above 85 selects the "
                            "overweight equation).")
        if child and has_percentile and percentile < 5:
            warnings.append("BMI-for-age below the 5th percentile: the IOM child equations were "
                            "built for the 5th-85th percentile.")
        if child and has_percentile and data.get("bmi_percentile_source"):
            notes.append(f"BMI-for-age percentile {js(round_to(percentile, 1))}: "
                         f"{percentile_source}.")
        if not child and bmi < 18.5:
            warnings.append(f"BMI {js(round_to(bmi, 1))} is below 18.5: no IOM adult equation in "
                            "the chapter applies.")
        if results:
            iom = results[0]
            if len(results) > 1:
                iom["alternatives"] = results[1:]
        elif not child and bmi >= 18.5:
            notes.append("No IOM equation matched.")

    if iom and (pregnant or lactating):
        if not 14 <= age_years <= 50:
            warnings.append("The DRI pregnancy and lactation values cover ages 14-50. The adult "
                            "or adolescent value was used anyway.")
        add = add_on_for(data, age_years, warnings, notes)
        iom = estimate(iom | {
            "add_on": add, "kcal_unrounded": iom["kcal_unrounded"] + add["kcal"],
            "label": f"{iom['label']} + {add['type']}",
            "steps": [*iom["steps"], f"+ {add['kcal']} kcal ({add['type']})"],
        })
        if "alternatives" in iom:
            iom["alternatives"] = [
                estimate(a | {"kcal_unrounded": a["kcal_unrounded"] + add["kcal"]})
                for a in iom["alternatives"]
            ]
    elif pregnant or lactating:
        warnings.append("Pregnancy and lactation add-ons need an IOM equation to build on (PAL "
                        "and height are required).")
    if iom:
        estimates.append(iom)
        notes.append("IOM equations maintain current weight and activity. They are not meant to "
                     "promote weight loss.")
        if iom["pa_coefficient"] == 1 and category == "sedentary":
            notes.append("Sedentary PA coefficient is 1.")

    if not estimates and not ree:
        raise InputError("nothing could be calculated. Adults need height_cm; children need "
                         "height_cm and a PAL (pal, pal_category or activities).")
    if not estimates:
        notes.append("Only REE was calculated. Add activity_factor (minimal, moderate, strenuous) "
                     "for a REE-based total, or a PAL for the IOM equations.")

    from_ree = next((e for e in estimates if e["id"] in ("ree_x_activity", "ree_stressed")), None)
    prefer = data.get("prefer")
    chosen = reason = None
    if not estimates:
        pass
    elif prefer == "ree" and from_ree:
        chosen, reason = from_ree, "You asked for the REE-based estimate."
    elif prefer == "iom" and iom:
        chosen, reason = iom, "You asked for the IOM estimate."
    elif from_ree and (stress or ree["method"] == "measured"):
        chosen = from_ree
        reason = ("Stress factors or illness are present, and the IOM equations describe healthy "
                  "people." if stress else "A measured REE is more reliable than a predicted one.")
    elif iom:
        chosen, reason = iom, ("Healthy-person estimate from the IOM equations, which come from "
                               "doubly labeled water studies.")
    else:
        chosen, reason = from_ree, "Only the REE-based estimate could be calculated."
    if iom and from_ree and (abs(iom["kcal"] - from_ree["kcal"])
                             / max(iom["kcal"], from_ree["kcal"]) > 0.15):
        warnings.append(f"The IOM and REE-based estimates differ by more than 15% ({iom['kcal']} "
                        f"vs {from_ree['kcal']} kcal). Check the activity level.")

    components = None
    if ree and chosen:
        components = {
            "ree_kcal": round_to(ree["kcal"], 1),
            "tef_note": "TEF is about 10% of TEE and is already inside the activity multipliers "
            "and IOM equations. It is not added again. For reference, 10% of REE is "
            f"{js(round_to(ree['kcal'] * 0.1))} kcal.",
            "activity_and_other_kcal": round_to(chosen["kcal"] - ree["kcal"]),
        }
    return {
        "inputs_used": {
            "sex": sex, "age_years": round_to(age_years, 2), "age_months": age_months,
            "weight_kg": weight,
            "height_cm": None if height_cm is None else round_to(height_cm, 1),
            "bmi": None if bmi is None else round_to(bmi, 1),
            "bmi_for_age_percentile": round_to(percentile, 1) if has_percentile else None,
            "bmi_percentile_source": percentile_source, "pal": pal, "pal_category": category,
        },
        "ree": ree | {"kcal": round_to(ree["kcal"], 1)} if ree else None,
        "stress": {"factors": stress, "multiplier": round_to(multiplier, 4),
                   "ree_after_stress_kcal": round_to(stressed, 1)} if ree
        else {"factors": [], "multiplier": 1, "ree_after_stress_kcal": None},
        "activity": {"factor": activity, "pal": pal_info, "pal_category": category},
        "estimates": estimates,
        "recommended": {"id": chosen["id"], "kcal": chosen["kcal"], "reason": reason}
        if chosen else None,
        "components": components,
        "rq": rq,
        "warnings": warnings,
        "notes": notes,
        "sources": [SOURCE],
        "disclaimer": "Estimates for adults and children who are not critically ill unless a "
        "measured REE and stress factors are supplied. Individual variation can be wide. For "
        "critically ill patients the chapter refers to chapter 39. A dietitian's judgement "
        "applies.",
    }


# ── BMI-for-age percentile for children aged 3-18 ────────────────────────────

def percentile_from_cutoffs(row, bmi):
    cuts = growth.cutoffs_of(row)
    points = list(zip(range(-3, 4), cuts.values(), strict=True))
    if any(points[i][1] <= points[i - 1][1] for i in range(1, 7)):
        return None
    if bmi <= points[0][1]:
        z = -3 + (bmi - points[0][1]) / (points[1][1] - points[0][1])
    elif bmi >= points[6][1]:
        z = 3 + (bmi - points[6][1]) / (points[6][1] - points[5][1])
    else:
        i = next(i for i in range(1, 7) if bmi <= points[i][1])
        (z0, v0), (z1, v1) = points[i - 1], points[i]
        z = z0 + (bmi - v0) / (v1 - v0) * (z1 - z0)
    return z, "interpolated between the WHO -3 to +3 SD BMI cut-offs"


def needs_percentile(body):
    """(sex, age_months, bmi) when the WHO tables should be consulted, else None."""
    if not isinstance(body, dict) or present(body.get("bmi_for_age_percentile")):
        return None
    sex = normalize_sex(body.get("sex"))
    if not sex:
        return None
    months = math.nan
    if present(body.get("age_months")):
        months = num(body["age_months"])
    elif present(body.get("age_years")):
        years = num(body["age_years"]) * 12
        months = math.floor(years) if finite(years) else math.nan
    weight = num(body.get("weight_kg"))
    height = math.nan
    if present(body.get("height_cm")):
        height = num(body["height_cm"]) / 100
    elif present(body.get("height_m")):
        height = num(body["height_m"])
    if not 36 <= months <= 227 or not 0 < weight < math.inf or not 0.3 <= height <= 2.6:
        return None
    return sex, months, weight / (height * height)


def enrich_percentile(body, fetch):
    wanted = needs_percentile(body)
    if not wanted:
        return body
    sex, months, bmi = wanted
    table_sex = "boys" if sex == "male" else "girls"
    under5 = months <= 60

    def failed(reason):
        return body | {"bmi_percentile_lookup_error": reason}

    try:
        filters = {"sex": table_sex, "age_months": months}
        if under5:
            rows = fetch("who_bmi_for_age_under_5", filters | {"measured": "standing"}, 1)
        else:
            rows = fetch("bmi_for_age", filters, 1)
        if not rows:
            if under5:
                return failed("WHO under-5 BMI-for-age table has no row for this age (has sql/026 "
                              "been run and seeded?)")
            return failed("WHO 5-19 y BMI-for-age table has no row for this age (has sql/012 been "
                          "run and seeded?)")
        if under5:
            z = growth.z_score(rows[0], bmi, True)
            found = None if z is None else (z, "exact from the WHO L, M, S values")
        else:
            found = percentile_from_cutoffs(rows[0], bmi)
        if not found:
            return failed("could not compute a z-score from the WHO "
                          f"{'under-5' if under5 else '5-19 y'} row")
    except Exception:
        log.exception("BMI-for-age percentile lookup failed")
        return failed("BMI-for-age lookup failed")
    z, method = found
    ages_text = "0-60 months" if under5 else "5-19 years"
    standing = ", standing" if under5 else ""
    return body | {
        "bmi_for_age_percentile": whole(growth.normal_cdf(z) * 1000) / 10,
        "bmi_percentile_source": f"WHO BMI-for-age {ages_text}, {table_sex}, {js(months)} months"
        f"{standing}; BMI {js(whole(bmi * 10) / 10)}, z {js(growth.rnd(z, 2) + 0)}, {method}",
    }


PAL_CATEGORIES = (("sedentary", "Sedentary", 1, 1.4), ("low_active", "Low active", 1.4, 1.6),
                  ("active", "Active", 1.6, 1.9), ("very_active", "Very active", 1.9, 2.5))
# In the order of ACTIVITIES.
ACTIVITY_GROUPS = (("daily", 7), ("mild", 4), ("moderate", 3), ("vigorous", 10))
DELTA_PAL_PER_10_MIN = (
    0, 0, 0.005, 0.024, 0.024, 0.032, 0.033, 0.014, 0.014, 0.014, 0.018, 0.022, 0.024, 0.033,
    0.037, 0.038, 0.043, 0.045, 0.055, 0.057, 0.061, 0.067, 0.088, 0.105)
STRESS_INPUTS = {
    "fever": [
        {"name": "temperature_c", "type": "number", "unit": "C",
         "description": "Body temperature. 13% REE increase per degree C above 37."},
        {"name": "temperature_f", "type": "number", "unit": "F",
         "description": "Alternative to temperature_c. 7% REE increase per degree F above 98.6."},
    ],
    "custom": [
        {"name": "multiplier", "type": "number", "unit": "x REE",
         "description": "Between 0.5 and 3. For example 1.2 for +20%."},
        {"name": "label", "type": "string",
         "description": "What the factor represents, shown in the result."},
        {"name": "source", "type": "string",
         "description": "Optional citation for the factor."},
    ],
}


def _equation_entry(eq):
    return {
        "id": eq["id"], "label": eq["label"], "kind": eq["kind"], "sex": eq["sex"],
        "age_min_years": eq["from"], "age_max_years": None if eq["to"] >= 200 else eq["to"],
        "bmi_min": eq["low"], "bmi_max": eq["high"], "weight_status": eq["status"],
        "intercept": eq["a"], "age_coefficient": eq["b"], "weight_coefficient": eq["w"],
        "height_m_coefficient": eq["h"], "energy_deposition_kcal": eq["dep"],
        "pa_coefficients": dict(zip(PAL_LEVELS, eq["pa"], strict=True)),
    }


def factor_catalog():
    """The factors and equations the estimate uses (GET /energy/factors)."""
    groups = [group for group, count in ACTIVITY_GROUPS for _ in range(count)]
    activities = [
        {"id": key, "label": label, "group": group, "mets": mets,
         "delta_pal_per_10min": per_ten, "delta_pal_per_hour": per_hour}
        for (key, (label, mets, per_hour)), group, per_ten
        in zip(ACTIVITIES.items(), groups, DELTA_PAL_PER_10_MIN, strict=True)
    ]
    return {
        "source": SOURCE,
        "activity_factors": [
            {"id": key, "label": label, "min": low, "max": high,
             "min_percent": whole(low * 100), "max_percent": whole(high * 100),
             "source": ACTIVITY_SOURCE, "evidence": ACTIVITY_EVIDENCE}
            for key, (label, low, high) in ACTIVITY_FACTORS.items()
        ],
        "stress_factors": [
            {"id": key, "label": label, "source": source, "evidence": evidence,
             "inputs": STRESS_INPUTS[key]}
            for key, (label, source, evidence) in STRESS.items()
        ],
        "pal_categories": [
            {"id": key, "label": label, "min": low, "max": high}
            for key, label, low, high in PAL_CATEGORIES
        ],
        "activities": activities,
        "iom_equations": [_equation_entry(eq) for eq in EQUATIONS],
        "infant_equation": {
            "formula": "EER = 89 x weight_kg - 100 + energy deposition",
            "energy_deposition_kcal": [
                {"fromMonths": start, "toMonths": end, "kcal": kcal}
                for start, end, kcal in INFANT_DEPOSITION
            ],
        },
        "pregnancy_add_kcal": {str(k): v for k, v in PREGNANCY_ADD.items()},
        "lactation_add_kcal": dict(LACTATION_ADD),
        "rq_reference": [{"rq": rq, "fuel": fuel} for rq, fuel in RQ_REFERENCE],
        "food_energy": food_energy.catalog(),
        "combining_rule": "REE x stress factors, then x (1 + activity fraction). IOM equations "
                          "stand alone. TEF is never added separately.",
    }
