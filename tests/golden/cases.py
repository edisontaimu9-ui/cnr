"""Made-up patients only. Never put real patient data here."""

# (id, method, path, parameters)
CASES = [
    ("growth-boy-12m", "GET", "/growth/assess",
     {"sex": "male", "age_months": 12, "weight_kg": 9.6, "length_cm": 75.7, "measured": "lying"}),
    ("growth-girl-24m-wasted", "GET", "/growth/assess",
     {"sex": "female", "age_months": 24, "weight_kg": 8.0, "height_cm": 82, "muac_cm": 11.2,
      "measured": "standing"}),
    ("growth-boy-6m-hc", "GET", "/growth/assess",
     {"sex": "male", "age_months": 6, "weight_kg": 7.9, "length_cm": 67.6, "hc_cm": 43.3}),
    ("bmiage-girl-10y", "GET", "/bmi-for-age/classify",
     {"sex": "female", "age_months": 120, "weight_kg": 32, "height_cm": 138}),
    ("bmiage-boy-15y-thin", "GET", "/bmi-for-age/classify",
     {"sex": "male", "age_months": 180, "weight_kg": 40, "height_cm": 170}),
    ("muac-child-sam", "GET", "/muac/classify", {"age_months": 18, "muac_mm": 110}),
    ("muac-child-boundary-115", "GET", "/muac/classify", {"age_months": 18, "muac_mm": 115}),
    ("muac-child-boundary-125", "GET", "/muac/classify", {"age_months": 18, "muac_mm": 125}),
    ("energy-woman-30y", "POST", "/energy/requirements",
     {"sex": "female", "age_years": 30, "weight_kg": 65, "height_cm": 177,
      "pal_category": "active", "activity_factor": "moderate"}),
    ("energy-man-60y", "POST", "/energy/requirements",
     {"sex": "male", "age_years": 60, "weight_kg": 58, "height_cm": 168,
      "pal_category": "sedentary"}),
    ("paed-energy-girl-6y", "POST", "/paediatric/energy",
     {"sex": "female", "age_years": 6, "weight_kg": 20, "height_cm": 115,
      "pal_category": "low_active"}),
    ("paed-protein-sick-30m", "POST", "/paediatric/protein",
     {"age_months": 30, "weight_kg": 12, "clinical_status": "sick"}),
    ("paed-fluid-8kg", "POST", "/paediatric/fluid", {"weight_kg": 8}),
    ("paed-fluid-15kg", "POST", "/paediatric/fluid", {"weight_kg": 15}),
    ("paed-fluid-28kg", "POST", "/paediatric/fluid", {"weight_kg": 28}),
    ("refeeding-high-risk", "POST", "/refeeding/risk-adult",
     {"bmi": 15, "caloric_intake_level": "significant", "weight_loss_percent": 12,
      "weight_loss_timeframe": "3_months"}),
    ("refeeding-low-risk", "POST", "/refeeding/risk-adult",
     {"bmi": 22, "caloric_intake_level": "none"}),
    ("error-fluid-no-weight", "POST", "/paediatric/fluid", {}),
]


def quantity(value, unit):
    return {"value": value, "unit": unit, "system": "http://unitsofmeasure.org", "code": unit}


def fhir(*parameters):
    return {"resourceType": "Parameters", "parameter": list(parameters)}


def measurement(kind, value, unit):
    return {"name": "measurement", "part": [
        {"name": "type", "valueCode": kind},
        {"name": "value", "valueQuantity": quantity(value, unit)},
    ]}


CASES += [
    ("foods-search-maize-flour", "GET", "/foods/search", {"q": "maize flour", "max_results": 5}),
    ("foods-search-beans", "GET", "/foods/search", {"q": "beans", "max_results": 5}),
    ("foods-search-typo", "GET", "/foods/search", {"q": "grounnut", "max_results": 5}),
    ("foods-search-brand", "GET", "/foods/search", {"brand": "mill", "max_results": 5}),
    ("foods-search-ingredient", "GET", "/foods/search", {"ingredient": "sugar", "max_results": 5}),
    ("foods-search-combined", "GET", "/foods/search",
     {"q": "maize flour", "ingredient": "maize", "max_results": 3}),
    ("foods-autocomplete", "GET", "/foods/autocomplete", {"q": "swee", "max_results": 5}),
    ("foods-local-categories", "GET", "/foods/local-categories", {}),
    ("careplan-adult-hiv", "POST", "/care-plan/adime", {
        "patient": {"sex": "female", "age_years": 34, "setting": "hospital"},
        "anthropometry": {"weight_kg": 41, "height_cm": 160, "usual_weight_kg": 50,
                          "weight_loss_days": 91},
        "clinical": {"conditions": ["advanced HIV"], "appetite": "poor"},
        "diet": {"energy_kcal": 700, "protein_g": 25},
    }),
    ("careplan-child-sam", "POST", "/care-plan/adime", {
        "patient": {"sex": "male", "age_months": 18, "setting": "outpatient"},
        "anthropometry": {"weight_kg": 8, "height_cm": 80, "muac_mm": 110},
    }),
    ("error-careplan-no-sex", "POST", "/care-plan/adime",
     {"patient": {"age_years": 30}, "anthropometry": {"weight_kg": 60}}),
    ("fhir-must-low-risk", "POST", "/fhir/Observation/$screen", fhir(
        {"name": "weight", "valueQuantity": quantity(70, "kg")},
        {"name": "height", "valueQuantity": quantity(170, "cm")},
        {"name": "weightLossPercent3to6Months", "valueDecimal": 0},
        {"name": "acuteDiseaseNoIntake", "valueBoolean": False},
    )),
    ("fhir-must-high-risk", "POST", "/fhir/Observation/$screen", fhir(
        {"name": "bmi", "valueDecimal": 17},
        {"name": "weightLossPercent3to6Months", "valueDecimal": 12},
        {"name": "acuteDiseaseNoIntake", "valueBoolean": True},
    )),
    ("fhir-growth-girl-12m", "POST", "/fhir/Observation/$evaluate-growth", fhir(
        {"name": "sex", "valueCode": "female"},
        {"name": "birthDate", "valueDate": "2025-10-11"},
        {"name": "effectiveDateTime", "valueString": "2026-10-11T08:00:00Z"},
        measurement("weight", 7.0, "kg"),
        measurement("length", 72, "cm"),
        measurement("muac", 11.2, "cm"),
    )),
]

CASES += [
    (f"muac-{name}", "GET", "/muac/classify", params)
    for name, params in [
        ("5y-at-135", {"age_months": 60, "muac_cm": 13.5}),
        ("12y-184", {"age_months": 150, "muac_cm": 18.4}),
        ("15y-at-185", {"age_months": 180, "muac_cm": 18.5}),
        ("adult-189", {"age_months": 360, "muac_cm": 18.9}),
        ("pregnant-219", {"age_months": 300, "muac_cm": 21.9, "maternal_status": "pregnant"}),
        ("cmam-114", {"age_months": 18, "muac_cm": 11.4, "scheme": "cmam"}),
        ("who-hiv-110", {"age_months": 18, "muac_cm": 11, "scheme": "who_hiv_2008"}),
    ]
]
CASES.append(
    ("error-muac-cmam-too-old", "GET", "/muac/classify",
     {"age_months": 72, "muac_cm": 13, "scheme": "cmam"})
)
