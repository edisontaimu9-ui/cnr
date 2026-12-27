"""Malawi IMPOW 2025 outpatient care for severe acute malnutrition, 6 months to under 15 years."""

# Table 21 (pp.76-77): (from kg, RUTF sachets a day, a week)
RUTF_TABLE = ((14, 5, 35), (13, 4.5, 32), (11, 4, 28), (10, 3.5, 25), (8, 3, 21), (7, 2.5, 18),
              (5, 2, 14), (4, 1.5, 11), (3, 1, 7))
EXIT = ("Exit when WHZ/WLZ is -2 or above on two visits, or MUAC is 12.5 cm or more (6-59 months), "
        "or BMI-for-age is above -2 (5-15 years); and no oedema for 14 days, and clinically well "
        "(IMPOW p.86)")
NON_RESPONSE = ("Failure to respond (IMPOW p.82): no weight gain at 21 days, weight loss at 14 "
                "days, oedema not starting to go by 14 days or still present at 21, failed "
                "appetite test, 5% weight loss, or weight loss on two visits")


def rutf_ration(weight_kg):
    for start, per_day, per_week in RUTF_TABLE:
        if weight_kg >= start:
            return {"per_day": per_day, "per_week": per_week}
    return None


def medicines(age_months, weight_kg):
    """Routine outpatient medicines, pp.79-80."""
    if weight_kg < 5:
        amoxicillin = 125
    elif weight_kg < 10:
        amoxicillin = 250
    elif weight_kg < 20:
        amoxicillin = 500
    else:
        amoxicillin = 750 if weight_kg <= 35 else 1000
    parts = [f"amoxicillin {amoxicillin} mg twice daily for 7 days (new enrolments)"]
    if age_months >= 12:
        dose = "half a 400 mg tablet" if age_months < 24 else "one 400 mg tablet"
        parts.append(f"albendazole {dose} once (the guideline gives both the second visit and "
                     "enrolment: confirm the timing)")
    units = "100,000" if age_months < 12 else "200,000"
    parts.append(f"vitamin A {units} IU at the 4th visit")
    parts.append("measles-rubella vaccine at the 4th visit if there is no record of it")
    return f"Routine outpatient medicines (IMPOW pp.79-80): {'; '.join(parts)}."
