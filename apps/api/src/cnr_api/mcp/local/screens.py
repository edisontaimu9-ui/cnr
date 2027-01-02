"""Whole malnutrition screens: under 5, 5 to 17 years, adults, and pregnant or postpartum women.

They put the other modules together: measurements are checked, classified by NACS and the WHO
standards, questionnaires are scored, and one action follows from fixed rules. Nothing that was not
measured is made up, and an assistant only tells the result; it never changes it.
"""

import math
from datetime import date

from cnr_api.clinical.growth import rnd
from cnr_api.mcp.local import estimates, growth, nacs
from cnr_api.mcp.local import questionnaires as ask
from cnr_api.mcp.results import MISSING, Refused, known
from cnr_api.mcp.results import javascript as js

CHILD_META = {"disclaimer": ask.CHILD, "nacs_disclaimer": nacs.DISCLAIMER}
PREGNANT = ("Screening/decision-support tool only. Classification is produced by deterministic NACS "
            "rules (edema/MUAC/confirmed weight loss). This is not a diagnosis and not a substitute for "
            "assessment and management by a qualified health worker. Referral wording is "
            "generic/CMAM-aligned, not the specific Malawi Ministry of Health protocol \u2014 see the "
            "todo_malawi_protocol field.")
SCHOOL = ("Screening/decision-support tool only. Classifications are produced by deterministic rules: "
          "BMI-for-age from the WHO 2007 reference (Malawi MoH 'Eat Well to Live Well' 2021, Annex 2, "
          "via the Chakudya API; in-process WHO 2007 LMS fallback), and edema/age-banded MUAC from the "
          "NACS User's Guide. This is not a diagnosis and not a substitute for assessment and "
          "management by a qualified health worker. Referral wording is generic/CMAM-aligned, not the "
          "specific Malawi Ministry of Health protocol \u2014 see the todo_malawi_protocol field.")
PROTOTYPE = ("This is a screening/decision-support prototype, not a diagnostic device. All findings "
             "should be confirmed and acted on by a qualified health worker.")
TO_MEASURE = ("Not enough measurements to classify nutritional status. Measure MUAC, check for "
              "bilateral pitting oedema, and record weight and height, then screen again.")
NO_ANSWERS = "Not administered: no responses were provided."


# ── what the screens share ──────────────────────────────────────────────────

def days_between(born, seen):
    made = []
    for name, text in (("date_of_birth", born), ("assessment_date", seen)):
        try:
            made.append(date.fromisoformat(text))
        except ValueError:
            raise Refused(f'{name} "{text}" is not a valid ISO date (YYYY-MM-DD).') from None
    days = (made[1] - made[0]).days
    if days < 0:
        raise Refused("assessment_date is before date_of_birth.")
    return days


def age(args):
    """(days, months, where that came from)"""
    days, months, years, born = (args.get(k) for k in ("age_days", "age_months", "age_years",
                                                       "date_of_birth"))
    if days is not None:
        return days, days / growth.DAYS, "age_days"
    if months is not None:
        return months * growth.DAYS, months, "age_months"
    if years is not None:
        return years * 365.25, years * 12, "age_years"
    if born is None:
        raise Refused("Provide one of: age_days, age_months, age_years, or date_of_birth (with "
                      "assessment_date).")
    if args.get("assessment_date") is None:
        raise Refused("assessment_date is required alongside date_of_birth (the date of this screening "
                      "encounter).")
    days = days_between(born, args["assessment_date"])
    return days, days / growth.DAYS, "date_of_birth"


def issue(field, name, detail):
    return {"field": field, "issue": name, "detail": detail}


def implausible(measures, limits):
    return [issue(name, "implausible_value",
                  f"{name} = {js(measures[name])} is outside the plausible data-entry range ({low}-"
                  f"{high}). Check for a unit or transcription error before using this value.")
            for name, (low, high) in limits.items()
            if measures.get(name) is not None and not low <= measures[name] <= high]


def body_mass(kg, cm):
    metres = cm / 100
    return kg / (metres * metres)  # never rounded first: that can flip a borderline result


def flag(name, detail):
    return {"flag": name, "detail": detail}


def found_words(indicator):
    return (f"{indicator['indicator']} = {indicator['value']} -> {indicator['classification']} "
            f"({indicator['cutoffApplied']}).")


def quality_flags(issues):
    return [flag(f"data_quality:{i['issue']}", i["detail"]) for i in issues]


def nacs_flags(result):
    return [flag(f"nacs_{i['indicator']}:{i['classification']}", found_words(i))
            for i in (result or {"indicators": []})["indicators"] if i["classification"] != "normal"]


def missing_flags(names):
    return [flag(f"missing_measurement:{name}",
                 f"{name} was not provided \u2014 not invented or substituted.") for name in names]


def above_normal(result):
    return any(i["classification"] in ("overweight", "obesity")
               for i in (result or {"indicators": []})["indicators"])


def closing(urgency, action, protocol):
    return {"recommended_action": {"urgency": urgency, "action": action},
            "referral": {"pathway": action, "todo_malawi_protocol": (
                f"TODO: replace with the current Malawi Ministry of Health {protocol} Not present in "
                "this repository, so not invented here.")}}


def lacking(bmi, kg, cm, args, *names):
    """What was not measured, where BMI can stand for weight and height."""
    missing = []
    if bmi is None:
        missing.append("weight_kg + height_cm (or bmi)" if kg is None and cm is None else
                       "weight_kg" if kg is None else "height_cm")
    return missing + [name for name in names if args.get(name) is None]


def generic_wording(rest):
    return ("Referral pathway wording is generic/CMAM-aligned; it must be replaced with the current "
            f"Malawi Ministry of Health {rest}")


# ── under 5 ─────────────────────────────────────────────────────────────────

UNDER_5_LIMITS = {"weight_kg": (0.3, 40), "length_or_height_cm": (25, 130), "muac_mm": (40, 300)}
Z_LIMITS = {"weight_for_age": (-6, 5), "height_for_age": (-6, 6), "weight_for_length": (-5, 5),
            "weight_for_height": (-5, 5)}
TOO_YOUNG = ("MUAC/WHZ were not passed to the NACS classification because this child is under 6 months, "
             "and the NACS MUAC/WHZ cutoffs are documented as applicable to 6-59 months.")


def unavailable(reason):
    return {"available": False, "reason_unavailable": reason}


def who_indicator(standard, sex, value, shown, **key):
    try:
        found = growth.who(standard, sex, value, **key)
    except Refused as reason:
        return unavailable(str(reason))
    return {"available": True, "raw_value": shown,
            **{k: found[k] for k in ("z_score", "percentile", "classification", "source_range")}}


def put_right(size, method, months):
    """(length or height as the standard wants it, what was done to it or None)"""
    if months < 24 and method == "standing_height":
        made = size + 0.7
        return made, (f"Child is under 24 months; measured standing ({js(size)}cm) \u2014 added 0.7cm "
                      f"per WHO convention to estimate recumbent length ({js(made)}cm).")
    if months >= 24 and method == "recumbent_length":
        made = size - 0.7
        return made, (f"Child is 24 months or older; measured lying down ({js(size)}cm) \u2014 "
                      "subtracted 0.7cm per WHO convention to estimate standing height "
                      f"({js(made)}cm).")
    return size, None


def under_5_nacs(args, months, for_size):
    """(the NACS classification or None, why something was left out or None)"""
    arm, whz = args.get("muac_mm"), for_size.get("z_score")
    young = months < 6 and (arm is not None or whz is not None)
    used = {"edema": args.get("edema")} | ({"muac_mm": arm, "whz": whz} if months >= 6 else {})
    if all(value is None for value in used.values()):
        return None, (f"{TOO_YOUNG} No edema was provided either, so no NACS classification could be "
                      "computed." if young else "No edema, MUAC, or WHZ available to classify.")
    return nacs.under_5(used), f"{TOO_YOUNG} Only edema (if provided) was used." if young else None


def assess_under_5(args):
    sex, kg, size = args["sex"], args.get("weight_kg"), args.get("length_or_height_cm")
    days, months, source = age(args)
    if days >= 60 * growth.DAYS:
        raise Refused(f"Age ({rnd(months, 0):.0f} months) is outside the 0-59 month scope of this "
                      "module. For ages 5-17 years use school_age_integrated_screen; for adults (18+) "
                      "use adult_integrated_screen (pregnant/postpartum women: "
                      "pregnant_postpartum_integrated_screen).")
    issues = implausible(args, UNDER_5_LIMITS)
    method = args.get("measurement_method")
    cm, adjusted = (None, None) if size is None else put_right(size, method, months)
    both = "weight_kg and/or length_or_height_cm not provided"
    standard = None if kg is None or cm is None else (
        "weight_for_length" if months < 24 else "weight_for_height")
    by_age = (unavailable("weight_kg not provided") if kg is None else
              who_indicator("weight_for_age", sex, kg, kg, days=days))
    tall = (unavailable("length_or_height_cm not provided") if cm is None else
            who_indicator("height_for_age", sex, cm, cm, days=days))
    for_size, mass = unavailable(both), unavailable(both)
    if standard:
        for_size = who_indicator(standard, sex, kg, kg, size=cm)
        bmi = body_mass(kg, cm)
        mass = who_indicator("bmi_for_age_0_5y", sex, bmi, rnd(bmi, 1), days=days)
    for name, found in (("weight_for_age", by_age), ("height_for_age", tall), (standard, for_size)):
        if found["available"]:
            low, high = Z_LIMITS[name]
            if not low <= found["z_score"] <= high:
                issues.append(issue(name, "implausible_zscore", (
                    f"{name} z-score of {js(found['z_score'])} is outside the WHO/SMART plausibility "
                    f"range ({low} to {high}) and likely reflects a measurement or data-entry error "
                    "rather than a true value. Re-measure before using this indicator.")))
    classified, skipped = under_5_nacs(args, months, for_size)
    return {
        "age_days": rnd(days, 1), "age_months": rnd(months, 1), "age_source": source,
        "age_in_scope": True, "sex": sex,
        "measurements": {"weight_kg": kg, "length_or_height_cm": size,
                         "measurement_method_provided": method, "muac_mm": args.get("muac_mm"),
                         "edema": args.get("edema")},
        "measurement_adjustment": {"applied": adjusted is not None, "detail": adjusted},
        "indicators": {"weight_for_age": by_age, "height_for_age": tall,
                       "weight_for_length_or_height": {**for_size, "standard_used": standard},
                       "bmi_for_age": mass},
        "nacs_classification": classified, "nacs_classification_skipped_reason": skipped,
        "data_quality_flags": issues,
        "missing_measurements": [name for name in ("weight_kg", "length_or_height_cm", "muac_mm",
                                                   "edema") if args.get(name) is None]}


def under5_anthropometric_assessment(args):
    return assess_under_5(args), {"disclaimer": ask.CHILD}


def under_5_questionnaires(args, months):
    """({name: result or None}, those given, those left out and why)"""
    results, given, skipped = {}, [], []
    for name, score in (("strongkids", ask.strongkids), ("pnst", ask.pnst), ("pyms", ask.pyms),
                        ("stamp", ask.stamp)):
        results[name] = None
        if months < 12:
            reason = ("Not administered: children under 12 months are screened using anthropometry + "
                      "NACS only (see strongkids note)." if name != "strongkids" else
                      "Not administered: children under 12 months are screened using anthropometry + "
                      "NACS (edema/MUAC/WHZ) only in this module's design, rather than a "
                      "hospital-validated questionnaire not specifically validated for young infants in "
                      "this age band.")
        elif args.get(name):
            results[name] = score(args[name])
            given.append(name)
            continue
        else:
            reason = NO_ANSWERS
        skipped.append({"tool": name, "reason": reason})
    return results, given, skipped


def under_5_action(edema, status, indicators, risky):
    def says(name, *words):
        return indicators[name].get("classification") in words

    if edema or status == "severe":
        return "urgent", ("Urgent referral to a qualified health worker for assessment and management of "
                          "suspected severe acute malnutrition (SAM), per national CMAM protocol \u2014 "
                          "same day if possible.")
    if status == "moderate" or says("weight_for_length_or_height", "wasted", "severely wasted"):
        return "priority", ("Refer for supplementary feeding / dietetic assessment for suspected "
                            "moderate acute malnutrition (MAM).")
    if risky:
        return "priority", ("Anthropometry does not currently indicate acute malnutrition, but screening "
                            "indicates nutrition risk \u2014 refer for further dietetic assessment.")
    if (says("height_for_age", "stunted", "severely stunted")
            or says("weight_for_age", "underweight", "severely underweight")):
        return "routine", ("No acute malnutrition identified, but growth faltering (stunting and/or "
                           "underweight) was noted \u2014 nutrition counselling and routine "
                           "growth-monitoring follow-up recommended.")
    return "routine", ("No malnutrition risk identified on this screening \u2014 continue routine growth "
                       "monitoring per the national schedule.")


def under5_integrated_screen(args):
    context = args.get("measurement_context") or "community"
    child = assess_under_5(args)
    months, indicators, classified = (child[k] for k in ("age_months", "indicators",
                                                         "nacs_classification"))
    results, given, skipped = under_5_questionnaires(args, months)
    limits = [PROTOTYPE, generic_wording(
        "CMAM/NACS protocol (facility names, follow-up intervals, commodity guidance) before real-world "
        "deployment \u2014 see referral.todo_malawi_protocol.")]
    if months < 12:
        limits.append("Screening questionnaires (STRONGkids/PNST/PYMS/STAMP) were not administered for "
                      "this child (under 12 months) by design; nutrition risk for this age is based on "
                      "anthropometry + NACS classification only.")
    if context != "hospital" and given:
        limits.append("STRONGkids/PNST/PYMS/STAMP were derived and validated in hospitalized paediatric "
                      f"inpatient populations, not {context.replace('_', ' ', 1)} screening \u2014 "
                      "interpret their result as supportive, not primary, evidence in this context.")

    flags = quality_flags(child["data_quality_flags"])
    for name, found in indicators.items():
        word = found.get("classification", "normal")
        if word != "normal":
            flags.append(flag(f"{name}:{word.replace(' ', '_')}",
                              f'{name} classified as "{word}" (z={js(found["z_score"])}).'))
    flags += nacs_flags(classified) + missing_flags(child["missing_measurements"])
    risks = {name: result["risk_category"] not in ("low", "not_at_risk")
             for name, result in results.items() if result}
    for name in (name for name, risky in risks.items() if risky):
        level = results[name]["risk_category"] if name in ("strongkids", "stamp") else "at_risk"
        flags.append(flag(f"screening_risk:{name}:{level}", f"{name} flagged nutrition risk."))
    risky, differ = any(risks.values()), len(set(risks.values())) > 1
    if differ:
        flags.append(flag("screening_tool_disagreement", "Administered screening tools did not agree on "
                          "nutrition risk \u2014 see the individual tool results rather than relying on "
                          "a single summary."))
        limits.append("Screening tools disagreed on nutrition risk for this child; report all individual "
                      "tool results, not a single collapsed verdict.")

    status = (classified["overallAcuteMalnutritionClassification"] if classified else
              "not_classified_insufficient_data")
    urgency, action = under_5_action(args.get("edema"), status, indicators, risky)
    said = [f"Child: {js(months)} months old, {args['sex']}."]
    size = indicators["weight_for_length_or_height"]
    if size["available"]:
        said.append(f"{size['standard_used']} z-score = {js(size['z_score'])} "
                    f"({size['classification']}).")
    if classified:
        said += [found_words(i) for i in classified["indicators"]]
        said.append(f"Overall NACS acute-malnutrition classification: {status}.")
    else:
        said.append("NACS classification not computed: "
                    f"{child['nacs_classification_skipped_reason']}")
    said += [result["explanation"] for result in results.values() if result]
    said.append(f"Recommended action ({urgency}): {action}")
    return {
        "status": "success",
        "child": {"sex": args["sex"], **{k: child[k] for k in ("age_days", "age_months",
                                                               "age_source")}},
        "measurement_context": context,
        "measurement_quality": {k: child[k] for k in ("data_quality_flags", "missing_measurements",
                                                      "measurement_adjustment")},
        "anthropometry": indicators, "nacs_classification": classified,
        "nacs_classification_skipped_reason": child["nacs_classification_skipped_reason"],
        "screening": {"tools_administered": given, "tools_skipped": skipped, **results,
                      "disagreement_noted": differ},
        "risk": {"anthropometric_malnutrition_status": status, "screening_risk_summary": (
            "not_administered" if not risks else "risk_flagged_by_at_least_one_tool" if risky else
            "no_risk_flagged")},
        "clinical_flags": flags,
        **closing(urgency, action, "CMAM/NACS referral protocol (specific facility types \u2014 e.g. "
                  "outpatient therapeutic program vs. inpatient stabilization centre \u2014 plus "
                  "follow-up intervals and commodity guidance)."),
        "explanation": " ".join(said), "limitations": limits}, CHILD_META


# ── pregnant or postpartum ──────────────────────────────────────────────────

def pregnant_postpartum_integrated_screen(args):
    classified = nacs.pregnant(args)
    status = classified["overallMalnutritionClassification"]
    urgency, action = {
        "severe": ("urgent", ("Urgent referral to a qualified health worker for assessment and management "
                             "of suspected severe acute malnutrition in this pregnant/postpartum woman, "
                             "per national CMAM protocol \u2014 same day if possible.")),
        "moderate": ("priority", ("Refer for supplementary feeding / nutrition counselling for suspected "
                                 "moderate acute malnutrition.")),
        "normal": ("routine", ("No acute malnutrition identified on this screening \u2014 continue "
                              "routine antenatal/postnatal nutrition counselling.")),
    }[status]
    missing = [n for n in ("edema", "muac_mm", nacs.LOSS) if args.get(n) is None]
    said = [found_words(i) for i in classified["indicators"]]
    said += [f"Overall NACS classification: {status}.", f"Recommended action ({urgency}): {action}"]
    return {
        "status": "success", "classification": classified,
        "clinical_flags": nacs_flags(classified) + missing_flags(missing),
        **closing(urgency, action, "CMAM/NACS referral protocol for pregnant/postpartum women."),
        "explanation": " ".join(said),
        "limitations": [
            PROTOTYPE, ("WHO has not established a single standard MUAC cutoff for this population; "
            "confirm which moderate_muac_upper_mm (220 or 230mm) your program uses."),
            generic_wording("CMAM/NACS protocol before real-world deployment.")]}, {
                "disclaimer": PREGNANT, "nacs_disclaimer": nacs.DISCLAIMER}


# ── 5 to 17 years ───────────────────────────────────────────────────────────

SCHOOL_LIMITS = {"weight_kg": (5, 200), "height_cm": (60, 220), "muac_mm": (80, 450), "bmi": (5, 60)}
SEVERITY = {"severe thinness": "severe", "thinness": "moderate", "normal": "normal",
            "overweight": "overweight", "obesity": "obesity"}
STATUS = {"severely thin": "severe thinness", "thin": "thinness", "normal": "normal",
          "overweight": "overweight", "obese": "obesity"}


def school_age_start(args):
    """(age in days, months, where it came from, BMI or None). Refuses who the screen is not for."""
    if args.get("pregnant_or_postpartum"):
        raise Refused("BMI-for-age does not apply to a pregnant or postpartum adolescent. Use "
                      "pregnant_postpartum_integrated_screen instead.")
    days, months, source = age(args)
    if months < 60:
        raise Refused(f"Age ({rnd(months, 0):.0f} months) is below the 5-year lower bound of this "
                      "module. Use under5_integrated_screen for children 0-59 months.")
    if months >= 216:
        raise Refused(f"Age ({js(rnd(months / 12, 1))} years) is outside the 5-17 year scope of this "
                      "module (NACS classifies 18+ as adults). Use adult_integrated_screen.")
    measured = args.get("weight_kg") is not None and args.get("height_cm") is not None
    return days, months, source, (body_mass(args["weight_kg"], args["height_cm"]) if measured else
                                  args.get("bmi"))


def school_age_question(args):
    """What to ask /bmi-for-age/classify, or None when there is nothing to ask."""
    _, months, _, bmi = school_age_start(args)
    if bmi is None or math.floor(months) < 61:
        return None
    sizes = {k: args.get(k) for k in ("weight_kg", "height_cm")}
    return {"sex": growth.SEX[args["sex"]], "age_months": math.floor(months),
            **({"bmi": bmi} if None in sizes.values() else sizes)}


def bmi_for_age(sex, days, months, bmi, said, problem):
    """The classification by the API's answer, or by our own sum when it could not be had."""
    if bmi is None:
        return unavailable("weight_kg + height_cm (or bmi) not provided")
    if math.floor(months) < 61:
        return unavailable("BMI-for-age reference covers 61-228 completed months (5y 1m to 19y 0m); this "
                           f"child is {math.floor(months)} completed months. Edema/MUAC classification "
                           "still applies.")
    own, failed = {}, None
    try:
        own = growth.who("bmi_for_age_5_19y", sex, bmi, days=days)
    except Refused as reason:
        failed = str(reason)
    ours, theirs = STATUS.get(own.get("classification")), (said or {}).get("status")
    status = theirs or ours
    if not status:
        return {**unavailable(f"BMI-for-age could not be classified: API error ({problem}) and local WHO "
                              f"2007 calculation failed ({failed})."), "api_error": problem}
    return known(
        available=True, bmi=rnd(bmi, 1), status=status, severity=SEVERITY[status],
        z_score=own.get("z_score", MISSING), percentile=own.get("percentile", MISSING),
        source="chakudya_api_bmi_for_age" if theirs else "local_who2007_lms",
        reference=(said.get("source") or "WHO 2007 BMI-for-age, Malawi MoH Eat Well to Live Well (2021), "
                                         "Annex 2") if theirs else
        "WHO Reference 2007 BMI-for-age (in-process LMS calculation; Chakudya API unavailable)",
        cutoffs=said.get("cutoffs", MISSING) if theirs else MISSING,
        sources_agree=theirs == ours if theirs and ours else None,
        api_error=MISSING if theirs else problem)


def school_age_nacs(args, months, mass):
    found = []
    if args.get("edema") is not None or args.get("muac_mm") is not None:
        found = nacs.age_5_to_17({"age_years": months / 12, "edema": args.get("edema"),
                                  "muac_mm": args.get("muac_mm")})["indicators"]
    if mass["available"]:
        by = ("Chakudya API /bmi-for-age/classify" if mass["source"].startswith("chakudya") else
              "local WHO 2007 LMS fallback")
        z = f" (z={js(mass['z_score'])})" if "z_score" in mass else ""
        found = [*found, nacs.indicator(
            "bmi_for_age", f"{js(mass['bmi'])} kg/m2{z} -> {mass['status']}", mass["severity"],
            "severe thinness < -3SD (severe), thinness < -2SD (moderate), normal -2SD to +1SD, "
            f"overweight > +1SD, obesity > +2SD [{by}]")]
    if not found:
        return None
    return {"ageGroup": "5-17 years", "indicators": found,
            "overallMalnutritionClassification": nacs.worst(found), "note": f"{nacs.NOT_LISTED}."}


def school_age_action(edema, status, risky, heavy):
    if edema or status == "severe":
        return "urgent", ("Urgent referral to a qualified health worker for assessment and management of "
                          "suspected severe acute malnutrition (SAM), per national protocol \u2014 same "
                          "day if possible.")
    if status == "moderate":
        return "priority", ("Refer for nutrition assessment and supplementary feeding / nutrition "
                            "counselling for suspected moderate acute malnutrition.")
    if risky:
        return "priority", ("Anthropometry does not currently indicate acute malnutrition, but screening "
                            "indicates nutrition risk \u2014 refer for further dietetic assessment.")
    if status.startswith("not_"):
        return "routine", TO_MEASURE
    if heavy:
        return "routine", ("No acute malnutrition identified, but BMI-for-age is above the normal range "
                           "(overweight/obesity) \u2014 nutrition and physical-activity counselling and "
                           "routine growth monitoring.")
    return "routine", ("No acute malnutrition identified on this screening \u2014 continue routine growth "
                       "monitoring and school/community nutrition follow-up.")


def school_age_limits(context, months, mass, kids):
    limits = [
        PROTOTYPE, generic_wording("protocol (facility names, follow-up intervals, commodity guidance) "
                                   "before real-world deployment \u2014 see "
                                   "referral.todo_malawi_protocol."),
        ("Height-for-age (stunting) and weight-for-age are not computed for 5-19 years: no WHO 2007 "
        "reference for those indicators is loaded in this server. Only BMI-for-age, MUAC and oedema are "
        "assessed."),
        "A single measurement is not a substitute for growth trajectory over time."]
    if mass.get("source") == "local_who2007_lms":
        limits.append("BMI-for-age was classified by the in-process WHO 2007 calculation because the "
                      f"Chakudya API call failed ({mass['api_error']}).")
    if mass.get("sources_agree") is False:
        limits.append("The Chakudya API table and the in-process WHO 2007 calculation gave different "
                      "BMI-for-age categories (a borderline value \u2014 the table's cut-offs are "
                      "printed to 1 decimal). The API category was used; consider re-measuring.")
    if months < 61:
        limits.append("BMI-for-age reference starts at 5y 1m (61 months); re-screen BMI-for-age after "
                      "that age.")
    if kids and context != "hospital":
        limits.append("STRONGkids was derived and validated in hospitalized paediatric inpatients, not "
                      f"{context.replace('_', ' ', 1)} screening \u2014 interpret its result as "
                      "supportive, not primary, evidence in this context.")
    return limits


def school_age(args, said, problem):
    """The screen, with the API's answer on BMI-for-age, or why there is none."""
    context = args.get("measurement_context") or "community"
    days, months, source, bmi = school_age_start(args)
    kg, cm = args.get("weight_kg"), args.get("height_cm")
    issues = implausible({**args, "bmi": None}, SCHOOL_LIMITS)
    if None not in (kg, cm, args.get("bmi")):
        issues.append(issue("bmi", "ignored", "bmi was ignored because weight_kg and height_cm were both "
                                              "provided; BMI was calculated from those instead."))
    issues += implausible({"bmi": bmi}, SCHOOL_LIMITS)
    missing = lacking(bmi, kg, cm, args, "muac_mm", "edema")
    mass = bmi_for_age(args["sex"], days, months, bmi, said, problem)
    if not -5 <= mass.get("z_score", 0) <= 5:
        issues.append(issue("bmi_for_age", "implausible_z_score", (
            f"BMI-for-age z-score {js(mass['z_score'])} is outside the WHO plausibility range (-5 to "
            "+5); re-measure and check units before acting on it.")))
    classified = school_age_nacs(args, months, mass)
    skipped = None if classified else ("No classifiable measurement was provided (need MUAC, oedema "
                                       "present, or weight + height / BMI).")
    kids = ask.strongkids(args["strongkids"]) if args.get("strongkids") else None
    risky = bool(kids) and kids["risk_category"] != "low"

    flags = quality_flags(issues) + nacs_flags(classified)
    if mass.get("sources_agree") is False:
        flags.append(flag("bmi_for_age_source_disagreement", "Chakudya API table and local WHO 2007 "
                          "calculation gave different BMI-for-age categories; API category used."))
    flags += missing_flags(missing)
    if risky:
        flags.append(flag(f"screening_risk:strongkids:{kids['risk_category']}",
                          "strongkids flagged nutrition risk."))
    status = (classified["overallMalnutritionClassification"] if classified else
              "not_classified_insufficient_data")
    urgency, action = school_age_action(args.get("edema"), status, risky, above_normal(classified))

    words = [(f"Child: {js(rnd(months / 12, 1))} years ({math.floor(months)} completed months), "
             f"{args['sex']}.")]
    if mass["available"]:
        z = f", z={js(mass['z_score'])}" if "z_score" in mass else ""
        by = "Chakudya API" if mass["source"].startswith("chakudya") else "local WHO 2007 fallback"
        words.append(f"BMI-for-age: {js(mass['bmi'])} kg/m2{z} -> {mass['status']} ({by}).")
    else:
        words.append(f"BMI-for-age not computed: {mass['reason_unavailable']}")
    if classified:
        words += [found_words(i) for i in classified["indicators"] if i["indicator"] != "bmi_for_age"]
        words.append(f"Overall NACS acute-malnutrition classification: {status}.")
    else:
        words.append(f"NACS classification not computed: {skipped}")
    words += [kids["explanation"]] if kids else []
    words.append(f"Recommended action ({urgency}): {action}")
    return {
        "status": "success",
        "child": {"sex": args["sex"], "age_days": rnd(days, 1), "age_months": rnd(months, 1),
                  "age_years": rnd(months / 12, 1), "age_source": source},
        "measurement_context": context,
        "measurement_quality": {"data_quality_flags": issues, "missing_measurements": missing},
        "anthropometry": {"bmi_for_age": mass}, "nacs_classification": classified,
        "nacs_classification_skipped_reason": skipped,
        "screening": {
            "tools_administered": ["strongkids"] if kids else [],
            "tools_skipped": ([] if kids else [{"tool": "strongkids", "reason": NO_ANSWERS}]) + [
                {"tool": "pnst/pyms/stamp", "reason": (
                    "Not part of this integrated screen; call pnst_screen, pyms_screen or stamp_screen "
                    "directly if needed (validated up to ~16 years, hospital inpatients).")}],
            "strongkids": kids},
        "risk": {"anthropometric_malnutrition_status": status, "screening_risk_summary": (
            "not_administered" if not kids else "risk_flagged_by_at_least_one_tool" if risky else
            "no_risk_flagged")},
        "clinical_flags": flags,
        **closing(urgency, action, "referral protocol for school-age children and adolescents (specific "
                                   "facility types, follow-up intervals, commodity guidance)."),
        "explanation": " ".join(words),
        "limitations": school_age_limits(context, months, mass, kids)}, {
            "disclaimer": SCHOOL, "nacs_disclaimer": nacs.DISCLAIMER}


# ── adults ──────────────────────────────────────────────────────────────────

ADULT_LIMITS = {"weight_kg": (20, 300), "height_cm": (100, 230), "muac_mm": (100, 500),
                "bmi": (8, 80)}
FROM = {"ulna_length": "ulna length", "knee_height": "knee height"}


def adult_height(args, years):
    """(height or None, where it came from, its error or None, what to say about it)"""
    ulna, knee, race = (args.get(k) for k in ("ulna_length_cm", "knee_height_cm", "race"))
    if args.get("height_cm") is not None:
        return args["height_cm"], "measured", None, [] if ulna is None and knee is None else [issue(
            "height_cm", "ignored", "ulna_length_cm / knee_height_cm were ignored because a measured "
                                    "height_cm was provided.")]
    issues = []

    def unused(field, detail):
        issues.append(issue(field, "height_estimate_unavailable", detail))

    if ulna is not None:
        try:
            found = estimates.height_from_ulna(args["sex"], years, ulna)
        except Refused as reason:
            unused("ulna_length_cm", str(reason))
        else:
            if not found["doubt"]:
                return found["cm"], "ulna_length", None, issues
            unused("ulna_length_cm",
                   f"Height was NOT estimated from this ulna length: {found['doubt']}")
    if knee is not None and race is None:
        unused("knee_height_cm", "knee_height_cm was not used because race is required by the Lee & "
                                 "Nieman equations and was not provided.")
    elif knee is not None:
        try:
            found = estimates.height_from_knee(race, args["sex"], years, knee)
            return found["cm"], "knee_height", found["error"], issues
        except Refused as reason:
            unused("knee_height_cm", str(reason))
    return None, None, None, issues


def weight_candidates(args, years):
    """(the weights that the equations give, the most precise first; why others were not used)"""
    arm, calf, knee, race = (args.get(k) for k in ("muac_mm", "calf_circumference_cm",
                                                   "knee_height_cm", "race"))
    if arm is None:
        return [], ["arm circumference (muac_mm) is required for every weight equation"]
    made, reasons, arm = [], [], arm / 10
    if calf is not None and years < 65:
        reasons.append("the calf-circumference equations are for people 65 and older")
    try:
        if calf is not None and years >= 65:
            made += [("estimated_65plus", e["estimated_weight_kg"], e["see_kg"], e["formula"])
                     for e in estimates.weight_from_65(args["sex"], {
                         "muac": arm, "cc": calf, "ssf": args.get("subscapular_skinfold_mm"),
                         "kh": knee})]
        if knee is not None and race is None:
            reasons.append("knee_height_cm was not used for weight because race is required by the Lee & "
                           "Nieman equations and was not provided")
        elif knee is not None:
            e = estimates.weight_from_knee_and_arm(args["sex"], race, years, knee, arm)
            made.append(("estimated_knee_height_mac", e["kg"], e["see"], e["formula"]))
    except Refused as reason:
        reasons.append(str(reason))
    return sorted(made, key=lambda m: m[2]), reasons


def adult_weight(args, years):
    """({kg, source, and for an estimate its error and equations}, what to say about it)"""
    kg = args.get("weight_kg")
    if kg is not None:
        extra = args.get("calf_circumference_cm"), args.get("subscapular_skinfold_mm")
        return {"kg": kg, "source": "measured"}, [] if extra == (None, None) else [issue(
            "weight_kg", "ignored", "calf_circumference_cm / subscapular_skinfold_mm were ignored "
                                    "because a measured weight_kg was provided.")]
    nothing = {"kg": None, "source": None}
    if not args.get("estimate_weight_if_missing"):
        return nothing, []
    made, reasons = weight_candidates(args, years)
    if not made:
        why = "; ".join(reasons) or ("not enough measurements (65+: arm + calf; any adult up to 80: arm "
                                     "+ knee height + race)")
        return nothing, [issue("weight_kg", "weight_estimate_unavailable",
                               f"Weight could not be estimated: {why}.")]
    source, kg, see, formula = made[0]
    low, high = ADULT_LIMITS["weight_kg"]
    if not low <= kg <= high:
        return nothing, [issue("weight_kg", "weight_estimate_unavailable", (
            f"The estimated weight ({js(rnd(kg, 1))} kg) is outside the plausible range ({low}-{high}); "
            "it was not used. Check the circumference measurements and units."))]
    return {"kg": kg, "source": source, "error": see, "estimate": {
        "formula": formula, "see_kg": see, "alternatives": [
            {"estimated_weight_kg": k, "see_kg": s, "formula": f} for _, k, s, f in made[1:]]}}, []


def bmi_range(weight, cm, error):
    """What BMI could be, given the published errors of what was estimated. None if nothing was."""
    off = weight.get("error")
    if weight["kg"] is None or cm is None or (off is None and error is None):
        return None
    off, error = off or 0, error or 0
    return (max(weight["kg"] - off, 0.1) / ((cm + error) / 100) ** 2,
            (weight["kg"] + off) / ((cm - error) / 100) ** 2)


def adult_action(status, must, heavy):
    if status == "severe":
        return "urgent", ("Urgent referral to a qualified health worker for assessment and management of "
                          "suspected severe acute malnutrition in this adult, per national protocol "
                          "\u2014 same day if possible.")
    if status == "moderate":
        return "priority", ("Refer for nutrition assessment and supplementary feeding / nutrition "
                            "counselling for suspected moderate acute malnutrition.")
    if must and must["risk_category"] != "low":
        return "priority", ("Anthropometry does not currently indicate acute malnutrition, but MUST "
                            f"indicates {must['risk_category']} nutrition risk \u2014 refer for further "
                            "dietetic assessment.")
    if status.startswith("not_"):
        return "routine", TO_MEASURE
    if heavy:
        return "routine", ("No acute malnutrition identified, but BMI is above the normal range "
                           "(overweight/obesity) \u2014 nutrition and physical-activity counselling and "
                           "routine follow-up.")
    return "routine", ("No acute malnutrition identified on this screening \u2014 continue routine "
                       "nutrition counselling and follow-up.")


def adult_limits(context, years, weight, height, spread, must):
    cm, source, error = height
    limits = [
        PROTOTYPE, ("NACS adult MUAC cut-offs are suggestions based on current practice, not a WHO "
        "standard, and the cut-offs are not adjusted for age, sex, or oedema-free weight."),
        generic_wording("protocol before real-world deployment \u2014 see "
                        "referral.todo_malawi_protocol.")]
    if source in FROM:
        limits.append(
            f"Height ({rnd(cm, 0):.0f} cm) was ESTIMATED from {FROM[source]}, not measured. BMI, the "
            "NACS BMI classification and the MUST BMI score all inherit that uncertainty; MUAC, oedema "
            "and weight-loss findings do not depend on height." + (
                " The ulna table publishes no error figure." if source == "ulna_length" else
                f" The equation's published error is +/-{js(error)} cm."))
    if "error" in weight:
        which = ("65+ equations" if weight["source"] == "estimated_65plus" else
                 "race-specific knee-height and arm-circumference equation")
        limits.append(
            f"Weight ({js(rnd(weight['kg'], 1))} kg) was ESTIMATED (Lee & Nieman, {which}), not measured. "
            f"The equation's standard error is +/-{js(weight['error'])} kg, which is large relative to "
            "the BMI cut-offs. BMI, the NACS BMI classification and the MUST BMI score all inherit that "
            "uncertainty; MUAC, oedema and weight-loss findings do not depend on weight. Weigh the "
            "person as soon as a scale is available.")
    if spread:
        limits.append("Allowing for the published error of the estimated input(s), BMI could be anywhere "
                      f"from {js(rnd(spread[0], 1))} to {js(rnd(spread[1], 1))}.")
    if years >= 65:
        limits.append("Person is 65+ years: NACS adult BMI/MUAC cut-offs are not age-adjusted and can "
                      "under-detect malnutrition in older adults. GLIM (glim_malnutrition_diagnosis) uses "
                      "higher BMI thresholds from 70 years; consider it alongside this screen.")
    if years < 19:
        limits.append("Age 18 to under 19: NACS adult cut-offs are applied (NACS groups 18+ as adults). "
                      "bmi_for_age_classify (WHO 2007, to 19 years) can be used as a cross-check.")
    if must and context == "nutrition_rehabilitation":
        limits.append("MUST is a general adult screening tool; in a nutrition rehabilitation setting "
                      "treat anthropometric classification as primary.")
    return limits


def estimate_flags(weight, height, spread):
    cm, source, _ = height
    flags = []
    if source in FROM:
        flags.append(flag("bmi_from_estimated_height", f"Height estimated from {FROM[source]} "
                          f"({rnd(cm, 0):.0f} cm) \u2014 BMI-based findings are estimates."))
    if "error" in weight:
        flags.append(flag("bmi_from_estimated_weight", f"Weight estimated ({js(rnd(weight['kg'], 1))} kg, "
                          f"standard error +/-{js(weight['error'])} kg) \u2014 BMI-based findings are "
                          "estimates."))
    if spread and any(spread[0] < cut <= spread[1] for cut in (16, 18.5, 25, 30)):
        flags.append(flag("bmi_classification_uncertain", (
            "The BMI range implied by the published error of the estimated input(s) "
            f"({js(rnd(spread[0], 1))}-{js(rnd(spread[1], 1))}) straddles a NACS BMI cut-off, so the BMI "
            "category could differ.")))
    return flags


def adult_start(args):
    if args.get("pregnant_or_postpartum"):
        raise Refused("This tool is for non-pregnant, non-postpartum adults. Use "
                      "pregnant_postpartum_integrated_screen instead.")
    _, months, source = age(args)
    if months < 216:
        raise Refused(f"Age ({js(rnd(months / 12, 1))} years) is below the 18-year lower bound of this "
                      "module. Use school_age_integrated_screen for 5-17 years, or "
                      "under5_integrated_screen for 0-59 months.")
    return months / 12, source


def adult_integrated_screen(args):
    context = args.get("measurement_context") or "community"
    years, source = adult_start(args)
    issues = implausible({**args, "bmi": None}, ADULT_LIMITS)
    cm, height_source, height_error, more = adult_height(args, years)
    issues += more
    weight, more = adult_weight(args, years)
    issues += more
    kg, bmi, height = weight["kg"], args.get("bmi"), (cm, height_source, height_error)
    if kg is not None and cm is not None:
        if bmi is not None:
            issues.append(issue("bmi", "ignored", "bmi was ignored because weight and height were both "
                                "available; BMI was calculated from those instead."))
        bmi = body_mass(kg, cm)
    issues += implausible({"bmi": bmi}, ADULT_LIMITS)
    spread = bmi_range(weight, cm, height_error)
    missing = lacking(bmi, kg, cm, args, "muac_mm", "edema", nacs.LOSS)

    used = {"bmi": bmi, **{k: args.get(k) for k in ("edema", "muac_mm", nacs.LOSS)}}
    classified = None if all(v is None for v in used.values()) else nacs.adult(used)
    for found in classified["indicators"] if classified else []:
        if found["indicator"] == "bmi":
            found["value"] = js(rnd(bmi, 1))
    skipped = None if classified else ("No measurement was provided (need MUAC, oedema, confirmed weight "
                                       "loss, or weight + height / BMI).")
    must = ask.must({"bmi": bmi, **args["must"]}) if args.get("must") and bmi is not None else None
    left_out = [] if must else [{"tool": "must", "reason": NO_ANSWERS if not args.get("must") else (
        "Not administered: MUST needs a BMI (weight + height, or bmi) and none was provided.")}]
    risky = bool(must) and must["risk_category"] != "low"

    flags = (quality_flags(issues) + nacs_flags(classified) + missing_flags(missing)
             + estimate_flags(weight, height, spread))
    if risky:
        flags.append(flag(f"screening_risk:must:{must['risk_category']}", "must flagged nutrition risk."))
    if years >= 65:
        flags.append(flag("older_adult", f"Age {js(rnd(years, 1))} years: see limitations on "
                                         "age-adjustment of adult cut-offs."))
    status = (classified["overallMalnutritionClassification"]
              if classified and classified["indicators"] else "not_classified_insufficient_data")
    urgency, action = adult_action(status, must, above_normal(classified))

    words = [f"Adult: {js(rnd(years, 1))} years, {args['sex']}."]
    if "error" in weight:
        words.append(f"Weight estimated: {js(rnd(kg, 1))} kg (standard error +/-{js(weight['error'])} kg; "
                     "not measured).")
    if height_source in FROM:
        words.append(f"Height estimated from {FROM[height_source]}: {rnd(cm, 0):.0f} cm (not measured).")
    if classified and classified["indicators"]:
        words += [found_words(i) for i in classified["indicators"]]
        words.append(f"Overall NACS acute-malnutrition classification: {status}.")
    elif skipped:
        words.append(f"NACS classification not computed: {skipped}")
    words += [must["explanation"]] if must else []
    words.append(f"Recommended action ({urgency}): {action}")
    return {
        "status": "success",
        "person": {"sex": args["sex"], "age_years": rnd(years, 1), "age_source": source,
                   "older_adult": years >= 65},
        "measurement_context": context,
        "measurement_quality": {"data_quality_flags": issues, "missing_measurements": missing},
        "measurements": known(
            bmi=None if bmi is None else rnd(bmi, 1), weight_kg=None if kg is None else rnd(kg, 1),
            weight_source=weight["source"], weight_error_kg=weight.get("error", MISSING),
            weight_estimate=weight.get("estimate", MISSING),
            height_cm=None if cm is None else rnd(cm, 1), height_source=height_source,
            height_error_cm=MISSING if height_error is None else height_error,
            bmi_range_from_estimate_error=MISSING if not spread else {
                "low": rnd(spread[0], 1), "high": rnd(spread[1], 1)}),
        "nacs_classification": classified, "nacs_classification_skipped_reason": skipped,
        "screening": {"tools_administered": ["must"] if must else [], "tools_skipped": left_out,
                      "must": must},
        "risk": {"anthropometric_malnutrition_status": status, "screening_risk_summary": (
            "not_administered" if not must else "risk_flagged_by_at_least_one_tool" if risky else
            "no_risk_flagged")},
        "clinical_flags": flags,
        **closing(urgency, action, "referral protocol for adults (specific facility types, follow-up "
                                   "intervals, commodity guidance)."),
        "explanation": " ".join(words),
        "limitations": adult_limits(context, years, weight, height, spread, must)}, {
            "disclaimer": ask.ADULT, "nacs_disclaimer": nacs.DISCLAIMER}
