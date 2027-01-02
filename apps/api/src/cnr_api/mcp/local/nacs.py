"""Nutritional status by the cut-offs of the NACS User's Guide, Module 2 (April 2016; WHO 1995).

A cut-off that the guide does not give is never made up here.
"""

from cnr_api.mcp.results import Refused
from cnr_api.mcp.results import javascript as js

DISCLAIMER = (
    "Classification only, per NACS User's Guide Module 2 cutoffs (source: WHO 1995, Technical Report "
    "Series 854). Any bilateral pitting edema alone classifies as the most severe category regardless "
    "of other measures. Not a substitute for a full clinical nutrition assessment.")
NOT_LISTED = ("Weight loss >5% since last visit is not a listed classification criterion for this age "
              "group in the source guide")
LOSS = "confirmed_weight_loss_over_10_percent"


def worst(indicators):
    found = {i["classification"] for i in indicators}
    return "severe" if "severe" in found else "moderate" if "moderate" in found else "normal"


def need(args, *names):
    if all(args.get(name) is None for name in names):
        raise Refused(f"Provide at least one of {', '.join(names[:-1])}, or {names[-1]}.")


def indicator(name, value, classification, cutoff):
    return {"indicator": name, "value": value, "classification": classification,
            "cutoffApplied": cutoff}


def edema(args, said="severe malnutrition"):
    if not args.get("edema"):
        return []
    return [indicator("bilateral_pitting_edema", "present", "severe",
                      f"Any bilateral pitting edema = {said}")]


def weight_loss(args):
    if not args.get(LOSS):
        return []
    return [indicator("weight_loss", ">10% since last visit", "severe",
                      "Confirmed unintentional weight loss >10% since last visit = severe "
                      "malnutrition")]


def muac(args, severe, moderate, cutoff):
    mm = args.get("muac_mm")
    if mm is None:
        return []
    found = "severe" if mm < severe else "moderate" if mm < moderate else "normal"
    return [indicator("muac", f"{js(mm)} mm", found, cutoff)]


def z_score(name, z, overweight, obesity, cutoff):
    if z is None:
        return []
    found = ("severe" if z < -3 else "moderate" if z < -2 else "normal" if z <= overweight
             else "overweight" if z <= obesity else "obesity")
    return [indicator(name, js(z), found, cutoff)]


def under_5(args):
    need(args, "edema", "muac_mm", "whz")
    found = (edema(args, "SAM (severe acute malnutrition)")
             + muac(args, 115, 125, "SAM < 115mm, MAM >= 115 to < 125mm, normal >= 125mm")
             + z_score("whz", args.get("whz"), 2, 3,
                       "SAM < -3, MAM >= -3 to < -2, normal >= -2 to <= +2, overweight > +2 to <= +3, "
                       "obesity > +3"))
    return {"ageGroup": "0-59 months", "indicators": found,
            "overallAcuteMalnutritionClassification": worst(found),
            "note": f"{NOT_LISTED} (WHZ/MUAC/edema are used instead)."}


def age_5_to_17(args):
    need(args, "edema", "muac_mm", "bmi_for_age_z")
    years, arm = args.get("age_years"), []
    if args.get("muac_mm") is not None:
        if years is None:
            raise Refused("age_years is required when muac_mm is supplied, to select the correct MUAC "
                          "band.")
        severe, moderate, label = ((135, 145, "5-9 years") if years < 10 else
                                   (160, 185, "10-14 years") if years < 15 else
                                   (185, 220, "15-17 years"))
        arm = muac(args, severe, moderate,
                   f"{label} band: severe < {severe}mm, moderate >= {severe} to < {moderate}mm, "
                   f"normal >= {moderate}mm")
    found = edema(args) + arm + z_score(
        "bmi_for_age_z", args.get("bmi_for_age_z"), 1, 2,
        "severe < -3, moderate >= -3 to < -2, normal >= -2 to <= +1, overweight > +1 to <= +2, "
        "obesity > +2")
    return {"ageGroup": "5-17 years", "indicators": found,
            "overallMalnutritionClassification": worst(found), "note": f"{NOT_LISTED}."}


def pregnant(args):
    need(args, "edema", "muac_mm", LOSS)
    upper = args.get("moderate_muac_upper_mm") or 220
    found = edema(args) + weight_loss(args) + muac(
        args, 190, upper, f"severe < 190mm, moderate >= 190 to < {upper}mm, normal >= {upper}mm "
                          "(country-specific MAM upper cutoff)")
    return {"population": "pregnant/postpartum women", "indicators": found,
            "overallMalnutritionClassification": worst(found),
            "note": "WHO has not established a single standard MUAC cutoff for this population; "
                    "countries may use 220 or 230mm for the moderate/normal boundary \u2014 confirm "
                    "which your program uses."}


def adult(args):
    need(args, "edema", "muac_mm", "bmi", LOSS)
    found = edema(args) + weight_loss(args) + muac(
        args, 185, 220, "severe < 185mm, moderate >= 185 to < 220mm, normal >= 220mm (suggested, not a "
                        "WHO standard)")
    bmi = args.get("bmi")
    if bmi is not None:
        found.append(indicator(
            "bmi", js(bmi), "severe" if bmi < 16 else "moderate" if bmi < 18.5 else
            "normal" if bmi < 25 else "overweight" if bmi < 30 else "obesity",
            "severe < 16.0, moderate >= 16.0 to < 18.5, normal >= 18.5 to < 25.0, overweight >= 25.0 "
            "to < 30.0, obesity >= 30.0"))
    return {"population": "adults 18+ (non-pregnant/non-postpartum)", "indicators": found,
            "overallMalnutritionClassification": worst(found)}


def told(classify):
    return lambda args: (classify(args), {"disclaimer": DISCLAIMER})


TOOLS = {"nacs_classify_children_0_59m": told(under_5), "nacs_classify_children_5_17y": told(age_5_to_17),
         "nacs_classify_pregnant_postpartum": told(pregnant), "nacs_classify_adult": told(adult)}
