# Clinical review

Check each answer by hand. Tick it only if correct.

These are the old API's answers, with NCP codes of the 2006 edition. cnr uses 2020.

## growth-boy-12m

- [x] Correct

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
      "note": "Signals only, using weight-for-length/height z-score (WHO) and MUAC 115/125 mm (WHO/UNICEF community cut-offs). Severe acute malnutrition is also diagnosed by bilateral pitting oedema, which this endpoint cannot assess; check for it, and follow the Malawi IMPOW guideline."
    },
    "note": "Screening aid only, not a diagnosis. Each indicator is the same calculation as its own endpoint (/length-height-for-age, /weight-for-age, /weight-for-length-height, /bmi-for-age-under-5 or /bmi-for-age, /hc-for-age, /muac-for-age, /muac/classify). Indicators without the needed measurement, or outside their WHO age range, are listed in not_assessed. A bad value in one measurement only errors that indicator. attention lists everything outside the normal range, most serious first (severity: severe, concern, watch). acute_malnutrition_signals combines weight-for-length/height and MUAC but cannot assess oedema. Interpret with the child's history, clinical signs and growth trend, and confirm age and measurements."
  }
}
```

## growth-girl-24m-wasted

- [x] Correct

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
        "scheme": "impow",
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
      "note": "Signals only, using weight-for-length/height z-score (WHO) and MUAC 115/125 mm (WHO/UNICEF community cut-offs). Severe acute malnutrition is also diagnosed by bilateral pitting oedema, which this endpoint cannot assess; check for it, and follow the Malawi IMPOW guideline."
    },
    "note": "Screening aid only, not a diagnosis. Each indicator is the same calculation as its own endpoint (/length-height-for-age, /weight-for-age, /weight-for-length-height, /bmi-for-age-under-5 or /bmi-for-age, /hc-for-age, /muac-for-age, /muac/classify). Indicators without the needed measurement, or outside their WHO age range, are listed in not_assessed. A bad value in one measurement only errors that indicator. attention lists everything outside the normal range, most serious first (severity: severe, concern, watch). acute_malnutrition_signals combines weight-for-length/height and MUAC but cannot assess oedema. Interpret with the child's history, clinical signs and growth trend, and confirm age and measurements."
  }
}
```

## growth-boy-6m-hc

- [x] Correct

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
      "note": "Signals only, using weight-for-length/height z-score (WHO) and MUAC 115/125 mm (WHO/UNICEF community cut-offs). Severe acute malnutrition is also diagnosed by bilateral pitting oedema, which this endpoint cannot assess; check for it, and follow the Malawi IMPOW guideline."
    },
    "note": "Screening aid only, not a diagnosis. Each indicator is the same calculation as its own endpoint (/length-height-for-age, /weight-for-age, /weight-for-length-height, /bmi-for-age-under-5 or /bmi-for-age, /hc-for-age, /muac-for-age, /muac/classify). Indicators without the needed measurement, or outside their WHO age range, are listed in not_assessed. A bad value in one measurement only errors that indicator. attention lists everything outside the normal range, most serious first (severity: severe, concern, watch). acute_malnutrition_signals combines weight-for-length/height and MUAC but cannot assess oedema. Interpret with the child's history, clinical signs and growth trend, and confirm age and measurements."
  }
}
```

## bmiage-girl-10y

- [x] Correct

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

- [x] Correct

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

- [x] Correct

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
    "scheme": "impow",
    "age_group": "6-59 months",
    "status": "severe",
    "muac_cm": 11,
    "cutoffs_cm": {
      "severe_below": 11.5,
      "normal_at_or_above": 12.5
    },
    "source": "Malawi Ministry of Health, Guidelines for Integrated Management and Prevention of Nutritional Oedema and Wasting (IMPOW), 3rd edition, January 2025",
    "note": "Screening aid only, not a diagnosis. Check for bilateral pitting oedema and assess weight-for-height/length or BMI-for-age. IMPOW cut-offs cover 6 months to under 15 years, and pregnant or breastfeeding women with maternal_status; other people aged 15 years and over use the Malawi NCST 2017 cut-offs."
  }
}
```

## muac-child-boundary-115

- [x] Correct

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
    "scheme": "impow",
    "age_group": "6-59 months",
    "status": "moderate",
    "muac_cm": 11.5,
    "cutoffs_cm": {
      "severe_below": 11.5,
      "normal_at_or_above": 12.5
    },
    "source": "Malawi Ministry of Health, Guidelines for Integrated Management and Prevention of Nutritional Oedema and Wasting (IMPOW), 3rd edition, January 2025",
    "note": "Screening aid only, not a diagnosis. Check for bilateral pitting oedema and assess weight-for-height/length or BMI-for-age. IMPOW cut-offs cover 6 months to under 15 years, and pregnant or breastfeeding women with maternal_status; other people aged 15 years and over use the Malawi NCST 2017 cut-offs."
  }
}
```

## muac-child-boundary-125

- [x] Correct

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
    "scheme": "impow",
    "age_group": "6-59 months",
    "status": "normal",
    "muac_cm": 12.5,
    "cutoffs_cm": {
      "severe_below": 11.5,
      "normal_at_or_above": 12.5
    },
    "source": "Malawi Ministry of Health, Guidelines for Integrated Management and Prevention of Nutritional Oedema and Wasting (IMPOW), 3rd edition, January 2025",
    "note": "Screening aid only, not a diagnosis. Check for bilateral pitting oedema and assess weight-for-height/length or BMI-for-age. IMPOW cut-offs cover 6 months to under 15 years, and pregnant or breastfeeding women with maternal_status; other people aged 15 years and over use the Malawi NCST 2017 cut-offs."
  }
}
```

## energy-woman-30y

- [x] Correct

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
      "formula": "10 x kg + 6.25 x cm - 5 x age - 161"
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

- [x] Correct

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

- [x] Correct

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

- [x] Correct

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

- [x] Correct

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

- [x] Correct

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

- [x] Correct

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

- [x] Correct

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

- [x] Correct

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

- [x] Correct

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

## foods-search-maize-flour

- [x] Correct

`GET /foods/search`

```json
{"q": "maize flour", "max_results": 5}
```

Answer (200):

```json
{
  "status": "success",
  "count": 5,
  "query": "maize flour",
  "data": [
    {
      "id": 29,
      "food_name": "Maize flour snack, fried, (Kadyaubwerere/Mbajira)",
      "category": "Staples",
      "measure": "100g",
      "weight_g": 100,
      "kcal": 149,
      "kj": 629,
      "protein_g": 3.9,
      "carbs_g": 26.5,
      "fat_g": 2.1,
      "fiber_g": 2,
      "vita_rae_mcg": 0,
      "vitc_mg": 0,
      "vitd_mcg": 0,
      "vitb12_mcg": 0,
      "folate_mcg": 7,
      "calcium_mg": 10,
      "iron_mg": 1.4,
      "zinc_mg": 0.65,
      "magnesium_mg": 37,
      "potassium_mg": 112,
      "sodium_mg": 4,
      "iodine_mcg": 1.12,
      "safa_g": null,
      "sugar_total_g": null,
      "mfct_code": "MW01_0029",
      "mfct_reference": "R39",
      "moisture_g": 65.1,
      "nitrogen_g": 0.63,
      "mufa_g": null,
      "pufa_g": null,
      "cholesterol_mg": 0,
      "carb_total_g": 28.5,
      "sugar_added_g": 1.74,
      "starch_g": null,
      "ash_g": 0.4,
      "phosphorus_mg": 1,
      "copper_mg": 0.09,
      "manganese_mcg": null,
      "selenium_mcg": 0,
      "vita_re_mcg": null,
      "thiamin_mg": 0.15,
      "riboflavin_mg": 0.04,
      "niacin_mg": 0.5,
      "vitb6_mg": 0.125,
      "pantothenic_acid_mg": 0,
      "biotin_mcg": 0,
      "vite_mg": 0.49,
      "phytate_mg": null,
      "data_quality_flags": "cholesterol_mg:assumed;added_sugar_g:low_confidence;vitamin_b12_mcg:assumed;vitamin_d_mcg:assumed",
      "_source": "foods",
      "_match_type": "fuzzy"
    },
    {
      "id": 32,
      "food_name": "Maize thick porridge, refined flour, (Nsima ya ufa oyera)",
      "category": "Staples",
      "measure": "100g",
      "weight_g": 100,
      "kcal": 85,
      "kj": 362,
      "protein_g": 1.8,
      "carbs_g": 16.7,
      "fat_g": 0.7,
      "fiber_g": 1.3,
      "vita_rae_mcg": null,
      "vitc_mg": 0,
      "vitd_mcg": 0,
      "vitb12_mcg": 0,
      "folate_mcg": 5,
      "calcium_mg": 5,
      "iron_mg": 0.3,
      "zinc_mg": 0.18,
      "magnesium_mg": 8,
      "potassium_mg": 22,
      "sodium_mg": null,
      "iodine_mcg": 1.7,
      "safa_g": null,
      "sugar_total_g": null,
      "mfct_code": "MW01_0032",
      "mfct_reference": "R15",
      "moisture_g": 79.3,
      "nitrogen_g": 0.28,
      "mufa_g": null,
      "pufa_g": null,
      "cholesterol_mg": 0,
      "carb_total_g": 18,
      "sugar_added_g": 0,
      "starch_g": null,
      "ash_g": 0.2,
      "phosphorus_mg": 23,
      "copper_mg": 0.02,
      "manganese_mcg": 29,
      "selenium_mcg": 0,
      "vita_re_mcg": null,
      "thiamin_mg": 0.07,
      "riboflavin_mg": 0.01,
      "niacin_mg": 0.3,
      "vitb6_mg": 0.078,
      "pantothenic_acid_mg": null,
      "biotin_mcg": null,
      "vite_mg": 0.11,
      "phytate_mg": null,
      "data_quality_flags": "cholesterol_mg:assumed;added_sugar_g:assumed;vitamin_b12_mcg:assumed;vitamin_d_mcg:assumed",
      "_source": "foods",
      "_match_type": "fuzzy"
    },
    {
      "id": 31,
      "food_name": "Maize thick porridge, degermed- dehulled flour, (Nsima ya galamilu)",
      "category": "Staples",
      "measure": "100g",
      "weight_g": 100,
      "kcal": 72,
      "kj": 306,
      "protein_g": 2.2,
      "carbs_g": 14.1,
      "fat_g": 0.8,
      "fiber_g": 0,
      "vita_rae_mcg": 0,
      "vitc_mg": 0,
      "vitd_mcg": 0,
      "vitb12_mcg": 0,
      "folate_mcg": 1,
      "calcium_mg": 5,
      "iron_mg": 0.2,
      "zinc_mg": 0.1,
      "magnesium_mg": 10,
      "potassium_mg": 26,
      "sodium_mg": 0,
      "iodine_mcg": 1.75,
      "safa_g": null,
      "sugar_total_g": null,
      "mfct_code": "MW01_0031",
      "mfct_reference": "R18",
      "moisture_g": 82.7,
      "nitrogen_g": 0.35,
      "mufa_g": null,
      "pufa_g": null,
      "cholesterol_mg": 0,
      "carb_total_g": 14.2,
      "sugar_added_g": 0,
      "starch_g": null,
      "ash_g": 0.2,
      "phosphorus_mg": 18,
      "copper_mg": 0.02,
      "manganese_mcg": null,
      "selenium_mcg": 0,
      "vita_re_mcg": null,
      "thiamin_mg": 0.02,
      "riboflavin_mg": 0.01,
      "niacin_mg": 0.1,
      "vitb6_mg": 0.014,
      "pantothenic_acid_mg": null,
      "biotin_mcg": null,
      "vite_mg": 0.08,
      "phytate_mg": null,
      "data_quality_flags": "cholesterol_mg:assumed;added_sugar_g:assumed;vitamin_b12_mcg:assumed;vitamin_d_mcg:assumed",
      "_source": "foods",
      "_match_type": "fuzzy"
    },
    {
      "id": 19,
      "food_name": "Flour, maize, white, whole, unfortified, raw, (Ufa wa mgaiwa )",
      "category": "Staples",
      "measure": "100g",
      "weight_g": 100,
      "kcal": 374,
      "kj": 1584,
      "protein_g": 10.4,
      "carbs_g": 65.5,
      "fat_g": 5.5,
      "fiber_g": 5.3,
      "vita_rae_mcg": 0,
      "vitc_mg": 0,
      "vitd_mcg": 0,
      "vitb12_mcg": 0,
      "folate_mcg": 25,
      "calcium_mg": 18,
      "iron_mg": 3.8,
      "zinc_mg": 1.71,
      "magnesium_mg": 92,
      "potassium_mg": 312,
      "sodium_mg": 11,
      "iodine_mcg": null,
      "safa_g": null,
      "sugar_total_g": null,
      "mfct_code": "MW01_0019",
      "mfct_reference": "6",
      "moisture_g": 12.3,
      "nitrogen_g": 1.66,
      "mufa_g": null,
      "pufa_g": null,
      "cholesterol_mg": 0,
      "carb_total_g": 70.8,
      "sugar_added_g": 0,
      "starch_g": null,
      "ash_g": 1,
      "phosphorus_mg": 2,
      "copper_mg": 0.23,
      "manganese_mcg": null,
      "selenium_mcg": null,
      "vita_re_mcg": null,
      "thiamin_mg": 0.5,
      "riboflavin_mg": 0.12,
      "niacin_mg": 1.4,
      "vitb6_mg": 0.367,
      "pantothenic_acid_mg": null,
      "biotin_mcg": null,
      "vite_mg": 1.29,
      "phytate_mg": null,
      "data_quality_flags": "cholesterol_mg:assumed;added_sugar_g:assumed",
      "_source": "foods",
      "_match_type": "fuzzy"
    },
    {
      "id": 21,
      "food_name": "Flour, maize-soy, commercial, raw, (Ufa wosakaniza chimanga ndi soya/ ufa wa likuni phala)",
      "category": "Staples",
      "measure": "100g",
      "weight_g": 100,
      "kcal": 403,
      "kj": 1703,
      "protein_g": 14.2,
      "carbs_g": 62.4,
      "fat_g": 8.2,
      "fiber_g": 5.9,
      "vita_rae_mcg": null,
      "vitc_mg": null,
      "vitd_mcg": 0,
      "vitb12_mcg": 0,
      "folate_mcg": null,
      "calcium_mg": null,
      "iron_mg": null,
      "zinc_mg": null,
      "magnesium_mg": null,
      "potassium_mg": null,
      "sodium_mg": null,
      "iodine_mcg": null,
      "safa_g": null,
      "sugar_total_g": null,
      "mfct_code": "MW01_0021",
      "mfct_reference": "6",
      "moisture_g": 6.6,
      "nitrogen_g": 2.26,
      "mufa_g": null,
      "pufa_g": null,
      "cholesterol_mg": 0,
      "carb_total_g": 68.2,
      "sugar_added_g": 0,
      "starch_g": null,
      "ash_g": 2.9,
      "phosphorus_mg": null,
      "copper_mg": null,
      "manganese_mcg": null,
      "selenium_mcg": null,
      "vita_re_mcg": null,
      "thiamin_mg": null,
      "riboflavin_mg": null,
      "niacin_mg": null,
      "vitb6_mg": null,
      "pantothenic_acid_mg": null,
      "biotin_mcg": null,
      "vite_mg": null,
      "phytate_mg": null,
      "data_quality_flags": "cholesterol_mg:assumed;added_sugar_g:assumed;vitamin_b12_mcg:assumed;vitamin_d_mcg:assumed",
      "_source": "foods",
      "_match_type": "fuzzy"
    }
  ]
}
```

## foods-search-beans

- [x] Correct

`GET /foods/search`

```json
{"q": "beans", "max_results": 5}
```

Answer (200):

```json
{
  "status": "success",
  "count": 5,
  "query": "beans",
  "data": [
    {
      "id": 75,
      "food_name": "Beans, boiled, (Nyemba zowilitsa)",
      "category": "Legume",
      "measure": "100g",
      "weight_g": 100,
      "kcal": 24,
      "kj": 101,
      "protein_g": 1.6,
      "carbs_g": 2.4,
      "fat_g": 0.1,
      "fiber_g": 1.7,
      "vita_rae_mcg": 0,
      "vitc_mg": 0,
      "vitd_mcg": 0,
      "vitb12_mcg": 0,
      "folate_mcg": 10,
      "calcium_mg": 7,
      "iron_mg": 0.43,
      "zinc_mg": 0.21,
      "magnesium_mg": 10,
      "potassium_mg": 68,
      "sodium_mg": 2,
      "iodine_mcg": 0.51,
      "safa_g": null,
      "sugar_total_g": null,
      "mfct_code": "MW02_0005",
      "mfct_reference": "R66A",
      "moisture_g": 93.8,
      "nitrogen_g": 0.26,
      "mufa_g": null,
      "pufa_g": null,
      "cholesterol_mg": 0,
      "carb_total_g": 4.2,
      "sugar_added_g": 0,
      "starch_g": null,
      "ash_g": 0.2,
      "phosphorus_mg": 26,
      "copper_mg": 0.03,
      "manganese_mcg": 99,
      "selenium_mcg": 0.7,
      "vita_re_mcg": null,
      "thiamin_mg": 0.02,
      "riboflavin_mg": 0.01,
      "niacin_mg": 0.1,
      "vitb6_mg": 0.015,
      "pantothenic_acid_mg": 0,
      "biotin_mcg": 0,
      "vite_mg": 0.02,
      "phytate_mg": null,
      "data_quality_flags": "cholesterol_mg:assumed;added_sugar_g:assumed;vitamin_b12_mcg:assumed;vitamin_d_mcg:assumed",
      "_source": "foods",
      "_match_type": "fuzzy"
    },
    {
      "id": 166,
      "food_name": "Green beans, raw, (Zitheba)",
      "category": "Vegetables",
      "measure": "100g",
      "weight_g": 100,
      "kcal": 38,
      "kj": 162,
      "protein_g": 2.1,
      "carbs_g": 3.8,
      "fat_g": 0.1,
      "fiber_g": 3.4,
      "vita_rae_mcg": null,
      "vitc_mg": 9,
      "vitd_mcg": 0,
      "vitb12_mcg": 0,
      "folate_mcg": 23,
      "calcium_mg": 51,
      "iron_mg": 1.3,
      "zinc_mg": 0.36,
      "magnesium_mg": 24,
      "potassium_mg": 265,
      "sodium_mg": 5,
      "iodine_mcg": null,
      "safa_g": 0.02,
      "sugar_total_g": null,
      "mfct_code": "MW04_0008",
      "mfct_reference": "10",
      "moisture_g": 89.7,
      "nitrogen_g": 0.34,
      "mufa_g": 0,
      "pufa_g": 0.05,
      "cholesterol_mg": 0,
      "carb_total_g": 7.2,
      "sugar_added_g": 0,
      "starch_g": null,
      "ash_g": 0.8,
      "phosphorus_mg": 45,
      "copper_mg": 0.11,
      "manganese_mcg": 250,
      "selenium_mcg": null,
      "vita_re_mcg": 36,
      "thiamin_mg": 0.07,
      "riboflavin_mg": 0.06,
      "niacin_mg": 0.8,
      "vitb6_mg": 0.07,
      "pantothenic_acid_mg": 0.17,
      "biotin_mcg": 6.1,
      "vite_mg": 0,
      "phytate_mg": null,
      "data_quality_flags": "cholesterol_mg:assumed;added_sugar_g:assumed;vitamin_b12_mcg:assumed;vitamin_d_mcg:assumed",
      "_source": "foods",
      "_match_type": "fuzzy"
    },
    {
      "id": 45,
      "food_name": "Plantain and bean casserole, (Mbalagha za nyemba)",
      "category": "Staples",
      "measure": "100g",
      "weight_g": 100,
      "kcal": 89,
      "kj": 376,
      "protein_g": 1.3,
      "carbs_g": 15.9,
      "fat_g": 1.8,
      "fiber_g": 0.9,
      "vita_rae_mcg": 18,
      "vitc_mg": 6,
      "vitd_mcg": 0,
      "vitb12_mcg": 0,
      "folate_mcg": 7,
      "calcium_mg": 88,
      "iron_mg": 2,
      "zinc_mg": 0.83,
      "magnesium_mg": 37,
      "potassium_mg": 132,
      "sodium_mg": 4,
      "iodine_mcg": 0.16,
      "safa_g": 0.18,
      "sugar_total_g": null,
      "mfct_code": "MW01_0045",
      "mfct_reference": "R66",
      "moisture_g": 77.3,
      "nitrogen_g": 0.21,
      "mufa_g": 0.35,
      "pufa_g": 1.17,
      "cholesterol_mg": 0,
      "carb_total_g": 16.8,
      "sugar_added_g": 0,
      "starch_g": null,
      "ash_g": 0.6,
      "phosphorus_mg": 28,
      "copper_mg": 0.52,
      "manganese_mcg": 28,
      "selenium_mcg": 1.7,
      "vita_re_mcg": 0,
      "thiamin_mg": 0.03,
      "riboflavin_mg": 0.02,
      "niacin_mg": 0.3,
      "vitb6_mg": 0.111,
      "pantothenic_acid_mg": 0,
      "biotin_mcg": 0,
      "vite_mg": 0.89,
      "phytate_mg": null,
      "data_quality_flags": "cholesterol_mg:assumed;added_sugar_g:assumed;vitamin_b12_mcg:assumed;vitamin_d_mcg:assumed",
      "_source": "foods",
      "_match_type": "fuzzy"
    },
    {
      "id": 159,
      "food_name": "Bean, lima, green, fresh, Phaseolus lunatus, (Kabaifa/Kamumpanda)",
      "category": "Vegetables",
      "measure": "100g",
      "weight_g": 100,
      "kcal": 132,
      "kj": 561,
      "protein_g": 7.8,
      "carbs_g": 17.5,
      "fat_g": 1,
      "fiber_g": 5.6,
      "vita_rae_mcg": 11,
      "vitc_mg": 27,
      "vitd_mcg": 0,
      "vitb12_mcg": 0,
      "folate_mcg": null,
      "calcium_mg": 29,
      "iron_mg": 3.6,
      "zinc_mg": 1.3,
      "magnesium_mg": 66,
      "potassium_mg": 660,
      "sodium_mg": 17,
      "iodine_mcg": null,
      "safa_g": null,
      "sugar_total_g": 0,
      "mfct_code": "MW04_0001",
      "mfct_reference": "9",
      "moisture_g": 66,
      "nitrogen_g": 1.26,
      "mufa_g": null,
      "pufa_g": null,
      "cholesterol_mg": 0,
      "carb_total_g": 23.1,
      "sugar_added_g": 0,
      "starch_g": null,
      "ash_g": 2.2,
      "phosphorus_mg": 161,
      "copper_mg": 0.3,
      "manganese_mcg": 700,
      "selenium_mcg": 2.1,
      "vita_re_mcg": null,
      "thiamin_mg": 0.25,
      "riboflavin_mg": 0.12,
      "niacin_mg": 1.7,
      "vitb6_mg": 0.232,
      "pantothenic_acid_mg": 0.28,
      "biotin_mcg": null,
      "vite_mg": 0.37,
      "phytate_mg": null,
      "data_quality_flags": "cholesterol_mg:assumed;total_sugar_g:assumed;added_sugar_g:assumed",
      "_source": "foods",
      "_match_type": "fuzzy"
    },
    {
      "id": 74,
      "food_name": "Bean, kidney, dry, Phaseolus vulgaris, (Nyemba zouma)",
      "category": "Legume",
      "measure": "100g",
      "weight_g": 100,
      "kcal": 343,
      "kj": 1455,
      "protein_g": 23.8,
      "carbs_g": 34.9,
      "fat_g": 0.8,
      "fiber_g": 25.1,
      "vita_rae_mcg": 0,
      "vitc_mg": 5,
      "vitd_mcg": 0,
      "vitb12_mcg": 0,
      "folate_mcg": 397,
      "calcium_mg": 90,
      "iron_mg": 7.7,
      "zinc_mg": 3.3,
      "magnesium_mg": 172,
      "potassium_mg": 1397,
      "sodium_mg": 27,
      "iodine_mcg": null,
      "safa_g": null,
      "sugar_total_g": null,
      "mfct_code": "MW02_0004",
      "mfct_reference": "9",
      "moisture_g": 11,
      "nitrogen_g": 3.8,
      "mufa_g": null,
      "pufa_g": null,
      "cholesterol_mg": 0,
      "carb_total_g": 60,
      "sugar_added_g": 0,
      "starch_g": null,
      "ash_g": 3.6,
      "phosphorus_mg": 440,
      "copper_mg": 0.7,
      "manganese_mcg": 1420,
      "selenium_mcg": 10.4,
      "vita_re_mcg": null,
      "thiamin_mg": 0.54,
      "riboflavin_mg": 0.22,
      "niacin_mg": 2.1,
      "vitb6_mg": 0.4,
      "pantothenic_acid_mg": null,
      "biotin_mcg": null,
      "vite_mg": 0.22,
      "phytate_mg": null,
      "data_quality_flags": "cholesterol_mg:assumed;added_sugar_g:assumed",
      "_source": "foods",
      "_match_type": "fuzzy"
    }
  ]
}
```

## foods-search-typo

- [x] Correct

`GET /foods/search`

```json
{"q": "grounnut", "max_results": 5}
```

Answer (200):

```json
{
  "status": "success",
  "count": 5,
  "query": "grounnut",
  "data": [
    {
      "id": 80,
      "food_name": "Flour, groundnut, Arachis hypogaea, (Nsinjilo)",
      "category": "Legume",
      "measure": "100g",
      "weight_g": 100,
      "kcal": 583,
      "kj": 2420,
      "protein_g": 25.6,
      "carbs_g": 10.2,
      "fat_g": 44.6,
      "fiber_g": 9.5,
      "vita_rae_mcg": 0,
      "vitc_mg": 0,
      "vitd_mcg": 0,
      "vitb12_mcg": 0,
      "folate_mcg": 108,
      "calcium_mg": 83,
      "iron_mg": 3.8,
      "zinc_mg": 2.8,
      "magnesium_mg": 187,
      "potassium_mg": 892,
      "sodium_mg": 18,
      "iodine_mcg": null,
      "safa_g": null,
      "sugar_total_g": null,
      "mfct_code": "MW02_0010",
      "mfct_reference": "9",
      "moisture_g": 8,
      "nitrogen_g": 4.09,
      "mufa_g": null,
      "pufa_g": null,
      "cholesterol_mg": 0,
      "carb_total_g": 19.7,
      "sugar_added_g": 0,
      "starch_g": null,
      "ash_g": 2,
      "phosphorus_mg": 455,
      "copper_mg": 0.8,
      "manganese_mcg": 930,
      "selenium_mcg": null,
      "vita_re_mcg": null,
      "thiamin_mg": 0.86,
      "riboflavin_mg": 0.14,
      "niacin_mg": 9.5,
      "vitb6_mg": 0.577,
      "pantothenic_acid_mg": null,
      "biotin_mcg": null,
      "vite_mg": 10.6,
      "phytate_mg": null,
      "data_quality_flags": "cholesterol_mg:assumed;added_sugar_g:assumed;fiber_g:low_confidence",
      "_source": "foods",
      "_match_type": "fuzzy"
    },
    {
      "id": 84,
      "food_name": "Groundnut, dry, Arachis hypogae, (Mtedza wouma)",
      "category": "Legume",
      "measure": "100g",
      "weight_g": 100,
      "kcal": 597,
      "kj": 2481,
      "protein_g": 23.2,
      "carbs_g": 14.6,
      "fat_g": 45.8,
      "fiber_g": 8.5,
      "vita_rae_mcg": 0,
      "vitc_mg": 0,
      "vitd_mcg": 0,
      "vitb12_mcg": 0,
      "folate_mcg": 110,
      "calcium_mg": 45,
      "iron_mg": 2.1,
      "zinc_mg": 2.32,
      "magnesium_mg": 200,
      "potassium_mg": 725,
      "sodium_mg": 6,
      "iodine_mcg": null,
      "safa_g": null,
      "sugar_total_g": null,
      "mfct_code": "MW02_0014",
      "mfct_reference": "10",
      "moisture_g": 6.5,
      "nitrogen_g": 3.72,
      "mufa_g": null,
      "pufa_g": null,
      "cholesterol_mg": 0,
      "carb_total_g": 23.1,
      "sugar_added_g": 0,
      "starch_g": null,
      "ash_g": 2.3,
      "phosphorus_mg": 358,
      "copper_mg": 0.93,
      "manganese_mcg": null,
      "selenium_mcg": 2.9,
      "vita_re_mcg": null,
      "thiamin_mg": 0.87,
      "riboflavin_mg": 0.14,
      "niacin_mg": 15.5,
      "vitb6_mg": 0.589,
      "pantothenic_acid_mg": null,
      "biotin_mcg": null,
      "vite_mg": 10.88,
      "phytate_mg": null,
      "data_quality_flags": "cholesterol_mg:assumed;added_sugar_g:assumed",
      "_source": "foods",
      "_match_type": "fuzzy"
    },
    {
      "id": 85,
      "food_name": "Groundnut, dry, boiled, Arachis hypogae, (Mtedza wouma wophika)",
      "category": "Legume",
      "measure": "100g",
      "weight_g": 100,
      "kcal": 324,
      "kj": 1345,
      "protein_g": 12.2,
      "carbs_g": 7.9,
      "fat_g": 25,
      "fiber_g": 4.6,
      "vita_rae_mcg": 0,
      "vitc_mg": 0,
      "vitd_mcg": 0,
      "vitb12_mcg": 0,
      "folate_mcg": 60,
      "calcium_mg": 41,
      "iron_mg": 2.1,
      "zinc_mg": 1.4,
      "magnesium_mg": 123,
      "potassium_mg": 510,
      "sodium_mg": 15,
      "iodine_mcg": null,
      "safa_g": null,
      "sugar_total_g": null,
      "mfct_code": "MW02_0015",
      "mfct_reference": "9",
      "moisture_g": 49,
      "nitrogen_g": 1.95,
      "mufa_g": null,
      "pufa_g": null,
      "cholesterol_mg": 0,
      "carb_total_g": 12.6,
      "sugar_added_g": 0,
      "starch_g": null,
      "ash_g": 1.3,
      "phosphorus_mg": 265,
      "copper_mg": 0.4,
      "manganese_mcg": 650,
      "selenium_mcg": null,
      "vita_re_mcg": null,
      "thiamin_mg": 0.47,
      "riboflavin_mg": 0.08,
      "niacin_mg": 8.4,
      "vitb6_mg": 0.321,
      "pantothenic_acid_mg": null,
      "biotin_mcg": null,
      "vite_mg": 5.93,
      "phytate_mg": null,
      "data_quality_flags": "cholesterol_mg:assumed;added_sugar_g:assumed",
      "_source": "foods",
      "_match_type": "fuzzy"
    },
    {
      "id": 67,
      "food_name": "Sweet potatoes, boiled, with groundnut flour, (Futali wa mbatata yakholowa)",
      "category": "Staples",
      "measure": "100g",
      "weight_g": 100,
      "kcal": 95,
      "kj": 399,
      "protein_g": 3.1,
      "carbs_g": 10.6,
      "fat_g": 3.4,
      "fiber_g": 2.4,
      "vita_rae_mcg": 564,
      "vitc_mg": 15,
      "vitd_mcg": 0,
      "vitb12_mcg": 0,
      "folate_mcg": 13,
      "calcium_mg": 24,
      "iron_mg": 0.6,
      "zinc_mg": 0.52,
      "magnesium_mg": 23,
      "potassium_mg": 214,
      "sodium_mg": 8,
      "iodine_mcg": 0.44,
      "safa_g": null,
      "sugar_total_g": null,
      "mfct_code": "MW01_0067",
      "mfct_reference": "R08",
      "moisture_g": 78.2,
      "nitrogen_g": 0.49,
      "mufa_g": null,
      "pufa_g": null,
      "cholesterol_mg": 0,
      "carb_total_g": 13.1,
      "sugar_added_g": 0,
      "starch_g": null,
      "ash_g": 0.6,
      "phosphorus_mg": 63,
      "copper_mg": 0.06,
      "manganese_mcg": 69,
      "selenium_mcg": 0,
      "vita_re_mcg": null,
      "thiamin_mg": 0.08,
      "riboflavin_mg": 0.04,
      "niacin_mg": 1.3,
      "vitb6_mg": 0.165,
      "pantothenic_acid_mg": 0,
      "biotin_mcg": null,
      "vite_mg": 0.95,
      "phytate_mg": null,
      "data_quality_flags": "cholesterol_mg:assumed;added_sugar_g:assumed;vitamin_b12_mcg:assumed;vitamin_d_mcg:assumed",
      "_source": "foods",
      "_match_type": "fuzzy"
    },
    {
      "id": 83,
      "food_name": "Groundnut sauce, (Thendo)",
      "category": "Legume",
      "measure": "100g",
      "weight_g": 100,
      "kcal": 98,
      "kj": 409,
      "protein_g": 4.2,
      "carbs_g": 3.1,
      "fat_g": 6.8,
      "fiber_g": 1.9,
      "vita_rae_mcg": 12,
      "vitc_mg": 4,
      "vitd_mcg": 0,
      "vitb12_mcg": 0,
      "folate_mcg": 16,
      "calcium_mg": 161,
      "iron_mg": 3.4,
      "zinc_mg": 1.49,
      "magnesium_mg": 40,
      "potassium_mg": 209,
      "sodium_mg": 5,
      "iodine_mcg": 0.78,
      "safa_g": null,
      "sugar_total_g": null,
      "mfct_code": "MW02_0013",
      "mfct_reference": "R09",
      "moisture_g": 83.9,
      "nitrogen_g": 0.67,
      "mufa_g": null,
      "pufa_g": null,
      "cholesterol_mg": 0,
      "carb_total_g": 5,
      "sugar_added_g": 0,
      "starch_g": null,
      "ash_g": 0.5,
      "phosphorus_mg": 78,
      "copper_mg": 1.1,
      "manganese_mcg": 127,
      "selenium_mcg": 3.2,
      "vita_re_mcg": null,
      "thiamin_mg": 0.12,
      "riboflavin_mg": 0.03,
      "niacin_mg": 1.5,
      "vitb6_mg": 0.112,
      "pantothenic_acid_mg": 0.01,
      "biotin_mcg": null,
      "vite_mg": 1.77,
      "phytate_mg": null,
      "data_quality_flags": "cholesterol_mg:assumed;added_sugar_g:assumed;vitamin_b12_mcg:assumed;vitamin_d_mcg:assumed",
      "_source": "foods",
      "_match_type": "fuzzy"
    }
  ]
}
```

## foods-search-brand

- [x] Correct

`GET /foods/search`

```json
{"brand": "mill", "max_results": 5}
```

Answer (200):

```json
{
  "status": "success",
  "count": 1,
  "brand": "mill",
  "data": [
    {
      "id": 9,
      "product_name": "Honey Nut Cheerios",
      "brand": "General Mills",
      "barcode": null,
      "serving_size_g": 100,
      "energy_kcal": 379.31,
      "protein_g": 10.34,
      "carbs_g": 79.31,
      "fat_g": 5.17,
      "sugar_g": 31.03,
      "fiber_g": 6.9,
      "sodium_mg": 551.72,
      "status": "approved",
      "submitted_at": "<datetime>",
      "source": "ocr_ai",
      "ai_confidence": 0.95,
      "ocr_raw": {
        "per": "serving",
        "brand": "General Mills",
        "fat_g": 1.5,
        "salt_g": null,
        "barcode": null,
        "carbs_g": 23,
        "fiber_g": 2,
        "sugars_g": 9,
        "allergens": null,
        "protein_g": 3,
        "sodium_mg": 160,
        "confidence": 0.95,
        "energy_kcal": 110,
        "product_name": "Honey Nut Cheerios",
        "serving_size": "3/4 cup (29 g)",
        "label_detected": true,
        "saturated_fat_g": 0.3,
        "ingredients_text": null
      },
      "serving_size": "3/4 cup (29 g)",
      "saturated_fat_g": 1.03,
      "sugars_g": null,
      "salt_g": null,
      "ingredients_text": null,
      "allergens": null,
      "reviewed_at": null,
      "rejection_reason": null,
      "duplicate_of": null,
      "calcium_mg": null,
      "iron_mg": null,
      "zinc_mg": null,
      "magnesium_mg": null,
      "potassium_mg": null,
      "folate_mcg": null,
      "vita_rae_mcg": null,
      "vitc_mg": null,
      "vitd_mcg": null,
      "vitb12_mcg": null,
      "iodine_mcg": null,
      "_source": "packaged_foods",
      "_match_type": "brand",
      "_score": 0.8
    }
  ]
}
```

## foods-search-ingredient

- [x] Correct

`GET /foods/search`

```json
{"ingredient": "sugar", "max_results": 5}
```

Answer (200):

```json
{
  "status": "success",
  "count": 2,
  "ingredient": "sugar",
  "data": [
    {
      "id": 16,
      "product_name": "Pop-Tarts toaster pastries",
      "brand": "Kellogg's",
      "barcode": "36USC220506",
      "serving_size_g": 100,
      "energy_kcal": 420,
      "protein_g": 4,
      "carbs_g": 68,
      "fat_g": 16,
      "sugar_g": 24,
      "fiber_g": null,
      "sodium_mg": 380,
      "status": "approved",
      "submitted_at": "<datetime>",
      "source": "ocr_ai",
      "ai_confidence": 0.95,
      "ocr_raw": {
        "per": "serving",
        "brand": "Kellogg's",
        "fat_g": 8,
        "salt_g": null,
        "barcode": "36USC220506",
        "carbs_g": 34,
        "fiber_g": null,
        "sugars_g": 12,
        "allergens": "CONTAINS WHEAT AND SOY INGREDIENTS.",
        "protein_g": 2,
        "sodium_mg": 190,
        "confidence": 0.95,
        "energy_kcal": 210,
        "product_name": "Pop-Tarts toaster pastries",
        "serving_size": "1 Pastry (50g)",
        "label_detected": true,
        "saturated_fat_g": 2.5,
        "ingredients_text": "ENRICHED FLOUR (WHEAT FLOUR, NIACIN, REDUCED IRON, VITAMIN B1 [THIAMIN MONONITRATE], VITAMIN B2 [RIBOFLAVIN], FOLIC ACID), SOYBEAN AND PALM OIL (WITH TBHQ FOR FRESHNESS), SUGAR, CORN SYRUP, DEXTROSE, HIGH FRUCTOSE CORN SYRUP, CRACKER MEAL, CONTAINS TWO PERCENT OR LESS OF MOLASSES, SALT, CALCIUM CARBONATE, LEAVENING (BAKING SODA, SODIUM ACID PYROPHOSPHATE, MONOCALCIUM PHOSPHATE), CINNAMON, WHEAT STARCH, SOY OIL, THIN, VITAMIN A PALMITATE, NIACINAMIDE, REDUCED IRON, VITAMIN B6 (PYRIDOXINE HYDROCHLORIDE), VITAMIN B2 (RIBOFLAVIN), VITAMIN B1 (THIAMIN HYDROCHLORIDE)."
      },
      "serving_size": "1 Pastry (50g)",
      "saturated_fat_g": 5,
      "sugars_g": null,
      "salt_g": null,
      "ingredients_text": "ENRICHED FLOUR (WHEAT FLOUR, NIACIN, REDUCED IRON, VITAMIN B1 [THIAMIN MONONITRATE], VITAMIN B2 [RIBOFLAVIN], FOLIC ACID), SOYBEAN AND PALM OIL (WITH TBHQ FOR FRESHNESS), SUGAR, CORN SYRUP, DEXTROSE, HIGH FRUCTOSE CORN SYRUP, CRACKER MEAL, CONTAINS TWO PERCENT OR LESS OF MOLASSES, SALT, CALCIUM CARBONATE, LEAVENING (BAKING SODA, SODIUM ACID PYROPHOSPHATE, MONOCALCIUM PHOSPHATE), CINNAMON, WHEAT STARCH, SOY OIL, THIN, VITAMIN A PALMITATE, NIACINAMIDE, REDUCED IRON, VITAMIN B6 (PYRIDOXINE HYDROCHLORIDE), VITAMIN B2 (RIBOFLAVIN), VITAMIN B1 (THIAMIN HYDROCHLORIDE).",
      "allergens": "CONTAINS WHEAT AND SOY INGREDIENTS.",
      "reviewed_at": null,
      "rejection_reason": null,
      "duplicate_of": null,
      "calcium_mg": null,
      "iron_mg": null,
      "zinc_mg": null,
      "magnesium_mg": null,
      "potassium_mg": null,
      "folate_mcg": null,
      "vita_rae_mcg": null,
      "vitc_mg": null,
      "vitd_mcg": null,
      "vitb12_mcg": null,
      "iodine_mcg": null,
      "_source": "packaged_foods",
      "_match_type": "ingredient",
      "_score": 1
    },
    {
      "id": 31,
      "product_name": "More! Long Life Yoghurt Drink",
      "brand": "More!",
      "barcode": "6009678591340",
      "serving_size_g": 100,
      "energy_kcal": 79,
      "protein_g": 2.34,
      "carbs_g": 13.2,
      "fat_g": 1.8,
      "sugar_g": null,
      "fiber_g": 0,
      "sodium_mg": 46,
      "status": "approved",
      "submitted_at": "<datetime>",
      "source": "ocr_ai",
      "ai_confidence": 0.95,
      "ocr_raw": {
        "per": "100ml",
        "brand": "More!",
        "fat_g": 1.8,
        "salt_g": null,
        "barcode": "6009678591340",
        "carbs_g": 13.2,
        "fiber_g": 0,
        "iron_mg": null,
        "vitc_mg": null,
        "zinc_mg": null,
        "sugars_g": null,
        "vitd_mcg": null,
        "allergens": "Milk",
        "protein_g": 2.34,
        "sodium_mg": 46,
        "calcium_mg": 100,
        "confidence": 0.95,
        "folate_mcg": null,
        "iodine_mcg": null,
        "vitb12_mcg": null,
        "energy_kcal": 79,
        "magnesium_mg": null,
        "potassium_mg": null,
        "product_name": "Yoghurt Drink",
        "serving_size": "100ml",
        "vita_rae_mcg": null,
        "label_detected": true,
        "saturated_fat_g": null,
        "ingredients_text": "LOW FAT MILK, CANE SUGAR, STABILISER (E1422, E466, E412), ACIDIFIER (E270), VANILLA COMPOUND (E160B), YOGHURT CULTURES"
      },
      "serving_size": "100ml",
      "saturated_fat_g": null,
      "sugars_g": null,
      "salt_g": null,
      "ingredients_text": "LOW FAT MILK, CANE SUGAR, STABILISER (E1422, E466, E412), ACIDIFIER (E270), VANILLA COMPOUND (E160B), YOGHURT CULTURES",
      "allergens": "Milk",
      "reviewed_at": "<datetime>",
      "rejection_reason": null,
      "duplicate_of": null,
      "calcium_mg": 100,
      "iron_mg": null,
      "zinc_mg": null,
      "magnesium_mg": null,
      "potassium_mg": null,
      "folate_mcg": null,
      "vita_rae_mcg": null,
      "vitc_mg": null,
      "vitd_mcg": null,
      "vitb12_mcg": null,
      "iodine_mcg": null,
      "_source": "packaged_foods",
      "_match_type": "ingredient",
      "_score": 1
    }
  ]
}
```

## foods-search-combined

- [x] Correct

`GET /foods/search`

```json
{"q": "maize flour", "ingredient": "maize", "max_results": 3}
```

Answer (200):

```json
{
  "status": "success",
  "count": 3,
  "query": "maize flour",
  "ingredient": "maize",
  "data": [
    {
      "id": 29,
      "food_name": "Maize flour snack, fried, (Kadyaubwerere/Mbajira)",
      "category": "Staples",
      "measure": "100g",
      "weight_g": 100,
      "kcal": 149,
      "kj": 629,
      "protein_g": 3.9,
      "carbs_g": 26.5,
      "fat_g": 2.1,
      "fiber_g": 2,
      "vita_rae_mcg": 0,
      "vitc_mg": 0,
      "vitd_mcg": 0,
      "vitb12_mcg": 0,
      "folate_mcg": 7,
      "calcium_mg": 10,
      "iron_mg": 1.4,
      "zinc_mg": 0.65,
      "magnesium_mg": 37,
      "potassium_mg": 112,
      "sodium_mg": 4,
      "iodine_mcg": 1.12,
      "safa_g": null,
      "sugar_total_g": null,
      "mfct_code": "MW01_0029",
      "mfct_reference": "R39",
      "moisture_g": 65.1,
      "nitrogen_g": 0.63,
      "mufa_g": null,
      "pufa_g": null,
      "cholesterol_mg": 0,
      "carb_total_g": 28.5,
      "sugar_added_g": 1.74,
      "starch_g": null,
      "ash_g": 0.4,
      "phosphorus_mg": 1,
      "copper_mg": 0.09,
      "manganese_mcg": null,
      "selenium_mcg": 0,
      "vita_re_mcg": null,
      "thiamin_mg": 0.15,
      "riboflavin_mg": 0.04,
      "niacin_mg": 0.5,
      "vitb6_mg": 0.125,
      "pantothenic_acid_mg": 0,
      "biotin_mcg": 0,
      "vite_mg": 0.49,
      "phytate_mg": null,
      "data_quality_flags": "cholesterol_mg:assumed;added_sugar_g:low_confidence;vitamin_b12_mcg:assumed;vitamin_d_mcg:assumed",
      "_source": "foods",
      "_match_type": "fuzzy"
    },
    {
      "id": 32,
      "food_name": "Maize thick porridge, refined flour, (Nsima ya ufa oyera)",
      "category": "Staples",
      "measure": "100g",
      "weight_g": 100,
      "kcal": 85,
      "kj": 362,
      "protein_g": 1.8,
      "carbs_g": 16.7,
      "fat_g": 0.7,
      "fiber_g": 1.3,
      "vita_rae_mcg": null,
      "vitc_mg": 0,
      "vitd_mcg": 0,
      "vitb12_mcg": 0,
      "folate_mcg": 5,
      "calcium_mg": 5,
      "iron_mg": 0.3,
      "zinc_mg": 0.18,
      "magnesium_mg": 8,
      "potassium_mg": 22,
      "sodium_mg": null,
      "iodine_mcg": 1.7,
      "safa_g": null,
      "sugar_total_g": null,
      "mfct_code": "MW01_0032",
      "mfct_reference": "R15",
      "moisture_g": 79.3,
      "nitrogen_g": 0.28,
      "mufa_g": null,
      "pufa_g": null,
      "cholesterol_mg": 0,
      "carb_total_g": 18,
      "sugar_added_g": 0,
      "starch_g": null,
      "ash_g": 0.2,
      "phosphorus_mg": 23,
      "copper_mg": 0.02,
      "manganese_mcg": 29,
      "selenium_mcg": 0,
      "vita_re_mcg": null,
      "thiamin_mg": 0.07,
      "riboflavin_mg": 0.01,
      "niacin_mg": 0.3,
      "vitb6_mg": 0.078,
      "pantothenic_acid_mg": null,
      "biotin_mcg": null,
      "vite_mg": 0.11,
      "phytate_mg": null,
      "data_quality_flags": "cholesterol_mg:assumed;added_sugar_g:assumed;vitamin_b12_mcg:assumed;vitamin_d_mcg:assumed",
      "_source": "foods",
      "_match_type": "fuzzy"
    },
    {
      "id": 31,
      "food_name": "Maize thick porridge, degermed- dehulled flour, (Nsima ya galamilu)",
      "category": "Staples",
      "measure": "100g",
      "weight_g": 100,
      "kcal": 72,
      "kj": 306,
      "protein_g": 2.2,
      "carbs_g": 14.1,
      "fat_g": 0.8,
      "fiber_g": 0,
      "vita_rae_mcg": 0,
      "vitc_mg": 0,
      "vitd_mcg": 0,
      "vitb12_mcg": 0,
      "folate_mcg": 1,
      "calcium_mg": 5,
      "iron_mg": 0.2,
      "zinc_mg": 0.1,
      "magnesium_mg": 10,
      "potassium_mg": 26,
      "sodium_mg": 0,
      "iodine_mcg": 1.75,
      "safa_g": null,
      "sugar_total_g": null,
      "mfct_code": "MW01_0031",
      "mfct_reference": "R18",
      "moisture_g": 82.7,
      "nitrogen_g": 0.35,
      "mufa_g": null,
      "pufa_g": null,
      "cholesterol_mg": 0,
      "carb_total_g": 14.2,
      "sugar_added_g": 0,
      "starch_g": null,
      "ash_g": 0.2,
      "phosphorus_mg": 18,
      "copper_mg": 0.02,
      "manganese_mcg": null,
      "selenium_mcg": 0,
      "vita_re_mcg": null,
      "thiamin_mg": 0.02,
      "riboflavin_mg": 0.01,
      "niacin_mg": 0.1,
      "vitb6_mg": 0.014,
      "pantothenic_acid_mg": null,
      "biotin_mcg": null,
      "vite_mg": 0.08,
      "phytate_mg": null,
      "data_quality_flags": "cholesterol_mg:assumed;added_sugar_g:assumed;vitamin_b12_mcg:assumed;vitamin_d_mcg:assumed",
      "_source": "foods",
      "_match_type": "fuzzy"
    }
  ]
}
```

## foods-autocomplete

- [x] Correct

`GET /foods/autocomplete`

```json
{"q": "swee", "max_results": 5}
```

Answer (200):

```json
{
  "status": "success",
  "query": "swee",
  "expanded_terms": [
    "mbatata",
    "sweet potato"
  ],
  "data": [
    {
      "name": "Sweet potato fritters, (Zitumbuwa za mbatata)",
      "_match_type": "local_fct",
      "id": 62,
      "category": "Staples"
    },
    {
      "name": "Sweet potato, orange fleshed, raw, (Mbatata yofiila mkati)",
      "_match_type": "local_fct",
      "id": 63,
      "category": "Staples"
    },
    {
      "name": "Sweet potato, white-fleshed, raw, Ipomoea batatas, (Mbatata zoyera mkati)",
      "_match_type": "local_fct",
      "id": 65,
      "category": "Staples"
    },
    {
      "name": "Sweet potatoes, boiled, with groundnut flour, (Futali wa mbatata yakholowa)",
      "_match_type": "local_fct",
      "id": 67,
      "category": "Staples"
    },
    {
      "name": "Sweet potato, orange fleshed, with milk, (Mbatata yofiila mkati yothira mkaka)",
      "_match_type": "local_fct",
      "id": 64,
      "category": "Staples"
    }
  ]
}
```

## foods-local-categories

- [x] Correct

`GET /foods/local-categories`

```json
{}
```

Answer (200):

```json
{
  "status": "success",
  "count": 8,
  "data": [
    {
      "name": "Animal",
      "count": 69
    },
    {
      "name": "Baby foods",
      "count": 84
    },
    {
      "name": "Fats and Oils",
      "count": 5
    },
    {
      "name": "Fruits",
      "count": 25
    },
    {
      "name": "Legume",
      "count": 19
    },
    {
      "name": "Miscellaneous",
      "count": 8
    },
    {
      "name": "Staples",
      "count": 70
    },
    {
      "name": "Vegetables",
      "count": 36
    }
  ]
}
```

## careplan-adult-hiv

- [ ] Correct

`POST /care-plan/adime`

```json
{"patient": {"sex": "female", "age_years": 34, "setting": "hospital"}, "anthropometry": {"weight_kg": 41, "height_cm": 160, "usual_weight_kg": 50, "weight_loss_days": 91}, "clinical": {"conditions": ["advanced HIV"], "appetite": "poor"}, "diet": {"energy_kcal": 700, "protein_g": 25}}
```

Answer (200):

```json
{
  "status": "success",
  "message": "Care plan (ADIME)",
  "data": {
    "subject": {
      "name": null,
      "id": null,
      "sex": "female",
      "age_years": 34,
      "age_months": 408,
      "setting": "hospital",
      "group": "adult"
    },
    "status": "draft_for_clinician_review",
    "adime": {
      "assessment": {
        "anthropometric": {
          "weight_kg": 41,
          "height_cm": 160,
          "bmi": 16,
          "bmi_class": "moderate-thinness",
          "ncst": {
            "classification": "severe_undernutrition",
            "reasons": [
              "weight loss 18% (more than 10%)"
            ],
            "maternal": false,
            "source": "Malawi NCST guidelines for adolescents and adults, 2nd edition, November 2017"
          }
        },
        "weight_history": {
          "usual_weight_kg": 50,
          "loss_percent": 18,
          "period_days": 91,
          "significance": "severe",
          "interval": "3 months",
          "intentional": false
        },
        "biochemical": null,
        "clinical": null,
        "client_history": {
          "conditions": [
            "advanced HIV"
          ],
          "symptoms": [],
          "appetite": "poor"
        },
        "dietary": {
          "reported_intake": {
            "energy_kcal": 700,
            "protein_g": 25
          },
          "energy_percent_of_estimated_needs": 57,
          "protein_percent_of_target": 49
        },
        "requirements": {
          "energy": {
            "recommended": {
              "id": "weight_based_30_kcal_per_kg",
              "kcal": 1230,
              "reason": "Provisional weight-based estimate of 30 kcal/kg/day (the usual clinical range is 25 to 35), used because no equation-based total energy estimate applied"
            },
            "ree": {
              "kcal": 1079,
              "method": "mifflin_st_jeor",
              "label": "Mifflin-St Jeor",
              "formula": "10 x kg + 6.25 x cm - 5 x age - 161"
            },
            "estimates": [],
            "stress": {
              "factors": [],
              "multiplier": 1,
              "ree_after_stress_kcal": 1079
            },
            "resting_energy_expenditure": {
              "kcal": 1079,
              "method": "mifflin_st_jeor",
              "note": "Energy at rest only. It is not the total energy requirement."
            },
            "total_energy_estimate": {
              "kcal": 1230,
              "kind": "provisional_weight_based",
              "provisional": true,
              "basis": "weight_based_30_kcal_per_kg",
              "includes": "A whole-day estimate from body weight. It is not built from REE, so it carries no activity or stress factor.",
              "ratio_to_ree": 1.14
            }
          },
          "protein": {
            "g_per_kg": 1.25,
            "range_g_per_kg": [
              1,
              1.5
            ],
            "basis": "Illness or malnutrition: usual clinical range 1.0 to 1.5 g/kg/day, midpoint used. Adjust to the condition and to renal and hepatic function"
          },
          "prescription_goal": "weight_gain"
        },
        "refeeding_risk": {
          "possible": true,
          "level": "significant",
          "method": "ASPEN 2020 consensus, adult Table 3 (da Silva et al., Nutr Clin Pract 2020;35(2):178-195)",
          "reasons": [
            "bmi: BMI 16: moderate 16 to 18.5, significant 16 or below (moderate)",
            "weight loss: 18% over 91 days (checked against 3 months, 6 months): moderate = 5% in 1 month, significant = 7.5% in 3 months or more than 10% in 6 months (significant)"
          ],
          "missing_information": [
            {
              "item": "intake_duration",
              "message": "How long intake has been little or none (or below 75% or 50% of requirement) was not supplied, so the intake criterion was not graded. Adequate intake is not assumed.",
              "action": "Add clinical.intake: {days_negligible?, days_below_75pct?, days_below_50pct?}."
            },
            {
              "item": "baseline_potassium",
              "message": "Baseline potassium is not available (no result was sent). It is not assumed to be normal.",
              "action": "Obtain it before nutrition starts. ASPEN advises checking potassium, magnesium and phosphorus first, and delaying the start or any increase in calories while any is severely low."
            },
            {
              "item": "baseline_phosphate",
              "message": "Baseline phosphate (phosphorus) is not available (no result was sent). It is not assumed to be normal.",
              "action": "Obtain it before nutrition starts. ASPEN advises checking potassium, magnesium and phosphorus first, and delaying the start or any increase in calories while any is severely low."
            },
            {
              "item": "baseline_magnesium",
              "message": "Baseline magnesium is not available (no result was sent). It is not assumed to be normal.",
              "action": "Obtain it before nutrition starts. ASPEN advises checking potassium, magnesium and phosphorus first, and delaying the start or any increase in calories while any is severely low."
            }
          ],
          "advice": "Baseline potassium, phosphate, magnesium are missing: check potassium, magnesium and phosphorus before nutrition starts (ASPEN). They are not assumed normal. Do not start at the goal. Starting target 410 to 820 kcal/day for the first 24 hours (10 to 20 kcal/kg). Advance by 33% of goal every 1-2 days. (ASPEN 2020 consensus, from the stored refeeding reference.)"
        },
        "refeeding_screen": {
          "method": "ASPEN 2020 consensus, adult Table 3 (da Silva et al., Nutr Clin Pract 2020;35(2):178-195)",
          "rule": "Significant risk: at least 1 criterion at 'significant'. Moderate risk: at least 2 criteria at 'moderate' or higher. ASPEN has no 'mild' category for adults.",
          "status": "at_risk",
          "level": "significant",
          "criteria": [
            {
              "criterion": "bmi",
              "level": "moderate",
              "value": 16,
              "basis": "BMI 16: moderate 16 to 18.5, significant 16 or below"
            },
            {
              "criterion": "weight_loss",
              "level": "significant",
              "value": 18,
              "basis": "18% over 91 days (checked against 3 months, 6 months): moderate = 5% in 1 month, significant = 7.5% in 3 months or more than 10% in 6 months"
            },
            {
              "criterion": "prefeeding_electrolytes",
              "level": "none",
              "basis": "no low result among those supplied; potassium, phosphate (phosphorus), magnesium not available, so this is not a normal result",
              "results": [
                {
                  "analyte": "potassium",
                  "state": "not_supplied"
                },
                {
                  "analyte": "phosphate",
                  "state": "not_supplied"
                },
                {
                  "analyte": "magnesium",
                  "state": "not_supplied"
                }
              ]
            }
          ],
          "reasons": [
            "bmi: BMI 16: moderate 16 to 18.5, significant 16 or below (moderate)",
            "weight loss: 18% over 91 days (checked against 3 months, 6 months): moderate = 5% in 1 month, significant = 7.5% in 3 months or more than 10% in 6 months (significant)"
          ],
          "not_graded": [],
          "missing_information": [
            {
              "item": "intake_duration",
              "message": "How long intake has been little or none (or below 75% or 50% of requirement) was not supplied, so the intake criterion was not graded. Adequate intake is not assumed.",
              "action": "Add clinical.intake: {days_negligible?, days_below_75pct?, days_below_50pct?}."
            },
            {
              "item": "baseline_potassium",
              "message": "Baseline potassium is not available (no result was sent). It is not assumed to be normal.",
              "action": "Obtain it before nutrition starts. ASPEN advises checking potassium, magnesium and phosphorus first, and delaying the start or any increase in calories while any is severely low."
            },
            {
              "item": "baseline_phosphate",
              "message": "Baseline phosphate (phosphorus) is not available (no result was sent). It is not assumed to be normal.",
              "action": "Obtain it before nutrition starts. ASPEN advises checking potassium, magnesium and phosphorus first, and delaying the start or any increase in calories while any is severely low."
            },
            {
              "item": "baseline_magnesium",
              "message": "Baseline magnesium is not available (no result was sent). It is not assumed to be normal.",
              "action": "Obtain it before nutrition starts. ASPEN advises checking potassium, magnesium and phosphorus first, and delaying the start or any increase in calories while any is severely low."
            }
          ],
          "not_scored_here": [
            "subcutaneous fat loss",
            "muscle mass loss",
            "comorbidity severity"
          ],
          "electrolytes_severely_low_reported": false,
          "note": "Refeeding risk: significant. Some information is missing (see missing_information), so the risk may be higher than shown."
        }
      },
      "diagnosis": {
        "statements": [
          {
            "code": "NC-3.2",
            "term": "Involuntary weight loss",
            "problem": "Involuntary weight loss",
            "domain": "clinical",
            "status": "provisional",
            "severity": "severe",
            "evidence_status": "supported",
            "signs": [
              "18% weight loss over 3 months",
              "usual 50 kg, now 41 kg"
            ],
            "evidence": {
              "confirmed": [
                {
                  "finding": "18% weight loss over 3 months",
                  "source": "weight history",
                  "basis": "calculated from the supplied weights and period"
                },
                {
                  "finding": "usual 50 kg, now 41 kg",
                  "source": "weight history",
                  "basis": "supplied weights"
                }
              ],
              "provisional": []
            },
            "etiology": "cause not stated (to be confirmed by the dietitian)",
            "etiology_detail": {
              "status": "not_established",
              "source": null,
              "basis": [],
              "linked_conditions": [],
              "pending": [],
              "note": "Medical condition(s) supplied (advanced HIV) are context only and were not used as the cause. Link one with clinical.etiologies if the dietitian confirms it."
            },
            "terminology": {
              "edition": "2006",
              "validated": true
            },
            "pes": "Involuntary weight loss related to cause not stated (to be confirmed by the dietitian) as evidenced by 18% weight loss over 3 months; usual 50 kg, now 41 kg."
          },
          {
            "code": "NC-3.1",
            "term": "Underweight",
            "problem": "Underweight",
            "domain": "clinical",
            "status": "provisional",
            "severity": "moderate",
            "evidence_status": "supported",
            "signs": [
              "BMI 16 kg/m2 (moderate thinness)"
            ],
            "evidence": {
              "confirmed": [
                {
                  "finding": "BMI 16 kg/m2 (moderate thinness)",
                  "source": "anthropometry",
                  "basis": "calculated from the supplied weight and height"
                }
              ],
              "provisional": []
            },
            "etiology": "cause not stated (to be confirmed by the dietitian)",
            "etiology_detail": {
              "status": "not_established",
              "source": null,
              "basis": [],
              "linked_conditions": [],
              "pending": [],
              "note": "Medical condition(s) supplied (advanced HIV) are context only and were not used as the cause. Link one with clinical.etiologies if the dietitian confirms it."
            },
            "terminology": {
              "edition": "2006",
              "validated": true
            },
            "pes": "Underweight related to cause not stated (to be confirmed by the dietitian) as evidenced by BMI 16 kg/m2 (moderate thinness)."
          },
          {
            "code": "NI-1.4",
            "term": "Inadequate energy intake",
            "problem": "Inadequate energy intake",
            "domain": "intake",
            "status": "provisional",
            "severity": "moderate",
            "evidence_status": "provisional_only",
            "signs": [
              "reported intake about 57% of estimated energy needs",
              "poor appetite"
            ],
            "evidence": {
              "confirmed": [],
              "provisional": [
                {
                  "finding": "reported intake about 57% of estimated energy needs",
                  "source": "dietary intake",
                  "basis": "reported intake against an estimated need",
                  "assumption": "intake is compared with a provisional weight-based energy estimate, not an equation-based need"
                },
                {
                  "finding": "poor appetite",
                  "source": "clinical history",
                  "basis": "reported, not measured",
                  "assumption": "appetite is the patient's or carer's report, not a measurement"
                }
              ]
            },
            "etiology": "cause not stated (to be confirmed by the dietitian)",
            "etiology_detail": {
              "status": "not_established",
              "source": null,
              "basis": [],
              "linked_conditions": [],
              "pending": [],
              "note": "Medical condition(s) supplied (advanced HIV) are context only and were not used as the cause. Link one with clinical.etiologies if the dietitian confirms it."
            },
            "terminology": {
              "edition": "2006",
              "validated": true
            },
            "pes": "Inadequate energy intake related to cause not stated (to be confirmed by the dietitian) as evidenced by [provisional, to be confirmed: reported intake about 57% of estimated energy needs; poor appetite]."
          },
          {
            "code": "NI-52.1",
            "term": "Inadequate protein intake",
            "problem": "Inadequate protein intake",
            "domain": "intake",
            "status": "provisional",
            "severity": "severe",
            "evidence_status": "provisional_only",
            "signs": [
              "reported protein about 49% of target"
            ],
            "evidence": {
              "confirmed": [],
              "provisional": [
                {
                  "finding": "reported protein about 49% of target",
                  "source": "dietary intake",
                  "basis": "reported intake against a reference target",
                  "assumption": "intake is a single reported value, not a multi-day dietary assessment"
                }
              ]
            },
            "etiology": "cause not stated (to be confirmed by the dietitian)",
            "etiology_detail": {
              "status": "not_established",
              "source": null,
              "basis": [],
              "linked_conditions": [],
              "pending": [],
              "note": "Medical condition(s) supplied (advanced HIV) are context only and were not used as the cause. Link one with clinical.etiologies if the dietitian confirms it."
            },
            "terminology": {
              "edition": "2006",
              "validated": true
            },
            "pes": "Inadequate protein intake related to cause not stated (to be confirmed by the dietitian) as evidenced by [provisional, to be confirmed: reported protein about 49% of target]."
          }
        ],
        "none_identified": false,
        "context_conditions": [
          "advanced HIV"
        ],
        "terminology": {
          "configured_edition": "2006",
          "validated": true,
          "issues": []
        },
        "suppressed": [],
        "merged_codes": [],
        "not_supported": [],
        "note": "Provisional, from rules over the supplied findings. Each sign is marked confirmed or provisional (evidence). The 'related to' part is never taken from the medical condition: it is what the clinician supplied under clinical.etiologies, a reported symptom that limits intake (provisional), or 'not stated'."
      },
      "intervention": {
        "prescription": {
          "energy_kcal": null,
          "energy_basis": "Severe undernutrition: the goal is the NCST ration (3 RUTF sachets plus 300 g likuni phala (CSB+) or Vitameal a day, with family meals), not a calculated figure. Feeding starts at the ASPEN refeeding target and builds up to the ration. For symptomatic HIV, NCST p.59 gives 20% above 2000 to 2580 kcal (about 2400 to 3100 kcal).",
          "protein_g": 51,
          "protein_g_per_kg": 1.25,
          "protein_basis": "Illness or malnutrition: usual clinical range 1.0 to 1.5 g/kg/day, midpoint used. Adjust to the condition and to renal and hepatic function",
          "estimated_needs_kcal": 1230,
          "energy_status": "by_ncst_ration",
          "energy_is_provisional": false,
          "refeeding": {
            "initial": {
              "energy_kcal_range": [
                410,
                820
              ],
              "kcal_per_kg_range": [
                10,
                20
              ],
              "window": "first 24 hours",
              "alternative_dextrose_g_first_24h": [
                100,
                150
              ],
              "note": "The 100-150 g dextrose figure is Table 6's alternative, weight-independent guideline for the same first-24h window \u2014 use whichever fits your protocol, not both. Includes enteral as well as parenteral glucose, and dextrose from IV fluids/medications."
            },
            "goal": {
              "energy_kcal": null,
              "ration": "3 RUTF sachets plus 300 g likuni phala (CSB+) or Vitameal a day, with family meals",
              "provisional": false
            },
            "advancement": "Advance by 33% of goal every 1-2 days. If a patient has received significant dextrose for several days (e.g. maintenance IV fluids/medications) and has been asymptomatic with stable electrolytes, calories from nutrition may be reintroduced at a higher amount than the above.",
            "thiamin": [
              "Supplement thiamin 100 mg before feeding or before initiating dextrose-containing IV fluids in patients at risk.",
              "Supplement thiamin 100 mg/day for 5-7 days or longer in patients with severe starvation, chronic alcoholism, or other high risk for deficiency and/or signs of thiamin deficiency.",
              "Routine thiamin levels are unlikely to be of value.",
              "MVI added to PN daily unless contraindicated, for as long as PN continues. For oral/enteral nourishment, add a complete oral/enteral multivitamin once daily for 10 days or greater based on clinical status and mode of therapy."
            ],
            "electrolytes": [
              "Check serum potassium, magnesium, and phosphorus before initiation of nutrition.",
              "Monitor every 12 hours for the first 3 days in high-risk patients (may be more frequent based on clinical picture).",
              "Replete low electrolytes based on established standards of care.",
              "No recommendation can be made for whether prophylactic electrolyte dosing should be given if prefeeding levels are normal.",
              "If electrolytes become difficult to correct or drop precipitously during initiation, decrease calories/grams of dextrose by 50% and advance by approximately 33% of goal every 1-2 days based on clinical presentation; consider ceasing nutrition support if levels are severely/life-threateningly low or dropping precipitously."
            ],
            "monitoring": [
              "Vital signs every 4 hours for the first 24 hours after initiation of calories.",
              "Cardiorespiratory monitoring for unstable patients or those with severe deficiencies, per established standards of care.",
              "Daily weights with monitored intake and output.",
              "Evaluate short- and long-term nutrition care goals daily during the first several days until stabilized (e.g. no electrolyte supplementation required for 2 days), then per institutional standards."
            ],
            "fluid_sodium_protein_restriction": "No recommendation in any of these for adults.",
            "missing_baseline_electrolytes": [
              "potassium",
              "phosphate",
              "magnesium"
            ],
            "delay_initiation_note": null,
            "reference": "da Silva JSV, Seres DS, Sabino K, et al. ASPEN Consensus Recommendations for Refeeding Syndrome. Nutr Clin Pract 2020;35(2):178-195. doi:10.1002/ncp.10474"
          },
          "initial_energy_kcal_range": [
            410,
            820
          ],
          "ration": "3 RUTF sachets plus 300 g likuni phala (CSB+) or Vitameal a day, with family meals",
          "protein_g_range": [
            41,
            62
          ],
          "goal": "weight_gain"
        },
        "goals": [
          {
            "indicator": "Initial energy (starting target)",
            "target": "410 to 820 kcal/day",
            "timeframe": "first 24 hours"
          },
          {
            "indicator": "Full ration",
            "target": "3 RUTF sachets plus 300 g likuni phala (CSB+) or Vitameal a day, with family meals",
            "timeframe": "built up stepwise while stable"
          },
          {
            "indicator": "Protein intake",
            "target": "51 g/day",
            "timeframe": "reached as energy is advanced, not started in full"
          },
          {
            "indicator": "Weight",
            "target": "Stop the loss, then gain about 0.25 to 0.5 kg a week",
            "timeframe": "4 to 8 weeks"
          },
          {
            "indicator": "Move to the moderate undernutrition plan",
            "target": "BMI 16.0 or more, or MUAC 190 mm or more, on two visits; if admitted for weight loss, also 10% weight gain",
            "timeframe": "NCST p.28"
          }
        ],
        "strategies": [
          {
            "domain": "Food and/or nutrient delivery",
            "text": "Energy- and protein-dense meals and snacks, small and frequent (about 6 eating times a day)."
          },
          {
            "domain": "Food and/or nutrient delivery",
            "text": "Fortify nsima porridge, phala and relishes with groundnut flour, soya flour, milk and cooking oil."
          },
          {
            "domain": "Food and/or nutrient delivery",
            "text": "Outpatient, if the appetite test is passed: 3 RUTF sachets plus 300 g likuni phala (CSB+) or Vitameal a day, with family meals (NCST p.27). No extra micronutrient supplement is needed with this ration."
          },
          {
            "domain": "Food and/or nutrient delivery",
            "text": "Refeeding risk: start at the ASPEN starting target, counting any RUTF and likuni phala inside it, and build up to the full NCST ration while the patient stays stable."
          },
          {
            "domain": "Food and/or nutrient delivery",
            "text": "Refeeding precautions. Baseline potassium, phosphate, magnesium are missing: check potassium, magnesium and phosphorus before nutrition starts (ASPEN). They are not assumed normal. Do not start at the goal. Starting target 410 to 820 kcal/day for the first 24 hours (10 to 20 kcal/kg). Advance by 33% of goal every 1-2 days. (ASPEN 2020 consensus, from the stored refeeding reference.)"
          },
          {
            "domain": "Food and/or nutrient delivery",
            "text": "Thiamin (ASPEN): Supplement thiamin 100 mg before feeding or before initiating dextrose-containing IV fluids in patients at risk."
          }
        ],
        "education": [
          {
            "domain": "Nutrition education",
            "text": "Explain why small frequent meals and fortified foods matter, and how to fortify home meals."
          }
        ],
        "coordination": [
          {
            "domain": "Coordination of nutrition care",
            "text": "Look for and treat the cause with the clinical team (infection, HIV/TB, GI symptoms, depression, food access)."
          },
          {
            "domain": "Coordination of nutrition care",
            "text": "Do an appetite test and check for complications (NCST pp.26-29). Failed test, oedema +++, infection needing IV antibiotics or admission, or no carer at home: treat as an inpatient."
          },
          {
            "domain": "Coordination of nutrition care",
            "text": "Confirm pregnancy and breastfeeding status before giving RUTF (NCST p.27)."
          },
          {
            "domain": "Coordination of nutrition care",
            "text": "Confirm the weight loss was unintentional: the classification relies on it."
          },
          {
            "domain": "Coordination of nutrition care",
            "text": "HIV and TB: test or screen whichever is not known, start or confirm treatment, and check adherence. If on treatment and losing weight, assess further for the cause (NCST pp.24-29)."
          },
          {
            "domain": "Coordination of nutrition care",
            "text": "Tell the medical team about the refeeding risk before feeding starts."
          },
          {
            "domain": "Coordination of nutrition care",
            "text": "Request baseline potassium before nutrition starts. Obtain it before nutrition starts. ASPEN advises checking potassium, magnesium and phosphorus first, and delaying the start or any increase in calories while any is severely low."
          },
          {
            "domain": "Coordination of nutrition care",
            "text": "Request baseline phosphate before nutrition starts. Obtain it before nutrition starts. ASPEN advises checking potassium, magnesium and phosphorus first, and delaying the start or any increase in calories while any is severely low."
          },
          {
            "domain": "Coordination of nutrition care",
            "text": "Request baseline magnesium before nutrition starts. Obtain it before nutrition starts. ASPEN advises checking potassium, magnesium and phosphorus first, and delaying the start or any increase in calories while any is severely low."
          }
        ]
      },
      "monitoring_evaluation": {
        "next_review": "daily during the first several days until stabilised, then per institutional standards (ASPEN); after that every 2 weeks in the first month, then monthly (NCST p.28)",
        "risk": {
          "tier": "refeeding_high",
          "label": "Refeeding risk, high (ASPEN significant, or any child flagged at risk)",
          "reasons": [
            "refeeding risk (significant): bmi: BMI 16: moderate 16 to 18.5, significant 16 or below (moderate); weight loss: 18% over 91 days (checked against 3 months, 6 months): moderate = 5% in 1 month, significant = 7.5% in 3 months or more than 10% in 6 months (significant)",
            "malnutrition criteria met or significant weight loss",
            "a severe nutrition diagnosis"
          ],
          "drives": "frequency and review timeframe of every indicator below"
        },
        "indicators": [
          {
            "baseline": "41 kg",
            "target_status": "clinician_to_set",
            "domain": "Anthropometric",
            "indicator": "Daily weight (kg) read with fluid balance",
            "target": "Tracked daily against the starting weight of 41 kg; early change is mainly fluid, not tissue",
            "needs": [
              "acceptable daily weight change for this patient (fluid status)"
            ],
            "frequency": "Daily weights with monitored intake and output.",
            "review_timeframe": "Evaluate short- and long-term nutrition care goals daily during the first several days until stabilized (e.g. no electrolyte supplementation required for 2 days), then per institutional standards.",
            "risk_tier": "refeeding_high"
          },
          {
            "baseline": "41 kg (usual 50 kg)",
            "target_status": "patient_specific",
            "domain": "Anthropometric",
            "indicator": "Weight (kg), tissue gain",
            "target": "No loss below 41 kg; then gain 0.25 to 0.5 kg a week: 42 kg to 43 kg by week 4, 43 kg to 45 kg by week 8. Usual weight 50 kg is the long-term mark (9 kg to regain)",
            "frequency": "weekly, once the refeeding schedule ends (until then the daily weight above is read for fluid, not tissue)",
            "review_timeframe": "week 4 (trend checked at week 2); final judgement at week 8",
            "risk_tier": "refeeding_high"
          },
          {
            "baseline": "about 700 kcal/day (57% of estimated needs)",
            "target_status": "protocol",
            "domain": "Food and nutrient intake",
            "indicator": "Feed taken against the staged target",
            "target": "410 to 820 kcal/day at first, then build up to: 3 RUTF sachets plus 300 g likuni phala (CSB+) or Vitameal a day, with family meals",
            "frequency": "Daily weights with monitored intake and output.",
            "review_timeframe": "Evaluate short- and long-term nutrition care goals daily during the first several days until stabilized (e.g. no electrolyte supplementation required for 2 days), then per institutional standards.",
            "risk_tier": "refeeding_high"
          },
          {
            "baseline": "about 25 g/day",
            "target_status": "patient_specific",
            "domain": "Food and nutrient intake",
            "indicator": "Protein intake (g/day)",
            "target": "At least 51 g/day, reached as feeding is advanced",
            "frequency": "Daily weights with monitored intake and output.",
            "review_timeframe": "Evaluate short- and long-term nutrition care goals daily during the first several days until stabilized (e.g. no electrolyte supplementation required for 2 days), then per institutional standards.",
            "risk_tier": "refeeding_high"
          },
          {
            "baseline": "not available: obtain before feeding",
            "target_status": "reference_range",
            "domain": "Biochemical",
            "indicator": "Potassium, phosphate, magnesium",
            "target": "Potassium within the reference range on the lab report (baseline not available: obtain before feeding); Phosphate within the reference range on the lab report (baseline not available: obtain before feeding); Magnesium within the reference range on the lab report (baseline not available: obtain before feeding). Low values are repleted per standard of care (ASPEN)",
            "frequency": "Check serum potassium, magnesium, and phosphorus before initiation of nutrition. Monitor every 12 hours for the first 3 days in high-risk patients (may be more frequent based on clinical picture).",
            "review_timeframe": "Evaluate short- and long-term nutrition care goals daily during the first several days until stabilized (e.g. no electrolyte supplementation required for 2 days), then per institutional standards.",
            "escalate_if": "If electrolytes become difficult to correct or drop precipitously during initiation, decrease calories/grams of dextrose by 50% and advance by approximately 33% of goal every 1-2 days based on clinical presentation; consider ceasing nutrition support if levels are severely/life-threateningly low or dropping precipitously.",
            "risk_tier": "refeeding_high"
          },
          {
            "baseline": null,
            "target_status": "clinician_to_set",
            "domain": "Nutrition-focused physical findings",
            "indicator": "NFPE sites with fat or muscle loss (count)",
            "target": "No new site flagged against the baseline exam",
            "needs": [
              "a baseline nutrition-focused physical exam (nfpe)"
            ],
            "frequency": "weekly",
            "review_timeframe": "4 weeks (muscle and fat change slowly)",
            "risk_tier": "refeeding_high"
          },
          {
            "baseline": "poor",
            "target_status": "patient_specific",
            "domain": "Food and nutrient intake",
            "indicator": "Appetite rating (good, fair, poor)",
            "target": "Fair or better within 1 week, good within 4 weeks",
            "frequency": "daily (nursing chart)",
            "review_timeframe": "1 week, then 4 weeks",
            "risk_tier": "refeeding_high"
          },
          {
            "baseline": "record before feeding starts",
            "target_status": "clinician_to_set",
            "domain": "Clinical (refeeding safety)",
            "indicator": "Vital signs: heart rate, blood pressure, respiratory rate, temperature",
            "target": "Stable against the pre-feeding baseline; new arrhythmia, hypotension, tachypnoea or oedema reported to the medical team",
            "needs": [
              "baseline vital signs and the limits the team accepts for this patient"
            ],
            "frequency": "Vital signs every 4 hours for the first 24 hours after initiation of calories. Cardiorespiratory monitoring for unstable patients or those with severe deficiencies, per established standards of care.",
            "review_timeframe": "Evaluate short- and long-term nutrition care goals daily during the first several days until stabilized (e.g. no electrolyte supplementation required for 2 days), then per institutional standards.",
            "risk_tier": "refeeding_high"
          },
          {
            "baseline": "record before feeding starts",
            "target_status": "protocol",
            "domain": "Clinical (refeeding safety)",
            "indicator": "Fluid balance (intake minus output, mL/day) and oedema",
            "target": "No recommendation in any of these for adults.",
            "frequency": "Daily weights with monitored intake and output.",
            "review_timeframe": "Evaluate short- and long-term nutrition care goals daily during the first several days until stabilized (e.g. no electrolyte supplementation required for 2 days), then per institutional standards.",
            "risk_tier": "refeeding_high"
          },
          {
            "baseline": "not yet given",
            "target_status": "protocol",
            "domain": "Clinical (refeeding safety)",
            "indicator": "Thiamin given (dose charted: yes or no)",
            "target": "Supplement thiamin 100 mg before feeding or before initiating dextrose-containing IV fluids in patients at risk.",
            "frequency": "before the first feed, then each dose charted at the daily review",
            "review_timeframe": "Evaluate short- and long-term nutrition care goals daily during the first several days until stabilized (e.g. no electrolyte supplementation required for 2 days), then per institutional standards.",
            "risk_tier": "refeeding_high"
          }
        ],
        "targets_to_set": [
          {
            "indicator": "Daily weight (kg) read with fluid balance",
            "needs": [
              "acceptable daily weight change for this patient (fluid status)"
            ]
          },
          {
            "indicator": "NFPE sites with fat or muscle loss (count)",
            "needs": [
              "a baseline nutrition-focused physical exam (nfpe)"
            ]
          },
          {
            "indicator": "Vital signs: heart rate, blood pressure, respiratory rate, temperature",
            "needs": [
              "baseline vital signs and the limits the team accepts for this patient"
            ]
          }
        ],
        "note": "Every indicator has a measurable target, a frequency and a review timeframe. Frequency and review follow the risk tier. Refeeding schedules come from the stored ASPEN reference; the other frequencies are suggestions: set them to local protocol. A target marked clinician_to_set could not be worked out from the data supplied (see needs): it is never guessed."
      }
    },
    "assumptions": [
      "No activity level supplied, so a sedentary PAL was assumed for the energy estimate."
    ],
    "warnings": [
      "The total energy figure is a provisional weight-based estimate, not a prescription: no IOM or REE-based total applied to this patient. Confirm it with a measured REE or an equation chosen by the clinician.",
      "BMI 16 is below 18.5: no IOM adult equation in the chapter applies.",
      "Refeeding risk is flagged and baseline potassium, phosphate, magnesium are missing. Obtain them before nutrition starts; not assumed normal.",
      "Some diagnoses rest only on provisional findings (an estimated need, a single reported intake or a self-reported symptom). Confirm the evidence before they go in the record."
    ],
    "sections_unavailable": [],
    "missing_information": [
      {
        "id": "intake_duration",
        "domain": "dietary_intake",
        "importance": "essential",
        "item": "How long intake has been poor",
        "why": "How long intake has been little or none (or below 75% or 50% of requirement) was not supplied, so the intake criterion was not graded. Adequate intake is not assumed.",
        "supply_as": "clinical.intake",
        "status": "not_provided",
        "source": "refeeding_screen",
        "action": "Add clinical.intake: {days_negligible?, days_below_75pct?, days_below_50pct?}."
      },
      {
        "id": "baseline_potassium",
        "domain": "biochemical",
        "importance": "essential",
        "item": "Baseline potassium",
        "why": "Baseline potassium is not available (no result was sent). It is not assumed to be normal.",
        "supply_as": "biochemistry",
        "status": "not_provided",
        "source": "refeeding_screen",
        "action": "Obtain it before nutrition starts. ASPEN advises checking potassium, magnesium and phosphorus first, and delaying the start or any increase in calories while any is severely low."
      },
      {
        "id": "baseline_phosphate",
        "domain": "biochemical",
        "importance": "essential",
        "item": "Baseline phosphate",
        "why": "Baseline phosphate (phosphorus) is not available (no result was sent). It is not assumed to be normal.",
        "supply_as": "biochemistry",
        "status": "not_provided",
        "source": "refeeding_screen",
        "action": "Obtain it before nutrition starts. ASPEN advises checking potassium, magnesium and phosphorus first, and delaying the start or any increase in calories while any is severely low."
      },
      {
        "id": "baseline_magnesium",
        "domain": "biochemical",
        "importance": "essential",
        "item": "Baseline magnesium",
        "why": "Baseline magnesium is not available (no result was sent). It is not assumed to be normal.",
        "supply_as": "biochemistry",
        "status": "not_provided",
        "source": "refeeding_screen",
        "action": "Obtain it before nutrition starts. ASPEN advises checking potassium, magnesium and phosphorus first, and delaying the start or any increase in calories while any is severely low."
      },
      {
        "id": "nfpe",
        "domain": "nfpe",
        "importance": "essential",
        "item": "Nutrition-focused physical examination: muscle wasting, subcutaneous fat loss, fluid accumulation and grip strength",
        "why": "Malnutrition is diagnosed from at least two of six characteristics, and the physical ones (fat loss, muscle loss, fluid, grip strength) can only come from an examination. Without it malnutrition cannot be confirmed or excluded.",
        "supply_as": "nfpe",
        "status": "not_provided"
      },
      {
        "id": "weight_loss_intent",
        "domain": "anthropometric",
        "importance": "important",
        "item": "Whether the weight loss was intentional",
        "why": "Intentional loss is interpreted differently from unintentional loss, and unintentional loss drives the diagnosis.",
        "supply_as": "anthropometry.weight_loss_intentional",
        "status": "not_provided"
      },
      {
        "id": "symptoms",
        "domain": "symptoms",
        "importance": "important",
        "item": "Symptoms that affect eating or absorption: nausea, vomiting, diarrhoea, constipation, difficulty chewing or swallowing, early fullness, pain on eating",
        "why": "These explain a low intake and point to the 'related to' part of a diagnosis. Their absence from the request is not read as 'none'.",
        "supply_as": "clinical.symptoms (send an empty list if none are present, so it is recorded as none reported)",
        "status": "not_provided"
      },
      {
        "id": "biochemistry",
        "domain": "biochemical",
        "importance": "important",
        "item": "Recent biochemical results",
        "why": "No laboratory data were supplied, so no biochemical sign can be used for diagnosis, and anaemia, electrolyte, renal and glucose problems cannot be seen. They are not assumed normal.",
        "supply_as": "biochemistry",
        "status": "not_provided",
        "suggested_analytes": [
          "haemoglobin / full blood count",
          "sodium, potassium, urea and creatinine",
          "glucose",
          "magnesium and phosphate"
        ]
      },
      {
        "id": "medications",
        "domain": "medical_history",
        "importance": "important",
        "item": "Current medications and supplements",
        "why": "Drugs change appetite, absorption and laboratory results, and some interact with nutrients. This endpoint has no field for them.",
        "supply_as": null,
        "status": "not_provided",
        "note": "Record them in the clinical note. They are not read by this endpoint."
      },
      {
        "id": "illness_context",
        "domain": "medical_history",
        "importance": "important",
        "item": "Illness context for the malnutrition criteria (acute illness or injury, chronic illness, or social/environmental)",
        "why": "The Academy/ASPEN thresholds differ by context, so the criteria cannot be applied to the right column without it.",
        "supply_as": "clinical.context",
        "status": "not_provided"
      },
      {
        "id": "pregnancy_status",
        "domain": "medical_history",
        "importance": "important",
        "item": "Pregnancy or lactation status",
        "why": "Both change energy, protein and micronutrient needs. Not stated is not read as not pregnant.",
        "supply_as": "patient.pregnancy {trimester} or patient.lactation",
        "status": "not_provided"
      },
      {
        "id": "dietary_intake_days",
        "domain": "dietary_intake",
        "importance": "useful",
        "item": "Intake over more than one day (three or more days, including a weekend day)",
        "why": "Intake was given as a single reported value, so it is treated as provisional.",
        "supply_as": "diet.days",
        "status": "not_provided"
      }
    ],
    "clinical_warnings": [
      {
        "id": "refeeding_risk",
        "severity": "high",
        "domain": "biochemical",
        "message": "Refeeding risk (significant).",
        "basis": [
          "bmi: BMI 16: moderate 16 to 18.5, significant 16 or below (moderate)",
          "weight loss: 18% over 91 days (checked against 3 months, 6 months): moderate = 5% in 1 month, significant = 7.5% in 3 months or more than 10% in 6 months (significant)"
        ],
        "action": "Check potassium, phosphate and magnesium before feeding, start at the initial target in the prescription and advance stepwise, with thiamine and electrolyte monitoring."
      },
      {
        "id": "weight_loss_severe",
        "severity": "high",
        "domain": "anthropometric",
        "message": "Severe weight loss: 18% over 3 months.",
        "basis": [
          "loss 18%",
          "over 91 days"
        ],
        "action": "Look for the cause, confirm intake and examine for muscle and fat loss."
      },
      {
        "id": "bmi_underweight",
        "severity": "moderate",
        "domain": "anthropometric",
        "message": "BMI 16 kg/m2 is underweight.",
        "basis": [
          "BMI 16"
        ],
        "action": "Check intake and weight trend."
      },
      {
        "id": "intake_low",
        "severity": "moderate",
        "domain": "dietary_intake",
        "message": "Reported energy intake is about 57% of an estimate that is itself provisional.",
        "basis": [
          "intake 57% of target",
          "single reported value, not a multi-day assessment"
        ],
        "action": "Confirm the intake history and its duration, and review the cause."
      },
      {
        "id": "protein_intake_low",
        "severity": "moderate",
        "domain": "dietary_intake",
        "message": "Reported protein intake is about 49% of the protein target.",
        "basis": [
          "protein 49% of target"
        ],
        "action": "Confirm the intake history and consider protein-rich food or a supplement."
      },
      {
        "id": "diagnosis_provisional_only",
        "severity": "moderate",
        "domain": "diagnosis",
        "message": "2 diagnosis(es) rest only on provisional findings: NI-1.4, NI-52.1.",
        "basis": [
          "NI-1.4: intake is compared with a provisional weight-based energy estimate, not an equation-based need",
          "NI-52.1: intake is a single reported value, not a multi-day dietary assessment"
        ],
        "action": "Confirm the evidence before it goes in the record."
      },
      {
        "id": "essential_information_missing",
        "severity": "moderate",
        "domain": "completeness",
        "message": "5 essential item(s) are missing, so the diagnoses and targets here are provisional.",
        "basis": [
          "How long intake has been poor",
          "Baseline potassium",
          "Baseline phosphate",
          "Baseline magnesium",
          "Nutrition-focused physical examination: muscle wasting, subcutaneous fat loss, fluid accumulation and grip strength"
        ],
        "action": "Supply them and run the plan again. See missing_information."
      },
      {
        "id": "energy_provisional",
        "severity": "info",
        "domain": "dietary_intake",
        "message": "Total energy is a provisional weight-based estimate (30 kcal/kg/day), not a prescription.",
        "basis": [
          "no equation-based total applied"
        ],
        "action": "Confirm with a measured REE or an equation chosen by the clinician."
      }
    ],
    "data_completeness": {
      "essential_missing": 5,
      "important_missing": 6,
      "useful_missing": 1,
      "status": "essential_information_missing",
      "note": "Counts cover only the areas this endpoint checks. A clean result is not proof that the assessment is complete."
    },
    "sources": [
      "Composed from the API's own engines: WHO growth references, IOM/Mifflin-St Jeor energy (Krause 16th ed. ch. 2), biochemistry and NFPE references (clinical_reference_values), DRI dietary assessment, Academy/ASPEN malnutrition characteristics, NCP terminology (2006 edition)"
    ],
    "disclaimer": "A draft generated from the data supplied. It does not replace a dietitian's or clinician's assessment. Check every figure, diagnosis and plan against the patient and local protocols before it goes in the record.",
    "note": {
      "format": "markdown",
      "text": "# Nutrition care note (ADIME)\n**Patient** | female, 34 years | hospital\nDate: 2026-12-27 | Status: DRAFT for clinician review\n\n## A. Assessment\n- **Anthropometry:** 41 kg, 160 cm, BMI 16 (moderate thinness).\n- **Weight history:** 18% loss over 3 months (severe).\n- **Clinical:** advanced HIV; appetite poor.\n- **Diet:** Reported 700 kcal, 25 g protein (energy 57% of estimated needs).\n- **Resting energy (REE):** 1079 kcal/day (mifflin st jeor). Resting only, not the total requirement.\n- **NCST classification:** severe undernutrition (weight loss 18% (more than 10%)).\n- **Energy:** Severe undernutrition: the goal is the NCST ration (3 RUTF sachets plus 300 g likuni phala (CSB+) or Vitameal a day, with family meals), not a calculated figure. Feeding starts at the ASPEN refeeding target and builds up to the ration. For symptomatic HIV, NCST p.59 gives 20% above 2000 to 2580 kcal (about 2400 to 3100 kcal).\n- **Initial feeding target (refeeding risk):** 410 to 820 kcal/day, first 24 hours.\n- **Protein:** 51 g/day (1.25 g/kg).\n- **Refeeding risk (significant):** bmi: BMI 16: moderate 16 to 18.5, significant 16 or below (moderate); weight loss: 18% over 91 days (checked against 3 months, 6 months): moderate = 5% in 1 month, significant = 7.5% in 3 months or more than 10% in 6 months (significant).\n- **Missing for the refeeding screen:** How long intake has been little or none (or below 75% or 50% of requirement) was not supplied, so the intake criterion was not graded. Adequate intake is not assumed.\n- **Missing for the refeeding screen:** Baseline potassium is not available (no result was sent). It is not assumed to be normal.\n- **Missing for the refeeding screen:** Baseline phosphate (phosphorus) is not available (no result was sent). It is not assumed to be normal.\n- **Missing for the refeeding screen:** Baseline magnesium is not available (no result was sent). It is not assumed to be normal.\n\n## D. Nutrition diagnosis\n1. **NC-3.2** Involuntary weight loss related to cause not stated (to be confirmed by the dietitian) as evidenced by 18% weight loss over 3 months; usual 50 kg, now 41 kg. (severe)\n2. **NC-3.1** Underweight related to cause not stated (to be confirmed by the dietitian) as evidenced by BMI 16 kg/m2 (moderate thinness). (moderate)\n3. **NI-1.4** Inadequate energy intake related to cause not stated (to be confirmed by the dietitian) as evidenced by [provisional, to be confirmed: reported intake about 57% of estimated energy needs; poor appetite]. (moderate)\n4. **NI-52.1** Inadequate protein intake related to cause not stated (to be confirmed by the dietitian) as evidenced by [provisional, to be confirmed: reported protein about 49% of target]. (severe)\n_Medical condition(s) supplied (advanced HIV) are context. They are not used as the cause unless the clinician links one._\n\n## I. Intervention\n- **Goal, Initial energy (starting target):** 410 to 820 kcal/day (first 24 hours).\n- **Goal, Full ration:** 3 RUTF sachets plus 300 g likuni phala (CSB+) or Vitameal a day, with family meals (built up stepwise while stable).\n- **Goal, Protein intake:** 51 g/day (reached as energy is advanced, not started in full).\n- **Goal, Weight:** Stop the loss, then gain about 0.25 to 0.5 kg a week (4 to 8 weeks).\n- **Goal, Move to the moderate undernutrition plan:** BMI 16.0 or more, or MUAC 190 mm or more, on two visits; if admitted for weight loss, also 10% weight gain (NCST p.28).\n- Energy- and protein-dense meals and snacks, small and frequent (about 6 eating times a day).\n- Fortify nsima porridge, phala and relishes with groundnut flour, soya flour, milk and cooking oil.\n- Outpatient, if the appetite test is passed: 3 RUTF sachets plus 300 g likuni phala (CSB+) or Vitameal a day, with family meals (NCST p.27). No extra micronutrient supplement is needed with this ration.\n- Refeeding risk: start at the ASPEN starting target, counting any RUTF and likuni phala inside it, and build up to the full NCST ration while the patient stays stable.\n- Refeeding precautions. Baseline potassium, phosphate, magnesium are missing: check potassium, magnesium and phosphorus before nutrition starts (ASPEN). They are not assumed normal. Do not start at the goal. Starting target 410 to 820 kcal/day for the first 24 hours (10 to 20 kcal/kg). Advance by 33% of goal every 1-2 days. (ASPEN 2020 consensus, from the stored refeeding reference.)\n- Thiamin (ASPEN): Supplement thiamin 100 mg before feeding or before initiating dextrose-containing IV fluids in patients at risk.\n- Explain why small frequent meals and fortified foods matter, and how to fortify home meals.\n- Look for and treat the cause with the clinical team (infection, HIV/TB, GI symptoms, depression, food access).\n- Do an appetite test and check for complications (NCST pp.26-29). Failed test, oedema +++, infection needing IV antibiotics or admission, or no carer at home: treat as an inpatient.\n- Confirm pregnancy and breastfeeding status before giving RUTF (NCST p.27).\n- Confirm the weight loss was unintentional: the classification relies on it.\n- HIV and TB: test or screen whichever is not known, start or confirm treatment, and check adherence. If on treatment and losing weight, assess further for the cause (NCST pp.24-29).\n- Tell the medical team about the refeeding risk before feeding starts.\n- Request baseline potassium before nutrition starts. Obtain it before nutrition starts. ASPEN advises checking potassium, magnesium and phosphorus first, and delaying the start or any increase in calories while any is severely low.\n- Request baseline phosphate before nutrition starts. Obtain it before nutrition starts. ASPEN advises checking potassium, magnesium and phosphorus first, and delaying the start or any increase in calories while any is severely low.\n- Request baseline magnesium before nutrition starts. Obtain it before nutrition starts. ASPEN advises checking potassium, magnesium and phosphorus first, and delaying the start or any increase in calories while any is severely low.\n\n## M&E. Monitoring and evaluation\nRisk tier: Refeeding risk, high (ASPEN significant, or any child flagged at risk). Next review: daily during the first several days until stabilised, then per institutional standards (ASPEN); after that every 2 weeks in the first month, then monthly (NCST p.28).\n- **Daily weight (kg) read with fluid balance** (baseline 41 kg): target Tracked daily against the starting weight of 41 kg; early change is mainly fluid, not tissue [clinician to set: needs acceptable daily weight change for this patient (fluid status)]. Measure Daily weights with monitored intake and output.. Review Evaluate short- and long-term nutrition care goals daily during the first several days until stabilized (e.g. no electrolyte supplementation required for 2 days), then per institutional standards..\n- **Weight (kg), tissue gain** (baseline 41 kg (usual 50 kg)): target No loss below 41 kg; then gain 0.25 to 0.5 kg a week: 42 kg to 43 kg by week 4, 43 kg to 45 kg by week 8. Usual weight 50 kg is the long-term mark (9 kg to regain). Measure weekly, once the refeeding schedule ends (until then the daily weight above is read for fluid, not tissue). Review week 4 (trend checked at week 2); final judgement at week 8.\n- **Feed taken against the staged target** (baseline about 700 kcal/day (57% of estimated needs)): target 410 to 820 kcal/day at first, then build up to: 3 RUTF sachets plus 300 g likuni phala (CSB+) or Vitameal a day, with family meals. Measure Daily weights with monitored intake and output.. Review Evaluate short- and long-term nutrition care goals daily during the first several days until stabilized (e.g. no electrolyte supplementation required for 2 days), then per institutional standards..\n- **Protein intake (g/day)** (baseline about 25 g/day): target At least 51 g/day, reached as feeding is advanced. Measure Daily weights with monitored intake and output.. Review Evaluate short- and long-term nutrition care goals daily during the first several days until stabilized (e.g. no electrolyte supplementation required for 2 days), then per institutional standards..\n- **Potassium, phosphate, magnesium** (baseline not available: obtain before feeding): target Potassium within the reference range on the lab report (baseline not available: obtain before feeding); Phosphate within the reference range on the lab report (baseline not available: obtain before feeding); Magnesium within the reference range on the lab report (baseline not available: obtain before feeding). Low values are repleted per standard of care (ASPEN). Measure Check serum potassium, magnesium, and phosphorus before initiation of nutrition. Monitor every 12 hours for the first 3 days in high-risk patients (may be more frequent based on clinical picture).. Review Evaluate short- and long-term nutrition care goals daily during the first several days until stabilized (e.g. no electrolyte supplementation required for 2 days), then per institutional standards.. If: If electrolytes become difficult to correct or drop precipitously during initiation, decrease calories/grams of dextrose by 50% and advance by approximately 33% of goal every 1-2 days based on clinical presentation; consider ceasing nutrition support if levels are severely/life-threateningly low or dropping precipitously.\n- **NFPE sites with fat or muscle loss (count)**: target No new site flagged against the baseline exam [clinician to set: needs a baseline nutrition-focused physical exam (nfpe)]. Measure weekly. Review 4 weeks (muscle and fat change slowly).\n- **Appetite rating (good, fair, poor)** (baseline poor): target Fair or better within 1 week, good within 4 weeks. Measure daily (nursing chart). Review 1 week, then 4 weeks.\n- **Vital signs: heart rate, blood pressure, respiratory rate, temperature** (baseline record before feeding starts): target Stable against the pre-feeding baseline; new arrhythmia, hypotension, tachypnoea or oedema reported to the medical team [clinician to set: needs baseline vital signs and the limits the team accepts for this patient]. Measure Vital signs every 4 hours for the first 24 hours after initiation of calories. Cardiorespiratory monitoring for unstable patients or those with severe deficiencies, per established standards of care.. Review Evaluate short- and long-term nutrition care goals daily during the first several days until stabilized (e.g. no electrolyte supplementation required for 2 days), then per institutional standards..\n- **Fluid balance (intake minus output, mL/day) and oedema** (baseline record before feeding starts): target No recommendation in any of these for adults.. Measure Daily weights with monitored intake and output.. Review Evaluate short- and long-term nutrition care goals daily during the first several days until stabilized (e.g. no electrolyte supplementation required for 2 days), then per institutional standards..\n- **Thiamin given (dose charted: yes or no)** (baseline not yet given): target Supplement thiamin 100 mg before feeding or before initiating dextrose-containing IV fluids in patients at risk.. Measure before the first feed, then each dose charted at the daily review. Review Evaluate short- and long-term nutrition care goals daily during the first several days until stabilized (e.g. no electrolyte supplementation required for 2 days), then per institutional standards..\n\n## Clinical warnings\n- **HIGH:** Refeeding risk (significant). Check potassium, phosphate and magnesium before feeding, start at the initial target in the prescription and advance stepwise, with thiamine and electrolyte monitoring.\n- **HIGH:** Severe weight loss: 18% over 3 months. Look for the cause, confirm intake and examine for muscle and fat loss.\n\n## Missing information (not assumed)\n- **essential:** How long intake has been poor (send as clinical.intake)\n- **essential:** Baseline potassium (send as biochemistry)\n- **essential:** Baseline phosphate (send as biochemistry)\n- **essential:** Baseline magnesium (send as biochemistry)\n- **essential:** Nutrition-focused physical examination: muscle wasting, subcutaneous fat loss, fluid accumulation and grip strength (send as nfpe)\n- **important:** Whether the weight loss was intentional (send as anthropometry.weight_loss_intentional)\n- **important:** Symptoms that affect eating or absorption: nausea, vomiting, diarrhoea, constipation, difficulty chewing or swallowing, early fullness, pain on eating (send as clinical.symptoms (send an empty list if none are present, so it is recorded as none reported))\n- **important:** Recent biochemical results (send as biochemistry)\n- **important:** Current medications and supplements\n- **important:** Illness context for the malnutrition criteria (acute illness or injury, chronic illness, or social/environmental) (send as clinical.context)\n- **important:** Pregnancy or lactation status (send as patient.pregnancy {trimester} or patient.lactation)\n\n## Notes for the reviewer\n- No activity level supplied, so a sedentary PAL was assumed for the energy estimate.\n- The total energy figure is a provisional weight-based estimate, not a prescription: no IOM or REE-based total applied to this patient. Confirm it with a measured REE or an equation chosen by the clinician.\n- BMI 16 is below 18.5: no IOM adult equation in the chapter applies.\n- Refeeding risk is flagged and baseline potassium, phosphate, magnesium are missing. Obtain them before nutrition starts; not assumed normal.\n- Some diagnoses rest only on provisional findings (an estimated need, a single reported intake or a self-reported symptom). Confirm the evidence before they go in the record.\n\n_A draft generated from the data supplied. It does not replace a dietitian's or clinician's assessment. Check every figure, diagnosis and plan against the patient and local protocols before it goes in the record._"
    }
  }
}
```

## careplan-child-sam

- [ ] Correct

`POST /care-plan/adime`

```json
{"patient": {"sex": "male", "age_months": 18, "setting": "outpatient"}, "anthropometry": {"weight_kg": 8, "height_cm": 80, "muac_mm": 110}}
```

Answer (200):

```json
{
  "status": "success",
  "message": "Care plan (ADIME)",
  "data": {
    "subject": {
      "name": null,
      "id": null,
      "sex": "male",
      "age_years": 1.5,
      "age_months": 18,
      "setting": "outpatient",
      "group": "child_or_adolescent"
    },
    "status": "draft_for_clinician_review",
    "adime": {
      "assessment": {
        "anthropometric": {
          "weight_kg": 8,
          "height_cm": 80,
          "bmi": 12.5,
          "muac_mm": 110,
          "growth": {
            "attention": [
              {
                "indicator": "weight_for_length_height",
                "status": "severe wasting",
                "severity": "severe",
                "z_score": -3.34
              },
              {
                "indicator": "bmi_for_age",
                "status": "severe wasting",
                "severity": "severe",
                "z_score": -3.45
              },
              {
                "indicator": "muac_for_age",
                "status": "very low",
                "severity": "severe",
                "z_score": -3.82
              },
              {
                "indicator": "muac_fixed",
                "status": "severe",
                "severity": "severe"
              },
              {
                "indicator": "weight_for_age",
                "status": "underweight",
                "severity": "concern",
                "z_score": -2.8
              }
            ],
            "acute_malnutrition_signals": {
              "level": "severe",
              "reasons": [
                "weight-for-length/height z -3.34 (below -3)",
                "MUAC 11 cm (below 11.5 cm)"
              ],
              "oedema_assessed": false,
              "note": "Signals only, using weight-for-length/height z-score (WHO) and MUAC 115/125 mm (WHO/UNICEF community cut-offs). Severe acute malnutrition is also diagnosed by bilateral pitting oedema, which this endpoint cannot assess; check for it, and follow the Malawi IMPOW guideline."
            },
            "indicators": {
              "length_height_for_age": {
                "status": "normal",
                "reference": "length (lying down)",
                "value_cm": 80,
                "z_score": -0.84,
                "percentile": 20.1,
                "implausible": false,
                "cutoffs": {
                  "-3SD": 74.167,
                  "-2SD": 76.864,
                  "-1SD": 79.561,
                  "median": 82.259,
                  "+1SD": 84.956,
                  "+2SD": 87.653,
                  "+3SD": 90.35
                }
              },
              "weight_for_age": {
                "status": "underweight",
                "weight_kg": 8,
                "z_score": -2.8,
                "percentile": 0.3,
                "implausible": false,
                "cutoffs": {
                  "-3SD": 7.827,
                  "-2SD": 8.753,
                  "-1SD": 9.786,
                  "median": 10.938,
                  "+1SD": 12.223,
                  "+2SD": 13.656,
                  "+3SD": 15.252
                }
              },
              "weight_for_length_height": {
                "status": "severe wasting",
                "reference": "weight-for-length (lying down)",
                "weight_kg": 8,
                "z_score": -3.34,
                "percentile": 0,
                "implausible": false,
                "cutoffs": {
                  "-3SD": 8.227,
                  "-2SD": 8.89,
                  "-1SD": 9.626,
                  "median": 10.448,
                  "+1SD": 11.367,
                  "+2SD": 12.399,
                  "+3SD": 13.561
                }
              },
              "bmi_for_age": {
                "status": "severe wasting",
                "reference": "BMI-for-age (length, lying down)",
                "bmi": 12.5,
                "z_score": -3.45,
                "percentile": 0,
                "implausible": false,
                "cutoffs": {
                  "-3SD": 12.925,
                  "-2SD": 13.877,
                  "-1SD": 14.942,
                  "median": 16.139,
                  "+1SD": 17.492,
                  "+2SD": 19.028,
                  "+3SD": 20.784
                }
              },
              "muac_for_age": {
                "status": "very low",
                "muac_cm": 11,
                "z_score": -3.82,
                "percentile": 0,
                "cutoffs": {
                  "-3SD": 11.776,
                  "-2SD": 12.724,
                  "-1SD": 13.747,
                  "median": 14.85,
                  "+1SD": 16.039,
                  "+2SD": 17.322,
                  "+3SD": 18.706
                }
              },
              "muac_fixed": {
                "scheme": "impow",
                "age_group": "6-59 months",
                "status": "severe",
                "muac_cm": 11,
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
            ]
          }
        },
        "weight_history": null,
        "biochemical": null,
        "clinical": null,
        "client_history": {
          "conditions": [],
          "symptoms": [],
          "appetite": null
        },
        "dietary": null,
        "requirements": {
          "energy": {
            "recommended": {
              "id": "eer_infant_0_35m",
              "kcal": 632,
              "reason": "Healthy-person estimate from the IOM equations, which come from doubly labeled water studies."
            },
            "ree": null,
            "estimates": [
              {
                "id": "eer_infant_0_35m",
                "label": "EER, infants and young children 0-35 months (weight-for-height 3rd-97th percentile)",
                "kcal_unrounded": 632,
                "basis": "IOM EER",
                "kind": "EER",
                "pa_coefficient": null,
                "energy_deposition_kcal": 20,
                "steps": [
                  "89 x 8 kg - 100 + 20 (energy deposition, 13-35 months)"
                ],
                "source": "Krause and Mahan's Food and the Nutrition Care Process, 16th ed., ch. 2 (IOM 2002/2005; Mifflin et al. 1990)",
                "evidence": "IOM DRI",
                "kcal": 632
              }
            ],
            "stress": {
              "factors": [],
              "multiplier": 1,
              "ree_after_stress_kcal": null
            },
            "resting_energy_expenditure": {
              "kcal": null,
              "method": null,
              "note": "REE could not be calculated (needs height for an adult, or a measured value)."
            },
            "total_energy_estimate": {
              "kcal": 632,
              "kind": "equation_based",
              "provisional": false,
              "basis": "eer_infant_0_35m",
              "includes": "An IOM equation for total energy: it already includes physical activity at the PAL used (and any pregnancy or lactation add-on). It is not REE.",
              "ratio_to_ree": null
            }
          },
          "protein": {
            "g_per_kg": null,
            "range_g_per_kg": null,
            "basis": "Acute malnutrition: protein comes from the feed given under the Malawi IMPOW guidelines (therapeutic or supplementary). No separate protein target is set."
          },
          "prescription_goal": "weight_gain"
        },
        "refeeding_risk": {
          "possible": true,
          "reasons": [
            "severe acute malnutrition"
          ],
          "missing_information": [
            {
              "item": "baseline_potassium",
              "message": "Baseline potassium is not available (no result was sent). It is not assumed to be normal.",
              "action": "IMPOW lists urea and electrolytes for acutely unwell children and those referred for inpatient care."
            },
            {
              "item": "baseline_phosphate",
              "message": "Baseline phosphate (phosphorus) is not available (no result was sent). It is not assumed to be normal.",
              "action": "IMPOW lists urea and electrolytes for acutely unwell children and those referred for inpatient care."
            },
            {
              "item": "baseline_magnesium",
              "message": "Baseline magnesium is not available (no result was sent). It is not assumed to be normal.",
              "action": "IMPOW lists urea and electrolytes for acutely unwell children and those referred for inpatient care."
            }
          ],
          "advice": "No calculated starting target is set: the Malawi IMPOW protocol for the child's classification sets the feed. IMPOW lists urea and electrolytes for acutely unwell children and those referred for inpatient care."
        },
        "refeeding_screen": null
      },
      "diagnosis": {
        "statements": [
          {
            "code": "NI-5.2",
            "term": "Evident protein-energy malnutrition",
            "problem": "Evident protein-energy malnutrition",
            "domain": "intake",
            "status": "provisional",
            "severity": "severe",
            "evidence_status": "supported",
            "signs": [
              "weight-for-length/height z -3.34 (below -3)",
              "MUAC 11 cm (below 11.5 cm)"
            ],
            "evidence": {
              "confirmed": [
                {
                  "finding": "weight-for-length/height z -3.34 (below -3)",
                  "source": "WHO growth indicators",
                  "basis": "measured"
                },
                {
                  "finding": "MUAC 11 cm (below 11.5 cm)",
                  "source": "WHO growth indicators",
                  "basis": "measured"
                }
              ],
              "provisional": []
            },
            "etiology": "cause not stated (to be confirmed by the dietitian)",
            "etiology_detail": {
              "status": "not_established",
              "source": null,
              "basis": [],
              "linked_conditions": [],
              "pending": []
            },
            "terminology": {
              "edition": "2006",
              "validated": true
            },
            "pes": "Evident protein-energy malnutrition related to cause not stated (to be confirmed by the dietitian) as evidenced by weight-for-length/height z -3.34 (below -3); MUAC 11 cm (below 11.5 cm)."
          }
        ],
        "none_identified": false,
        "context_conditions": [],
        "terminology": {
          "configured_edition": "2006",
          "validated": true,
          "issues": []
        },
        "suppressed": [],
        "merged_codes": [],
        "not_supported": [],
        "note": "Provisional, from rules over the supplied findings. Each sign is marked confirmed or provisional (evidence). The 'related to' part is never taken from the medical condition: it is what the clinician supplied under clinical.etiologies, a reported symptom that limits intake (provisional), or 'not stated'."
      },
      "intervention": {
        "prescription": {
          "energy_kcal": null,
          "energy_basis": "Estimated maintenance 632 kcal/day is not the target: acute malnutrition is treated by protocol (RUTF/F-75/F-100 under the Malawi IMPOW guidelines and WHO), not by an adult-style kcal figure.",
          "protein_g": null,
          "protein_g_per_kg": null,
          "protein_basis": "Acute malnutrition: protein comes from the feed given under the Malawi IMPOW guidelines (therapeutic or supplementary). No separate protein target is set.",
          "estimated_needs_kcal": 632,
          "energy_status": "by_protocol",
          "energy_is_provisional": false,
          "goal": "weight_gain"
        },
        "goals": [
          {
            "indicator": "Exit from outpatient care",
            "target": "Exit when WHZ/WLZ is -2 or above on two visits, or MUAC is 12.5 cm or more (6-59 months), or BMI-for-age is above -2 (5-15 years); and no oedema for 14 days, and clinically well (IMPOW p.86)",
            "timeframe": "reviewed weekly"
          }
        ],
        "strategies": [
          {
            "domain": "Food and/or nutrient delivery",
            "text": "Manage severe wasting or nutritional oedema by the Malawi IMPOW guidelines: check for medical complications and do an appetite test. Outpatient care with RUTF if there are no complications and the test is passed; otherwise inpatient care, starting on F-75."
          },
          {
            "domain": "Food and/or nutrient delivery",
            "text": "Continue breastfeeding for infants and young children, with extra energy- and protein-dense foods once recovering."
          },
          {
            "domain": "Food and/or nutrient delivery",
            "text": "RUTF if outpatient care applies: 3 sachets a day, 21 a week, for 8 kg (IMPOW Table 21)."
          },
          {
            "domain": "Food and/or nutrient delivery",
            "text": "Refeeding precautions. No calculated starting target is set: the Malawi IMPOW protocol for the child's classification sets the feed. IMPOW lists urea and electrolytes for acutely unwell children and those referred for inpatient care."
          }
        ],
        "education": [
          {
            "domain": "Nutrition education",
            "text": "Teach the caregiver how to give RUTF (sip water, not shared, hygiene) and complementary feeding with local foods."
          }
        ],
        "coordination": [
          {
            "domain": "Coordination of nutrition care",
            "text": "Refer to the nearest IMPOW site or the paediatric ward, and screen for HIV, TB and other illness per protocol."
          },
          {
            "domain": "Coordination of nutrition care",
            "text": "Routine outpatient medicines (IMPOW pp.79-80): amoxicillin 250 mg twice daily for 7 days (new enrolments); albendazole half a 400 mg tablet once (the guideline gives both the second visit and enrolment: confirm the timing); vitamin A 200,000 IU at the 4th visit; measles-rubella vaccine at the 4th visit if there is no record of it."
          },
          {
            "domain": "Coordination of nutrition care",
            "text": "Tell the medical team about the refeeding risk before feeding starts."
          }
        ]
      },
      "monitoring_evaluation": {
        "next_review": "weekly at the outpatient therapeutic site; length and z-score monthly (IMPOW p.81)",
        "risk": {
          "tier": "high",
          "label": "High nutrition risk",
          "reasons": [
            "acute malnutrition in a child",
            "a severe nutrition diagnosis",
            "refeeding risk flagged: cautious feeding per the IMPOW protocol"
          ],
          "drives": "frequency and review timeframe of every indicator below"
        },
        "indicators": [
          {
            "baseline": "8 kg",
            "target_status": "protocol",
            "domain": "Anthropometric",
            "indicator": "Weight trend",
            "target": "Gaining from 8 kg. Failure to respond (IMPOW p.82): no weight gain at 21 days, weight loss at 14 days, oedema not starting to go by 14 days or still present at 21, failed appetite test, 5% weight loss, or weight loss on two visits",
            "frequency": "weekly, at each IMPOW visit",
            "review_timeframe": "each weekly IMPOW review; non-response judged by the IMPOW criteria (confirm at the site)",
            "risk_tier": "high"
          },
          {
            "baseline": "110 mm",
            "target_status": "protocol",
            "domain": "Anthropometric",
            "indicator": "MUAC (mm)",
            "target": "Rising at each visit; exit at 125 mm or more (IMPOW p.86)",
            "frequency": "weekly, at each IMPOW visit",
            "review_timeframe": "each weekly IMPOW review",
            "risk_tier": "high"
          },
          {
            "baseline": "z -3.34 (severe wasting)",
            "target_status": "protocol",
            "domain": "Anthropometric",
            "indicator": "Weight-for-length/height z-score",
            "target": "Rising from z -3.34 at each visit; exit at -2 or above on two visits",
            "frequency": "weekly, at each IMPOW visit",
            "review_timeframe": "each weekly IMPOW review",
            "risk_tier": "high"
          },
          {
            "baseline": null,
            "target_status": "protocol",
            "domain": "Food and nutrient intake",
            "indicator": "Therapeutic feed taken (RUTF, F-75 or F-100) as a share of the ration",
            "target": "3 RUTF sachets a day (21 a week) for 8 kg; appetite test passed before outpatient care",
            "frequency": "weekly, at each IMPOW visit (carer report and sachets returned)",
            "review_timeframe": "each weekly IMPOW review",
            "risk_tier": "high"
          },
          {
            "baseline": null,
            "target_status": "clinician_to_set",
            "domain": "Nutrition-focused physical findings",
            "indicator": "NFPE sites with fat or muscle loss (count)",
            "target": "No new site flagged against the baseline exam",
            "needs": [
              "a baseline nutrition-focused physical exam (nfpe)"
            ],
            "frequency": "every visit",
            "review_timeframe": "4 weeks (muscle and fat change slowly)",
            "risk_tier": "high"
          },
          {
            "baseline": null,
            "target_status": "clinician_to_set",
            "domain": "Food and nutrient intake",
            "indicator": "Appetite rating (good, fair, poor)",
            "target": "Improves or stays good against the baseline rating",
            "needs": [
              "baseline appetite (clinical.appetite)"
            ],
            "frequency": "at each visit",
            "review_timeframe": "1 week",
            "risk_tier": "high"
          }
        ],
        "targets_to_set": [
          {
            "indicator": "NFPE sites with fat or muscle loss (count)",
            "needs": [
              "a baseline nutrition-focused physical exam (nfpe)"
            ]
          },
          {
            "indicator": "Appetite rating (good, fair, poor)",
            "needs": [
              "baseline appetite (clinical.appetite)"
            ]
          }
        ],
        "note": "Every indicator has a measurable target, a frequency and a review timeframe. Frequency and review follow the risk tier. Refeeding schedules come from the stored ASPEN reference; the other frequencies are suggestions: set them to local protocol. A target marked clinician_to_set could not be worked out from the data supplied (see needs): it is never guessed."
      }
    },
    "assumptions": [],
    "warnings": [],
    "sections_unavailable": [],
    "missing_information": [
      {
        "id": "dietary_intake",
        "domain": "dietary_intake",
        "importance": "essential",
        "item": "Usual dietary intake (24-hour recall or a food diary)",
        "why": "Without intake, an inadequate-intake diagnosis cannot be made or ruled out, and energy and protein targets cannot be compared with what the person eats.",
        "supply_as": "diet (days of foods, or energy_kcal and protein_g)",
        "status": "not_provided"
      },
      {
        "id": "nfpe",
        "domain": "nfpe",
        "importance": "essential",
        "item": "Nutrition-focused physical examination: muscle wasting, subcutaneous fat loss, fluid accumulation and grip strength",
        "why": "Malnutrition is diagnosed from at least two of six characteristics, and the physical ones (fat loss, muscle loss, fluid, grip strength) can only come from an examination. Without it malnutrition cannot be confirmed or excluded.",
        "supply_as": "nfpe",
        "status": "not_provided"
      },
      {
        "id": "oedema_assessed",
        "domain": "nfpe",
        "importance": "important",
        "item": "Whether bilateral pitting oedema was checked",
        "why": "Oedema marks severe acute malnutrition in a child even when weight looks adequate. 'Not reported' is not the same as 'absent'.",
        "supply_as": "anthropometry.oedema (true or false)",
        "status": "not_provided"
      },
      {
        "id": "symptoms",
        "domain": "symptoms",
        "importance": "important",
        "item": "Symptoms that affect eating or absorption: nausea, vomiting, diarrhoea, constipation, difficulty chewing or swallowing, early fullness, pain on eating",
        "why": "These explain a low intake and point to the 'related to' part of a diagnosis. Their absence from the request is not read as 'none'.",
        "supply_as": "clinical.symptoms (send an empty list if none are present, so it is recorded as none reported)",
        "status": "not_provided"
      },
      {
        "id": "appetite",
        "domain": "symptoms",
        "importance": "important",
        "item": "Appetite (good, fair or poor)",
        "why": "Appetite is a sign for inadequate intake and feeds the refeeding screen.",
        "supply_as": "clinical.appetite",
        "status": "not_provided"
      },
      {
        "id": "biochemistry",
        "domain": "biochemical",
        "importance": "important",
        "item": "Recent biochemical results",
        "why": "No laboratory data were supplied, so no biochemical sign can be used for diagnosis, and anaemia, electrolyte, renal and glucose problems cannot be seen. They are not assumed normal.",
        "supply_as": "biochemistry",
        "status": "not_provided",
        "suggested_analytes": [
          "haemoglobin / full blood count",
          "sodium, potassium, urea and creatinine",
          "glucose",
          "magnesium and phosphate"
        ]
      },
      {
        "id": "conditions",
        "domain": "medical_history",
        "importance": "important",
        "item": "Medical diagnoses and comorbidities (for example HIV or TB, diabetes, kidney, liver or gut disease, cancer, recent surgery)",
        "why": "Conditions decide which condition-specific targets apply and what can cause a poor intake. No condition is assumed when none is supplied.",
        "supply_as": "clinical.conditions (send an empty list if none)",
        "status": "not_provided"
      },
      {
        "id": "illness_context",
        "domain": "medical_history",
        "importance": "important",
        "item": "Illness context for the malnutrition criteria (acute illness or injury, chronic illness, or social/environmental)",
        "why": "The Academy/ASPEN thresholds differ by context, so the criteria cannot be applied to the right column without it.",
        "supply_as": "clinical.context",
        "status": "not_provided"
      }
    ],
    "clinical_warnings": [
      {
        "id": "child_acute_malnutrition",
        "severity": "critical",
        "domain": "anthropometric",
        "message": "Signs of severe acute malnutrition in a child.",
        "basis": [
          "WHO/MUAC acute signal: severe"
        ],
        "action": "Assess and manage under the Malawi IMPOW or inpatient SAM protocol, and refer if there are danger signs or complications. No adult-style kcal target is set."
      },
      {
        "id": "refeeding_risk",
        "severity": "high",
        "domain": "biochemical",
        "message": "Refeeding risk possible.",
        "basis": [
          "severe acute malnutrition"
        ],
        "action": "Feed by the Malawi IMPOW protocol for the child's classification and watch for refeeding problems. IMPOW lists urea and electrolytes for acutely unwell children and those referred for inpatient care."
      },
      {
        "id": "essential_information_missing",
        "severity": "moderate",
        "domain": "completeness",
        "message": "2 essential item(s) are missing, so the diagnoses and targets here are provisional.",
        "basis": [
          "Usual dietary intake (24-hour recall or a food diary)",
          "Nutrition-focused physical examination: muscle wasting, subcutaneous fat loss, fluid accumulation and grip strength"
        ],
        "action": "Supply them and run the plan again. See missing_information."
      }
    ],
    "data_completeness": {
      "essential_missing": 2,
      "important_missing": 6,
      "useful_missing": 0,
      "status": "essential_information_missing",
      "note": "Counts cover only the areas this endpoint checks. A clean result is not proof that the assessment is complete."
    },
    "sources": [
      "Composed from the API's own engines: WHO growth references, IOM/Mifflin-St Jeor energy (Krause 16th ed. ch. 2), biochemistry and NFPE references (clinical_reference_values), DRI dietary assessment, Academy/ASPEN malnutrition characteristics, NCP terminology (2006 edition)"
    ],
    "disclaimer": "A draft generated from the data supplied. It does not replace a dietitian's or clinician's assessment. Check every figure, diagnosis and plan against the patient and local protocols before it goes in the record.",
    "note": {
      "format": "markdown",
      "text": "# Nutrition care note (ADIME)\n**Patient** | male, 18 months | outpatient\nDate: 2026-12-27 | Status: DRAFT for clinician review\n\n## A. Assessment\n- **Anthropometry:** 8 kg, 80 cm, BMI 12.5, MUAC 110 mm.\n- **Growth (WHO):** weight for length height severe wasting (z -3.34); bmi for age severe wasting (z -3.45); muac for age very low (z -3.82); muac fixed severe; weight for age underweight (z -2.8).\n- **Total energy requirement (estimate):** 632 kcal/day, equation-based.\n- **Refeeding risk possible:** severe acute malnutrition.\n\n## D. Nutrition diagnosis\n1. **NI-5.2** Evident protein-energy malnutrition related to cause not stated (to be confirmed by the dietitian) as evidenced by weight-for-length/height z -3.34 (below -3); MUAC 11 cm (below 11.5 cm). (severe)\n\n## I. Intervention\n- **Goal, Exit from outpatient care:** Exit when WHZ/WLZ is -2 or above on two visits, or MUAC is 12.5 cm or more (6-59 months), or BMI-for-age is above -2 (5-15 years); and no oedema for 14 days, and clinically well (IMPOW p.86) (reviewed weekly).\n- Manage severe wasting or nutritional oedema by the Malawi IMPOW guidelines: check for medical complications and do an appetite test. Outpatient care with RUTF if there are no complications and the test is passed; otherwise inpatient care, starting on F-75.\n- Continue breastfeeding for infants and young children, with extra energy- and protein-dense foods once recovering.\n- RUTF if outpatient care applies: 3 sachets a day, 21 a week, for 8 kg (IMPOW Table 21).\n- Refeeding precautions. No calculated starting target is set: the Malawi IMPOW protocol for the child's classification sets the feed. IMPOW lists urea and electrolytes for acutely unwell children and those referred for inpatient care.\n- Teach the caregiver how to give RUTF (sip water, not shared, hygiene) and complementary feeding with local foods.\n- Refer to the nearest IMPOW site or the paediatric ward, and screen for HIV, TB and other illness per protocol.\n- Routine outpatient medicines (IMPOW pp.79-80): amoxicillin 250 mg twice daily for 7 days (new enrolments); albendazole half a 400 mg tablet once (the guideline gives both the second visit and enrolment: confirm the timing); vitamin A 200,000 IU at the 4th visit; measles-rubella vaccine at the 4th visit if there is no record of it.\n- Tell the medical team about the refeeding risk before feeding starts.\n\n## M&E. Monitoring and evaluation\nRisk tier: High nutrition risk. Next review: weekly at the outpatient therapeutic site; length and z-score monthly (IMPOW p.81).\n- **Weight trend** (baseline 8 kg): target Gaining from 8 kg. Failure to respond (IMPOW p.82): no weight gain at 21 days, weight loss at 14 days, oedema not starting to go by 14 days or still present at 21, failed appetite test, 5% weight loss, or weight loss on two visits. Measure weekly, at each IMPOW visit. Review each weekly IMPOW review; non-response judged by the IMPOW criteria (confirm at the site).\n- **MUAC (mm)** (baseline 110 mm): target Rising at each visit; exit at 125 mm or more (IMPOW p.86). Measure weekly, at each IMPOW visit. Review each weekly IMPOW review.\n- **Weight-for-length/height z-score** (baseline z -3.34 (severe wasting)): target Rising from z -3.34 at each visit; exit at -2 or above on two visits. Measure weekly, at each IMPOW visit. Review each weekly IMPOW review.\n- **Therapeutic feed taken (RUTF, F-75 or F-100) as a share of the ration**: target 3 RUTF sachets a day (21 a week) for 8 kg; appetite test passed before outpatient care. Measure weekly, at each IMPOW visit (carer report and sachets returned). Review each weekly IMPOW review.\n- **NFPE sites with fat or muscle loss (count)**: target No new site flagged against the baseline exam [clinician to set: needs a baseline nutrition-focused physical exam (nfpe)]. Measure every visit. Review 4 weeks (muscle and fat change slowly).\n- **Appetite rating (good, fair, poor)**: target Improves or stays good against the baseline rating [clinician to set: needs baseline appetite (clinical.appetite)]. Measure at each visit. Review 1 week.\n\n## Clinical warnings\n- **CRITICAL:** Signs of severe acute malnutrition in a child. Assess and manage under the Malawi IMPOW or inpatient SAM protocol, and refer if there are danger signs or complications. No adult-style kcal target is set.\n- **HIGH:** Refeeding risk possible. Feed by the Malawi IMPOW protocol for the child's classification and watch for refeeding problems. IMPOW lists urea and electrolytes for acutely unwell children and those referred for inpatient care.\n\n## Missing information (not assumed)\n- **essential:** Usual dietary intake (24-hour recall or a food diary) (send as diet (days of foods, or energy_kcal and protein_g))\n- **essential:** Nutrition-focused physical examination: muscle wasting, subcutaneous fat loss, fluid accumulation and grip strength (send as nfpe)\n- **important:** Whether bilateral pitting oedema was checked (send as anthropometry.oedema (true or false))\n- **important:** Symptoms that affect eating or absorption: nausea, vomiting, diarrhoea, constipation, difficulty chewing or swallowing, early fullness, pain on eating (send as clinical.symptoms (send an empty list if none are present, so it is recorded as none reported))\n- **important:** Appetite (good, fair or poor) (send as clinical.appetite)\n- **important:** Recent biochemical results (send as biochemistry)\n- **important:** Medical diagnoses and comorbidities (for example HIV or TB, diabetes, kidney, liver or gut disease, cancer, recent surgery) (send as clinical.conditions (send an empty list if none))\n- **important:** Illness context for the malnutrition criteria (acute illness or injury, chronic illness, or social/environmental) (send as clinical.context)\n\n_A draft generated from the data supplied. It does not replace a dietitian's or clinician's assessment. Check every figure, diagnosis and plan against the patient and local protocols before it goes in the record._"
    }
  }
}
```

## error-careplan-no-sex

- [x] Correct

`POST /care-plan/adime`

```json
{"patient": {"age_years": 30}, "anthropometry": {"weight_kg": 60}}
```

Answer (400):

```json
{
  "status": "error",
  "message": "'patient.sex' is required: male or female"
}
```

## fhir-must-low-risk

- [x] Correct

`POST /fhir/Observation/$screen`

```json
{"resourceType": "Parameters", "parameter": [{"name": "weight", "valueQuantity": {"value": 70, "unit": "kg", "system": "http://unitsofmeasure.org", "code": "kg"}}, {"name": "height", "valueQuantity": {"value": 170, "unit": "cm", "system": "http://unitsofmeasure.org", "code": "cm"}}, {"name": "weightLossPercent3to6Months", "valueDecimal": 0}, {"name": "acuteDiseaseNoIntake", "valueBoolean": false}]}
```

Answer (200):

```json
{
  "resourceType": "Bundle",
  "type": "collection",
  "entry": [
    {
      "fullUrl": "urn:uuid:<uuid>",
      "resource": {
        "resourceType": "Observation",
        "status": "final",
        "category": [
          {
            "coding": [
              {
                "system": "https://api.chakudya.xyz/fhir/CodeSystem/ncp-step",
                "code": "nutrition-screening"
              }
            ]
          },
          {
            "coding": [
              {
                "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                "code": "survey"
              }
            ]
          }
        ],
        "code": {
          "coding": [
            {
              "system": "https://api.chakudya.xyz/fhir/CodeSystem/screening-tool",
              "code": "must",
              "display": "MUST score (adult)"
            }
          ],
          "text": "MUST nutrition screening score"
        },
        "effectiveDateTime": "<datetime>",
        "valueInteger": 0,
        "interpretation": [
          {
            "coding": [
              {
                "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                "code": "N"
              }
            ]
          }
        ],
        "component": [
          {
            "code": {
              "text": "BMI score"
            },
            "valueInteger": 0
          },
          {
            "code": {
              "text": "Unplanned weight loss score"
            },
            "valueInteger": 0
          },
          {
            "code": {
              "text": "Acute disease effect score"
            },
            "valueInteger": 0
          },
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/ncp-indicator",
                  "code": "must-risk-category"
                }
              ]
            },
            "valueCodeableConcept": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/must-risk",
                  "code": "low"
                }
              ]
            }
          },
          {
            "code": {
              "coding": [
                {
                  "system": "http://loinc.org",
                  "code": "39156-5",
                  "display": "Body mass index (BMI)"
                }
              ]
            },
            "valueQuantity": {
              "value": 24.2,
              "unit": "kg/m2",
              "system": "http://unitsofmeasure.org",
              "code": "kg/m2"
            }
          }
        ],
        "note": [
          {
            "text": "Routine clinical care; repeat screening per local policy. Screening/assessment aid only, not a diagnosis. A registered dietitian or clinician confirms findings."
          }
        ]
      }
    }
  ]
}
```

## fhir-must-high-risk

- [x] Correct

`POST /fhir/Observation/$screen`

```json
{"resourceType": "Parameters", "parameter": [{"name": "bmi", "valueDecimal": 17}, {"name": "weightLossPercent3to6Months", "valueDecimal": 12}, {"name": "acuteDiseaseNoIntake", "valueBoolean": true}]}
```

Answer (200):

```json
{
  "resourceType": "Bundle",
  "type": "collection",
  "entry": [
    {
      "fullUrl": "urn:uuid:<uuid>",
      "resource": {
        "resourceType": "Observation",
        "status": "final",
        "category": [
          {
            "coding": [
              {
                "system": "https://api.chakudya.xyz/fhir/CodeSystem/ncp-step",
                "code": "nutrition-screening"
              }
            ]
          },
          {
            "coding": [
              {
                "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                "code": "survey"
              }
            ]
          }
        ],
        "code": {
          "coding": [
            {
              "system": "https://api.chakudya.xyz/fhir/CodeSystem/screening-tool",
              "code": "must",
              "display": "MUST score (adult)"
            }
          ],
          "text": "MUST nutrition screening score"
        },
        "effectiveDateTime": "<datetime>",
        "valueInteger": 6,
        "interpretation": [
          {
            "coding": [
              {
                "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                "code": "AA"
              }
            ]
          }
        ],
        "component": [
          {
            "code": {
              "text": "BMI score"
            },
            "valueInteger": 2
          },
          {
            "code": {
              "text": "Unplanned weight loss score"
            },
            "valueInteger": 2
          },
          {
            "code": {
              "text": "Acute disease effect score"
            },
            "valueInteger": 2
          },
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/ncp-indicator",
                  "code": "must-risk-category"
                }
              ]
            },
            "valueCodeableConcept": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/must-risk",
                  "code": "high"
                }
              ]
            }
          },
          {
            "code": {
              "coding": [
                {
                  "system": "http://loinc.org",
                  "code": "39156-5",
                  "display": "Body mass index (BMI)"
                }
              ]
            },
            "valueQuantity": {
              "value": 17,
              "unit": "kg/m2",
              "system": "http://unitsofmeasure.org",
              "code": "kg/m2"
            }
          }
        ],
        "note": [
          {
            "text": "Treat: refer to a dietitian / nutrition support team. Screening/assessment aid only, not a diagnosis. A registered dietitian or clinician confirms findings."
          }
        ]
      }
    }
  ]
}
```

## fhir-growth-girl-12m

- [x] Correct

`POST /fhir/Observation/$evaluate-growth`

```json
{"resourceType": "Parameters", "parameter": [{"name": "sex", "valueCode": "female"}, {"name": "birthDate", "valueDate": "2025-10-11"}, {"name": "effectiveDateTime", "valueString": "2026-10-11T08:00:00Z"}, {"name": "measurement", "part": [{"name": "type", "valueCode": "weight"}, {"name": "value", "valueQuantity": {"value": 7.0, "unit": "kg", "system": "http://unitsofmeasure.org", "code": "kg"}}]}, {"name": "measurement", "part": [{"name": "type", "valueCode": "length"}, {"name": "value", "valueQuantity": {"value": 72, "unit": "cm", "system": "http://unitsofmeasure.org", "code": "cm"}}]}, {"name": "measurement", "part": [{"name": "type", "valueCode": "muac"}, {"name": "value", "valueQuantity": {"value": 11.2, "unit": "cm", "system": "http://unitsofmeasure.org", "code": "cm"}}]}]}
```

Answer (200):

```json
{
  "resourceType": "Bundle",
  "type": "collection",
  "total": 7,
  "entry": [
    {
      "resource": {
        "resourceType": "Observation",
        "status": "final",
        "code": {
          "coding": [
            {
              "system": "http://loinc.org",
              "code": "8302-2",
              "display": "Body height"
            }
          ]
        },
        "valueQuantity": {
          "value": 72,
          "unit": "cm",
          "system": "http://unitsofmeasure.org",
          "code": "cm"
        },
        "component": [
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "indicator",
                  "display": "Growth indicator"
                }
              ]
            },
            "valueCodeableConcept": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-indicator",
                  "code": "length-height-for-age",
                  "display": "Length/height-for-age"
                }
              ]
            }
          },
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "z-score",
                  "display": "Z-score"
                }
              ]
            },
            "valueQuantity": {
              "value": -0.78
            }
          },
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "percentile",
                  "display": "Percentile"
                }
              ]
            },
            "valueQuantity": {
              "value": 21.7,
              "unit": "%"
            }
          },
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "status",
                  "display": "Growth status"
                }
              ]
            },
            "valueCodeableConcept": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-status",
                  "code": "normal"
                }
              ]
            }
          }
        ],
        "interpretation": [
          {
            "coding": [
              {
                "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                "code": "N"
              }
            ]
          }
        ],
        "extension": [
          {
            "url": "https://api.chakudya.xyz/fhir/StructureDefinition/growth-reference-used",
            "valueString": "who-2006-2007-length-height-for-age"
          },
          {
            "url": "https://api.chakudya.xyz/fhir/StructureDefinition/postnatal-age-months",
            "valueString": "12"
          }
        ],
        "effectiveDateTime": "<datetime>"
      }
    },
    {
      "resource": {
        "resourceType": "Observation",
        "status": "final",
        "code": {
          "coding": [
            {
              "system": "http://loinc.org",
              "code": "29463-7",
              "display": "Body weight"
            }
          ]
        },
        "valueQuantity": {
          "value": 7,
          "unit": "kg",
          "system": "http://unitsofmeasure.org",
          "code": "kg"
        },
        "component": [
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "indicator",
                  "display": "Growth indicator"
                }
              ]
            },
            "valueCodeableConcept": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-indicator",
                  "code": "weight-for-age",
                  "display": "Weight-for-age"
                }
              ]
            }
          },
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "z-score",
                  "display": "Z-score"
                }
              ]
            },
            "valueQuantity": {
              "value": -2.05
            }
          },
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "percentile",
                  "display": "Percentile"
                }
              ]
            },
            "valueQuantity": {
              "value": 2,
              "unit": "%"
            }
          },
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "status",
                  "display": "Growth status"
                }
              ]
            },
            "valueCodeableConcept": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-status",
                  "code": "underweight"
                }
              ]
            }
          }
        ],
        "interpretation": [
          {
            "coding": [
              {
                "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                "code": "L"
              }
            ]
          }
        ],
        "extension": [
          {
            "url": "https://api.chakudya.xyz/fhir/StructureDefinition/growth-reference-used",
            "valueString": "who-2006-2007-weight-for-age"
          },
          {
            "url": "https://api.chakudya.xyz/fhir/StructureDefinition/postnatal-age-months",
            "valueString": "12"
          }
        ],
        "effectiveDateTime": "<datetime>"
      }
    },
    {
      "resource": {
        "resourceType": "Observation",
        "status": "final",
        "code": {
          "coding": [
            {
              "system": "http://loinc.org",
              "code": "29463-7",
              "display": "Body weight"
            }
          ]
        },
        "valueQuantity": {
          "value": 7,
          "unit": "kg",
          "system": "http://unitsofmeasure.org",
          "code": "kg"
        },
        "component": [
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "indicator",
                  "display": "Growth indicator"
                }
              ]
            },
            "valueCodeableConcept": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-indicator",
                  "code": "weight-for-length-height",
                  "display": "Weight-for-length/height"
                }
              ]
            }
          },
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "z-score",
                  "display": "Z-score"
                }
              ]
            },
            "valueQuantity": {
              "value": -2.32
            }
          },
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "percentile",
                  "display": "Percentile"
                }
              ]
            },
            "valueQuantity": {
              "value": 1,
              "unit": "%"
            }
          },
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "status",
                  "display": "Growth status"
                }
              ]
            },
            "valueCodeableConcept": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-status",
                  "code": "moderate wasting"
                }
              ]
            }
          }
        ],
        "interpretation": [
          {
            "coding": [
              {
                "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                "code": "L"
              }
            ]
          }
        ],
        "extension": [
          {
            "url": "https://api.chakudya.xyz/fhir/StructureDefinition/growth-reference-used",
            "valueString": "who-2006-weight-for-length-height"
          },
          {
            "url": "https://api.chakudya.xyz/fhir/StructureDefinition/postnatal-age-months",
            "valueString": "12"
          }
        ],
        "effectiveDateTime": "<datetime>"
      }
    },
    {
      "resource": {
        "resourceType": "Observation",
        "status": "final",
        "code": {
          "coding": [
            {
              "system": "http://loinc.org",
              "code": "39156-5",
              "display": "Body mass index (BMI)"
            }
          ]
        },
        "valueQuantity": {
          "value": 13.5,
          "unit": "kg/m2",
          "system": "http://unitsofmeasure.org",
          "code": "kg/m2"
        },
        "component": [
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "indicator",
                  "display": "Growth indicator"
                }
              ]
            },
            "valueCodeableConcept": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-indicator",
                  "code": "bmi-for-age",
                  "display": "BMI-for-age"
                }
              ]
            }
          },
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "z-score",
                  "display": "Z-score"
                }
              ]
            },
            "valueQuantity": {
              "value": -2.26
            }
          },
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "percentile",
                  "display": "Percentile"
                }
              ]
            },
            "valueQuantity": {
              "value": 1.2,
              "unit": "%"
            }
          },
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "status",
                  "display": "Growth status"
                }
              ]
            },
            "valueCodeableConcept": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-status",
                  "code": "moderate wasting"
                }
              ]
            }
          }
        ],
        "interpretation": [
          {
            "coding": [
              {
                "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                "code": "L"
              }
            ]
          }
        ],
        "extension": [
          {
            "url": "https://api.chakudya.xyz/fhir/StructureDefinition/growth-reference-used",
            "valueString": "who-2006-bmi-for-age-under-5"
          },
          {
            "url": "https://api.chakudya.xyz/fhir/StructureDefinition/postnatal-age-months",
            "valueString": "12"
          }
        ],
        "effectiveDateTime": "<datetime>"
      }
    },
    {
      "resource": {
        "resourceType": "Observation",
        "status": "final",
        "code": {
          "coding": [
            {
              "system": "http://loinc.org",
              "code": "56072-2",
              "display": "Circumference.mid upper arm - Left"
            }
          ]
        },
        "valueQuantity": {
          "value": 11.2,
          "unit": "cm",
          "system": "http://unitsofmeasure.org",
          "code": "cm"
        },
        "component": [
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "indicator",
                  "display": "Growth indicator"
                }
              ]
            },
            "valueCodeableConcept": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-indicator",
                  "code": "muac-for-age",
                  "display": "MUAC-for-age"
                }
              ]
            }
          },
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "z-score",
                  "display": "Z-score"
                }
              ]
            },
            "valueQuantity": {
              "value": -2.93
            }
          },
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "percentile",
                  "display": "Percentile"
                }
              ]
            },
            "valueQuantity": {
              "value": 0.2,
              "unit": "%"
            }
          },
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "status",
                  "display": "Growth status"
                }
              ]
            },
            "valueCodeableConcept": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-status",
                  "code": "low"
                }
              ]
            }
          }
        ],
        "interpretation": [
          {
            "coding": [
              {
                "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                "code": "L"
              }
            ]
          }
        ],
        "extension": [
          {
            "url": "https://api.chakudya.xyz/fhir/StructureDefinition/growth-reference-used",
            "valueString": "who-2006-muac-for-age"
          },
          {
            "url": "https://api.chakudya.xyz/fhir/StructureDefinition/postnatal-age-months",
            "valueString": "12"
          }
        ],
        "effectiveDateTime": "<datetime>"
      }
    },
    {
      "resource": {
        "resourceType": "Observation",
        "status": "final",
        "code": {
          "coding": [
            {
              "system": "http://loinc.org",
              "code": "56072-2",
              "display": "Circumference.mid upper arm - Left"
            }
          ]
        },
        "valueQuantity": {
          "value": 11.2,
          "unit": "cm",
          "system": "http://unitsofmeasure.org",
          "code": "cm"
        },
        "component": [
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "indicator",
                  "display": "Growth indicator"
                }
              ]
            },
            "valueCodeableConcept": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-indicator",
                  "code": "muac-fixed-cutoffs",
                  "display": "MUAC fixed cut-offs"
                }
              ]
            }
          },
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "status",
                  "display": "Growth status"
                }
              ]
            },
            "valueCodeableConcept": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-status",
                  "code": "severe"
                }
              ]
            }
          },
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "scheme",
                  "display": "Fixed MUAC scheme"
                }
              ]
            },
            "valueString": "impow"
          }
        ],
        "interpretation": [
          {
            "coding": [
              {
                "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                "code": "LL"
              }
            ]
          }
        ],
        "extension": [
          {
            "url": "https://api.chakudya.xyz/fhir/StructureDefinition/growth-reference-used",
            "valueString": "fixed-muac-cutoffs"
          },
          {
            "url": "https://api.chakudya.xyz/fhir/StructureDefinition/postnatal-age-months",
            "valueString": "12"
          }
        ],
        "effectiveDateTime": "<datetime>"
      }
    },
    {
      "resource": {
        "resourceType": "Observation",
        "status": "final",
        "effectiveDateTime": "<datetime>",
        "code": {
          "coding": [
            {
              "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-indicator",
              "code": "acute-malnutrition-signals",
              "display": "Acute malnutrition signals"
            }
          ]
        },
        "component": [
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "status",
                  "display": "Growth status"
                }
              ]
            },
            "valueCodeableConcept": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/acute-malnutrition-level",
                  "code": "severe"
                }
              ]
            }
          },
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "reason",
                  "display": "Reason"
                }
              ]
            },
            "valueString": "weight-for-length/height z -2.32 (-3 to -2)"
          },
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "reason",
                  "display": "Reason"
                }
              ]
            },
            "valueString": "MUAC 11.2 cm (below 11.5 cm)"
          },
          {
            "code": {
              "coding": [
                {
                  "system": "https://api.chakudya.xyz/fhir/CodeSystem/growth-metric",
                  "code": "oedema-assessed",
                  "display": "Oedema assessed"
                }
              ]
            },
            "valueBoolean": false
          }
        ],
        "note": [
          {
            "text": "Signals only, using weight-for-length/height z-score (WHO) and MUAC 115/125 mm (WHO/UNICEF community cut-offs). Severe acute malnutrition is also diagnosed by bilateral pitting oedema, which this endpoint cannot assess; check for it, and follow the Malawi IMPOW guideline."
          }
        ],
        "extension": [
          {
            "url": "https://api.chakudya.xyz/fhir/StructureDefinition/postnatal-age-months",
            "valueString": "12"
          }
        ]
      }
    },
    {
      "resource": {
        "resourceType": "OperationOutcome",
        "issue": [
          {
            "severity": "information",
            "code": "informational",
            "diagnostics": "hc_for_age: needs hc_cm"
          }
        ]
      }
    }
  ]
}
```

## muac-5y-at-135

- [ ] Correct

`GET /muac/classify`

```json
{"age_months": 60, "muac_cm": 13.5}
```

Answer (200):

```json
{
  "status": "success",
  "message": "MUAC classification",
  "data": {
    "age_months": 60,
    "scheme": "impow",
    "age_group": "5-9 years",
    "status": "moderate",
    "muac_cm": 13.5,
    "cutoffs_cm": {
      "severe_below": 13.5,
      "normal_at_or_above": 14.5
    },
    "source": "Malawi Ministry of Health, Guidelines for Integrated Management and Prevention of Nutritional Oedema and Wasting (IMPOW), 3rd edition, January 2025",
    "note": "Screening aid only, not a diagnosis. Check for bilateral pitting oedema and assess weight-for-height/length or BMI-for-age. IMPOW cut-offs cover 6 months to under 15 years, and pregnant or breastfeeding women with maternal_status; other people aged 15 years and over use the Malawi NCST 2017 cut-offs."
  }
}
```

## muac-12y-184

- [ ] Correct

`GET /muac/classify`

```json
{"age_months": 150, "muac_cm": 18.4}
```

Answer (200):

```json
{
  "status": "success",
  "message": "MUAC classification",
  "data": {
    "age_months": 150,
    "scheme": "impow",
    "age_group": "10-14 years",
    "status": "moderate",
    "muac_cm": 18.4,
    "cutoffs_cm": {
      "severe_below": 16,
      "normal_at_or_above": 18.5
    },
    "source": "Malawi Ministry of Health, Guidelines for Integrated Management and Prevention of Nutritional Oedema and Wasting (IMPOW), 3rd edition, January 2025",
    "note": "Screening aid only, not a diagnosis. Check for bilateral pitting oedema and assess weight-for-height/length or BMI-for-age. IMPOW cut-offs cover 6 months to under 15 years, and pregnant or breastfeeding women with maternal_status; other people aged 15 years and over use the Malawi NCST 2017 cut-offs."
  }
}
```

## muac-15y-at-185

- [ ] Correct

`GET /muac/classify`

```json
{"age_months": 180, "muac_cm": 18.5}
```

Answer (200):

```json
{
  "status": "success",
  "message": "MUAC classification",
  "data": {
    "age_months": 180,
    "scheme": "ncst",
    "age_group": "15-18 years",
    "status": "moderate",
    "muac_cm": 18.5,
    "cutoffs_cm": {
      "severe_below": 18.5,
      "normal_at_or_above": 22
    },
    "source": "Malawi Ministry of Health, National Guidelines on Nutrition Care, Support, and Treatment (NCST) for Adolescents and Adults, 2nd edition, November 2017",
    "note": "Screening aid only, not a diagnosis. Check for bilateral pitting oedema and assess weight-for-height/length or BMI-for-age. IMPOW cut-offs cover 6 months to under 15 years, and pregnant or breastfeeding women with maternal_status; other people aged 15 years and over use the Malawi NCST 2017 cut-offs."
  }
}
```

## muac-adult-189

- [ ] Correct

`GET /muac/classify`

```json
{"age_months": 360, "muac_cm": 18.9}
```

Answer (200):

```json
{
  "status": "success",
  "message": "MUAC classification",
  "data": {
    "age_months": 360,
    "scheme": "ncst",
    "age_group": "adults",
    "status": "severe",
    "muac_cm": 18.9,
    "cutoffs_cm": {
      "severe_below": 19,
      "normal_at_or_above": 22
    },
    "source": "Malawi Ministry of Health, National Guidelines on Nutrition Care, Support, and Treatment (NCST) for Adolescents and Adults, 2nd edition, November 2017",
    "note": "Screening aid only, not a diagnosis. Check for bilateral pitting oedema and assess weight-for-height/length or BMI-for-age. IMPOW cut-offs cover 6 months to under 15 years, and pregnant or breastfeeding women with maternal_status; other people aged 15 years and over use the Malawi NCST 2017 cut-offs."
  }
}
```

## muac-pregnant-219

- [ ] Correct

`GET /muac/classify`

```json
{"age_months": 300, "muac_cm": 21.9, "maternal_status": "pregnant"}
```

Answer (200):

```json
{
  "status": "success",
  "message": "MUAC classification",
  "data": {
    "age_months": 300,
    "maternal_status": "pregnant",
    "scheme": "impow",
    "age_group": "pregnant or breastfeeding",
    "status": "moderate",
    "muac_cm": 21.9,
    "cutoffs_cm": {
      "severe_below": 19,
      "normal_at_or_above": 22
    },
    "source": "Malawi Ministry of Health, Guidelines for Integrated Management and Prevention of Nutritional Oedema and Wasting (IMPOW), 3rd edition, January 2025",
    "note": "Screening aid only, not a diagnosis. Check for bilateral pitting oedema and assess weight-for-height/length or BMI-for-age. IMPOW cut-offs cover 6 months to under 15 years, and pregnant or breastfeeding women with maternal_status; other people aged 15 years and over use the Malawi NCST 2017 cut-offs."
  }
}
```

## muac-cmam-114

- [ ] Correct

`GET /muac/classify`

```json
{"age_months": 18, "muac_cm": 11.4, "scheme": "cmam"}
```

Answer (200):

```json
{
  "status": "success",
  "message": "MUAC classification",
  "data": {
    "age_months": 18,
    "scheme": "cmam",
    "age_group": "6-59 months",
    "status": "severe",
    "muac_cm": 11.4,
    "cutoffs_cm": {
      "severe_below": 11.5,
      "normal_at_or_above": 12.5
    },
    "source": "WHO/UNICEF community screening MUAC cut-offs for 6-59 months (115 mm / 125 mm)",
    "note": "Screening aid only, not a diagnosis. Check for bilateral pitting oedema and assess weight-for-height/length or BMI-for-age. IMPOW cut-offs cover 6 months to under 15 years, and pregnant or breastfeeding women with maternal_status; other people aged 15 years and over use the Malawi NCST 2017 cut-offs."
  }
}
```

## muac-who-hiv-110

- [ ] Correct

`GET /muac/classify`

```json
{"age_months": 18, "muac_cm": 11, "scheme": "who_hiv_2008"}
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
    "note": "Screening aid only, not a diagnosis. Check for bilateral pitting oedema and assess weight-for-height/length or BMI-for-age. IMPOW cut-offs cover 6 months to under 15 years, and pregnant or breastfeeding women with maternal_status; other people aged 15 years and over use the Malawi NCST 2017 cut-offs."
  }
}
```

## error-muac-cmam-too-old

- [ ] Correct

`GET /muac/classify`

```json
{"age_months": 72, "muac_cm": 13, "scheme": "cmam"}
```

Answer (400):

```json
{
  "status": "error",
  "message": "scheme=cmam only covers 6 to 59 months; use the default scheme for older ages"
}
```
