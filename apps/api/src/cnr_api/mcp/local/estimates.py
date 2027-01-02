"""Height and weight when they cannot be measured, and weight put right for what is not body mass.

The equations and tables are Lee & Nieman, Gibson, Osterkamp and Width & Reinhard as compiled in a
hospital dietetics guideline. Their figures are private rows (tables.py).
"""

import functools
import math
import operator

from cnr_api.clinical.growth import rnd
from cnr_api.mcp.local.tables import table
from cnr_api.mcp.results import MISSING, Refused, known
from cnr_api.mcp.results import javascript as js

STATURE = ("Estimate only, from published predictive equations for estimating stature when direct "
           "height measurement is not possible. Each equation carries its own error margin (see "
           "error_cm) \u2014 treat the result as an estimate band, not an exact height. Not a "
           "substitute for direct measurement when it is obtainable.")
WEIGHT = ("Estimate only, from published predictive equations for estimating body weight when direct "
          "weighing isn't possible. Each equation carries its own standard error of the estimate (SEE) "
          "\u2014 treat the result as an estimate band, not an exact weight. Not a substitute for "
          "direct measurement when it is obtainable.")
ADJUSTED = ("Educational/clinical-support tool only, per hospital clinical guideline 'Guidelines for "
            "the Calculation of Nutrition Requirements' (Adjusted Body Weight equations: Glynn et al, "
            "1999; Barak et al, 2002). Requires an externally supplied Ideal Body Weight, as this "
            "source does not specify which IBW formula to use. Not a substitute for individualized "
            "clinical assessment.")
BODY_WEIGHT = ("Estimate/reference only, from a hospital dietetics anthropometry guideline (citing Lee "
               "& Nieman; Width & Reinhard; Osterkamp 1995). Not a substitute for individualized "
               "clinical assessment.")
LEE = {"citation": "Lee & Nieman"}
WIDTH = {"citation": "Width & Reinhard"}


# ── height ──────────────────────────────────────────────────────────────────

def height_from_knee(race, sex, years, knee):
    row = next((r for r in table("stature_knee_height")
                if r["race"] == race and r["sex"] == sex and years >= r["age_min"]
                and (years <= r["age_max"] if r["age_max"] is not None else years > r["age_min"])), None)
    if not row:
        raise Refused(f'No matching equation for race="{race}", sex="{sex}", age_years={js(years)}. '
                      "Covered age bands: 6-18, 19-60, and >60 years.")
    height = row["base"] + row["kh"] * knee
    if row.get("age"):
        height -= row["age"] * years
    return {"cm": rnd(height, 2), "error": row["error_cm"], "band": row["age_band"],
            "formula": row["formula"]}


def height_from_ulna(sex, years, ulna):
    nearest = math.floor(ulna * 2 + 0.5) / 2
    row = next((r for r in table("stature_ulna") if r["ulna_cm"] == nearest), None)
    if not row:
        raise Refused(f"ulna_length_cm {js(ulna)} is outside the table range (18.5-32.0cm).")
    column = f"{'men' if sex == 'male' else 'women'}_{'gt65' if years >= 65 else 'lt65'}_m"
    return {"cm": rnd(row[column] * 100, 0), "m": row[column], "ulna": nearest,
            "band": ">=65 years" if years >= 65 else "<65 years",
            "doubt": row.get("doubt", {}).get(column)}


def stature_from_knee_height(args):
    race, sex, years, knee = (args[k] for k in ("race", "sex", "age_years", "knee_height_cm"))
    found = height_from_knee(race, sex, years, knee)
    return {"race": race, "sex": sex, "age_years": years, "age_band": found["band"],
            "knee_height_cm": knee, "estimated_stature_cm": found["cm"], "formula": found["formula"],
            "error_cm": found["error"],
            "note": "S: stature in cm; KH: knee height in cm; A: age in years."}, {
                "disclaimer": STATURE, **LEE}


def stature_from_demi_span(args):
    sex, years, span = args["sex"], args["age_years"], args["demi_span_cm"]
    row = next((r for r in table("stature_demi_span") if r["sex"] == sex and years >= r["age_min"]
                and (r["age_max"] is None or years <= r["age_max"])), None)
    if not row:
        raise Refused(f'No matching equation for sex="{sex}", age_years={js(years)}. Minimum covered '
                      "age is 16 years.")
    return {"sex": sex, "age_years": years, "age_band": row["age_band"], "demi_span_cm": span,
            "estimated_height_cm": rnd(span * row["ds"] + row["base"], 2), "formula": row["formula"],
            "note": "DS: demi span in cm."}, {"disclaimer": STATURE, "citation": "Gibson"}


def stature_from_ulna_length(args):
    found = height_from_ulna(args["sex"], args["age_years"], args["ulna_length_cm"])
    return known(sex=args["sex"], age_years=args["age_years"], age_band=found["band"],
                 ulna_length_cm=args["ulna_length_cm"], matched_table_ulna_cm=found["ulna"],
                 estimated_height_m=found["m"], estimated_height_cm=found["cm"],
                 note=found["doubt"] or MISSING), {"disclaimer": STATURE}


# ── weight ──────────────────────────────────────────────────────────────────

def weight_from_knee_and_arm(sex, race, years, knee, arm):
    row = next((r for r in table("weight_knee_arm") if r["sex"] == sex and r["race"] == race
                and r["age_min"] <= years <= r["age_max"]), None)
    if not row:
        raise Refused(f'No matching equation for sex="{sex}", race="{race}", age_years={js(years)}. '
                      "Covered age bands: 6-18, 19-59, 60-80 years.")
    return {"kg": rnd(row["kh_coef"] * knee + row["mac_coef"] * arm + row["constant"], 2),
            "formula": row["formula"], "see": row["see_kg"], "band": row["age_band"]}


def weight_from_65(sex, measures):
    """Every equation whose measurements were given, the most precise first."""
    made = []
    for row in table("weight_65_and_older")[sex]:
        if all(measures.get(m) is not None for m in row["requires"]):
            kg = functools.reduce(operator.add, (measures[m] * row["factors"][m]
                                                 for m in row["requires"])) - row["less"]
            made.append({"estimated_weight_kg": rnd(kg, 2), "formula": row["formula"],
                         "see_kg": row["see_kg"], "inputs_used": row["requires"]})
    return sorted(made, key=lambda e: e["see_kg"])


def weight_from_knee_height_and_mac(args):
    names = ("sex", "race", "age_years", "knee_height_cm", "mid_arm_circumference_cm")
    found = weight_from_knee_and_arm(*(args[n] for n in names))
    shown = {n: args[n] for n in names}
    return {"sex": shown.pop("sex"), "race": shown.pop("race"), "age_years": shown.pop("age_years"),
            "age_band": found["band"], **shown, "estimated_weight_kg": found["kg"],
            "formula": found["formula"], "see_kg": found["see"],
            "note": "KH: knee height in cm; MAC: mid-arm circumference in cm; SEE: standard error of "
                    "the estimate."}, {"disclaimer": WEIGHT, **LEE}


def weight_estimate_persons_65_and_older(args):
    made = weight_from_65(args["sex"], {
        "muac": args["mid_arm_circumference_cm"], "cc": args["calf_circumference_cm"],
        "ssf": args.get("subscapular_skinfold_mm"), "kh": args.get("knee_height_cm")})
    return {"sex": args["sex"], "estimates": made,
            "most_precise_estimate_kg": made[0]["estimated_weight_kg"],
            "note": "MUAC/MAC: mid-(upper-)arm circumference in cm; CC: calf circumference in cm; SSF: "
                    "subscapular skinfold in mm; KH: knee height in cm; SEE: standard error of the "
                    "estimate. Supply subscapular_skinfold_mm and/or knee_height_cm for a lower-SEE "
                    "(more precise) estimate."}, {"disclaimer": WEIGHT, **LEE}


# ── which weight, and weight put right ──────────────────────────────────────

def nutrition_requirement_weight_selection(args):
    said = []
    if args.get("is_edematous"):
        said.append("Patient is edematous: weight should be adjusted for excess fluid \u2014 actual "
                    "(fluid-inflated) weight will overestimate requirements. Consult your "
                    "institution's edema/dry-weight adjustment protocol (this source references an "
                    "appendix not included here).")
    if args.get("bmi") is not None and args["bmi"] < 15:
        said.append("BMI <15 kg/m2 (extremely underweight): always start with actual weight. Adjust "
                    "for weight gain as feeding progresses. Avoid using Ideal Body Weight here \u2014 "
                    "it may result in overfeeding.")
    if args.get("is_obese"):
        said.append("Obese: using actual weight will result in overfeeding. Consider an Adjusted Body "
                    "Weight equation (see adjusted_body_weight_calculator) instead.")
    return {"default_weight_basis": "actual body weight", "recommendations": said or [
        ("No adjustment situations flagged \u2014 use the patient's actual weight for calculating "
        "energy and protein requirements.")]}, {"disclaimer": ADJUSTED}


def adjusted_body_weight_calculator(args):
    actual, ideal = args["actual_body_weight_kg"], args["ideal_body_weight_kg"]
    barak = args.get("equation") == "b_50_percent_barak_2002"
    factor, excess = 0.5 if barak else 0.25, actual - ideal
    return known(
        adjusted_body_weight_kg=rnd(excess * factor + ideal, 1),
        equation_used="Equation b (50%, Barak et al 2002)" if barak
        else "Equation a (25%, Glynn et al 1999)",
        formula=f"[({js(actual)} - {js(ideal)}) x {factor}] + {js(ideal)}",
        weight_excess_kg=rnd(excess, 1),
        note=MISSING if excess >= 0 else
        "Actual weight is below ideal \u2014 Adjusted Body Weight is intended for overfatness/obesity, "
        "not underweight patients. Reconsider whether this equation applies."), {
            "disclaimer": ADJUSTED, "citation": "Barak et al, 2002" if barak else "Glynn et al, 1999"}


def amputation_weight_adjustment_calculator(args):
    part, percent, weight = (args.get(k) for k in ("body_part", "percent_amputation",
                                                   "current_weight_kg"))
    made = {}
    if part is not None:
        tables = [(label, table(name)) for name, label in (
            ("amputation_a", "Lee & Nieman individual body parts"),
            ("amputation_b", "Body part lost, table B"), ("amputation_c", "Body part lost, table C"))]
        made["matches"] = [{"table": label, "body_part": name, "percent": rows[name]}
                           for label, rows in tables for name in rows if name.lower() == part.lower()]
        if not made["matches"]:
            names = dict.fromkeys(name for _, rows in tables for name in rows)
            raise Refused(f'No match for body_part="{part}". Known parts: {", ".join(names)}')
        percent = made["matches"][0]["percent"] if percent is None else percent
    elif percent is None:
        raise Refused("Provide either body_part, or percent_amputation (optionally with "
                      "current_weight_kg).")
    if weight is not None:
        if percent >= 100:
            raise Refused("percent_amputation must be less than 100.")
        made |= {"percent_amputation_used": percent, "current_weight_kg": weight,
                 "adjusted_body_weight_kg": rnd(weight / (100 - percent) * 100, 2),
                 "formula": "Adjusted Weight = [current weight / (100 - % amputation)] x 100"}
    return made, {"disclaimer": BODY_WEIGHT,
                  "citation": "Lee & Nieman; Osterkamp, J Am Diet Assoc 1995;95(2):215-218"}


def oedema_ascites_weight_adjustment_reference(args):
    oedema, ascites, weight = (args.get(k) for k in ("oedema_severity", "ascites_severity",
                                                     "current_weight_kg"))
    kilograms = {name: table(name) for name in ("oedema", "ascites")}
    meta = {"disclaimer": BODY_WEIGHT}
    if oedema is None and ascites is None:
        return {f"{name}_weight_adjustment_kg": rows for name, rows in kilograms.items()}, meta
    fluid = kilograms["oedema"][oedema] if oedema else MISSING
    belly = kilograms["ascites"][ascites] if ascites else MISSING
    total = sum(kg for kg in (fluid, belly) if kg is not MISSING)
    return known(
        oedema_severity=oedema or MISSING, oedema_weight_adjustment_kg=fluid,
        ascites_severity=ascites or MISSING, ascites_weight_adjustment_kg=belly,
        total_weight_adjustment_kg=total,
        adjusted_dry_weight_kg=MISSING if weight is None else rnd(weight - total, 2)), meta


def spinal_cord_injury_ibw_adjustment_reference(args):
    level, ideal = args["injury_level"], args.get("standard_ibw_kg")
    row = table("spinal_cord_injury")[level]
    low, high = row["percent"]
    return known(
        injury_level=level, subtract_percent_range=f"{low}% - {high}%",
        subtract_absolute_range=row["absolute"],
        adjusted_ibw_range_kg=MISSING if ideal is None else {
            "low": rnd(ideal * (1 - high / 100), 2), "high": rnd(ideal * (1 - low / 100), 2)},
        rationale="Desirable IBW is lower than median standards for para-/quadriplegia due to the risk "
                  "of overweight from immobility."), {"disclaimer": BODY_WEIGHT, **LEE}


# ── weight against what it should be or was ─────────────────────────────────

IDEAL_AND_USUAL = [
    {"percent_ibw_range": ibw, "percent_ubw_range": ubw, "nutritional_risk": risk}
    for ibw, ubw, risk in (
        ("> 200", None, "Morbid obese"), ("> 120", None, "Obese"), ("110 - 120", None, "Overweight"),
        ("90 - 109", None, "Not at risk"), ("80 - 89", "85 - 95", "Mild"),
        ("70 - 79", "75 - 84", "Moderate"), ("< 70", "< 75", "Severe"))]
# time: the loss that is significant, in words and as a number, then the loss that is severe
LOSSES = {"1 week": ("1% - 2%", 1, 2), "1 month": ("5%", 5, 5), "3 months": ("7.5%", 7.5, 7.5),
          "6 months": ("10%", 10, 10)}
LOSS_TABLE = [{"time_frame": time, "significant_weight_loss": words, "severe_weight_loss": f"> {severe}%"}
              for time, (words, _, severe) in LOSSES.items()]


def significance(percent, time, otherwise):
    _, significant, severe = LOSSES[time]
    return ("Severe weight loss" if percent >= severe else
            "Significant weight loss" if percent >= significant else otherwise)


def percent_ideal_body_weight_calculator(args):
    return {"percent_ideal_body_weight": rnd(
                args["current_weight_kg"] / args["ideal_body_weight_kg"] * 100, 1),
            "formula": "%IBW = (current body weight / ideal body weight) x 100"}, {
                "disclaimer": BODY_WEIGHT, **LEE}


def percent_weight_change_calculator(args):
    now, usual = args["current_weight_kg"], args["usual_weight_kg"]
    percent = (usual - now) / usual * 100
    time = args["time_frame"].replace("_", " ") if args.get("time_frame") else MISSING
    return known(
        percent_weight_change=rnd(percent, 2),
        direction="loss" if percent > 0 else "gain" if percent < 0 else "no change",
        formula="% weight change = [(usual weight - current weight) / usual weight] x 100",
        time_frame=time, significance=MISSING if time is MISSING else significance(
            percent, time, "Not significant for this time frame")), {
                "disclaimer": BODY_WEIGHT, "citation": "Lee & Nieman; Width & Reinhard"}


def ibw_ubw_nutritional_risk_interpreter(args):
    ibw, ubw = args.get("percent_ibw"), args.get("percent_ubw")
    meta = {"disclaimer": BODY_WEIGHT, **WIDTH}
    if ibw is None and ubw is None:
        return {"table": IDEAL_AND_USUAL}, meta
    made = {}
    if ibw is not None:
        made |= {"percent_ibw": ibw, "ibw_risk": (
            "Morbid obese" if ibw > 200 else "Obese" if ibw > 120 else "Overweight" if ibw >= 110 else
            "Not at risk" if ibw >= 90 else "Mild" if ibw >= 80 else "Moderate" if ibw >= 70 else
            "Severe")}
    if ubw is not None:
        made |= {"percent_ubw": ubw, "ubw_risk": (
            "Not at risk (or above mild-risk band)" if ubw >= 95 else "Mild" if ubw >= 85 else
            "Moderate" if ubw >= 75 else "Severe")}
    return {**made, "note": "Table applies to males and non-pregnant females."}, meta


def weight_change_significance_interpreter(args):
    percent, time = args.get("percent_change"), args.get("time_frame")
    meta = {"disclaimer": BODY_WEIGHT, **WIDTH}
    if percent is None or time is None:
        return {"table": LOSS_TABLE}, meta
    time = time.replace("_", " ")
    return {"percent_change": percent, "time_frame": time,
            "significance": significance(percent, time, "Not significant"),
            "thresholds": next(row for row in LOSS_TABLE if row["time_frame"] == time)}, meta
