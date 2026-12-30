"""Weight management calculators, ported from chakudya-api (src/weightManagement.js).

Pure: no I/O. The textbook's tables (disease risk, diet adequacy, bariatric diet stages and
supplements, weight-loss tips, energy boosters, known issues) come from
clinical_reference_values, condition 'weight_management'. None of those rows is in this repo.

Maintenance energy is the chapter 2 engine (energy.py), BMI class and weight-loss significance are
careplan/classify.py, and grams to kcal is food_energy.py.
"""

import itertools
import re

from cnr_api.careplan.classify import adult_bmi_class as who_class
from cnr_api.careplan.classify import weight_loss_significance
from cnr_api.clinical import dietary, energy, food_energy, pregnancy
from cnr_api.clinical.energy import js, round_to
from cnr_api.clinical.muac import InputError
from cnr_api.clinical.pregnancy import _day_number, _flag, _num, _plain, _present, _range, _read

SOURCE = ("Krause and Mahan's Food and the Nutrition Care Process, 16th ed., ch. 21 (Nutrition in "
          "Weight Management)")
NOT_ADVICE = ("Screening and planning aid from a textbook chapter. It is not a prescription. "
              "Individual plans need clinical judgement, and anyone with an eating disorder, a "
              "medical condition or medicines that affect weight needs supervision.")
NOT_LOADED = "Load the private weight management seed into clinical_reference_values."
KG_PER_LB = 0.45359237
KCAL_PER_LB_FAT = 3500


class Reference(pregnancy.Reference):
    condition = "weight_management"
    missing = NOT_LOADED


CLASSES = {
    "severe-thinness": ("underweight", "Underweight", None),
    "moderate-thinness": ("underweight", "Underweight", None),
    "mild-thinness": ("underweight", "Underweight", None),
    "normal": ("normal", "Normal", None),
    "overweight": ("overweight", "Overweight", None),
    "obesity-class-1": ("obesity_class_1", "Obesity", "I"),
    "obesity-class-2": ("obesity_class_2", "Obesity", "II"),
    "obesity-class-3": ("obesity_class_3", "Extreme obesity", "III"),
}
RISK_CLASSES = ("overweight", "obesity_class_1", "obesity_class_2", "obesity_class_3")
WAIST_CUTOFFS_CM = {"male": 102, "female": 88}
METS_CRITERIA = [
    {"id": "waist", "label": "Waist circumference",
     "rule": "102 cm (40 in) or more in men, 88 cm (35 in) or more in women"},
    {"id": "triglycerides", "label": "Serum triglycerides", "rule": "150 mg/dL or more"},
    {"id": "hdl", "label": "HDL cholesterol",
     "rule": "below 40 mg/dL in men, below 50 mg/dL in women"},
    {"id": "blood_pressure", "label": "Blood pressure",
     "rule": "135/85 mm Hg or higher (printed; read here as systolic 135 or more, or diastolic "
             "85 or more)"},
    {"id": "glucose", "label": "Fasting glucose", "rule": "100 mg/dL or more"},
]
LOSS_RATE_BANDS = [
    {"id": "bmi_27_to_35", "label": "BMI 27 to 35", "lb_per_week": [0.5, 1]},
    {"id": "bmi_over_35", "label": "BMI over 35", "lb_per_week": [1, 2]},
]
AMDR_CURRENT = {"protein": [10, 35], "carbohydrate": [45, 65], "fat": [20, 35]}
CHILD_MACROS = {"carbohydrate": [45, 60], "fat": [25, 40], "protein": [10, 35]}
ACTIVITY_TARGETS = [
    {"id": "health", "label": "General health",
     "target": "At least 150 min/week of moderate aerobic activity, plus 2 muscle-strengthening "
               "sessions"},
    {"id": "loss", "label": "Weight loss and weight loss maintenance",
     "target": "250 to 300 min/week of moderate-intensity aerobic activity",
     "note": "Under 150 min/week has a minimal effect on weight. Over 150 min/week usually gives "
             "modest loss (2 to 3 kg). 225 to 420 min/week is likely to give the greatest loss "
             "(5 to 7.5 kg)."},
    {"id": "prevent_gain", "label": "Preventing weight gain",
     "target": "150 to 250 min/week of moderate to vigorous activity, about 1200 to 2000 "
               "kcal/week (12 to 20 miles/week of jogging or running)"},
    {"id": "maintain_after_loss", "label": "Keeping lost weight off",
     "target": "200 to 300 min/week may be more effective. Most National Weight Control Registry "
               "members report 1 h/day (at least 420 min/week), and report 60 to 90 min/day of "
               "activity.",
     "note": "Obese people who lost weight may need substantially more activity to maintain it."},
    {"id": "minimum_for_obese", "label": "If the full target cannot be reached",
     "target": "At least 30 min a day of moderate activity still gives significant health "
               "benefits"},
]
PROCEDURES = {
    "lagb": {"label": "Laparoscopic adjustable gastric banding (LAGB)"},
    "lsg": {"label": "Laparoscopic sleeve gastrectomy (LSG)"},
    "rygb": {"label": "Roux-en-Y gastric bypass (RYGB)"},
    "bpd_ds": {"label": "Biliopancreatic diversion with duodenal switch (BPD/DS)"},
}
EATING_DISORDER_NOTE = (
    "Not for anyone with a current or past eating disorder unless a trained clinician supervises. "
    "The chapter notes that people with body-image disturbance are at higher risk, and that "
    "programs run by trained, empathetic professionals did not raise the rate of eating "
    "disorders.")


# ── helpers ──────────────────────────────────────────────────────────────────

def _body(body, message="body must be a JSON object"):
    if not isinstance(body, dict):
        raise InputError(message)
    return body


def _sex(inp):
    sex = energy.normalize_sex(inp.get("sex"))
    if not sex:
        raise InputError("'sex' is required: male or female")
    return sex


def _bmi(kg, cm):
    return kg / (cm / 100) ** 2


def _weight_at(bmi, cm):
    return bmi * (cm / 100) ** 2


def _lb(kg):
    return kg / KG_PER_LB


def bmi_class(bmi):
    code = who_class(bmi)["code"]
    ident, label, nih = CLASSES[code]
    return {"id": ident, "label": label, "nih_class": nih, "code": code}


def loss_rate_band(bmi):
    if bmi > 35:
        return LOSS_RATE_BANDS[1] | {"assumed": False}
    if bmi >= 27:
        return LOSS_RATE_BANDS[0] | {"assumed": False}
    return LOSS_RATE_BANDS[0] | {
        "id": "below_27_assumed",
        "label": "BMI 25 to under 27 (no printed band, the lower band is used)", "assumed": True}


def treatment_options(bmi, comorbidities, age):
    """Flags, not prescriptions."""
    with_one = (comorbidities or 0) >= 1
    first = {
        "option": "Reduced-calorie diet, physical activity and lifestyle modification",
        "eligible": bmi >= 25,
        "criteria": "Overweight or obesity (BMI 25 or more). Fig 21.6 shows a low-calorie diet "
                    "(LCD) of 800 to 1500 kcal for BMI 25 to 30 and above.",
    }
    if age is not None and age >= 65:
        first["note"] = "From age 65 weight loss is not advised (loss of lean mass)."
    drugs = {
        "option": "Pharmacotherapy added to diet, activity and behavior therapy",
        "eligible": bmi >= 30 or (bmi >= 27 and with_one),
        "criteria": "BMI 30 or more, or 27 or more with significant risk factors or disease. "
                    "Needs a physician; not a magic pill; less effective without lifestyle change.",
    }
    if 27 <= bmi < 30 and comorbidities is None:
        drugs["note"] = "Give comorbidity_count to check the BMI 27 to 29.9 route."
    return [first, drugs, {
        "option": "Very-low-calorie diet (VLCD, 800 kcal or less)",
        "eligible": bmi >= 30 or (bmi >= 27 and with_one),
        "criteria": "BMI 30 or more, or 27 or more with at least one comorbidity, after other "
                    "diet programs have been unsuccessful. Medically supervised only: 12 to 16 "
                    "weeks, protein 0.8 to 1.5 g/kg/day, regular medical monitoring and weekly "
                    "group classes. Fig 21.6: VLCD 400 to 800 kcal (or LCD 800 to 1500) from "
                    "BMI 30.",
        "note": "This API never plans an intake below 800 kcal.",
    }, {
        "option": "Bariatric surgery",
        "eligible": bmi >= 40 or (bmi >= 35 and with_one),
        "criteria": "BMI 40 or more, or 35 or more with comorbidities, after failure of a "
                    "comprehensive program (calorie reduction, exercise, lifestyle modification, "
                    "psychological counseling, family involvement), with an extensive medical and "
                    "psychological evaluation.",
    }]


ENGINE_KEYS = ("pal", "pal_category", "activities", "activity_factor", "activity_position")


def _maintenance(inp, weight, age, sex):
    if _present(inp.get("maintenance_kcal")):
        supplied = _num(inp["maintenance_kcal"])
        if not 800 <= supplied <= 8000:
            raise InputError("'maintenance_kcal' must be between 800 and 8000")
        return {"kcal": round_to(supplied), "source": "supplied by the caller",
                "estimate_id": None, "reason": "Supplied by the caller.", "ree_kcal": None}
    request = {"sex": sex, "age_years": age, "weight_kg": weight,
               "height_cm": inp.get("height_cm")}
    request |= {key: inp[key] for key in ENGINE_KEYS if _present(inp.get(key))}
    try:
        found = energy.requirements(request)
    except InputError as error:
        raise InputError(f"maintenance energy: {error}") from None
    best = found.get("recommended")
    if not best:
        raise InputError(
            "maintenance energy could not be estimated from these inputs. Send an activity level "
            "(pal_category: sedentary, low_active, active or very_active), activities, an "
            "activity_factor (minimal, moderate or strenuous), or maintenance_kcal. Below BMI "
            "18.5 no IOM equation applies, so activity_factor or maintenance_kcal is needed.")
    return {"kcal": best["kcal"], "source": "POST /energy/requirements (chapter 2 engine)",
            "estimate_id": best["id"], "reason": best["reason"],
            "ree_kcal": (found.get("ree") or {}).get("kcal")}


def _macro_split(kcal, protein_g):
    per_gram = food_energy.KCAL_PER_GRAM
    protein_kcal = protein_g * per_gram["protein"]

    def at(fat_percent):
        fat_g = kcal * fat_percent / 100 / per_gram["fat"]
        carb_g = max(0, (kcal - protein_kcal - fat_g * per_gram["fat"])
                     / per_gram["carbohydrate"])
        return {"fat_percent": fat_percent, "fat_g": round_to(fat_g),
                "carbohydrate_g": round_to(carb_g),
                "carbohydrate_percent": round_to(carb_g * 4 / kcal * 100, 1)}

    return {
        "protein": {"grams": round_to(protein_g),
                    "percent_of_energy": round_to(protein_kcal / kcal * 100, 1)},
        "at_fat_low": at(AMDR_CURRENT["fat"][0]), "at_fat_high": at(AMDR_CURRENT["fat"][1]),
        "amdr": {name: _range(*AMDR_CURRENT[name])
                 for name in ("fat", "carbohydrate", "protein")},
    }


# ── assessment ───────────────────────────────────────────────────────────────

def assess(body, tables):
    inp = _body(body)
    sex = _sex(inp)
    if _present(inp.get("age_months")):
        months = _num(inp["age_months"])
        if not 0 <= months <= 1440:
            raise InputError("'age_months' must be between 0 and 1440")
        age = months / 12
    elif _present(inp.get("age_years")):
        age = _num(inp["age_years"])
        if not 0 <= age <= 120:
            raise InputError("'age_years' must be between 0 and 120")
    else:
        raise InputError("'age_years' (or 'age_months') is required")
    if age < 2:
        raise InputError("This chapter covers ages 2 and over. For younger children use GET "
                         "/growth/assess.")
    return _plain(_child(inp, sex, age) if age < 19 else _adult(inp, sex, age, tables))


ADULT_FIELDS = {
    "weight_kg": (25, 500, True, "kilograms"), "height_cm": (100, 260, True, "centimetres"),
    "waist_cm": (40, 250), "hip_cm": (50, 250), "body_fat_percent": (2, 70),
    "usual_weight_kg": (25, 500), "period_days": (1, 3650), "comorbidity_count": (0, 20),
    "systolic_mmhg": (60, 260), "diastolic_mmhg": (30, 160), "triglycerides_mg_dl": (20, 3000),
    "hdl_mg_dl": (5, 200), "fasting_glucose_mg_dl": (20, 700),
}


def _adult(inp, sex, age, tables):
    v = _read(inp, ADULT_FIELDS)
    warnings, notes, next_steps = [], [], []
    bmi = _bmi(v["weight_kg"], v["height_cm"])
    if not 8 <= bmi <= 90:
        raise InputError(f"BMI {js(round_to(bmi, 1))} is not plausible. Check weight and height.")
    cls = bmi_class(bmi)
    data = {
        "group": "adult",
        "inputs_used": {"sex": sex, "age_years": round_to(age, 1), "weight_kg": v["weight_kg"],
                        "height_cm": v["height_cm"]},
        "bmi": round_to(bmi, 1),
        "bmi_class": {"id": cls["id"], "label": cls["label"],
                      "nih_obesity_class": cls["nih_class"], "detailed_code": cls["code"],
                      "source": "Table 21.3 (the same cut-points as the WHO adult classes used "
                                "by $assess-nutrition)"},
        "older_adult": None, "waist": None, "waist_hip_ratio": None, "body_fat": None,
        "metabolic_syndrome": None, "weight_change": None,
        "weight_for_height_kg": {
            "bmi_18_5": round_to(_weight_at(18.5, v["height_cm"]), 1),
            "bmi_24_9": round_to(_weight_at(24.9, v["height_cm"]), 1),
            "bmi_25": round_to(_weight_at(25, v["height_cm"]), 1)},
        "treatment_options": None, "next_steps": next_steps, "warnings": warnings,
        "notes": notes,
    }

    waist, cutoff = v["waist_cm"], WAIST_CUTOFFS_CM[sex]
    if waist is not None:
        high = waist > cutoff
        row = None
        if cls["id"] in RISK_CLASSES:
            row = tables.need("risk_matrix", cls["id"])["grades"]
        data["waist"] = {
            "waist_cm": waist, "cutoff_cm": cutoff, "above_cutoff": high,
            "disease_risk": row[1 if high else 0] if row else None,
            "risk_note": "Risk of type 2 diabetes, hypertension and CVD relative to normal weight "
                         "and waist (Table 21.3)." if row else
                         "Table 21.3 gives no risk grade for underweight or normal BMI. An "
                         "increased waist circumference can still be a marker of increased risk "
                         "even in persons of normal weight."}
        if waist >= cutoff and not high:
            notes.append("Waist is exactly at the cut-off: Table 21.3 reads 'over', the metabolic "
                         "syndrome criterion reads 'or more'. See known issues.")
        if high and cls["id"] == "normal":
            warnings.append("Waist above the cut-off with a normal BMI is still a marker of "
                            "increased risk (Table 21.3, note b).")
    if v["hip_cm"] is not None and waist is not None:
        ratio = waist / v["hip_cm"]
        limit = 0.8 if sex == "female" else 1
        data["waist_hip_ratio"] = {
            "ratio": round_to(ratio, 2), "cutoff": limit, "high_risk": ratio > limit,
            "note": "A waist-to-hip ratio over 0.8 for women and over 1 for men is associated "
                    "with high risk of cardiovascular events."}
    fat = v["body_fat_percent"]
    if fat is not None:
        limit = 25 if sex == "male" else 30
        data["body_fat"] = {
            "percent": fat, "obesity_cutoff_percent": limit, "obese_by_body_fat": fat >= limit,
            "essential_fat_percent": 3 if sex == "male" else 12,
            "average_total_fat_percent": _range(18, 24) if sex == "male" else _range(25, 31),
            "source": "Body Fat and Assessment"}
        if fat >= limit and cls["id"] == "normal":
            warnings.append("Normal BMI with excess body fat (normal weight obesity) carries "
                            "greater cardiovascular risk and is easily missed.")
        if fat < limit and cls["id"] == "overweight":
            notes.append("BMI in the overweight range with body fat below the obesity cut-off: "
                         "BMI is only a proxy for adiposity.")

    _metabolic_syndrome(data, v, sex, warnings, notes)

    if age >= 65:
        data["older_adult"] = {
            "age_years": round_to(age, 1), "weight_loss_advised": False,
            "bmi_below_desirable": bmi < 23,
            "note": "In general weight loss after age 65 is not advised: actuarial tables show no "
                    "benefit and possible harm from loss of lean body mass, and sarcopenia is the "
                    "strongest predictor of disability. A BMI below 23 is below desirable in "
                    "older adults."}
        if bmi < 23:
            warnings.append(f"BMI {js(round_to(bmi, 1))} is below 23, below desirable for an "
                            "older adult.")

    usual, days = v["usual_weight_kg"], v["period_days"]
    if usual is not None:
        if days is None:
            raise InputError("'period_days' is required with 'usual_weight_kg' (days between the "
                             "usual weight and now)")
        lost = (usual - v["weight_kg"]) / usual * 100
        significance = weight_loss_significance(lost, days)
        data["weight_change"] = {
            "usual_weight_kg": usual, "current_weight_kg": v["weight_kg"], "period_days": days,
            "change_kg": round_to(v["weight_kg"] - usual, 2), "loss_percent": round_to(lost, 2),
            "significance": significance,
            "note": "Percent loss of usual weight over the standard intervals (Blackburn), the "
                    "same rule as $assess-nutrition. Only meaningful for unintentional loss: "
                    "unexplained weight loss in adults is often a symptom of stress or underlying "
                    "disease."}
        if significance and significance["level"] in ("significant", "severe"):
            warnings.append(
                f"Weight loss of {js(round_to(lost, 1))}% over {js(days)} days is "
                f"{significance['level']} ({significance['interval']}). If unintentional, look "
                "for the cause first (see GET /weight-management/reference?section="
                "unintentional_loss).")

    comorbidities = v["comorbidity_count"]
    if cls["id"] == "underweight":
        warnings.append(f"BMI {js(round_to(bmi, 1))} is below 18.5 (underweight), linked to "
                        "greater mortality risk. Assess the cause medically before starting a "
                        "treatment program.")
        next_steps.append("POST /weight-management/gain-plan for an energy and protein plan once "
                          "the cause is addressed.")
        next_steps.append("GET /weight-management/reference?section=unintentional_loss for "
                          "cause-specific tips.")
        if bmi < 16:
            warnings.append("BMI below 16 (severe thinness): medical assessment comes first. "
                            "Refeeding risk is not covered by this chapter and needs separate "
                            "screening before intake is raised.")
    elif cls["id"] == "normal":
        if age >= 65 and bmi < 23:
            next_steps.append("POST /weight-management/gain-plan if weight gain is wanted (target "
                              "BMI of at least 23 in older adults).")
    else:
        data["treatment_options"] = treatment_options(bmi, comorbidities, age)
        if comorbidities is None:
            notes.append("Give comorbidity_count (type 2 diabetes, hypertension, stroke, sleep "
                         "apnea and so on) to check the options that depend on comorbidities.")
        if age < 65:
            next_steps.append("POST /weight-management/loss-plan for a calorie target, rate and "
                              "goal weights.")
        next_steps.append("A 5% to 10% loss of initial body weight is the first goal: it "
                          "improves blood glucose, blood pressure and cholesterol and lowers "
                          "inflammation markers.")
    data["sources"] = [SOURCE + " - Assessment, Fat Deposition and the Metabolic Syndrome, Goals "
                       "of Treatment, Table 21.3"]
    data["disclaimer"] = NOT_ADVICE
    return data


def _metabolic_syndrome(data, v, sex, warnings, notes):
    met, not_met, unknown = [], [], []
    systolic, diastolic = v["systolic_mmhg"], v["diastolic_mmhg"]
    pressure = None
    if systolic is not None or diastolic is not None:
        pressure = ((systolic is not None and systolic >= 135)
                    or (diastolic is not None and diastolic >= 85))

    def passes(key, rule):
        return None if v[key] is None else rule(v[key])

    for ident, passed in (
        ("waist", passes("waist_cm", lambda x: x >= WAIST_CUTOFFS_CM[sex])),
        ("triglycerides", passes("triglycerides_mg_dl", lambda x: x >= 150)),
        ("hdl", passes("hdl_mg_dl", lambda x: x < (40 if sex == "male" else 50))),
        ("blood_pressure", pressure),
        ("glucose", passes("fasting_glucose_mg_dl", lambda x: x >= 100)),
    ):
        (unknown if passed is None else met if passed else not_met).append(ident)
    if not met and not not_met:
        return
    if len(met) >= 3:
        status = "present"
    else:
        status = "possible" if len(met) + len(unknown) >= 3 else "not_present"
    data["metabolic_syndrome"] = {
        "status": status, "criteria_met": met, "criteria_not_met": not_met,
        "criteria_unknown": unknown, "count_met": len(met),
        "rule": "Three or more of five criteria", "criteria": METS_CRITERIA}
    if status == "possible":
        notes.append("Metabolic syndrome cannot be ruled out: not enough criteria were supplied.")
    if status == "present":
        warnings.append("Metabolic syndrome criteria are met (three or more). It raises the risk "
                        "of CAD, hypertension, stroke and type 2 diabetes.")


def _child(inp, sex, age):
    v = _read(inp, {"weight_kg": (5, 250), "height_cm": (60, 230),
                    "bmi_for_age_percentile": (0, 100)})
    warnings, notes, next_steps = [], [], []
    percentile = v["bmi_for_age_percentile"]
    if percentile is None:
        raise InputError(
            "'bmi_for_age_percentile' is required for children (0 to 100). For ages 3 to 18 it "
            "is looked up in the WHO tables when weight_kg, height_cm and age are given; outside "
            "that range send the percentile from your growth chart. See GET /bmi-for-age or GET "
            "/growth/assess.")
    complications = _flag(inp.get("secondary_complications"))
    bmi = None
    if v["weight_kg"] is not None and v["height_cm"] is not None:
        bmi = _bmi(v["weight_kg"], v["height_cm"])
    if percentile < 5:
        band = "underweight"
    elif percentile < 85:
        band = "below_85th"
    else:
        band = "overweight" if percentile < 95 else "obesity"
    needs_workup = (percentile >= 85 and complications) or percentile >= 95
    may_lose = False
    if band == "underweight":
        goal = ("BMI below the 5th percentile: assess the cause (undernutrition, disease, eating "
                "disorder, food insecurity) before any weight plan. Nonnutritional factors, "
                "insufficient intake, excess losses and abnormal metabolism can cause growth "
                "failure.")
    elif band == "below_85th":
        goal = "No weight goal. Keep healthy eating and activity habits."
    elif age < 6:
        if percentile >= 95 and complications:
            goal = ("Age 2 to 5 with a BMI at the 95th percentile or higher and secondary "
                    "complications: weight loss may be beneficial.")
            may_lose = True
        else:
            goal = ("Age 2 to 5: the goal is prolonged weight maintenance or slowing the rate of "
                    "weight gain, which lets BMI decline gradually as the child grows in height. "
                    "This is appropriate when there are no secondary complications.")
    elif complications or percentile >= 95:
        goal = ("Age 6 and older with a secondary complication or a BMI at or above the 95th "
                "percentile: weight loss may be advised. Offer comprehensive, intensive "
                "behavioral interventions.")
        may_lose = True
    else:
        goal = ("Age 6 and older, BMI between the 85th and 95th percentile with no secondary "
                "complications: prolonged weight maintenance is appropriate.")
    if needs_workup:
        next_steps.append("Assess carefully for genetic, endocrinologic and psychological "
                          "conditions and for secondary complications: hypertension, "
                          "dyslipidemia, type 2 diabetes, sleep apnea and orthopedic problems.")
    if percentile >= 85:
        next_steps.append("Assess social and environmental factors, family dynamics, eating and "
                          "activity habits and readiness for change. The primary goal is healthy "
                          "eating and activity, not an ideal body weight. Involve the family and "
                          "plan for the whole growth period.")
        notes.append("Vitamin D: low 25(OH)D (57 nmol/L or 20 ng/mL or lower) is common in obese "
                     "children and is linked to inflammation and insulin resistance. The chapter "
                     "recommends testing.")
    if may_lose and percentile >= 95 and age >= 6:
        notes.append("A child who already exceeds an optimal adult weight can safely lose slowly: "
                     "10 to 12 lb (4.5 to 5.4 kg) a year until the optimal adult weight is "
                     "reached, and if the weight suited to the anticipated adult height is "
                     "already reached, maintain it for life.")
    notes.append("The chapter's percentile bands come from CDC growth charts. A percentile looked "
                 "up by this API comes from the WHO tables.")
    source = inp.get("bmi_percentile_source")
    return {
        "group": "child_or_adolescent",
        "inputs_used": {"sex": sex, "age_years": round_to(age, 2), "weight_kg": v["weight_kg"],
                        "height_cm": v["height_cm"], "secondary_complications": complications},
        "bmi": None if bmi is None else round_to(bmi, 1),
        "bmi_for_age_percentile": percentile,
        "percentile_source": str(source)[:200] if _present(source) else "supplied by the caller",
        "band": band,
        "band_rule": "Below the 5th percentile underweight; 85th to under 95th overweight; 95th "
                     "and above obesity",
        "goal": goal, "weight_loss_may_be_advised": may_lose, "needs_workup": needs_workup,
        "macronutrient_ranges_percent_of_energy": {
            **{name: _range(*CHILD_MACROS[name]) for name in CHILD_MACROS},
            "note": "As printed in the chapter. See known issues."},
        "next_steps": next_steps, "warnings": warnings, "notes": notes,
        "sources": [SOURCE + " - Weight Management in Children and Adolescents"],
        "disclaimer": NOT_ADVICE,
    }


# ── loss plan ────────────────────────────────────────────────────────────────

LOSS_FIELDS = {
    "age_years": (0, 120, True), "weight_kg": (30, 500, True, "kilograms"),
    "height_cm": (120, 230, True, "centimetres"),
    "deficit_kcal": (500, 1000, False, "the chapter's deficit range"),
    "intake_kcal": (800, 6000, False, "800 kcal is the VLCD ceiling and is not planned here"),
    "target_weight_kg": (30, 500), "comorbidity_count": (0, 20),
}


def loss_plan(body):
    inp = _body(body)
    sex = _sex(inp)
    v = _read(inp, LOSS_FIELDS)
    age, weight, height = v["age_years"], v["weight_kg"], v["height_cm"]
    if _flag(inp.get("pregnant")) or _flag(inp.get("lactating")):
        raise InputError("No weight-loss plan during pregnancy or breastfeeding. Use POST "
                         "/energy/requirements for pregnancy and lactation energy.")
    if age < 19:
        raise InputError("Adult plans only (19 and over). For children use POST "
                         "/weight-management/assess, which applies the age-based goals.")
    if v["deficit_kcal"] is not None and v["intake_kcal"] is not None:
        raise InputError("give deficit_kcal or intake_kcal, not both")
    warnings, notes = [], []
    bmi = _bmi(weight, height)
    cls = bmi_class(bmi)
    if bmi < 18.5:
        raise InputError(f"BMI {js(round_to(bmi, 1))} is below 18.5. No weight-loss plan. Use "
                         "POST /weight-management/assess and, if appropriate, /gain-plan.")
    if bmi < 25:
        raise InputError(f"BMI {js(round_to(bmi, 1))} is in the normal range. A calorie deficit "
                         "is not indicated by this chapter, which treats overweight and obesity "
                         "(BMI 25 or more).")
    maint = _maintenance(inp, weight, age, sex)
    head = {
        "group": "adult",
        "inputs_used": {"sex": sex, "age_years": round_to(age, 1), "weight_kg": weight,
                        "height_cm": height},
        "bmi": round_to(bmi, 1),
        "bmi_class": {"id": cls["id"], "label": cls["label"],
                      "nih_obesity_class": cls["nih_class"]},
        "maintenance": maint,
    }
    tail = {
        "sources": [SOURCE + " - Goals of Treatment, Rate and Extent of Weight Loss, "
                    "Restricted-Energy Eating Plan, Physical Activity",
                    "Chapter 2 energy engine for maintenance; chapter 23 for 3500 kcal/lb"],
        "disclaimer": NOT_ADVICE,
    }
    options = treatment_options(bmi, v["comorbidity_count"], age)

    if age >= 65:
        warnings.append("Weight loss after age 65 is not advised: actuarial tables show no "
                        "benefit and possible harm from loss of lean body mass, and sarcopenia is "
                        "the strongest predictor of disability and of being unable to do daily "
                        "activities.")
        return _plain(head | {
            "deficit_plan": None,
            "reason_no_plan": "Age 65 or older. Only the maintenance estimate is returned. A "
                              "clinician may still choose to treat; this API does not produce a "
                              "deficit.",
            "treatment_options": options, "warnings": warnings, "notes": notes} | tail)

    if v["intake_kcal"] is not None:
        intake = v["intake_kcal"]
        deficit = maint["kcal"] - intake
        if deficit <= 0:
            raise InputError(f"intake_kcal ({js(intake)}) is not below the maintenance estimate "
                             f"({js(maint['kcal'])} kcal), so there is no deficit.")
    else:
        deficit = 500 if v["deficit_kcal"] is None else v["deficit_kcal"]
        intake = maint["kcal"] - deficit
    if intake < 800:
        raise InputError(f"That leaves {js(round_to(intake))} kcal/day, below 800 kcal: the "
                         "very-low-calorie diet range, which is medically supervised only (12 to "
                         "16 weeks, protein 0.8 to 1.5 g/kg/day, regular monitoring). This API "
                         "does not plan it. Use a smaller deficit, or a clinician-run VLCD "
                         "program.")
    shown = js(round_to(deficit))
    if not 500 <= deficit <= 1000:
        warnings.append(f"A deficit of {shown} kcal/day is outside the 500 to 1000 kcal the "
                        "chapter gives for BMI 30 or more.")
    steps = [f"Maintenance {js(maint['kcal'])} kcal ({maint['source']})",
             f"Daily deficit {shown} kcal, intake {js(round_to(intake))} kcal"]
    if bmi < 27:
        notes.append("The chapter's deficit of 500 to 1000 kcal is stated for BMI 30 or more. "
                     "For BMI 25 to under 27 no rate or deficit is printed.")

    band = loss_rate_band(bmi)
    guide_lb = band["lb_per_week"]
    guide_kg = [guide_lb[0] * KG_PER_LB, guide_lb[1] * KG_PER_LB]
    static_lb = deficit * 7 / KCAL_PER_LB_FAT
    rate = {
        "chapter_guideline": {"band": band["label"], "lb_per_week": _range(*guide_lb, 2),
                              "kg_per_week": _range(*guide_kg, 2), "assumed": band["assumed"]},
        "static_expectation": {
            "lb_per_week": round_to(static_lb, 2),
            "kg_per_week": round_to(static_lb * KG_PER_LB, 2),
            "method": f"{shown} kcal/day x 7 / {KCAL_PER_LB_FAT} kcal per lb of body fat "
                      "(chapter 23 value)"},
        "note": "Real loss is usually slower than the static figure: resting metabolic rate can "
                "drop up to 15% within 2 weeks of restriction, a lighter body needs less energy, "
                "and the thermic effect of food (about 10% of intake) falls with intake. Steady "
                "loss over a longer period favors loss of fat and limits loss of lean tissue and "
                "of REE.",
    }
    if band["assumed"]:
        notes.append("No rate is printed for BMI under 27, so the lower band (0.5 to 1 lb/week) "
                     "is used.")
    if static_lb * KG_PER_LB > guide_kg[1] * 1.0001:
        notes.append("The deficit predicts a faster loss than the chapter's guideline band. "
                     "Expect the slower, guideline rate.")

    def goal(label, percent):
        goal_weight = weight * (1 - percent / 100)
        loss = weight - goal_weight
        return {
            "label": label, "percent_of_initial": percent,
            "weight_kg": round_to(goal_weight, 1), "weight_lb": round_to(_lb(goal_weight), 1),
            "loss_kg": round_to(loss, 1), "bmi_at_goal": round_to(_bmi(goal_weight, height), 1),
            "weeks_at_guideline": _range(loss / guide_kg[1], loss / guide_kg[0]),
            "weeks_at_static_rate": round_to(loss / (static_lb * KG_PER_LB))}

    goals = [goal("5% of initial weight", 5), goal("10% of initial weight", 10)]
    check = None
    target = v["target_weight_kg"]
    if target is not None:
        if target >= weight:
            raise InputError("target_weight_kg must be below the current weight")
        target_bmi = _bmi(target, height)
        if target_bmi < 18.5:
            raise InputError(f"target_weight_kg gives a BMI of {js(round_to(target_bmi, 1))}, "
                             "below 18.5 (underweight). Choose a higher target.")
        percent = (weight - target) / weight * 100
        check = goal("Your target", percent) | {"percent_of_initial": round_to(percent, 1)}
        if percent > 10:
            notes.append(f"A target loss of {js(round_to(percent, 1))}% is above 10%. The "
                         "chapter notes that patients' own goals are often far higher than "
                         "realistic and advises a first goal of 5% to 10%, which already improves "
                         "blood glucose, blood pressure and cholesterol.")

    protein_g = 1.2 * weight
    split = _macro_split(intake, protein_g)
    share = split["protein"]["percent_of_energy"]
    if share > 35:
        warnings.append(f"Protein at 1.2 g/kg ({js(round_to(protein_g))} g) is {js(share)}% of "
                        "this energy, above the 35% AMDR ceiling. Protein is based on current "
                        "weight (the chapter does not say which weight to use), so a lower figure "
                        "may suit a very high BMI.")
    if any(split[key]["carbohydrate_percent"] < 45 for key in ("at_fat_high", "at_fat_low")):
        notes.append("At 1.2 g/kg protein, carbohydrate falls below the 45% AMDR floor at the "
                     "higher fat share. All reduced-calorie diets (low-fat, low-carbohydrate, "
                     "balanced) give similar long-term loss, so the split can follow preference.")
    threshold = 1200 if sex == "female" else 1800
    supplement = intake < threshold
    if supplement:
        warnings.append(f"Intake under {threshold} kcal/day: the chapter recommends a vitamin and "
                        "mineral supplement that meets age-related requirements (printed "
                        "threshold: below 1200 kcal for women and 1800 kcal for men).")

    if _present(inp.get("maintenance_kcal")):
        at_goal = {"note": "Not recalculated because maintenance_kcal was supplied. Re-estimate "
                           "at the new weight with POST /energy/requirements."}
    else:
        wanted = [("target", target)] if check else [("5% goal", goals[0]["weight_kg"]),
                                                     ("10% goal", goals[1]["weight_kg"])]
        estimates = []
        for label, goal_weight in wanted:
            try:
                found = _maintenance(inp, goal_weight, age, sex)
            except InputError:
                continue
            estimates.append({"label": label, "weight_kg": goal_weight,
                              "maintenance_kcal": found["kcal"],
                              "change_from_now_kcal": round_to(found["kcal"] - maint["kcal"])})
        at_goal = {"estimates": estimates,
                   "note": "Energy needs for keeping weight off are lower than at the original "
                           "weight because smaller bodies have smaller energy requirements. "
                           "Intake must stay lower for good."}

    plan = {
        "deficit_kcal": round_to(deficit), "intake_kcal": round_to(intake),
        "intake_kj": round_to(intake * 4.184),
        "band": "low-calorie diet band (800 to 1500 kcal)" if intake <= 1500
                else "above the 800 to 1500 kcal low-calorie diet band",
        "rate": rate, "goals": goals, "target_check": check,
        "protein": {"g_per_kg": 1.2, "grams": round_to(protein_g),
                    "basis": "current body weight",
                    "rule": "1.2 g/kg during energy restriction to limit loss of lean body mass, "
                            "prevent a fall in REE and preserve bone mineral density. The protein "
                            "RDA is for maintenance and does not apply."},
        "macronutrients": split,
        "supplement": {"recommended": supplement,
                       "rule": "Multivitamin and mineral supplement meeting age-related "
                               "requirements when intake is below 1200 kcal (women) or 1800 kcal "
                               "(men), or when it is hard to choose foods that meet all nutrient "
                               "needs."},
        "food_pattern": "Mostly whole foods: fresh unprocessed vegetables, fruit, beans "
                        "(legumes), whole grains, plus a variety of seafood, poultry and lean "
                        "meats. Keep alcohol (7 kcal/g) and sugary drinks small. Nonnutritive "
                        "sweeteners are not shown to help weight loss.",
        "physical_activity": [a for a in ACTIVITY_TARGETS
                              if a["id"] in ("health", "loss", "maintain_after_loss")],
        "support": "Behavior modification is the cornerstone: goal setting, self-monitoring of "
                   "food and activity, stimulus control, problem solving, cognitive "
                   "restructuring and relapse prevention. Ongoing contact with a therapist or "
                   "dietitian improves maintenance.",
        "plateau": "A plateau mostly means the deficit has been lost (people hold a deficit for "
                   "about 6 weeks, then drift back toward their old intake). Re-establish the "
                   "deficit, and re-estimate energy at the new weight.",
        "steps": steps,
    }
    return _plain(head | {"deficit_plan": plan, "maintenance_at_goal": at_goal,
                          "treatment_options": options, "warnings": warnings,
                          "notes": [*notes, EATING_DISORDER_NOTE]} | tail)


# ── gain plan ────────────────────────────────────────────────────────────────

GAIN_FIELDS = {
    "age_years": (0, 120, True), "weight_kg": (25, 300, True, "kilograms"),
    "height_cm": (120, 230, True, "centimetres"),
    "surplus_kcal": (500, 1000, False, "the chapter's surplus range"),
    "target_weight_kg": (25, 300),
}


def _booster(row):
    items = [{"food": food, "kcal": kcal, "protein_g": protein}
             for food, kcal, protein in row["items"]]
    return {"tier_kcal": row["tier_kcal"], "option": row["option"], "items": items,
            "kcal_sum": sum(i["kcal"] for i in items),
            "protein_g_sum": sum(i["protein_g"] or 0 for i in items),
            "printed_total": row["printed_total"],
            "source": "Table 21.12 (USDA FoodData Central)"}


def _boosters(tables):
    return [_booster(row) for row in tables.table("booster").values()]


def gain_plan(body, tables):
    inp = _body(body)
    sex = _sex(inp)
    v = _read(inp, GAIN_FIELDS)
    age, weight, height = v["age_years"], v["weight_kg"], v["height_cm"]
    if age < 19:
        raise InputError("Adult plans only (19 and over). For children use POST "
                         "/weight-management/assess; underweight in children needs the cause "
                         "assessed and a growth-based plan.")
    warnings, notes = [], []
    bmi = _bmi(weight, height)
    if bmi >= 25:
        raise InputError(f"BMI {js(round_to(bmi, 1))} is 25 or more. A weight-gain plan is not "
                         "indicated.")
    older = age >= 65
    maint = _maintenance(inp, weight, age, sex)
    cls = bmi_class(bmi)
    if bmi >= 18.5 and not (older and bmi < 23):
        notes.append("BMI is in the normal range. The chapter's gain section is written for "
                     "underweight (BMI under 18.5, or under 23 in older adults).")
    if bmi < 16:
        warnings.append("BMI below 16 (severe thinness): medical assessment comes first, and "
                        "refeeding risk is not covered by this chapter. Raise intake gradually "
                        "under supervision.")
    if cls["id"] == "underweight":
        warnings.append("Assess the cause first (inadequate intake, excessive activity, "
                        "malabsorption, a wasting disease, stress, hyperthyroidism). Treat any "
                        "underlying cause as the first priority; see GET /weight-management/"
                        "reference?section=unintentional_loss.")

    surplus = v["surplus_kcal"]
    low = 500 if surplus is None else surplus
    high = 1000 if surplus is None else surplus
    start_kcal, goal_kcal = maint["kcal"] + low, maint["kcal"] + high
    levels = [("start", start_kcal)] + ([("goal", goal_kcal)] if high != low else [])

    def level(label, kcal):
        protein_min, protein_max = 0.12 * kcal / 4, 0.15 * kcal / 4
        fat_g = 0.30 * kcal / 9
        carb_at_min = (kcal - protein_min * 4 - fat_g * 9) / 4
        carb_at_max = (kcal - protein_max * 4 - fat_g * 9) / 4
        return {"label": label, "energy_kcal": round_to(kcal),
                "protein_g": _range(protein_min, protein_max),
                "protein_percent": _range(12, 15), "fat_g": round_to(fat_g), "fat_percent": 30,
                "carbohydrate_g": _range(carb_at_max, carb_at_min),
                "carbohydrate_percent": _range(carb_at_max * 4 / kcal * 100,
                                               carb_at_min * 4 / kcal * 100, 1)}

    rate = [low * 7 / KCAL_PER_LB_FAT, high * 7 / KCAL_PER_LB_FAT]
    low_bmi = 23 if older else 18.5
    lowest, highest = _weight_at(low_bmi, height), _weight_at(24.9, height)

    def weeks(kg):
        return _range(kg / (rate[1] * KG_PER_LB), kg / (rate[0] * KG_PER_LB))

    to_lowest = max(0, lowest - weight)
    check = None
    target = v["target_weight_kg"]
    if target is not None:
        if target <= weight:
            raise InputError("target_weight_kg must be above the current weight")
        target_bmi = _bmi(target, height)
        if target_bmi >= 25:
            raise InputError(f"target_weight_kg gives a BMI of {js(round_to(target_bmi, 1))}, "
                             "which is 25 or more. Choose a target below BMI 25.")
        check = {"target_weight_kg": target, "gain_kg": round_to(target - weight, 1),
                 "bmi_at_target": round_to(target_bmi, 1), "weeks": weeks(target - weight)}
    boosters = [b for b in _boosters(tables)
                if b["tier_kcal"] in (500, 1000) and b["tier_kcal"] <= max(500, high)]
    return _plain({
        "group": "adult",
        "inputs_used": {"sex": sex, "age_years": round_to(age, 1), "weight_kg": weight,
                        "height_cm": height},
        "bmi": round_to(bmi, 1), "bmi_class": {"id": cls["id"], "label": cls["label"]},
        "maintenance": maint,
        "energy": {
            "surplus_kcal": low if high == low else _range(low, high),
            "start_kcal": round_to(start_kcal),
            "goal_kcal": None if high == low else round_to(goal_kcal),
            "rule": "Intake for the present weight plus 500 to 1000 kcal a day. The chapter's "
                    "example: if 2400 kcal keeps weight, 2900 to 3400 kcal is needed for gain.",
            "gradual": "Increase intake gradually (Table 21.12 step-up plans) to avoid gastric "
                       "discomfort, discouragement, electrolyte imbalances and cardiac "
                       "dysfunction."},
        "macronutrients": {
            "levels": [level(label, kcal) for label, kcal in levels],
            "rule": "Protein at least 12% to 15% of kcal; about 30% of kcal from fat, mostly "
                    "mono- or polyunsaturated.",
            "amdr": {"carbohydrate": _range(*AMDR_CURRENT["carbohydrate"])}},
        "expected_rate": {
            "lb_per_week": _range(*rate, 2),
            "kg_per_week": _range(rate[0] * KG_PER_LB, rate[1] * KG_PER_LB, 2),
            "method": "surplus x 7 / 3500 kcal per lb (chapter 23 value). Chapter 21 prints no "
                      "rate of gain.",
            "note": "An estimate for planning, not a promise. Chapter 23's rates for lean-mass "
                    "gain in athletes are lower (0.25 to 1 lb/week)."},
        "target_range": {
            "lowest_weight_kg": round_to(lowest, 1), "highest_weight_kg": round_to(highest, 1),
            "lowest_bmi": low_bmi,
            "basis": "BMI 23 to 24.9 (a BMI under 23 is below desirable in older adults)"
                     if older else "BMI 18.5 to 24.9",
            "weeks_to_lowest": weeks(to_lowest) if to_lowest > 0 else None},
        "target_check": check,
        "eating_guidance": [
            ("Individualize with readily available foods the person enjoys, at regular times "
            "through the day."),
            ("Meals scheduled and eaten when relaxed, not rushed. Encourage eating even when not "
            "hungry."),
            ("Add snacks between meals; use high-calorie liquids with or between meals if "
            "appetite is poor or fullness comes early."),
            "Fortify everyday foods to raise calories and protein.",
            ("Limit activity if the cause is inadequate intake, and arrange psychological "
            "counseling if needed. If the cause is food insecurity, provide local food "
            "assistance."),
        ],
        "energy_boosters": boosters,
        "energy_boosters_note": "Foods to add between meals, from Table 21.12 (US foods and "
                                "portions). Pick the tier that matches the surplus.",
        "warnings": warnings,
        "notes": [*notes, ("Appetite stimulants (orexigenic drugs) are reserved for those whose "
                          "conditions are refractory to usual treatment, and are a physician's "
                          "decision.")],
        "sources": [SOURCE + " - Excessive Leanness or Unintentional Weight Loss, High-Energy "
                    "Diets, Table 21.12"],
        "disclaimer": NOT_ADVICE,
    })


# ── progress ─────────────────────────────────────────────────────────────────

PROGRESS_FIELDS = {
    "height_cm": (100, 260), "start_weight_kg": (20, 500), "target_weight_kg": (20, 500),
    "recent_days": (14, 90), "weight_before_loss_kg": (20, 500),
}


def _weigh_ins(raw):
    points = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            raise InputError(f"weigh_ins[{i}] must be an object")
        date = item.get("date")
        day = _day_number(date)
        if day is None:
            raise InputError(f"weigh_ins[{i}].date must be a real date written YYYY-MM-DD")
        kg = _num(item.get("weight_kg"))
        if not 20 <= kg <= 500:
            raise InputError(f"weigh_ins[{i}].weight_kg must be between 20 and 500")
        points.append((day, date, kg))
    points.sort(key=lambda p: p[0])
    for before, after in itertools.pairwise(points):
        if before[0] == after[0]:
            raise InputError(f"two weigh-ins share the date {after[1]}. Send one per date.")
    return points


def progress(body):
    inp = _body(body)
    goal = str("" if inp.get("goal") is None else inp["goal"]).strip().lower()
    if goal not in ("loss", "gain", "maintain"):
        raise InputError("'goal' is required: loss, gain or maintain")
    raw = inp.get("weigh_ins")
    if not isinstance(raw, list) or len(raw) < 2:
        raise InputError("'weigh_ins' must be an array of at least 2 { date: 'YYYY-MM-DD', "
                         "weight_kg }")
    if len(raw) > 400:
        raise InputError("at most 400 weigh-ins")
    v = _read(inp, PROGRESS_FIELDS)
    points = _weigh_ins(raw)
    first_day, first_date, first_kg = points[0]
    last_day, last_date, last_kg = points[-1]
    span = last_day - first_day
    if span < 7:
        raise InputError("the weigh-ins must span at least 7 days")
    start = first_kg if v["start_weight_kg"] is None else v["start_weight_kg"]
    height, target = v["height_cm"], v["target_weight_kg"]
    warnings, notes = [], []
    change = last_kg - start
    percent = change / start * 100
    per_week = (last_kg - first_kg) / (span / 7)
    window = last_day - (28 if v["recent_days"] is None else v["recent_days"])
    day, date, kg = next(p for p in points if p[0] >= window)
    recent = None
    if last_day - day >= 7:
        slope = (last_kg - kg) / ((last_day - day) / 7)
        recent = {"days": last_day - day, "from": date, "change_kg": round_to(last_kg - kg, 2),
                  "kg_per_week": round_to(slope, 2), "lb_per_week": round_to(_lb(slope), 2)}
    bmi_start = None if height is None else _bmi(start, height)
    data = {
        "goal": goal,
        "summary": {
            "first_date": first_date, "last_date": last_date, "weigh_ins": len(points),
            "span_days": span, "start_weight_kg": round_to(start, 2),
            "current_weight_kg": round_to(last_kg, 2), "change_kg": round_to(change, 2),
            "change_lb": round_to(_lb(change), 2), "change_percent_of_start": round_to(percent, 2),
            "average_kg_per_week": round_to(per_week, 2),
            "average_lb_per_week": round_to(_lb(per_week), 2), "recent": recent,
            "bmi_start": None if bmi_start is None else round_to(bmi_start, 1),
            "bmi_now": None if height is None else round_to(_bmi(last_kg, height), 1)},
        "warnings": warnings, "notes": notes,
        "sources": [SOURCE + " - Goals of Treatment, Rate and Extent of Weight Loss, Plateau "
                    "Effect, Maintaining Reduced Body Weight"],
        "disclaimer": NOT_ADVICE,
    }
    if goal == "loss":
        data["loss"] = _loss_progress(start, last_kg, percent, per_week, bmi_start, target,
                                      recent, warnings, notes)
    elif goal == "gain":
        data["gain"] = _gain_progress(last_kg, percent, per_week, target, warnings, notes)
    else:
        data["maintenance"] = _maintain_progress(v["weight_before_loss_kg"], last_kg, percent,
                                                 per_week, span, warnings)
    if goal != "loss" and change < 0:
        significance = weight_loss_significance(-percent, span)
        data["unintentional_loss"] = {
            "loss_percent": round_to(-percent, 2), "period_days": span,
            "significance": significance,
            "note": "Weight went down while the goal was not loss. Percent loss of usual weight "
                    "over the standard intervals (Blackburn), as in $assess-nutrition."}
        if significance and significance["level"] in ("significant", "severe"):
            warnings.append(f"Unplanned weight loss of {js(round_to(-percent, 1))}% over {span} "
                            f"days is {significance['level']} ({significance['interval']}). Look "
                            "for the cause.")
    return _plain(data)


def _loss_progress(start, last, percent, per_week, bmi_start, target, recent, warnings, notes):
    lost = -percent
    if bmi_start is None:
        band = {"label": "BMI not given (0.5 to 2 lb/week spans both printed bands)",
                "lb_per_week": [0.5, 2], "assumed": True}
    else:
        band = loss_rate_band(bmi_start)
    loss_lb = -_lb(per_week)
    low, high = band["lb_per_week"]
    status = "within_guideline"
    if loss_lb < low:
        status = "no_loss_or_gain" if loss_lb <= 0 else "slower_than_guideline"
    elif loss_lb > high:
        status = "faster_than_guideline"
    out = {
        "lost_percent": round_to(lost, 2),
        "rate_band": {"label": band["label"], "lb_per_week": _range(low, high, 2),
                      "assumed": band["assumed"]},
        "average_rate_status": status,
        "milestones": [{"percent": p, "reached": lost >= p,
                        "weight_kg": round_to(start * (1 - p / 100), 1)} for p in (5, 10)],
        "benefits": "Losing 5% to 10% of initial body weight is likely to improve blood glucose, "
                    "blood pressure and cholesterol and lower markers of systemic inflammation.",
        "benchmarks": "A comprehensive lifestyle program produced about 10% loss in 16 to 26 "
                      "weeks in a review of trials. Professional programs average 9.5% loss and "
                      "keep 54% of it at one year.",
    }
    if status == "faster_than_guideline":
        warnings.append("Loss is faster than the guideline band. Steady loss over a longer period "
                        "favors loss of fat and limits loss of lean tissue; check intake and that "
                        "the loss is not mostly water.")
    if status == "no_loss_or_gain":
        warnings.append("Weight has not gone down over this period. Check intake against the plan "
                        "(underreporting of intake and overestimating activity are common) and "
                        "re-establish the deficit.")
    if recent:
        recent_loss = -recent["lb_per_week"]
        plateau = recent_loss < low
        out["plateau"] = {
            "suspected": plateau, "recent_lb_per_week_lost": round_to(recent_loss, 2),
            "rule": f"Loss over the last {recent['days']} days is below the lowest guideline "
                    f"rate ({js(low)} lb/week). This threshold is derived from the chapter's rate "
                    "band; the chapter prints no numeric plateau definition."}
        if plateau and lost > 0:
            notes.append("Possible plateau. It is mainly due to a lost energy deficit (people "
                         "keep a deficit for about 6 weeks, then drift back to their baseline "
                         "intake), so re-establish the deficit. Also re-estimate energy at the "
                         "current, lower weight: POST /weight-management/loss-plan.")
    if target is not None:
        to_go, planned = last - target, start - target
        out["target"] = {
            "target_weight_kg": target, "kg_to_go": round_to(max(0, to_go), 2),
            "percent_of_planned_loss_done":
                round_to((start - last) / planned * 100, 1) if planned > 0 else None,
            "weeks_to_go_at_current_average":
                round_to(to_go / -per_week) if per_week < 0 and to_go > 0 else None}
    return out


def _gain_progress(last, percent, per_week, target, warnings, notes):
    gain_lb = _lb(per_week)
    status = "within_expected"
    if gain_lb < 1:
        status = "no_gain_or_loss" if gain_lb <= 0 else "slower_than_expected"
    elif gain_lb > 2:
        status = "faster_than_expected"
    out = {"gained_percent": round_to(percent, 2), "expected_lb_per_week": _range(1, 2, 2),
           "expected_basis": "a surplus of 500 to 1000 kcal/day on the 3500 kcal/lb rule "
                             "(chapter 21 prints no rate of gain)",
           "average_rate_status": status}
    if status == "no_gain_or_loss":
        warnings.append("No weight gain over this period. Re-check the cause of underweight and "
                        "the energy intake, and see Table 21.11.")
    if status == "faster_than_expected":
        notes.append("Gain is faster than a 500 to 1000 kcal surplus predicts, which may include "
                     "fluid. Increase intake gradually.")
    if target is not None:
        to_go = target - last
        out["target"] = {
            "target_weight_kg": target, "kg_to_go": round_to(max(0, to_go), 2),
            "weeks_to_go_at_current_average":
                round_to(to_go / per_week) if per_week > 0 and to_go > 0 else None}
    return out


def _maintain_progress(before, last, percent, per_week, span, warnings):
    out = {"change_since_start_percent": round_to(percent, 2),
           "drift_kg_per_week": round_to(per_week, 2),
           "note": "Energy needs for keeping weight off are lower than at the original weight. "
                   "Weight cycling (the yo-yo effect) is common."}
    if before is not None:
        kept = (before - last) / before * 100
        out["weight_before_loss_kg"] = before
        out["kept_off_percent"] = round_to(kept, 1)
        out["nwcr_criteria"] = {
            "rule": "National Weight Control Registry: kept off at least 10% of body weight for "
                    "at least a year",
            "kept_off_at_least_10_percent": kept >= 10, "span_days": span,
            "at_least_a_year": span >= 365, "met": kept >= 10 and span >= 365}
    out["habits_of_successful_maintainers"] = [
        "Eat a relatively low-fat (24%) diet", "Eat breakfast almost every day",
        "Weigh themselves regularly, once a day to once a week",
        "Do high levels of physical activity (60 to 90 min/day)"]
    if percent > 0:
        warnings.append("Weight is rising during maintenance. Return to self-monitoring, and "
                        "re-check intake and activity.")
    return out


# ── diet pattern ─────────────────────────────────────────────────────────────

def _status(value, limits):
    if value < limits[0]:
        return "below"
    return "above" if value > limits[1] else "within"


def diet_pattern(body, tables):
    inp = _body(body)
    v = _read(inp, {"weight_kg": (3, 500), "age_years": (1, 120)})
    weight, age = v["weight_kg"], v["age_years"]
    food = food_energy.compute({k: inp.get(k) for k in
                                ("carbohydrate_g", "protein_g", "fat_g", "alcohol_g")})
    total = food["total"]["kcal"]
    if not total > 0:
        raise InputError("give at least one of carbohydrate_g, protein_g, fat_g or alcohol_g "
                         "above zero")
    found = {line["nutrient"]: line for line in food["breakdown"]}

    def percent(name):
        return found.get(name, {}).get("percent_of_energy", 0)

    def grams(name):
        return found.get(name, {}).get("grams") or 0

    carbohydrate, fat, protein, alcohol = (
        percent(n) for n in ("carbohydrate", "fat", "protein", "alcohol"))
    carbohydrate_g = grams("carbohydrate")
    child = age is not None and age < 19
    ranges = CHILD_MACROS if child else AMDR_CURRENT
    compare = {"basis": "the chapter's range for children and adolescents (as printed)" if child
                        else "AMDR, Table 21.5 (2005)"}
    for name, value in (("carbohydrate", carbohydrate), ("fat", fat), ("protein", protein)):
        compare[name] = {"percent": value, "range": _range(*ranges[name]),
                         "status": _status(value, ranges[name])}
    if child:
        bucket = dietary._amdr_bucket(age)
        beside = dietary.AMDR.get(bucket)
        compare["dri_amdr_for_age_shown_beside"] = None if not beside else {
            "bucket": bucket,
            **{n: beside[n] for n in ("carbohydrate", "fat", "protein")}}

    tags, gaps, metabolic, warnings, notes = [], {}, {}, [], []

    def at_risk(pattern):
        adequacy = tables.need("diet_adequacy", pattern)
        gaps.update(dict.fromkeys(adequacy["low_in"]))
        return adequacy

    if fat < 10:
        tags.append("very_low_fat")
        at_risk("very_low_fat")
        warnings.append("Under 10% of energy from fat is well below the AMDR floor of 20%. Less "
                        "than 20% may harm essential fatty acid intake and the absorption of "
                        "fat-soluble nutrients, and compensatory sugar and processed "
                        "carbohydrate can trigger metabolic syndrome.")
    elif fat < 20 and not child:
        tags.append("low_fat_below_amdr")
        warnings.append("Fat under 20% of energy is below the AMDR and may reduce essential fatty "
                        "acid intake and fat-soluble nutrient absorption.")
    if carbohydrate_g < 50:
        tags.append("ketogenic_range")
        metabolic.update(dict.fromkeys(at_risk("high_fat_low_carbohydrate")["metabolic"]))
        notes.append("Under 50 g of carbohydrate a day produces ketosis. Early weight loss is "
                     "60% or more water (glycogen holds three to four times its weight in "
                     "water), so early loss is not fat loss.")
    elif carbohydrate < ranges["carbohydrate"][0]:
        tags.append("low_carbohydrate")
        at_risk("high_fat_low_carbohydrate")
    if carbohydrate <= 40 and 25 <= protein <= 35 and 25 <= fat <= 35:
        tags.append("high_protein_low_carbohydrate_pattern")
    if fat > 35:
        tags.append("fat_above_amdr")
    if not tags and all(compare[n]["status"] == "within"
                        for n in ("carbohydrate", "fat", "protein")):
        tags.append("balanced_within_amdr")
        metabolic.update(dict.fromkeys(
            tables.need("diet_adequacy", "moderate_fat_balanced")["metabolic"]))
    if alcohol > 0:
        notes.append(f"Alcohol supplies {js(alcohol)}% of this energy at 7 kcal/g.")
        if alcohol >= 50:
            warnings.append("Alcohol at 50% or more of energy: heavy drinkers may have a "
                            "depressed appetite and poor intake.")
        elif alcohol >= 10:
            warnings.append("Alcohol at 10% or more of energy, which is about what regular "
                            "drinkers take. Alcohol should be limited to small amounts in a "
                            "weight-loss diet, and habitual use can lead to lipid storage and "
                            "weight gain.")
    per_kg = None
    if weight is not None:
        ratio = grams("protein") / weight
        per_kg = {"g_per_kg": round_to(ratio, 2), "basis": "the weight supplied"}
        if _flag(inp.get("vlcd")):
            per_kg |= {"rule": "VLCD: 0.8 to 1.5 g/kg/day", "status": _status(ratio, (0.8, 1.5))}
        elif _flag(inp.get("energy_restriction")):
            per_kg |= {"rule": "During energy restriction about 1.2 g/kg is needed to limit "
                               "loss of lean mass",
                       "status": "meets" if ratio >= 1.2 else "below"}
            if ratio < 1.2:
                warnings.append(f"Protein of {js(round_to(ratio, 2))} g/kg is below the 1.2 g/kg "
                                "advised during energy restriction.")
    if total < 800:
        warnings.append(f"{js(total)} kcal is in the very-low-calorie diet range (800 kcal or "
                        "less), which is medically supervised only.")
    notes.append("All reduced-calorie diets (low-fat, low-carbohydrate, balanced) give similar "
                 "long-term weight loss, so the pattern can follow preference. No diet was best "
                 "for hunger. Carbohydrate-insulin theory has not held up in controlled studies "
                 "at equal energy.")
    return _plain({
        "energy_kcal": total,
        "breakdown": [{k: line[k] for k in
                       ("nutrient", "grams", "kcal", "percent_of_energy") if k in line}
                      for line in food["breakdown"]],
        "compare_with_ranges": compare, "pattern_tags": tags, "nutrients_at_risk": list(gaps),
        "metabolic_effects": list(metabolic), "protein": per_kg, "warnings": warnings,
        "notes": notes,
        "sources": [SOURCE + " - Dietary Modification Recommendations, Very-Low-Fat Diets, "
                    "Low-Carbohydrate and Ketogenic Diets, Tables 21.5 and 21.6"],
        "disclaimer": NOT_ADVICE,
    })


# ── bariatric guidance ───────────────────────────────────────────────────────

def _stages(tables):
    return list(tables.table("bariatric_stage").values())


def bariatric(query, tables):
    inp = _body(query, "query must be an object")
    ident = re.sub(r"[\s/-]+", "_", str(inp.get("procedure") or "").strip().lower())
    if ident not in PROCEDURES:
        raise InputError(f"'procedure' is required: {', '.join(PROCEDURES)}")
    sex = energy.normalize_sex(inp.get("sex")) if _present(inp.get("sex")) else None
    if _present(inp.get("sex")) and not sex:
        raise InputError("'sex' must be male or female")
    supplements = [dict(s) for s in tables.need("supplements", ident)["items"]]
    for item in supplements:
        if item["nutrient"].startswith("Folate") and _flag(inp.get("childbearing_age")):
            item["recommendation"] = tables.text("supplement_variant", "folate_childbearing")
        if item["nutrient"] == "Iron" and ident == "lagb" and sex == "male":
            item["recommendation"] = tables.text("supplement_variant", "iron_lagb_male")
    staged = ident in ("lsg", "rygb")
    warnings = []
    if _flag(inp.get("pregnant")):
        warnings.append("Special attention should be paid to supplementation of vitamins A and K "
                        "in pregnant women after weight loss surgery.")
    return {
        "procedure": {"id": ident, "label": PROCEDURES[ident]["label"]},
        "diet_progression": _stages(tables) if staged else None,
        "diet_progression_note":
            "Table 21.9 (sleeve gastrectomy and Roux-en-Y gastric bypass). Emphasis on protein "
            "and fluid intake. New stomach capacity may be as small as 30 mL (about 2 "
            "tablespoons)." if staged else
            "Table 21.9 covers sleeve gastrectomy and Roux-en-Y bypass only. The chapter gives "
            "no staged diet for this procedure.",
        "supplements": supplements,
        "monitoring": "Lifelong follow-up by the multidisciplinary team and a dietitian: "
                      "total-body fat loss and a full micronutrient assessment, including "
                      "thiamine, vitamin B12, folate, iron, vitamin D, calcium, the other "
                      "fat-soluble vitamins, zinc and copper, before and after surgery. A liquid "
                      "multivitamin-mineral supplement is often used.",
        "eligibility_reminder": "Bariatric surgery is considered for BMI 40 or more, or 35 or "
                                "more with comorbidities, after failure of a comprehensive "
                                "program.",
        "warnings": warnings,
        "notes": [("Table 21.10 has misprints. Suspect values are returned exactly as printed and "
                  "marked suspect: true. Check the ASMBS guideline (Parrott 2017) before using "
                  "them.")],
        "sources": [SOURCE + " - Bariatric Surgery, Tables 21.9 and 21.10 (Parrott et al, 2017)"],
        "disclaimer": NOT_ADVICE,
    }


# ── catalog ──────────────────────────────────────────────────────────────────

SECTIONS = {
    "bmi_classes": lambda t: {
        "table": "Table 21.3",
        "classes": [{"id": "underweight", "bmi": "under 18.5"},
                    {"id": "normal", "bmi": "18.5 to 24.9"},
                    {"id": "overweight", "bmi": "25.0 to 29.9"},
                    {"id": "obesity_class_1", "bmi": "30.0 to 34.9"},
                    {"id": "obesity_class_2", "bmi": "35.0 to 39.9"},
                    {"id": "obesity_class_3", "bmi": "40 or more (extreme obesity)"}],
        "older_adults": "BMI under 23 is below desirable",
        "children": "Percentile of BMI-for-age: under 5th underweight, 85th to under 95th "
                    "overweight, 95th and above obesity"},
    "disease_risk": lambda t: {
        "table": "Table 21.3", "waist_cutoff_cm": WAIST_CUTOFFS_CM,
        "matrix": {k: t.need("risk_matrix", k)["grades"] for k in RISK_CLASSES},
        "order": ["waist at or under the cut-off", "waist over the cut-off"],
        "note": "Disease risk for type 2 diabetes, hypertension and CVD relative to normal "
                "weight and waist."},
    "body_fat": lambda t: {
        "obesity_percent": {"male": 25, "female": 30},
        "essential_fat_percent": {"male": 3, "female": 12},
        "average_total_fat_percent": {"male": _range(18, 24), "female": _range(25, 31)},
        "elite_fit_percent": {"male": _range(2, 5), "female": _range(10, 13)},
        "waist_hip_ratio_high_risk": {"female": "over 0.8", "male": "over 1"}},
    "metabolic_syndrome": lambda t: {"rule": "Three or more of five", "criteria": METS_CRITERIA},
    "rates": lambda t: {
        "loss_guideline": LOSS_RATE_BANDS, "deficit_kcal_per_day": _range(500, 1000),
        "kcal_per_lb_fat": KCAL_PER_LB_FAT, "goal_percent_of_initial_weight": _range(5, 10),
        "older_adults": "Weight loss after 65 is not advised",
        "gain_energy_surplus_kcal_per_day": _range(500, 1000)},
    "energy_floors": lambda t: {
        "low_calorie_diet_kcal": _range(800, 1500),
        "vlcd_kcal": "800 or less (medically supervised only; Fig 21.6 shows 400 to 800)",
        "supplement_below_kcal": {"female": 1200, "male": 1800},
        "vlcd_protein_g_per_kg": _range(0.8, 1.5, 1), "vlcd_duration_weeks": _range(12, 16),
        "protein_g_per_kg_during_restriction": 1.2, "alcohol_kcal_per_gram": 7},
    "macronutrients": lambda t: {
        "amdr": {"current_2005": AMDR_CURRENT,
                 "previous_guidelines": t.need("amdr", "previous_guidelines")},
        "children_and_adolescents_percent": CHILD_MACROS,
        "gain_diet": {"protein_percent_at_least": "12 to 15", "fat_percent_about": 30},
        "low_carbohydrate": "Under 50 g/day carbohydrate gives ketosis",
        "high_protein_variants": "Zone and South Beach: carbohydrate 40% or less, fat and "
                                 "protein about 30% each"},
    "diets": lambda t: {
        "table": "Table 21.6 (USDA review)", "adequacy": t.table("diet_adequacy"),
        "findings": t.need("diet_findings", "all")["items"]},
    "activity": lambda t: {"targets": ACTIVITY_TARGETS},
    "treatment": lambda t: {
        "options": [{"option": o["option"], "criteria": o["criteria"]}
                    for o in treatment_options(30, 0, None)],
        "figure": "Fig 21.6: LCD 800 to 1500 kcal from BMI 25; VLCD 400 to 800 or LCD 800 to "
                  "1500 from BMI 30; surgery only with comorbidities at BMI 35 to under 40, and "
                  "acceptable at 40 or more"},
    "unintentional_loss": lambda t: {
        "table": "Table 21.11", "tips": list(t.table("loss_tip").values()),
        "underweight_definitions": "BMI under 18.5 in adults, under the 5th percentile in "
                                   "children, under 23 in older adults"},
    "energy_boosters": lambda t: {"table": "Table 21.12", "tiers": _boosters(t)},
    "bariatric": lambda t: {
        "diet_stages": _stages(t), "procedures": PROCEDURES,
        "see": "GET /weight-management/bariatric?procedure=rygb for one procedure's supplements"},
    "known_issues": lambda t: list(t.table("known_issue").values()),
}
RELATED = [
    "POST /energy/requirements (maintenance energy, reused)",
    "POST /energy/food-energy (grams and alcohol to kcal)", "GET /dri (AMDR)",
    "GET /bmi-for-age and GET /growth/assess (child growth)",
    "POST /sports/body-composition (athletes, chapter 23)",
    "POST /fhir/Observation/$assess-nutrition (BMI class and weight-loss significance)",
]


def reference_catalog(section, tables):
    if _present(section):
        name = str(section).strip().lower()
        if name not in SECTIONS:
            raise InputError(f"unknown section '{str(section)[:40]}'. Use {', '.join(SECTIONS)}")
        return _plain({"source": SOURCE, "section": name, name: SECTIONS[name](tables),
                       "disclaimer": NOT_ADVICE})
    out = {"source": SOURCE, "sections": list(SECTIONS), "disclaimer": NOT_ADVICE}
    out |= {name: build(tables) for name, build in SECTIONS.items()}
    out["related_endpoints"] = RELATED
    return _plain(out)
