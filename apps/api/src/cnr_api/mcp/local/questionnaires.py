"""Published malnutrition screening questionnaires, scored: STRONGkids, PNST, PYMS, STAMP and MUST."""

from cnr_api.mcp.results import known

CHILD = ("Screening/decision-support tool only. All classifications are produced by deterministic rules "
         "from the WHO Child Growth Standards, the NACS User's Guide (edema/MUAC/WHZ), and the cited "
         "published screening instruments. This is not a diagnosis and not a substitute for assessment "
         "and management by a qualified health worker. Referral wording is generic/CMAM-aligned, not the "
         "specific Malawi Ministry of Health protocol \u2014 see TODO(malawi-protocol) notes in tool "
         "output for what must be confirmed/configured locally before real-world use.")
ADULT = ("Screening/decision-support tool only. Classification is produced by deterministic NACS rules "
         "(edema/MUAC/BMI/confirmed weight loss) and, if supplied, the BAPEN MUST score. This is not a "
         "diagnosis and not a substitute for assessment and management by a qualified health worker. "
         "Adult MUAC cut-offs are suggestions, not a WHO standard. Referral wording is "
         "generic/CMAM-aligned, not the specific Malawi Ministry of Health protocol \u2014 see the "
         "todo_malawi_protocol field.")
IN_HOSPITAL = ("Validated primarily in hospitalized pediatric inpatient populations. Interpret with "
               "caution in community or health-centre screening, where anthropometry + NACS "
               "(edema/MUAC/WHZ) classification above is the primary, WHO/NACS-grounded indicator.")


def strongkids(said):
    points = {"clinical_assessment": int(said["clinical_assessment_poor_nutritional_status"]),
              "high_risk_disease": 2 * said["high_risk_disease"],
              "intake_or_losses": int(said["reduced_intake_or_losses"]),
              "weight_loss": int(said["weight_loss_or_poor_gain"])}
    clinical, disease, intake, loss = points.values()
    total = sum(points.values())
    risk = "low" if total == 0 else "medium" if total <= 3 else "high"
    return {"responses": said, "component_scores": points, "total_score": total, "risk_category": risk,
            "explanation": f"Score {total}/5 (clinical assessment {clinical}, high-risk disease "
                           f"{disease}, intake/losses {intake}, weight loss {loss}) -> {risk} risk per "
                           "Hulst et al. 2010 bands (0=low, 1-3=medium, 4-5=high).",
            "source": "Hulst JM, Zwart H, Hop WC, Joosten KFM. Clin Nutr. 2010;29(1):106-111.",
            "age_applicability": "~1 month to 16-18 years (not validated for neonates under 1 month)",
            "validated_context": IN_HOSPITAL}


def pnst(said):
    count = sum(said.values())
    risk = count >= 2
    return {"responses": said, "affirmative_count": count,
            "risk_category": "at_risk" if risk else "not_at_risk",
            "explanation": f"{count}/4 affirmative responses -> "
                           f"{'at risk (refer for full nutrition assessment)' if risk else 'not at risk'}"
                           ", per White et al. 2016 (cutoff: 2 or more affirmative answers).",
            "source": "White M, Lawson K, Ramsey R, et al. JPEN J Parenter Enteral Nutr. "
                      "2016;40(3):392-398.",
            "age_applicability": "hospitalized children, approximately up to 16 years",
            "validated_context": IN_HOSPITAL}


def pyms(said):
    points = {
        "bmi": ("gt_9th_centile", "2nd_to_9th_centile", "lt_2nd_centile").index(said["bmi_band"]),
        "weight_loss": ("none", "uncertain_or_mild", "obvious").index(said["weight_loss_band"]),
        "intake": ("no_change", "decreased_more_than_half", "little_or_none_last_week").index(
            said["intake_band"]),
        "prognosis": ("none_expected", "probable_decrease", "no_or_minimal_intake_expected").index(
            said["prognosis_band"])}
    bmi, loss, intake, prognosis = points.values()
    total = sum(points.values())
    risk = total >= 2
    return {"responses": said, "component_scores": points, "total_score": total,
            "risk_category": "at_risk_refer_for_dietetic_review" if risk else "not_at_risk",
            "explanation": f"Score {total}/8 (BMI {bmi}, weight loss {loss}, intake {intake}, prognosis "
                           f"{prognosis}) -> "
                           f"{'at risk, refer for dietetic review' if risk else 'not at risk'} "
                           "(cutoff: total >= 2, per Gerasimidis et al. 2010).",
            "source": "Gerasimidis K, Keane O, Macleod I, Flynn DM, Wright CM. Br J Nutr. "
                      "2010;104(5):751-756.",
            "age_applicability": "hospitalized children, approximately 1-16 years",
            "validated_context": IN_HOSPITAL,
            "scoring_note": "Uses the primary source's binary referral threshold (total >= 2) rather "
                            "than a 3-tier banding, since published 3-tier bands for this tool are "
                            "inconsistent across secondary sources."}


def stamp(said):
    points = {
        "diagnosis": {"no_nutritional_implications": 0, "possible_nutritional_implications": 2,
                      "definite_nutritional_implications": 3}[said["diagnosis_band"]],
        "intake": {"no_change_good": 0, "recently_decreased_or_poor": 2, "none": 3}[
            said["intake_band"]],
        "centile_gap": {"0_to_1_centile_space": 0, "2_centile_spaces": 1,
                        "3_or_more_centile_spaces_or_below_2nd_weight_centile": 3}[
            said["centile_gap_band"]]}
    diagnosis, intake, gap = points.values()
    total = sum(points.values())
    risk = "low" if total <= 1 else "medium" if total <= 3 else "high"
    return {"responses": said, "component_scores": points, "total_score": total, "risk_category": risk,
            "explanation": f"Score {total}/9 (diagnosis {diagnosis}, intake {intake}, centile gap {gap})"
                           f" -> {risk} risk per McCarthy et al. 2012 bands (0-1=low, 2-3=medium, "
                           ">=4=high).",
            "source": "McCarthy H, Dixon M, Crabtree I, Eaton-Evans MJ, McNulty H. J Hum Nutr Diet. "
                      "2012;25(4):311-318.",
            "age_applicability": "~2 weeks to 16 years (published paediatric form)",
            "validated_context": IN_HOSPITAL}


def must(said):
    points = {"bmi": 0 if said["bmi"] > 20 else 1 if said["bmi"] >= 18.5 else 2,
              "weight_loss": ("lt_5_percent", "5_to_10_percent", "gt_10_percent").index(
                  said["weight_loss_band"]),
              "acute_disease": 2 * said["acute_disease_no_intake_over_5_days"]}
    bmi, loss, acute = points.values()
    total = sum(points.values())
    risk = "high" if total >= 2 else "medium" if total == 1 else "low"
    return {"responses": said, "component_scores": points, "total_score": total, "risk_category": risk,
            "explanation": f"MUST score {total} (BMI {bmi}, weight loss {loss}, acute disease {acute}) "
                           f"-> {risk} risk (0 = low, 1 = medium, >= 2 = high).",
            "source": "BAPEN 'MUST' (Elia 2003); Stratton RJ et al. Br J Nutr. 2004;92(5):799-808.",
            "age_applicability": "adults (18+)"}


def told(score, disclaimer=CHILD):
    return lambda args: (score(known(**args)), {"disclaimer": disclaimer})


TOOLS = {"strongkids_screen": told(strongkids), "pnst_screen": told(pnst), "pyms_screen": told(pyms),
         "stamp_screen": told(stamp), "must_screen": told(must, ADULT)}
