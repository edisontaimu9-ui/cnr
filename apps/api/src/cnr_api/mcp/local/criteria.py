"""Published criteria and reference tables: GLIM, SGA, AND/ASPEN, BMI, waist, MUAC, DRI and others.

Differences from the old MCP server, all on purpose:
- The five DRI tools answer from the DRI table that /dri uses. The old server had a copy of its own,
  from a printed logbook in which vitamin A repeated the vitamin C column (90 for a man, where the DRI is 900), omega-6 and
  iron were wrong in places, sodium and potassium were the 2005 values, and percent of energy from
  fat was called grams.
- Energy by life stage is left to dri_eer_reference_lookup, which the answer names.
- An arm exactly at the upper MUAC cut-off (12.5, 14.5, 18.5, or 22 cm for adults) is "No wasting", as
  the CMAM table says. The old server said "Moderate wasting".
- glim_malnutrition_diagnosis counts weight loss above 5% (or 10% beyond 6 months), as GLIM Table 3
  says. The old server also counted exactly 5% and 10%.
- A disease, or none, is never malnutrition by itself. nutrition_status_classification diagnoses only by
  the GLIM criteria and keeps being at risk apart from that. The old server called everybody with a
  disease, and everybody without one, malnourished.
"""

import re

from cnr_api.clinical import dietary
from cnr_api.clinical.growth import rnd
from cnr_api.fhir.assessment import evaluate_glim
from cnr_api.mcp.local.tables import table
from cnr_api.mcp.results import MISSING, Refused, known
from cnr_api.mcp.results import javascript as js

# ── GLIM ────────────────────────────────────────────────────────────────────

GLIM = ("Classification only, per GLIM Criteria for the Diagnosis of Malnutrition (Cederholm et al, "
        "J Cachexia Sarcopenia Muscle. 2019;10(1):207-217). GLIM assumes prior risk screening by a "
        "validated tool. Only phenotypic criteria are used for severity grading; etiologic criteria "
        "are used to guide intervention and anticipated outcomes, not severity. Not a substitute for "
        "individualized clinical assessment or comprehensive nutrition assessment by a qualified "
        "practitioner.")


def loss_level(percent, time):
    """The severity stage, which Table 4 starts at 5% or 10%. Table 3 diagnoses only above them."""
    moderate, severe = (5, 10) if time == "within_6_months" else (10, 20)
    return "severe" if percent > severe else "moderate" if percent >= moderate else "not_met"


def bmi_level(bmi, years, asia):
    if asia:
        return "moderate" if bmi < (20 if years >= 70 else 18.5) else "not_met"
    severe, moderate = (20, 22) if years >= 70 else (18.5, 20)
    return "severe" if bmi < severe else "moderate" if bmi < moderate else "not_met"


def _pair(args, one, other):
    return args.get(one) is not None and args.get(other) is not None


def glim_malnutrition_diagnosis(args):
    looks, causes = [], []
    if _pair(args, "weight_loss_percent", "weight_loss_timeframe"):
        percent, time = args["weight_loss_percent"], args["weight_loss_timeframe"]
        looks.append({"criterion": "weight_loss", "met": percent > (5 if time == "within_6_months" else 10),
                      "basis": f"{js(percent)}% {time.replace('_', ' ')}: threshold >5% within 6 months "
                               "or >10% beyond 6 months"})
    if _pair(args, "bmi", "age_years"):
        bmi, years = args["bmi"], args["age_years"]
        asia, old = args.get("bmi_region") == "asia", years >= 70
        limit = (20 if old else 18.5) if asia else (22 if old else 20)
        looks.append({"criterion": "low_bmi", "met": bmi_level(bmi, years, asia) != "not_met",
                      "basis": f"BMI {js(bmi)}, age {js(years)}{' (Asia)' if asia else ''}: threshold "
                               f"<{limit}"})
    for name, found, basis in (
            ("reduced_muscle_mass", looks, ("Clinician-assessed via validated body composition method or "
                                           "physical exam/anthropometry")),
            ("reduced_food_intake_or_assimilation", causes,
             ("<=50% of estimated energy requirement >1 week, any reduction >2 weeks, or a chronic GI "
             "condition impairing assimilation")),
            ("inflammation_or_disease_burden", causes,
             "Acute disease/injury-related or chronic disease-related inflammation")):
        if args.get(name) is not None:
            found.append({"criterion": name, "met": args[name], "basis": basis})
    if not looks or not causes:
        raise Refused("Provide at least one phenotypic criterion (weight_loss, bmi+age, or "
                      "reduced_muscle_mass) and at least one etiologic criterion "
                      "(reduced_food_intake_or_assimilation or inflammation_or_disease_burden).")
    counts = [sum(c["met"] for c in found) for found in (looks, causes)]
    return {
        "phenotypicCriteria": looks, "etiologicCriteria": causes,
        "phenotypicCriteriaMetCount": counts[0], "etiologicCriteriaMetCount": counts[1],
        "meetsGlimCriteriaForMalnutrition": all(counts),
        "note": "Diagnosis met. Use glim_malnutrition_severity to grade severity and "
                "glim_etiology_classification to categorize etiology." if all(counts) else
                "Diagnosis not met with the criteria provided \u2014 either no phenotypic criterion, no "
                "etiologic criterion, or neither was assessed as met. Consider whether additional "
                "criteria (e.g. reduced muscle mass) should be assessed before ruling out "
                "malnutrition."}, {"disclaimer": GLIM}


def glim_malnutrition_severity(args):
    found = []
    if _pair(args, "weight_loss_percent", "weight_loss_timeframe"):
        percent, time = args["weight_loss_percent"], args["weight_loss_timeframe"]
        limits = ("within 6 months: moderate 5-10%, severe >10%" if time == "within_6_months" else
                  "beyond 6 months: moderate 10-20%, severe >20%")
        found.append({"criterion": "weight_loss", "level": loss_level(percent, time),
                      "basis": f"{js(percent)}% {limits}"})
    if _pair(args, "bmi", "age_years"):
        bmi, years = args["bmi"], args["age_years"]
        basis = f"BMI {js(bmi)}, age {js(years)}"
        if args.get("bmi_region") == "asia":
            found.append({"criterion": "low_bmi", "level": "not_met", "basis": f"{basis} (Asia)",
                          "excluded": "Table 4 publishes no Asia-specific severity cutoffs; BMI "
                                      "excluded from severity grading for this region."})
        else:
            moderate, severe = (22, 20) if years >= 70 else (20, 18.5)
            found.append({"criterion": "low_bmi", "level": bmi_level(bmi, years, False),
                          "basis": f"{basis}: moderate <{moderate}, severe <{severe}"})
    if args.get("muscle_mass_deficit"):
        found.append({"criterion": "reduced_muscle_mass",
                      "level": {"none": "not_met", "mild_to_moderate": "moderate",
                                "severe": "severe"}[args["muscle_mass_deficit"]],
                      "basis": "Clinician-assessed deficit: none / mild-to-moderate / severe"})
    if not found:
        raise Refused("Provide at least one phenotypic criterion: weight_loss_percent+"
                      "weight_loss_timeframe, bmi+age_years, or muscle_mass_deficit.")
    levels = {c["level"] for c in found}
    severity = ("stage_2_severe" if "severe" in levels else
                "stage_1_moderate" if "moderate" in levels else
                "not_graded_no_phenotypic_criterion_met")
    return {"criteria": found, "severity": severity, "note": (
        "None of the phenotypic criteria provided reached the moderate or severe threshold. Severity "
        "grading per Table 4 assumes the patient already meets GLIM diagnostic criteria (see "
        "glim_malnutrition_diagnosis) \u2014 confirm diagnosis first if that hasn't been done."
        if severity.startswith("not") else
        "Only one phenotypic criterion needs to reach a stage's threshold for that overall stage to "
        "apply.")}, {"disclaimer": GLIM}


def glim_etiology_classification(args):
    course, inflammation = args.get("disease_course"), args.get("inflammation_level")
    if args.get("starvation_related") is None and not course and not inflammation:
        raise Refused("Provide at least starvation_related, or disease_course together with "
                      "inflammation_level.")
    if args.get("starvation_related"):
        found = ("starvation_related", ("Hunger/food shortage associated with socioeconomic or "
                                       "environmental factors."))
    elif course == "acute_disease_or_injury" and inflammation == "severe":
        found = ("acute_disease_or_injury_with_severe_inflammation",
                 ("Acute disease/injury (e.g. major infection, burns, trauma, closed head injury) with "
                 "severe inflammation."))
    elif course == "chronic_disease" and inflammation in ("mild_to_moderate", "severe"):
        found = ("chronic_disease_with_inflammation",
                 ("Chronic disease (e.g. malignancy, COPD, CHF, chronic kidney/liver disease) with "
                 "chronic or recurrent inflammation."))
    elif course == "chronic_disease" and inflammation == "none":
        found = ("chronic_disease_with_minimal_or_no_perceived_inflammation",
                 "Chronic disease present but without perceived inflammation.")
    else:
        found = ("unable_to_classify_from_inputs_given",
                 ("The combination of disease_course/inflammation_level given doesn't map cleanly onto "
                 "one of the four Table 5 categories (e.g. acute disease/injury without severe "
                 "inflammation is not a distinct GLIM category) \u2014 use clinical judgment or provide "
                 "a fuller picture."))
    return {"category": found[0], "basis": found[1]}, {"disclaimer": GLIM}


# ── SGA ─────────────────────────────────────────────────────────────────────

SGA = ("Structuring aid only, per the Canadian Malnutrition Task Force Subjective Global Assessment "
       "Form (April 2017). SGA is an inherently subjective, gestalt clinical rating \u2014 the form "
       "itself directs the assessor to weigh domains together rather than sum them, and includes "
       "trajectory-based overrides (recent improvement or deterioration can shift the rating). The "
       "suggestedOverallRating here is a worst-domain-dominant starting point only, not the form's own "
       "algorithm \u2014 final rating requires clinical synthesis. Not a substitute for a full clinical "
       "nutrition assessment.")
EXAM = {"normal": "A", "mild_to_moderate": "B", "severe": "C"}
# argument: the domain's name, the word before the finding, and the finding's rating
DOMAINS = {
    "nutrient_intake_level": ("nutrient_intake", "Intake", {
        "adequate": "A", "moderately_reduced": "B", "severely_reduced": "C"}),
    "weight_loss_percent_6_months": None,
    "symptoms_affecting_intake": ("symptoms", "Symptoms", {
        "none": "A", "intermittent_mild_few": "B", "constant_severe_multiple": "C"}),
    "functional_capacity": ("functional_capacity", "Function", {
        "no_dysfunction": "A", "reduced_ambulation_or_normal_activities": "B",
        "bed_or_chair_ridden": "C"}),
    "subcutaneous_fat_loss": ("subcutaneous_fat_loss", "Physical exam", EXAM),
    "muscle_mass_loss": ("muscle_mass_loss", "Physical exam", EXAM),
    "edema_or_ascites": ("edema_or_ascites", "Physical exam", EXAM),
}
TRAJECTORY = {
    "clear_recent_improvement":
        "Clear recent improvement noted: per the form's 'OR *' clause, this can justify rating one "
        "level better than the domain snapshot above (e.g. C-looking criteria with adequate recent "
        "intake, weight stabilization, symptom resolution, and functional improvement can be rated B; "
        "B-looking criteria with the same pattern can be rated A).",
    "recent_significant_deterioration":
        "Recent significant deterioration noted: per the form's 'OR *' clause, this can justify rating "
        "one level worse than the domain snapshot above, even if cumulative losses don't yet meet the "
        "worse category's usual thresholds.",
}


def sga_rating_classification(args):
    domains = []
    for name, rule in DOMAINS.items():
        value = args.get(name)
        if value is None:
            continue
        if rule:
            domain, word, levels = rule
            domains.append({"domain": domain, "level": levels[value],
                            "basis": f"{word}: {value.replace('_', ' ')}"})
            continue
        ongoing = args.get("weight_loss_ongoing_or_no_stabilization")
        level = "C" if value > 10 and ongoing is not False else "B" if value >= 5 else "A"
        said = "" if ongoing is None else (
            ", ongoing/not stabilized" if ongoing else ", stabilized or improving")
        domains.append({"domain": "weight_loss", "level": level, "basis": (
            f"{js(value)}% over 6 months{said}: <5% = A, 5-10% without stabilization = B, >10% ongoing "
            "= C")})
    if not domains:
        raise Refused("Provide at least one domain to classify.")
    return known(
        domains=domains, highMetabolicRequirement=args.get("high_metabolic_requirement"),
        suggestedOverallRating=max(d["level"] for d in domains),
        suggestedOverallRatingBasis="Worst-domain-dominant heuristic (the lowest-scoring domain "
                                    "determines the suggestion) \u2014 a common starting point, not the "
                                    "form's own method.",
        recentTrajectoryNote=TRAJECTORY.get(args.get("recent_trajectory"), MISSING),
        note="SGA rating is a gestalt clinical judgment integrating all domains, not a sum or a strict "
             "worst-domain rule \u2014 use this classification as a structured starting point for that "
             "judgment, not as the final rating."), {"disclaimer": SGA}


def sga_physical_exam_reference(args):
    category, site = args["category"], args.get("site")
    rows = table("sga_physical_exam")[category]
    found = [r for r in rows if not site or site.lower() in r["site"].lower()]
    if not found:
        raise Refused(f'No site matching "{site}" in category "{category}". Available sites: '
                      f"{', '.join(r['site'] for r in rows)}")
    return known(
        category=category, sites=found,
        agingNote=MISSING if category != "muscle_wasting" else
        "In the elderly, prominent tendons and hollowing is the result of aging and may not reflect "
        "malnutrition."), {"disclaimer": SGA}


def sga_contributing_factor_classification(args):
    better = args["improvement_with_optimal_nutrient_intake"] == "adequate"

    def judged(disorder, other, words):
        missing = [said for lacking, said in (
            (not args["has_underlying_predisposing_disorder"], disorder),
            (not args["reduced_muscle_mass"], "reduced muscle mass"), (not args.get(other), words),
            (better, "no/limited improvement with optimal nutrient intake (improvement was adequate)"))
            if lacking]
        return {"criteria_met": not missing, "missing_criteria": missing}

    return {
        "cachexia": judged("underlying predisposing disorder", "reduced_fat_mass", "reduced fat mass"),
        "sarcopenia": judged("underlying disorder", "reduced_strength", "reduced strength"),
        "disorder_type_provided": args.get("disorder_type"),
        "note": "Per the form: cachexia requires reduced muscle AND fat; sarcopenia requires reduced "
                "muscle mass AND strength. Both require an underlying disorder and no/limited "
                "improvement despite optimal nutrient intake \u2014 distinguishing them from reversible "
                "undernutrition. A patient can meet neither, either, or (in principle) both sets of "
                "criteria; this is a separate determination from the overall SGA A/B/C rating, not a "
                "replacement for it."}, {"disclaimer": SGA}


# ── nutrition status: risk, then diagnosis by GLIM, named by AND/ASPEN ──────

ASPEN = ("Educational/clinical-support tool only. Nutrition status categories correspond to the "
         "published AND/ASPEN 2012 consensus characteristics for identifying and documenting adult "
         "malnutrition (White et al, JPEN 2012;36(3):275-283) \u2014 a distinct etiology-based framework "
         "from the GLIM tools elsewhere in this tool set. Not a substitute for a full clinical "
         "nutrition assessment.")
STATUS = ("Educational/clinical-support tool only. Malnutrition is diagnosed here only by the GLIM "
          "criteria (Cederholm et al, 2019); the category names follow the AND/ASPEN 2012 etiologies. "
          "For adults. Being at risk is not a diagnosis. Not a substitute for a full clinical nutrition "
          "assessment.")
INFLAMED = {"none": "none", "mild_to_moderate_chronic": "chronic-disease",
            "severe_acute": "acute-disease-or-injury"}
CRITERIA = {"weight-loss": "weight_loss", "low-bmi": "low_bmi",
            "reduced-muscle-mass": "reduced_muscle_mass",
            "reduced-intake": "reduced_food_intake_or_assimilation",
            "reduced-assimilation": "reduced_food_intake_or_assimilation",
            "inflammation": "inflammation_or_disease_burden"}


def glim(args):
    """The GLIM criteria that are met and those not assessed, by the same rules as the API's own."""
    fasting, eaten = args.get("no_nutrition_days"), args.get("inadequate_intake_percent_of_needs")
    intake = {"intake": eaten, "intake_days": args.get("inadequate_intake_days")}
    poorly = args.get("reduced_food_intake_or_assimilation")
    muscle, severity = args.get("reduced_muscle_mass"), args.get("inflammation_severity")
    if severity is None and args.get("has_inflammation_or_disease_process") is False:
        severity = "none"
    rest = {
        "bmi": args.get("bmi"), "age": args.get("age_years"),
        "bmi_set": "asian" if args.get("bmi_region") == "asia" else "default",
        "loss": args.get("weight_loss_percent"),
        # It asks for days; the two answers stand for either side of six months
        "loss_days": {"within_6_months": 1, "beyond_6_months": 366}.get(
            args.get("weight_loss_timeframe")),
        "muscle": None if muscle is None else "mild-moderate" if muscle else "none",
        "inflammation": INFLAMED.get(severity), "malabsorption": poorly}
    found = [evaluate_glim(**rest, **intake)]
    if fasting is not None:  # days without food are days at 0% of needs
        found.append(evaluate_glim(**rest, intake=0, intake_days=fasting))
    met = {kind: list(dict.fromkeys(CRITERIA[c] for f in found for c in f[kind]))
           for kind in ("phenotypic", "etiologic")}
    unknown = [CRITERIA[c] for c in found[-1]["not_assessed"]
               if c != "reduced-intake" or (poorly is None and eaten is None)]
    return met, unknown


def risk_factors(args):
    """What puts somebody at risk. A disease is not here: alone, it says nothing about nutrition."""
    eaten, days = args.get("inadequate_intake_percent_of_needs"), args.get("inadequate_intake_days")
    return [name for name, there in (
        ("reduced_food_intake", bool(args.get("no_nutrition_days"))
         or (eaten < 100 if eaten is not None else bool(days))
         or args.get("reduced_food_intake_or_assimilation") is True),
        ("unintentional_weight_loss", (args.get("weight_loss_percent") or 0) > 0),
        ("at_nutritional_risk", args.get("at_nutritional_risk") is True)) if there]


def cause(args):
    """(status, category, basis) for malnutrition that GLIM confirms."""
    severity = args.get("inflammation_severity")
    disease = args.get("has_inflammation_or_disease_process")
    if severity == "severe_acute":
        return "disease_related_malnutrition", "acute_disease_related_malnutrition", (
            "Active disease process with severe acute inflammatory response (e.g. major infection, burns, "
            "trauma).")
    if severity == "mild_to_moderate_chronic":
        return "disease_related_malnutrition", "chronic_disease_related_malnutrition", (
            "Sustained mild-to-moderate chronic inflammation from an underlying disease process.")
    if disease and severity == "none":
        return "disease_related_malnutrition", "disease_related_malnutrition (no inflammation)", (
            "Active disease process without inflammation.")
    if disease:
        return "disease_related_malnutrition", "disease_related_malnutrition (severity unspecified)", (
            "Active disease process. Give inflammation_severity to tell acute from chronic.")
    if disease is False or severity == "none":
        return "starvation_related_malnutrition", "starvation_related_malnutrition", (
            "Chronic inadequate intake without an active inflammatory disease process (pure or "
            "social/environmental starvation).")
    return "malnutrition_etiology_unspecified", "malnutrition (etiology unspecified)", (
        "Say whether there is a disease process, and how severe any inflammation is, to name the cause.")


def nutrition_status_classification(args):
    if args.get("age_years") is not None and args["age_years"] < 18:
        raise Refused("The GLIM criteria are for adults. For a younger person use under5_integrated_screen "
                      "or school_age_integrated_screen.")
    if args.get("bmi") is not None and args.get("age_years") is None:
        raise Refused("age_years is needed with bmi, because the GLIM cut-off changes at 70 years.")
    met, unknown = glim(args)
    looks, causes, risks = met["phenotypic"], met["etiologic"], risk_factors(args)
    if looks and causes:
        status, category, basis = cause(args)
        basis = ("Meets the GLIM criteria for malnutrition (at least one phenotypic and one etiologic). "
                 f"{basis}")
        then = "Grade it with glim_malnutrition_severity and confirm with a full clinical assessment."
    elif looks or risks:
        status, category = "at_risk", "at_risk_for_malnutrition"
        basis = "Risk factors present but does not yet meet a malnutrition category."
        then = ("Assess food intake, absorption and inflammation: a phenotypic criterion is met, and GLIM "
                "needs an etiologic one too." if looks else
                "Assess weight loss, BMI and muscle mass: GLIM needs a phenotypic criterion before "
                "malnutrition is diagnosed.")
    else:
        status, category = "well_nourished", "adequately_nourished"
        basis = "No evidence of malnutrition or nutritional risk in what was given." + (
            " A disease or inflammation alone is not malnutrition."
            if causes or args.get("has_inflammation_or_disease_process") else "")
        then = ("Not everything was assessed; see glim.not_assessed." if unknown else
                "Screen again if the condition, intake or weight changes.")
    flags = []
    if args.get("no_nutrition_days"):
        flags.append(f"No nutrition for {js(args['no_nutrition_days'])} day(s)")
    if _pair(args, "inadequate_intake_percent_of_needs", "inadequate_intake_days"):
        flags.append(f"Intake <{js(args['inadequate_intake_percent_of_needs'])}% of estimated needs for "
                     f"{js(args['inadequate_intake_days'])} day(s)")
    return {"category": category, "status": status, "basis": basis, "next_step": then,
            "risk_factors": risks,
            "glim": {"criteria_met": bool(looks and causes), "phenotypic_criteria_met": looks,
                     "etiologic_criteria_met": causes, "not_assessed": unknown},
            "inadequate_intake_flags": flags, "note": (
                "Risk and diagnosis are kept apart: at_risk asks for further assessment, and malnutrition "
                "is named only when the GLIM 2019 criteria are met. The category then gives the cause in "
                "the words of AND/ASPEN 2012.")}, {
        "disclaimer": STATUS,
        "citation": "Cederholm et al, J Cachexia Sarcopenia Muscle 2019;10(1):207-217 (GLIM); White et al, "
                    "JPEN J Parenter Enteral Nutr 2012;36(3):275-283 (AND/ASPEN consensus)"}


def percent_usual_body_weight(args):
    now, usual = args["current_weight_kg"], args["usual_weight_kg"]
    return {"percent_usual_body_weight": rnd(now / usual * 100, 1),
            "weight_change_kg": rnd(now - usual, 1),
            "formula": "%UBW = (current weight / usual weight) x 100"}, {"disclaimer": ASPEN}


# ── BMI, waist and arm ──────────────────────────────────────────────────────

TABLES = ("Classification/reference only, per the cited source tables. Not a substitute for a full "
          "clinical nutrition assessment.")
WHO_2000 = ((16, "Severe thinness", "Low risk"), (17, "Moderate thinness", "Low risk"),
            (18.5, "Mild thinness", "Low risk"), (25, "Normal", "Average risk"),
            (30, "Pre-obese", "Increased risk"), (35, "Obese class 1", "Moderate risk"),
            (40, "Obese class 2", "Severe risk"), (float("inf"), "Obese class 3", "Very severe risk"))
# the lowest arm that is not severe, and the lowest that is not wasted (for pregnant women, the
# highest that still is)
ARMS = {"6_59_months": (11.5, 12.5, "6-59 months"), "5_9_years": (13, 14.5, "5-9 years"),
        "10_15_years": (16, 18.5, "10-15 years"), "adult": (19, 22, "Adults"),
        "pregnant_lactating": (19, 23, "Pregnant & lactating women (up to 6 months post-partum)")}


def bmi_classification(args):
    bmi = args.get("bmi")
    if bmi is None:
        if not _pair(args, "weight_kg", "height_cm"):
            raise Refused("Provide either bmi, or both weight_kg and height_cm.")
        metres = args["height_cm"] / 100
        bmi = args["weight_kg"] / (metres * metres)
    name, risk = next((name, risk) for limit, name, risk in WHO_2000 if bmi < limit)
    ncst = ("Severe acute malnutrition (SAM) \u2014 check for medical complications" if bmi < 16 else
            "Moderate acute malnutrition (MAM)" if bmi < 18.5 else "Normal" if bmi <= 25 else
            "Overweight" if bmi < 30 else "Obese")
    return {"bmi": rnd(bmi, 1), "who_2000": {"classification": name, "risk_of_comorbidities": risk},
            "ncst_2015": {"classification": ncst}}, {
                "disclaimer": TABLES,
                "citation": "WHO 2000 Technical Report Series 894; WHO Global Database on BMI; Malawi "
                            "NCST Guidelines 2015"}


def waist_circumference_interpretation(args):
    sex, waist = args["sex"], args["waist_circumference_cm"]
    low, high = (94, 101.9) if sex == "male" else (80, 87.9)
    level = 1 if waist < low else 2 if waist <= high else 3
    return {"sex": sex, "waist_circumference_cm": waist, "action_level": level, "advice": (
        "No action", "'Be aware of risk' / 'avoid weight gain'",
        "'Seek advice' / 'lose or maintain weight'")[level - 1]}, {"disclaimer": TABLES}


def muac_cutoff_cmam_2017(args):
    severe, moderate, label = ARMS[args["age_group"]]
    arm = args["muac_cm"]
    wasted = arm <= moderate if args["age_group"] == "pregnant_lactating" else arm < moderate
    return {"age_group": label, "muac_cm": arm, "classification": (
        "Severe wasting" if arm < severe else "Moderate wasting" if wasted else "No wasting")}, {"disclaimer": TABLES, "citation": "CMAM Guidelines, 2017"}


# ── DRI ─────────────────────────────────────────────────────────────────────

DRI = ("Reference values only, from published Institute of Medicine and National Academies Dietary "
       "Reference Intake tables. Individualize to the patient; these are population reference values, "
       "not per-patient prescriptions.")
# the name these tools use: the table's name, and what to multiply it by
ENERGY_GIVERS = {"carbs_g": ("carbs_g", 1), "fibre_g": ("fiber_g", 1),
                 "omega6_g": ("linoleic_acid_g", 1), "omega3_g": ("ala_g", 1),
                 "protein_g": ("protein_g", 1)}
WATER_SOLUBLE = {"vitamin_c_mg": ("vitc_mg", 1), "thiamine_mg": ("thiamin_mg", 1),
                 "riboflavin_mg": ("riboflavin_mg", 1), "niacin_mg": ("niacin_mg", 1),
                 "vitamin_b6_mg": ("vitb6_mg", 1), "folate_ug": ("folate_mcg", 1),
                 "vitamin_b12_ug": ("vitb12_mcg", 1),
                 "pantothenic_acid_mg": ("pantothenic_acid_mg", 1), "biotin_ug": ("biotin_mcg", 1),
                 "choline_mg": ("choline_mg", 1)}
FAT_SOLUBLE = {"vitamin_a_ug": ("vita_rae_mcg", 1), "vitamin_d_iu": ("vitd_mcg", 40),
               "vitamin_e_mg": ("vite_mg", 1), "vitamin_k_ug": ("vitk_mcg", 1)}
MINERALS = {"calcium_mg": ("calcium_mg", 1), "phosphorus_mg": ("phosphorus_mg", 1),
            "magnesium_mg": ("magnesium_mg", 1), "iron_mg": ("iron_mg", 1), "zinc_mg": ("zinc_mg", 1),
            "iodine_ug": ("iodine_mcg", 1), "fluoride_mg": ("fluoride_mg", 1),
            "selenium_ug": ("selenium_mcg", 1)}
SALTS = {"sodium_g": ("sodium_mg", 0.001), "chloride_g": ("chloride_g", 1),
         "potassium_g": ("potassium_mg", 0.001), "water_l": ("water_l", 1)}


def plainly(words):
    """'Males, 19–30 years' as somebody types it: 'males 19-30 years'."""
    return re.sub(r"\s+", " ", words.replace("\u2013", "-").replace(",", " ")).strip().lower()


def fat_percent(stage):
    low = stage["age_min"]
    return None if low < 1 else "30-40" if low < 4 else "25-35" if low < 19 else "20-35"


def dri(args, columns, extra=None):
    search = args.get("life_stage_search")
    rows = []
    for stage in dietary.LIFE_STAGES:
        if search is not None and plainly(search) not in plainly(stage["label"]):
            continue
        values, row, adequate = dietary.VALUES.get(stage["code"], {}), {"life_stage": stage["label"]}, []
        for name, (key, times) in columns.items():
            value = values.get(key, {})
            target = value.get("rda") if value.get("rda") is not None else value.get("ai")
            row[name] = None if target is None else round(target * times, 4)
            if target is not None and value.get("rda") is None:
                adequate.append(name)
        rows.append({**row, **(extra(stage) if extra else {}), "adequate_intakes": adequate})
    if not rows:
        raise Refused(f'No life stage matched "{search}". Life stages: '
                      f"{'; '.join(s['label'] for s in dietary.LIFE_STAGES)}.")
    return {"results": rows, "note": "Each value is the RDA, or the Adequate Intake (AI) where it is "
                                     "named in adequate_intakes. null means that none is set."}, {
        "disclaimer": DRI, "citation": "Institute of Medicine DRI tables"}


def dri_macronutrient_reference(args):
    data, meta = dri(args, ENERGY_GIVERS, lambda s: {"fat_percent_of_energy": fat_percent(s)})
    data["note"] += " For energy by life stage use dri_eer_reference_lookup."
    return data, meta


def dri_water_soluble_vitamin_reference(args):
    return dri(args, WATER_SOLUBLE)


def dri_fat_soluble_vitamin_reference(args):
    return dri(args, FAT_SOLUBLE)


def dri_mineral_trace_element_reference(args):
    data, meta = dri(args, MINERALS)
    data["note"] += (
        " Iron: needs are higher on a vegetarian diet, because its iron is absorbed less well. The RDA "
        "assumes girls <14y don't menstruate; increase by ~2.5mg/day if menarche is before 14y. Increase "
        "by ~2.9mg/day (boys) or ~1.1mg/day (girls) during the adolescent growth spurt. Oral "
        "contraceptives may reduce iron requirements in pre-menopausal women; post-menopausal women on "
        "HRT who continue to menstruate may have higher requirements than those not on HRT.")
    return data, meta


def dri_electrolyte_water_reference(args):
    return dri(args, SALTS)


# ── other references and small calculators ──────────────────────────────────

def clinical_reference_ranges(args):
    rows, category = table("clinical_ranges"), args.get("category")
    if category == "intracranial_pressure":
        rows = {category: {"intracranial_pressure_mmHg": rows["intracranial_pressure_mmHg"]}}
    elif category:
        rows = {category: rows["lactate_mmol_l" if category == "lactate" else category]}
    return rows, {"disclaimer": (
        "Reference ranges only, from a hospital dietetics ICU nutrition support guideline. Not a "
        "substitute for institutional lab reference ranges or clinical judgment.")}


def indication_based_energy_protein_reference(args):
    rows, wanted = table("indications"), args.get("indication")
    meta = {"disclaimer": (
        "Reference lookup only, merged from a hospital dietetics guideline ('Part A: Estimation of "
        "Requirements for Adults') and an interns' nutrition requirements compilation, both compiling "
        "ASPEN/ESPEN/WHO/KDIGO/Krause's and other named-source recommendations. Multiple guideline "
        "bodies are shown per indication where a source lists more than one \u2014 they can disagree "
        "with each other; use clinical judgment to select the applicable one for your setting. Not a "
        "substitute for individualized clinical assessment.")}
    if not wanted:
        return {"available_indications": [{"key": r["key"], "label": r["label"]} for r in rows]}, meta
    row = next((r for r in rows if r["key"] == wanted), None)
    if not row:
        raise Refused(f'No entry for indication "{wanted}".')
    return {"indication": row["label"], "guideline_recommendations": row["rows"]}, meta


def nutrition_calculator(args):
    kg, cm, years = args["weight_kg"], args["height_cm"], args["age_years"]
    metres = cm / 100
    bmi = rnd(kg / (metres * metres), 1)
    bmr = 10 * kg + 6.25 * cm - 5 * years + (5 if args["sex"] == "male" else -161)
    factor = {"sedentary": 1.2, "light": 1.375, "moderate": 1.55, "active": 1.725,
              "very_active": 1.9}[args["activity_level"]]
    return {"bmi": bmi, "bmi_category": "underweight" if bmi < 18.5 else "normal" if bmi < 25 else
            "overweight" if bmi < 30 else "obese",
            "bmr_kcal_per_day": rnd(bmr, 0), "tdee_kcal_per_day": rnd(bmr * factor, 0),
            "formula": "Mifflin-St Jeor", "activity_level": args["activity_level"], "disclaimer": (
                "Estimate only. Does not account for illness state, body composition, pregnancy, or "
                "clinical condition (e.g. burns, critical illness) \u2014 use appropriate stress/injury "
                "factors and clinical judgement for patient care decisions.")}, None


def respiratory_quotient_interpreter(args):
    rq = args["rq"]
    if rq > 1:
        nearest, says = "above carbohydrate (1.0)", (
            "RQ > 1: suggests net fat synthesis (lipogenesis), high carbohydrate/glucose intake, or "
            "excessive total caloric intake (overfeeding).")
    elif rq >= 0.92:
        nearest, says = "carbohydrate (1.0)", (
            "Close to 1.0 \u2014 fuel mixture weighted toward carbohydrate oxidation.")
    elif rq >= 0.78:
        nearest, says = "mixed diet (0.85)", (
            "Close to 0.85 \u2014 consistent with a mixed diet (typical resting fuel mixture).")
    elif rq >= 0.72:
        nearest, says = "fat (0.7) / protein (0.82)", (
            "Close to 0.7-0.82 \u2014 fuel mixture weighted toward fat/protein oxidation.")
    elif rq > 0.65:
        nearest, says = "fat (0.7), trending toward ketone production", (
            "Approaching 0.65 \u2014 fuel mixture heavily weighted toward fat oxidation; may reflect "
            "inadequate nutrient/caloric intake.")
    else:
        nearest, says = "ketone production (<=0.65)", (
            "RQ <= 0.65: consistent with ketone production, typically seen with markedly inadequate "
            "nutrient intake (e.g. starvation, severe underfeeding).")
    return {"rq": rq, "closest_reference_value": nearest, "interpretation": says, "note": (
        "RQ has been shown to correlate poorly with percent calories provided/required in hospitalized "
        "patients (McClave et al, 2003) \u2014 use primarily to confirm the measurement is "
        "physiologically plausible rather than to titrate feeding."), "disclaimer": (
        "Estimate only, derived from IOM/DRI published prediction equations. Individual variation may be "
        "wide; measured indirect calorimetry is preferred when available and clinically indicated.")}, None
