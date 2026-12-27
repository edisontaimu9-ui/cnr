"""Malawi NCST guidelines for adolescents and adults, 2nd edition (November 2017)."""

import math
import re

from cnr_api.clinical.energy import js, num

SOURCE = "Malawi NCST guidelines for adolescents and adults, 2nd edition, November 2017"
HIV_TB = re.compile(r"hiv|aids|\btb\b|tubercul", re.IGNORECASE)
RATION = "3 RUTF sachets plus 300 g likuni phala (CSB+) or Vitameal a day, with family meals"
FOOD = "Food and/or nutrient delivery"
CARE = "Coordination of nutrition care"


def assessment(req, bmi, loss):
    """NCST classification (p.14, pp.24-29), or None. Applied to people with HIV or TB only."""
    patient, anthro, clinical = req["patient"], req["anthro"], req["clinical"]
    if patient.get("child") or not any(HIV_TB.search(c) for c in clinical["conditions"]):
        return None
    lactation = patient.get("lactation")
    months = math.nan
    if isinstance(lactation, dict) and "months_postpartum" in lactation:
        value = lactation["months_postpartum"]
        months = 0.0 if value is None or value == "" else num(value)
    # An empty object still means "recorded", so test for None, not truthiness.
    maternal = patient.get("pregnancy") is not None or (lactation is not None and not months > 6)
    muac = anthro.get("muacMm")
    severe, moderate = [], []
    if anthro.get("oedema"):
        severe.append("bilateral pitting oedema")
    if muac and muac < 190:
        severe.append(f"MUAC {js(muac)} mm (below 190 mm)")
    elif muac and muac < 220:
        moderate.append(f"MUAC {js(muac)} mm (190 to 219 mm)")
    if maternal:
        if loss is not None and loss > 0:
            severe.append("weight loss in pregnancy or breastfeeding")
    else:
        if bmi is not None and bmi < 16:
            severe.append("BMI below 16.0")
        elif bmi is not None and bmi < 18.5:
            moderate.append("BMI 16.0 to 18.4")
        if loss is not None and not anthro.get("intentional"):
            if loss > 10:
                severe.append(f"weight loss {js(loss)}% (more than 10%)")
            elif loss >= 5:
                moderate.append(f"weight loss {js(loss)}% (5 to 10%)")
    if not severe and not moderate:
        return None
    return {"classification": f"{'severe' if severe else 'moderate'}_undernutrition",
            "reasons": severe or moderate, "maternal": maternal, "source": SOURCE}


def on_rutf_ration(ncst):
    """True when the energy goal is the therapeutic ration instead of a kcal figure."""
    return bool(ncst) and ncst["classification"] == "severe_undernutrition" \
        and not ncst["maternal"]


def review(ncst):
    if ncst["classification"] == "severe_undernutrition":
        return "every 2 weeks in the first month, then monthly (NCST p.28)"
    return "after 1 month (NCST p.25)"


def add_intervention(req, ncst, refeeding, goals, strategies, coordination, add):
    severe = ncst["classification"] == "severe_undernutrition"
    patient, maternal = req["patient"], ncst["maternal"]
    if severe:
        add(coordination, CARE, "Do an appetite test and check for complications (NCST pp.26-29). "
            "Failed test, oedema +++, infection needing IV antibiotics or admission, or no carer "
            "at home: treat as an inpatient.")
        if maternal:
            add(strategies, FOOD, "Pregnant or breastfeeding: give likuni phala or another "
                "approved supplementary food. Do not give RUTF (NCST p.27).")
        else:
            add(strategies, FOOD, f"Outpatient, if the appetite test is passed: {RATION} (NCST "
                "p.27). No extra micronutrient supplement is needed with this ration.")
            if refeeding:
                add(strategies, FOOD, "Refeeding risk: start at the ASPEN starting target, "
                    "counting any RUTF and likuni phala inside it, and build up to the full NCST "
                    "ration while the patient stays stable.")
    else:
        add(strategies, FOOD, "Supplementary food: 300 g likuni phala (CSB+) with 33 ml oil, or "
            "300 g Vitameal, a day as an extra snack, and about 20% more energy from local foods "
            "(NCST p.25).")
    if not maternal:
        goals.append({
            "indicator": "Move to the moderate undernutrition plan" if severe
            else "Move to the normal nutrition plan",
            "target": "BMI 16.0 or more, or MUAC 190 mm or more, on two visits; if admitted for "
            "weight loss, also 10% weight gain" if severe
            else "BMI 18.5 or more, or MUAC 225 mm or more, on two visits; if admitted for weight "
            "loss, also 10% weight gain",
            "timeframe": "NCST p.28" if severe else "NCST p.26",
        })
    if (patient.get("sex") == "female" and patient["ageYears"] < 50
            and patient.get("pregnancy") is None and patient.get("lactation") is None):
        add(coordination, CARE, "Confirm pregnancy and breastfeeding status before giving RUTF "
            "(NCST p.27).")
    if (any(r.startswith("weight loss") for r in ncst["reasons"])
            and not req["provided"].get("intentional")):
        add(coordination, CARE, "Confirm the weight loss was unintentional: the classification "
            "relies on it.")
    add(coordination, CARE, "HIV and TB: test or screen whichever is not known, start or confirm "
        "treatment, and check adherence. If on treatment and losing weight, assess further for "
        "the cause (NCST pp.24-29).")
