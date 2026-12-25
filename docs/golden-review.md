# Clinical review

Check each answer by hand. Tick it only if correct.

## growth-boy-12m

- [ ] Correct

`GET /growth/assess`

```json
{"sex": "male", "age_months": 12, "weight_kg": 9.6, "length_cm": 75.7, "measured": "lying"}
```

Answer (200):

```json
{
  "status": "success",
  "message": "Growth assessment",
  "data": {
    "sex": "boys",
    "age_months": 12,
    "indicators": {
      "length_height_for_age": {
        "status": "normal",
        "reference": "length (lying down)",
        "value_cm": 75.7,
        "z_score": -0.02,
        "percentile": 49.2,
        "implausible": false,
        "cutoffs": {
          "-3SD": 68.62,
          "-2SD": 70.996,
          "-1SD": 73.373,
          "median": 75.749,
          "+1SD": 78.125,
          "+2SD": 80.501,
          "+3SD": 82.878
        }
      },
      "weight_for_age": {
        "status": "normal",
        "weight_kg": 9.6,
        "z_score": -0.05,
        "percentile": 48.2,
        "implausible": false,
        "cutoffs": {
          "-3SD": 6.927,
          "-2SD": 7.742,
          "-1SD": 8.646,
          "median": 9.648,
          "+1SD": 10.758,
          "+2SD": 11.986,
          "+3SD": 13.344
        }
      },
      "weight_for_length_height": {
        "status": "normal",
        "reference": "weight-for-length (lying down)",
        "weight_kg": 9.6,
        "z_score": -0.06,
        "percentile": 47.8,
        "implausible": false,
        "cutoffs": {
          "-3SD": 7.596,
          "-2SD": 8.207,
          "-1SD": 8.886,
          "median": 9.644,
          "+1SD": 10.492,
          "+2SD": 11.444,
          "+3SD": 12.516
        }
      },
      "bmi_for_age": {
        "status": "normal",
        "reference": "BMI-for-age (length, lying down)",
        "bmi": 16.75,
        "z_score": -0.03,
        "percentile": 48.6,
        "implausible": false,
        "cutoffs": {
          "-3SD": 13.358,
          "-2SD": 14.384,
          "-1SD": 15.525,
          "median": 16.798,
          "+1SD": 18.223,
          "+2SD": 19.825,
          "+3SD": 21.634
        }
      }
    },
    "not_assessed": [
      {
        "indicator": "hc_for_age",
        "reason": "needs hc_cm"
      },
      {
        "indicator": "muac_for_age",
        "reason": "needs muac_cm"
      },
      {
        "indicator": "muac_fixed",
        "reason": "needs muac_cm"
      }
    ],
    "attention": [],
    "acute_malnutrition_signals": {
      "level": "none",
      "reasons": [],
      "oedema_assessed": false,
      "note": "Signals only, using weight-for-length/height z-score (WHO) and MUAC 115/125 mm (WHO/UNICEF community cut-offs). Severe acute malnutrition is also diagnosed by bilateral pitting oedema, which this endpoint cannot assess; check for it, and follow your national CMAM guideline."
    },
    "note": "Screening aid only, not a diagnosis. Each indicator is the same calculation as its own endpoint (/length-height-for-age, /weight-for-age, /weight-for-length-height, /bmi-for-age-under-5 or /bmi-for-age, /hc-for-age, /muac-for-age, /muac/classify). Indicators without the needed measurement, or outside their WHO age range, are listed in not_assessed. A bad value in one measurement only errors that indicator. attention lists everything outside the normal range, most serious first (severity: severe, concern, watch). acute_malnutrition_signals combines weight-for-length/height and MUAC but cannot assess oedema. Interpret with the child's history, clinical signs and growth trend, and confirm age and measurements."
  }
}
```

## growth-girl-24m-wasted

- [ ] Correct

`GET /growth/assess`

```json
{"sex": "female", "age_months": 24, "weight_kg": 8.0, "height_cm": 82, "muac_cm": 11.2, "measured": "standing"}
```

Answer (200):

```json
{
  "status": "success",
  "message": "Growth assessment",
  "data": {
    "sex": "girls",
    "age_months": 24,
    "indicators": {
      "length_height_for_age": {
        "status": "normal",
        "reference": "height (standing)",
        "value_cm": 82,
        "z_score": -1.15,
        "percentile": 12.5,
        "implausible": false,
        "cutoffs": {
          "-3SD": 76.036,
          "-2SD": 79.263,
          "-1SD": 82.489,
          "median": 85.715,
          "+1SD": 88.942,
          "+2SD": 92.168,
          "+3SD": 95.394
        }
      },
      "weight_for_age": {
        "status": "severely underweight",
        "weight_kg": 8,
        "z_score": -3.07,
        "percentile": 0.1,
        "implausible": false,
        "cutoffs": {
          "-3SD": 8.066,
          "-2SD": 9.036,
          "-1SD": 10.162,
          "median": 11.477,
          "+1SD": 13.022,
          "+2SD": 14.845,
          "+3SD": 17.014
        }
      },
      "weight_for_length_height": {
        "status": "severe wasting",
        "reference": "weight-for-height (standing)",
        "weight_kg": 8,
        "z_score": -3.39,
        "percentile": 0,
        "implausible": false,
        "cutoffs": {
          "-3SD": 8.274,
          "-2SD": 8.982,
          "-1SD": 9.777,
          "median": 10.672,
          "+1SD": 11.685,
          "+2SD": 12.836,
          "+3SD": 14.15
        }
      },
      "bmi_for_age": {
        "status": "severe wasting",
        "reference": "BMI-for-age (height, standing)",
        "bmi": 11.9,
        "z_score": -3.5,
        "percentile": 0,
        "implausible": false,
        "cutoffs": {
          "-3SD": 12.379,
          "-2SD": 13.349,
          "-1SD": 14.445,
          "median": 15.688,
          "+1SD": 17.108,
          "+2SD": 18.74,
          "+3SD": 20.631
        }
      },
      "muac_for_age": {
        "status": "very low",
        "muac_cm": 11.2,
        "z_score": -3.54,
        "percentile": 0,
        "cutoffs": {
          "-3SD": 11.72,
          "-2SD": 12.677,
          "-1SD": 13.727,
          "median": 14.881,
          "+1SD": 16.15,
          "+2SD": 17.548,
          "+3SD": 19.09
        }
      },
      "muac_fixed": {
        "scheme": "cmam",
        "age_group": "6-59 months",
        "status": "severe",
        "muac_cm": 11.2,
        "cutoffs_cm": {
          "severe_below": 11.5,
          "normal_at_or_above": 12.5
        }
      }
    },
    "not_assessed": [
      {
        "indicator": "hc_for_age",
        "reason": "needs hc_cm"
      }
    ],
    "attention": [
      {
        "indicator": "weight_for_age",
        "status": "severely underweight",
        "severity": "severe",
        "z_score": -3.07
      },
      {
        "indicator": "weight_for_length_height",
        "status": "severe wasting",
        "severity": "severe",
        "z_score": -3.39
      },
      {
        "indicator": "bmi_for_age",
        "status": "severe wasting",
        "severity": "severe",
        "z_score": -3.5
      },
      {
        "indicator": "muac_for_age",
        "status": "very low",
        "severity": "severe",
        "z_score": -3.54
      },
      {
        "indicator": "muac_fixed",
        "status": "severe",
        "severity": "severe"
      }
    ],
    "acute_malnutrition_signals": {
      "level": "severe",
      "reasons": [
        "weight-for-length/height z -3.39 (below -3)",
        "MUAC 11.2 cm (below 11.5 cm)"
      ],
      "oedema_assessed": false,
      "note": "Signals only, using weight-for-length/height z-score (WHO) and MUAC 115/125 mm (WHO/UNICEF community cut-offs). Severe acute malnutrition is also diagnosed by bilateral pitting oedema, which this endpoint cannot assess; check for it, and follow your national CMAM guideline."
    },
    "note": "Screening aid only, not a diagnosis. Each indicator is the same calculation as its own endpoint (/length-height-for-age, /weight-for-age, /weight-for-length-height, /bmi-for-age-under-5 or /bmi-for-age, /hc-for-age, /muac-for-age, /muac/classify). Indicators without the needed measurement, or outside their WHO age range, are listed in not_assessed. A bad value in one measurement only errors that indicator. attention lists everything outside the normal range, most serious first (severity: severe, concern, watch). acute_malnutrition_signals combines weight-for-length/height and MUAC but cannot assess oedema. Interpret with the child's history, clinical signs and growth trend, and confirm age and measurements."
  }
}
```

## growth-boy-6m-hc

- [ ] Correct

`GET /growth/assess`

```json
{"sex": "male", "age_months": 6, "weight_kg": 7.9, "length_cm": 67.6, "hc_cm": 43.3}
```

Answer (200):

```json
{
  "status": "success",
  "message": "Growth assessment",
  "data": {
    "sex": "boys",
    "age_months": 6,
    "indicators": {
      "length_height_for_age": {
        "status": "normal",
        "reference": "length (lying down)",
        "value_cm": 67.6,
        "z_score": -0.01,
        "percentile": 49.6,
        "implausible": false,
        "cutoffs": {
          "-3SD": 61.203,
          "-2SD": 63.343,
          "-1SD": 65.483,
          "median": 67.624,
          "+1SD": 69.764,
          "+2SD": 71.904,
          "+3SD": 74.044
        }
      },
      "weight_for_age": {
        "status": "normal",
        "weight_kg": 7.9,
        "z_score": -0.04,
        "percentile": 48.4,
        "implausible": false,
        "cutoffs": {
          "-3SD": 5.671,
          "-2SD": 6.353,
          "-1SD": 7.105,
          "median": 7.934,
          "+1SD": 8.846,
          "+2SD": 9.849,
          "+3SD": 10.949
        }
      },
      "weight_for_length_height": {
        "status": "normal",
        "reference": "weight-for-length (lying down)",
        "weight_kg": 7.9,
        "z_score": 0.04,
        "percentile": 51.5,
        "implausible": false,
        "cutoffs": {
          "-3SD": 6.218,
          "-2SD": 6.713,
          "-1SD": 7.263,
          "median": 7.876,
          "+1SD": 8.56,
          "+2SD": 9.327,
          "+3SD": 10.191
        }
      },
      "bmi_for_age": {
        "status": "normal",
        "reference": "BMI-for-age (length, lying down)",
        "bmi": 17.29,
        "z_score": -0.04,
        "percentile": 48.5,
        "implausible": false,
        "cutoffs": {
          "-3SD": 13.623,
          "-2SD": 14.746,
          "-1SD": 15.982,
          "median": 17.342,
          "+1SD": 18.843,
          "+2SD": 20.501,
          "+3SD": 22.336
        }
      },
      "hc_for_age": {
        "status": "normal",
        "hc_cm": 43.3,
        "z_score": -0.03,
        "percentile": 49,
        "implausible": false,
        "cutoffs": {
          "-3SD": 39.669,
          "-2SD": 40.889,
          "-1SD": 42.11,
          "median": 43.331,
          "+1SD": 44.551,
          "+2SD": 45.772,
          "+3SD": 46.992
        }
      }
    },
    "not_assessed": [
      {
        "indicator": "muac_for_age",
        "reason": "needs muac_cm"
      },
      {
        "indicator": "muac_fixed",
        "reason": "needs muac_cm"
      }
    ],
    "attention": [],
    "acute_malnutrition_signals": {
      "level": "none",
      "reasons": [],
      "oedema_assessed": false,
      "note": "Signals only, using weight-for-length/height z-score (WHO) and MUAC 115/125 mm (WHO/UNICEF community cut-offs). Severe acute malnutrition is also diagnosed by bilateral pitting oedema, which this endpoint cannot assess; check for it, and follow your national CMAM guideline."
    },
    "note": "Screening aid only, not a diagnosis. Each indicator is the same calculation as its own endpoint (/length-height-for-age, /weight-for-age, /weight-for-length-height, /bmi-for-age-under-5 or /bmi-for-age, /hc-for-age, /muac-for-age, /muac/classify). Indicators without the needed measurement, or outside their WHO age range, are listed in not_assessed. A bad value in one measurement only errors that indicator. attention lists everything outside the normal range, most serious first (severity: severe, concern, watch). acute_malnutrition_signals combines weight-for-length/height and MUAC but cannot assess oedema. Interpret with the child's history, clinical signs and growth trend, and confirm age and measurements."
  }
}
```

## bmiage-girl-10y

- [ ] Correct

`GET /bmi-for-age/classify`

```json
{"sex": "female", "age_months": 120, "weight_kg": 32, "height_cm": 138}
```

Answer (200):

```json
{
  "status": "success",
  "message": "BMI-for-age classification",
  "data": {
    "sex": "girls",
    "age_months": 120,
    "status": "normal",
    "bmi": 16.8,
    "cutoffs": {
      "-3SD": 12.4,
      "-2SD": 13.5,
      "-1SD": 14.8,
      "median": 16.6,
      "+1SD": 19,
      "+2SD": 22.6,
      "+3SD": 28.4
    },
    "source": "WHO 2007 BMI-for-age (5-19 years), as printed in Malawi Ministry of Health, Eat Well to Live Well (2021), Annex 2",
    "note": "Screening aid only, not a diagnosis. Cut-offs: severe thinness < -3SD, thinness < -2SD, normal -2SD to +1SD, overweight > +1SD, obesity > +2SD."
  }
}
```

## bmiage-boy-15y-thin

- [ ] Correct

`GET /bmi-for-age/classify`

```json
{"sex": "male", "age_months": 180, "weight_kg": 40, "height_cm": 170}
```

Answer (200):

```json
{
  "status": "success",
  "message": "BMI-for-age classification",
  "data": {
    "sex": "boys",
    "age_months": 180,
    "status": "severe thinness",
    "bmi": 13.8,
    "cutoffs": {
      "-3SD": 14.7,
      "-2SD": 16,
      "-1SD": 17.6,
      "median": 19.8,
      "+1SD": 22.7,
      "+2SD": 27,
      "+3SD": 34.1
    },
    "source": "WHO 2007 BMI-for-age (5-19 years), as printed in Malawi Ministry of Health, Eat Well to Live Well (2021), Annex 2",
    "note": "Screening aid only, not a diagnosis. Cut-offs: severe thinness < -3SD, thinness < -2SD, normal -2SD to +1SD, overweight > +1SD, obesity > +2SD."
  }
}
```

## muac-child-sam

- [ ] Correct

`GET /muac/classify`

```json
{"age_months": 18, "muac_mm": 110}
```

Answer (200):

```json
{
  "status": "success",
  "message": "MUAC classification",
  "data": {
    "age_months": 18,
    "scheme": "who_hiv_2008",
    "age_group": "12-59 months",
    "status": "moderate",
    "muac_cm": 11,
    "cutoffs_cm": {
      "severe_below": 11,
      "normal_above": 13
    },
    "source": "WHO, Guideline for Integrated Approach to the National Care of HIV Infected Children (6 months - 14 years), 2008, as reproduced in the FANTA Ethiopia MUAC classification chart",
    "note": "Screening aid only, not a diagnosis. Fixed MUAC cut-offs by age group: severe below the first value, moderate from there up to and including the second, normal above it. Adults means 15 years and over (both sexes; pregnancy is not distinguished). For 6-59 months these cut-offs differ from the WHO/UNICEF community screening cut-offs (115 mm severe, 125 mm moderate) that most CMAM programmes use: check which one your programme follows (add &scheme=cmam for the 115/125 mm cut-offs). For MUAC as a WHO z-score for age (3-60 months) use /muac-for-age/classify."
  }
}
```

## muac-child-boundary-115

- [ ] Correct

`GET /muac/classify`

```json
{"age_months": 18, "muac_mm": 115}
```

Answer (200):

```json
{
  "status": "success",
  "message": "MUAC classification",
  "data": {
    "age_months": 18,
    "scheme": "who_hiv_2008",
    "age_group": "12-59 months",
    "status": "moderate",
    "muac_cm": 11.5,
    "cutoffs_cm": {
      "severe_below": 11,
      "normal_above": 13
    },
    "source": "WHO, Guideline for Integrated Approach to the National Care of HIV Infected Children (6 months - 14 years), 2008, as reproduced in the FANTA Ethiopia MUAC classification chart",
    "note": "Screening aid only, not a diagnosis. Fixed MUAC cut-offs by age group: severe below the first value, moderate from there up to and including the second, normal above it. Adults means 15 years and over (both sexes; pregnancy is not distinguished). For 6-59 months these cut-offs differ from the WHO/UNICEF community screening cut-offs (115 mm severe, 125 mm moderate) that most CMAM programmes use: check which one your programme follows (add &scheme=cmam for the 115/125 mm cut-offs). For MUAC as a WHO z-score for age (3-60 months) use /muac-for-age/classify."
  }
}
```

## muac-child-boundary-125

- [ ] Correct

`GET /muac/classify`

```json
{"age_months": 18, "muac_mm": 125}
```

Answer (200):

```json
{
  "status": "success",
  "message": "MUAC classification",
  "data": {
    "age_months": 18,
    "scheme": "who_hiv_2008",
    "age_group": "12-59 months",
    "status": "moderate",
    "muac_cm": 12.5,
    "cutoffs_cm": {
      "severe_below": 11,
      "normal_above": 13
    },
    "source": "WHO, Guideline for Integrated Approach to the National Care of HIV Infected Children (6 months - 14 years), 2008, as reproduced in the FANTA Ethiopia MUAC classification chart",
    "note": "Screening aid only, not a diagnosis. Fixed MUAC cut-offs by age group: severe below the first value, moderate from there up to and including the second, normal above it. Adults means 15 years and over (both sexes; pregnancy is not distinguished). For 6-59 months these cut-offs differ from the WHO/UNICEF community screening cut-offs (115 mm severe, 125 mm moderate) that most CMAM programmes use: check which one your programme follows (add &scheme=cmam for the 115/125 mm cut-offs). For MUAC as a WHO z-score for age (3-60 months) use /muac-for-age/classify."
  }
}
```

## energy-woman-30y

- [ ] Correct

`POST /energy/requirements`

```json
{"sex": "female", "age_years": 30, "weight_kg": 65, "height_cm": 177, "pal_category": "active", "activity_factor": "moderate"}
```

Answer (200):

```json
{
  "status": "success",
  "message": "Energy requirement estimate",
  "data": {
    "inputs_used": {
      "sex": "female",
      "age_years": 30,
      "age_months": 360,
      "weight_kg": 65,
      "height_cm": 177,
      "bmi": 20.7,
      "bmi_for_age_percentile": null,
      "bmi_percentile_source": null,
      "pal": null,
      "pal_category": "active"
    },
    "ree": {
      "kcal": 1445.3,
      "method": "mifflin_st_jeor",
      "label": "Mifflin-St Jeor",
      "formula": "10 x kg + 6.25 x cm - 5 x age + 5 - 161"
    },
    "stress": {
      "factors": [],
      "multiplier": 1,
      "ree_after_stress_kcal": 1445.3
    },
    "activity": {
      "factor": {
        "id": "moderate",
        "label": "Moderate activity",
        "range": {
          "min": 0.25,
          "max": 0.4
        },
        "position": "mid",
        "fraction": 0.325,
        "multiplier": 1.325,
        "source": "Krause ch. 2, Determining Total Energy Expenditure",
        "evidence": "expert opinion (the chapter says these are ranges used in practice, not evidence-based)"
      },
      "pal": null,
      "pal_category": "active"
    },
    "estimates": [
      {
        "id": "ree_x_activity",
        "label": "Predicted REE x moderate activity",
        "kcal_unrounded": 1915,
        "basis": "REE method",
        "source": "Krause ch. 2, Determining Total Energy Expenditure",
        "evidence": "expert opinion (the chapter says these are ranges used in practice, not evidence-based)",
        "steps": [
          "REE 1445.3",
          "x 1.325 (Moderate activity, mid of 25-40%)"
        ],
        "kcal": 1915
      },
      {
        "id": "eer_women_19",
        "label": "EER, women 19 y and older (BMI 18.5-25)",
        "kcal_unrounded": 2551.3,
        "basis": "IOM EER",
        "kind": "EER",
        "pa_coefficient": 1.27,
        "energy_deposition_kcal": 0,
        "steps": [
          "354 - 6.91 x 30 y + 1.27 x (9.36 x 65 kg + 726 x 1.77 m)"
        ],
        "source": "Krause and Mahan's Food and the Nutrition Care Process, 16th ed., ch. 2 (IOM 2002/2005; Mifflin et al. 1990)",
        "evidence": "IOM DRI",
        "kcal": 2551,
        "alternatives": [
          {
            "id": "tee_women_all_19",
            "label": "TEE, normal, overweight or obese women 19 y and older (BMI 18.5 or more)",
            "kcal_unrounded": 2552.7,
            "basis": "IOM weight-maintenance TEE",
            "kind": "TEE",
            "pa_coefficient": 1.27,
            "energy_deposition_kcal": 0,
            "steps": [
              "387 - 7.31 x 30 y + 1.27 x (10.9 x 65 kg + 660.7 x 1.77 m)"
            ],
            "source": "Krause and Mahan's Food and the Nutrition Care Process, 16th ed., ch. 2 (IOM 2002/2005; Mifflin et al. 1990)",
            "evidence": "IOM DRI",
            "kcal": 2553
          }
        ]
      }
    ],
    "recommended": {
      "id": "eer_women_19",
      "kcal": 2551,
      "reason": "Healthy-person estimate from the IOM equations, which come from doubly labeled water studies."
    },
    "components": {
      "ree_kcal": 1445.3,
      "tef_note": "TEF is about 10% of TEE and is already inside the activity multipliers and IOM equations. It is not added again. For reference, 10% of REE is 145 kcal.",
      "activity_and_other_kcal": 1106
    },
    "rq": null,
    "warnings": [
      "The IOM and REE-based estimates differ by more than 15% (2551 vs 1915 kcal). Check the activity level."
    ],
    "notes": [
      "The chapter does not recommend Harris-Benedict, so it is not offered. Mifflin-St Jeor was the most accurate in normal weight and obese adults (Frankenfield 2003).",
      "IOM equations maintain current weight and activity. They are not meant to promote weight loss."
    ],
    "sources": [
      "Krause and Mahan's Food and the Nutrition Care Process, 16th ed., ch. 2 (IOM 2002/2005; Mifflin et al. 1990)"
    ],
    "disclaimer": "Estimates for adults and children who are not critically ill unless a measured REE and stress factors are supplied. Individual variation can be wide. For critically ill patients the chapter refers to chapter 39. A dietitian's judgement applies."
  }
}
```

## energy-man-60y

- [ ] Correct

`POST /energy/requirements`

```json
{"sex": "male", "age_years": 60, "weight_kg": 58, "height_cm": 168, "pal_category": "sedentary"}
```

Answer (200):

```json
{
  "status": "success",
  "message": "Energy requirement estimate",
  "data": {
    "inputs_used": {
      "sex": "male",
      "age_years": 60,
      "age_months": 720,
      "weight_kg": 58,
      "height_cm": 168,
      "bmi": 20.5,
      "bmi_for_age_percentile": null,
      "bmi_percentile_source": null,
      "pal": null,
      "pal_category": "sedentary"
    },
    "ree": {
      "kcal": 1335,
      "method": "mifflin_st_jeor",
      "label": "Mifflin-St Jeor",
      "formula": "10 x kg + 6.25 x cm - 5 x age + 5"
    },
    "stress": {
      "factors": [],
      "multiplier": 1,
      "ree_after_stress_kcal": 1335
    },
    "activity": {
      "factor": null,
      "pal": null,
      "pal_category": "sedentary"
    },
    "estimates": [
      {
        "id": "eer_men_19",
        "label": "EER, men 19 y and older (BMI 18.5-25)",
        "kcal_unrounded": 1919.5,
        "basis": "IOM EER",
        "kind": "EER",
        "pa_coefficient": 1,
        "energy_deposition_kcal": 0,
        "steps": [
          "662 - 9.53 x 60 y + 1 x (15.91 x 58 kg + 539.6 x 1.68 m)"
        ],
        "source": "Krause and Mahan's Food and the Nutrition Care Process, 16th ed., ch. 2 (IOM 2002/2005; Mifflin et al. 1990)",
        "evidence": "IOM DRI",
        "kcal": 1920,
        "alternatives": [
          {
            "id": "tee_men_all_19",
            "label": "TEE, normal, overweight or obese men 19 y and older (BMI 18.5 or more)",
            "kcal_unrounded": 1949.4,
            "basis": "IOM weight-maintenance TEE",
            "kind": "TEE",
            "pa_coefficient": 1,
            "energy_deposition_kcal": 0,
            "steps": [
              "864 - 9.72 x 60 y + 1 x (14.2 x 58 kg + 503 x 1.68 m)"
            ],
            "source": "Krause and Mahan's Food and the Nutrition Care Process, 16th ed., ch. 2 (IOM 2002/2005; Mifflin et al. 1990)",
            "evidence": "IOM DRI",
            "kcal": 1949
          }
        ]
      }
    ],
    "recommended": {
      "id": "eer_men_19",
      "kcal": 1920,
      "reason": "Healthy-person estimate from the IOM equations, which come from doubly labeled water studies."
    },
    "components": {
      "ree_kcal": 1335,
      "tef_note": "TEF is about 10% of TEE and is already inside the activity multipliers and IOM equations. It is not added again. For reference, 10% of REE is 134 kcal.",
      "activity_and_other_kcal": 585
    },
    "rq": null,
    "warnings": [],
    "notes": [
      "The chapter does not recommend Harris-Benedict, so it is not offered. Mifflin-St Jeor was the most accurate in normal weight and obese adults (Frankenfield 2003).",
      "IOM equations maintain current weight and activity. They are not meant to promote weight loss.",
      "Sedentary PA coefficient is 1."
    ],
    "sources": [
      "Krause and Mahan's Food and the Nutrition Care Process, 16th ed., ch. 2 (IOM 2002/2005; Mifflin et al. 1990)"
    ],
    "disclaimer": "Estimates for adults and children who are not critically ill unless a measured REE and stress factors are supplied. Individual variation can be wide. For critically ill patients the chapter refers to chapter 39. A dietitian's judgement applies."
  }
}
```

## paed-energy-girl-6y

- [ ] Correct

`POST /paediatric/energy`

```json
{"sex": "female", "age_years": 6, "weight_kg": 20, "height_cm": 115, "pal_category": "low_active"}
```

Answer (200):

```json
{
  "status": "success",
  "message": "Paediatric nutrition: energy",
  "data": {
    "inputs_used": {
      "sex": "female",
      "age_months": 72,
      "weight_kg": 20,
      "height_cm": 115
    },
    "bmr_estimates": [
      {
        "id": "schofield_1985",
        "label": "Schofield (1985), weight and height",
        "source": "Schofield WN. Hum Nutr Clin Nutr 1985 (basal metabolic rate, weight and height equations)",
        "age_band": "3-10 years",
        "bmr_kcal": 897
      },
      {
        "id": "who_1985",
        "label": "WHO (1985), weight only",
        "source": "WHO Technical Report Series 724, 1985 (basal metabolic rate from weight)",
        "age_band": "3-10 years",
        "bmr_kcal": 949
      }
    ],
    "activity_factor": null,
    "stress_factor": null,
    "dri_fao_2004": {
      "id": "dri_fao_2004",
      "label": "DRI/FAO (2004) total energy expenditure by age",
      "kcal_per_kg_day": 69,
      "age_band": "6-7 years",
      "kcal": 1380,
      "source": "FAO Human Energy Requirements, Food and Nutrition Technical Report Series 1, 2004 (total energy expenditure, kcal/kg/day)"
    },
    "iom_eer": {
      "id": "eer_girls_3_8",
      "label": "EER, girls 3-8 y (BMI 5th-85th percentile)",
      "kcal": 1448,
      "kind": "EER",
      "steps": [
        "135.3 - 30.8 x 6 y + 1.16 x (10 x 20 kg + 934 x 1.15 m) + 20"
      ],
      "source": "Institute of Medicine Dietary Reference Intakes, estimated energy requirement (2005/2006)"
    },
    "recommended": {
      "id": "eer_girls_3_8",
      "kcal": 1448,
      "reason": "Healthy-child estimate from the IOM EER."
    },
    "macronutrient_distribution": {
      "reference": "4-18 years",
      "source": "Institute of Medicine Dietary Reference Intakes, acceptable macronutrient distribution ranges (2005)",
      "percent_of_energy": {
        "carbohydrate": [
          45,
          65
        ],
        "fat": [
          25,
          35
        ],
        "protein": [
          10,
          30
        ]
      },
      "grams_per_day": {
        "carbohydrate": {
          "min": 163,
          "max": 235
        },
        "fat": {
          "min": 40,
          "max": 56
        },
        "protein": {
          "min": 36,
          "max": 109
        }
      }
    },
    "warnings": [
      "No BMI-for-age percentile, so the normal-weight child equation was used. It needs height and weight to be looked up from the WHO tables. Send bmi_for_age_percentile (above 85 selects the overweight equation)."
    ],
    "notes": [
      "Add activity_level (or activity_factor) and/or stress_condition (or stress_factor) to turn the BMR into a total energy estimate."
    ],
    "sources": [
      "Schofield WN. Hum Nutr Clin Nutr 1985 (basal metabolic rate, weight and height equations)",
      "WHO Technical Report Series 724, 1985 (basal metabolic rate from weight)",
      "FAO Human Energy Requirements, Food and Nutrition Technical Report Series 1, 2004 (total energy expenditure, kcal/kg/day)",
      "Institute of Medicine Dietary Reference Intakes, estimated energy requirement (2005/2006)"
    ],
    "disclaimer": "Estimates. Re-assess against weight gain and clinical course. A dietitian should review a sick child's targets."
  }
}
```

## paed-protein-sick-30m

- [ ] Correct

`POST /paediatric/protein`

```json
{"age_months": 30, "weight_kg": 12, "clinical_status": "sick"}
```

Answer (200):

```json
{
  "status": "success",
  "message": "Paediatric nutrition: protein",
  "data": {
    "inputs_used": {
      "age_months": 30,
      "weight_kg": 12,
      "clinical_status": "sick"
    },
    "healthy_child": {
      "band": "1-3 years",
      "type": "RDA",
      "g_per_kg_day": 1.1,
      "g_per_day": 13.2,
      "source": "Institute of Medicine Dietary Reference Intakes, protein RDA/AI for healthy growth (2005)"
    },
    "sick_child": {
      "band": "2-13 years",
      "g_per_kg_day": {
        "min": 1.5,
        "max": 2
      },
      "g_per_day": {
        "min": 18,
        "max": 24
      },
      "source": "ASPEN guidance for sick children (protein dose)"
    },
    "recommended": {
      "basis": "sick_child",
      "g_per_kg_day": {
        "min": 1.5,
        "max": 2
      },
      "g_per_day": {
        "min": 18,
        "max": 24
      }
    },
    "protein_vs_energy": null,
    "notes": [
      "Protein targets for the sick child assume adequate energy is also given. In kidney or liver disease the dose is adjusted by the clinical team."
    ],
    "sources": [
      "Institute of Medicine Dietary Reference Intakes, protein RDA/AI for healthy growth (2005)",
      "ASPEN guidance for sick children (protein dose)"
    ]
  }
}
```

## paed-fluid-8kg

- [ ] Correct

`POST /paediatric/fluid`

```json
{"weight_kg": 8}
```

Answer (200):

```json
{
  "status": "success",
  "message": "Paediatric nutrition: fluid",
  "data": {
    "weight_kg": 8,
    "formula": "0-10 kg: 100-150 mL/kg/day (Holliday-Segar 100 mL/kg)",
    "daily_ml": {
      "min": 800,
      "max": 1200,
      "standard": 800
    },
    "ml_per_kg_day": {
      "min": 100,
      "max": 150,
      "standard": 100
    },
    "ml_per_hour": {
      "min": 33.3,
      "max": 50,
      "standard": 33.3
    },
    "notes": [
      "Maintenance fluid for a child with normal losses. Fever, vomiting, diarrhoea, burns, heart, kidney or brain conditions change the need. Fluid from feeds counts toward the total."
    ],
    "sources": [
      "Holliday MA, Segar WE. Pediatrics 1957 (maintenance fluid by body weight)"
    ]
  }
}
```

## paed-fluid-15kg

- [ ] Correct

`POST /paediatric/fluid`

```json
{"weight_kg": 15}
```

Answer (200):

```json
{
  "status": "success",
  "message": "Paediatric nutrition: fluid",
  "data": {
    "weight_kg": 15,
    "formula": "11-20 kg: 1000 mL + 50 mL for each kg above 10 kg",
    "daily_ml": {
      "min": 1250,
      "max": 1250,
      "standard": 1250
    },
    "ml_per_kg_day": {
      "min": 83.3,
      "max": 83.3,
      "standard": 83.3
    },
    "ml_per_hour": {
      "min": 52.1,
      "max": 52.1,
      "standard": 52.1
    },
    "notes": [
      "Maintenance fluid for a child with normal losses. Fever, vomiting, diarrhoea, burns, heart, kidney or brain conditions change the need. Fluid from feeds counts toward the total."
    ],
    "sources": [
      "Holliday MA, Segar WE. Pediatrics 1957 (maintenance fluid by body weight)"
    ]
  }
}
```

## paed-fluid-28kg

- [ ] Correct

`POST /paediatric/fluid`

```json
{"weight_kg": 28}
```

Answer (200):

```json
{
  "status": "success",
  "message": "Paediatric nutrition: fluid",
  "data": {
    "weight_kg": 28,
    "formula": "Above 20 kg: 1500 mL + 20 mL for each kg above 20 kg",
    "daily_ml": {
      "min": 1660,
      "max": 1660,
      "standard": 1660
    },
    "ml_per_kg_day": {
      "min": 59.3,
      "max": 59.3,
      "standard": 59.3
    },
    "ml_per_hour": {
      "min": 69.2,
      "max": 69.2,
      "standard": 69.2
    },
    "notes": [
      "Maintenance fluid for a child with normal losses. Fever, vomiting, diarrhoea, burns, heart, kidney or brain conditions change the need. Fluid from feeds counts toward the total."
    ],
    "sources": [
      "Holliday MA, Segar WE. Pediatrics 1957 (maintenance fluid by body weight)"
    ]
  }
}
```

## refeeding-high-risk

- [ ] Correct

`POST /refeeding/risk-adult`

```json
{"bmi": 15, "caloric_intake_level": "significant", "weight_loss_percent": 12, "weight_loss_timeframe": "3_months"}
```

Answer (200):

```json
{
  "status": "success",
  "message": "ASPEN refeeding: risk-adult",
  "data": {
    "population": "adults 18y+",
    "criteria": [
      {
        "criterion": "bmi",
        "level": "significant",
        "basis": "BMI 15: moderate 16-18.5, significant <16"
      },
      {
        "criterion": "weight_loss",
        "level": "significant",
        "basis": "12% over 3 months: moderate = 5% in 1 month, significant = 7.5% in 3 months or >10% in 6 months"
      },
      {
        "criterion": "caloric_intake",
        "level": "significant",
        "basis": "Clinician-assessed per Table 3 caloric intake pattern"
      }
    ],
    "overallRisk": "significant",
    "rule": "Significant risk needs only 1 criterion at 'significant'; moderate risk needs 2 criteria at 'moderate' or higher. ASPEN provides no 'mild risk' category for adults by design.",
    "disclaimer": "Classification only, per ASPEN Consensus Recommendations for Refeeding Syndrome (da Silva et al, Nutr Clin Pract. 2020;35(2):178-195). These criteria are based on expert consensus, not randomized trial evidence \u2014 the source paper states they 'will need to be tested in randomized trials.' Not a substitute for individualized clinical assessment.",
    "citation": "da Silva JSV, Seres DS, Sabino K, et al. ASPEN Consensus Recommendations for Refeeding Syndrome. Nutr Clin Pract 2020;35(2):178-195. doi:10.1002/ncp.10474"
  }
}
```

## refeeding-low-risk

- [ ] Correct

`POST /refeeding/risk-adult`

```json
{"bmi": 22, "caloric_intake_level": "none"}
```

Answer (200):

```json
{
  "status": "success",
  "message": "ASPEN refeeding: risk-adult",
  "data": {
    "population": "adults 18y+",
    "criteria": [
      {
        "criterion": "bmi",
        "level": "none",
        "basis": "BMI 22: moderate 16-18.5, significant <16"
      },
      {
        "criterion": "caloric_intake",
        "level": "none",
        "basis": "Clinician-assessed per Table 3 caloric intake pattern"
      }
    ],
    "overallRisk": "not_at_risk_by_these_criteria",
    "rule": "Significant risk needs only 1 criterion at 'significant'; moderate risk needs 2 criteria at 'moderate' or higher. ASPEN provides no 'mild risk' category for adults by design.",
    "disclaimer": "Classification only, per ASPEN Consensus Recommendations for Refeeding Syndrome (da Silva et al, Nutr Clin Pract. 2020;35(2):178-195). These criteria are based on expert consensus, not randomized trial evidence \u2014 the source paper states they 'will need to be tested in randomized trials.' Not a substitute for individualized clinical assessment.",
    "citation": "da Silva JSV, Seres DS, Sabino K, et al. ASPEN Consensus Recommendations for Refeeding Syndrome. Nutr Clin Pract 2020;35(2):178-195. doi:10.1002/ncp.10474"
  }
}
```

## error-fluid-no-weight

- [ ] Correct

`POST /paediatric/fluid`

```json
{}
```

Answer (400):

```json
{
  "status": "error",
  "message": "'weight_kg' is required (0.3-150)"
}
```
