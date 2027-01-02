# NCP codes in the care plan

What cnr gives a code of the Nutrition Care Process terminology (eNCPT, 2020 edition), and what it leaves
without one. **A dietitian should check these tables.** The codes are in
`apps/api/src/cnr_api/ncp/mapping.py`. Look one up with `GET /ncp/terms/{code}`: the Academy's terms are
licensed, so they are not written here. Diagnoses have their own rules in `careplan/diagnosis.py`.

An item gets a code only if the term means exactly the same.

## Assessment

| Finding | Code |
| --- | --- |
| Weight | AD-1.1.2 |
| Height | AD-1.1.1 |
| BMI | AD-1.1.5.1 |
| Waist | AD-1.1.7.14 |
| MUAC | AD-1.1.7.19 |
| Usual weight | AD-1.1.2.5 |
| Weight loss, percent | AD-1.1.4.3 |
| Whether the loss was intended | AD-1.1.4.8 |
| Weight-for-age z-score | AD-1.1.6.14 |
| BMI-for-age z-score | AD-1.1.6.2 |
| Head circumference-for-age z-score | AD-1.1.6.6 |
| MUAC-for-age z-score | AD-1.1.7.21 |
| Length-for-age z-score, under 24 months | AD-1.1.6.8 |
| Height-for-age z-score, from 24 months | AD-1.1.6.10 |
| Weight-for-length z-score, under 24 months | AD-1.1.6.12 |
| Weight-for-height z-score, from 24 months | AD-1.1.6.16 |
| Energy intake (as estimated) | FH-1.1.1.1.1 |
| Protein intake (as estimated) | FH-1.5.3.1.1 |
| Estimated energy needs, and the method | CS-1.1.1, CS-1.1.2 |
| Estimated protein needs per kg, and the method | CS-2.2.2, CS-2.2.3 |

| Laboratory result | Code |
| --- | --- |
| sodium | BD-1.2.5 |
| potassium | BD-1.2.7 |
| chloride | BD-1.2.6 |
| bun (only when the laboratory reported BUN, never urea) | BD-1.2.1 |
| creatinine | BD-1.2.2 |
| egfr | BD-1.2.4 |
| osmolality | BD-1.2.12 |
| calcium | BD-1.2.9 |
| calcium ionized | BD-1.2.10 |
| magnesium | BD-1.2.8 |
| phosphate | BD-1.2.11 |
| pth | BD-1.2.13 |
| urate | BD-1.4.45 |
| vitamin d | BD-1.13.3 |
| albumin | BD-1.11.1 |
| prealbumin | BD-1.11.2 |
| transferrin | BD-1.11.3 |
| ck | BD-1.11.50 |
| bilirubin total | BD-1.4.6 |
| alp | BD-1.4.1 |
| alt | BD-1.4.2 |
| ast | BD-1.4.3 |
| ggt | BD-1.4.4 |
| ammonia | BD-1.4.7 |
| pt | BD-1.4.9 |
| aptt | BD-1.4.10 |
| amylase | BD-1.4.12 |
| lipase | BD-1.4.13 |
| faecal elastase | BD-1.4.19 |
| crp | BD-1.6.1 |
| hba1c | BD-1.5.3 |
| tsh | BD-1.5.9 |
| total cholesterol | BD-1.7.1 |
| hdl | BD-1.7.2 |
| ldl | BD-1.7.3 |
| triglycerides | BD-1.7.7 |
| haemoglobin | BD-1.10.1 |
| haematocrit | BD-1.10.2 |
| mcv | BD-1.10.3 |
| rbc folate | BD-1.10.4 |
| rdw | BD-1.10.5 |
| vitamin b12 | BD-1.10.6 |
| serum folate | BD-1.10.8 |
| homocysteine | BD-1.10.9 |
| ferritin | BD-1.10.10 |
| serum iron | BD-1.10.11 |
| transferrin saturation | BD-1.10.13 |

| Symptom, in these words | Code |
| --- | --- |
| nausea | PD-1.1.5.24 |
| vomiting | PD-1.1.5.27 |
| diarrhea | PD-1.1.5.11 |
| constipation | PD-1.1.5.9 |
| early satiety | PD-1.1.5.12 |
| abdominal pain | PD-1.1.5.4 |
| heartburn | PD-1.1.5.18 |
| dysphagia | PD-1.1.19.3 |
| difficulty swallowing | PD-1.1.19.3 |

## Intervention

| What the plan says | Code |
| --- | --- |
| The prescription | NP-1.1 |
| Goal: Weight | AD-1.1.2 |
| Goal: Weight gain | AD-1.1.4.1 |
| Goal: Energy intake | FH-1.1.1.1.1 |
| Goal: Initial energy (starting target) | FH-1.1.1.1.1 |
| Goal: Eventual energy goal | FH-1.1.1.1.1 |
| Goal: Protein intake | FH-1.5.3.1.1 |
| "RUTF if outpatient care applies..." | ND-3.1.2, for the RUTF |
| "Outpatient, if the appetite test is passed..." | ND-3.1.2, for the RUTF and the packaged likuni phala or Vitameal |
| "Supplementary food: 300 g likuni phala..." | ND-3.1.2, for the packaged product |
| "Pregnant or breastfeeding: give likuni phala..." | ND-3.1.2, for the packaged product |
| "Manage moderate wasting..." | ND-3.1.2, for the RUSF or packaged fortified blended food |
| "Fortify nsima porridge, phala and relishes..." | ND-3.1.4, for the home-cooked food that is enriched |
| "Energy- and protein-dense meals..." | ND-1.2.2.1, ND-1.2.3.2, ND-1.3 |
| "Energy-reduced healthful diet..." | ND-1.2.2.2 |
| "Thiamin (ASPEN)..." | ND-3.2.3(6) |
| "Build up to 150 minutes..." | E-1.3 |
| "Explain why small frequent meals..." | E-1.1, E-2.2 |
| "Teach the caregiver..." | E-2.2 |
| "Set one or two behaviour goals..." | C-2.2, C-2.3 |
| "Refer to the nearest IMPOW site..." | RC-1.5 |
| "Look for and treat the cause with the clinical team..." | RC-1.4 |
| "Tell the medical team..." | RC-1.4 |

### Commercial food or modified food

Both codes are under ND-3.1, which the eNCPT 2020 sheet for that class defines as commercial or prepared food
and drink meant to add energy, protein, carbohydrate, fibre or fat, and perhaps vitamins and minerals. The
sheet lists the two terms and **does not define each of them**. cnr reads "commercial" as a product that a factory
made, and "modified" as the prepared food of the definition: food that someone changed to add nutrients.

| Food | Code | Why |
| --- | --- | --- |
| Ready-to-use therapeutic food (RUTF): a specially formulated, commercially manufactured therapeutic food, eaten from the sachet without cooking or water | ND-3.1.2 | It is a commercial food, and it is given for its energy and protein |
| Ready-to-use supplementary food (RUSF) | ND-3.1.2 | The same |
| Likuni phala (CSB+), Vitameal or another fortified blended food, packaged and commercially manufactured | ND-3.1.2 | It is made and fortified in a factory. Cooking it with water as the packet says does not change what was given |
| Home porridge, nsima or relish that the household enriches with groundnut flour, soya flour, milk or oil | ND-3.1.4 | The household changes its own food on purpose to add energy and protein |
| A home-cooked meal with packaged likuni phala in it | ND-3.1.2 for the packaged likuni phala that is given, ND-3.1.4 for the meal **if it is enriched on purpose** | They are two things. The ingredient stays commercial, and the meal is never given the code of the packet |
| Likuni phala milled and mixed at home or in the village, not a packaged product | ND-3.1.4 if it is enriched on purpose | It is not a commercial product. The plan never writes this, so a person has to choose it |
| An ordinary home meal | None of these | Nothing was added |

When a text names more than one thing, the code in the plan has `for`, which says which of them it is for.

These codes are for what is **given or advised**. What the patient **ate** is another list: FH-1.2.2.2.1 (fortified
food), FH-1.2.2.2.4 (medical food) and FH-1.2.2.2.7 (self prepared food). The plan does not record those.

For a micronutrient gap, the goal gets the code of the intake and the food-first advice gets that of the diet:

| Nutrient | Intake, diet |
| --- | --- |
| vita | FH-1.6.1.1(1), ND-1.2.10.1.1 |
| vitc | FH-1.6.1.1(2), ND-1.2.10.2.1 |
| vitd | FH-1.6.1.1(3), ND-1.2.10.3.1 |
| vite | FH-1.6.1.1(4), ND-1.2.10.4.1 |
| vitk | FH-1.6.1.1(5), ND-1.2.10.5.1 |
| thiamin | FH-1.6.1.1(6), ND-1.2.10.6.1 |
| riboflavin | FH-1.6.1.1(7), ND-1.2.10.7.1 |
| niacin | FH-1.6.1.1(8), ND-1.2.10.8.1 |
| folate | FH-1.6.1.1(9), ND-1.2.10.9.1 |
| vitb6 | FH-1.6.1.1(10), ND-1.2.10.10.1 |
| vitb12 | FH-1.6.1.1(11), ND-1.2.10.11.1 |
| pantothenic | FH-1.6.1.1(12), ND-1.2.10.12.1 |
| biotin | FH-1.6.1.1(13), ND-1.2.10.13.1 |
| calcium | FH-1.6.2.1(1), ND-1.2.11.1.1 |
| iron | FH-1.6.2.1(3), ND-1.2.11.3.1 |
| magnesium | FH-1.6.2.1(4), ND-1.2.11.4.1 |
| potassium | FH-1.6.2.1(5), ND-1.2.11.5.1 |
| phosphorus | FH-1.6.2.1(6), ND-1.2.11.6.1 |
| zinc | FH-1.6.2.1(8), ND-1.2.11.8.1 |
| copper | FH-1.6.2.1(11), ND-1.2.11.11.1 |
| iodine | FH-1.6.2.1(12), ND-1.2.11.12.1 |
| fiber | FH-1.5.6.1.1, ND-1.2.7.1 |

## Monitoring

Weight, MUAC, z-scores, intake, laboratory results and symptoms have the same codes as above. Also:

| Indicator | Code |
| --- | --- |
| Weight trend | AD-1.1.4 |
| Weight gain | AD-1.1.4.1 |
| Heart rate, systolic and diastolic pressure, breathing rate, temperature | PD-1.1.21.5, PD-1.1.21.1, PD-1.1.21.2, PD-1.1.21.9, PD-1.1.21.10 |

A goal sent to `$monitor` with one of these codes finds the follow-up value of the same measurement:

| Measurement in cnr | Code |
| --- | --- |
| weight | AD-1.1.2 |
| height | AD-1.1.1 |
| length | AD-1.1.1.2 |
| hc | AD-1.1.6.3 |
| muac | AD-1.1.7.19 |
| weight-change-percent | AD-1.1.4.3 |
| waist | AD-1.1.7.14 |
| hemoglobin | BD-1.10.1 |
| hematocrit | BD-1.10.2 |
| albumin | BD-1.11.1 |
| glucose-fasting | BD-1.5.1 |
| hba1c | BD-1.5.3 |
| creatinine | BD-1.2.2 |
| sodium | BD-1.2.5 |
| potassium | BD-1.2.7 |
| ferritin | BD-1.10.10 |
| crp | BD-1.6.1 |
| cholesterol-total | BD-1.7.1 |
| ldl | BD-1.7.3 |
| hdl | BD-1.7.2 |
| triglycerides | BD-1.7.7 |
| vitamin-b12 | BD-1.10.6 |
| folate | BD-1.10.8 |
| heart-rate | PD-1.1.21.5 |
| systolic-bp | PD-1.1.21.1 |
| diastolic-bp | PD-1.1.21.2 |
| respiratory-rate | PD-1.1.21.9 |
| temperature | PD-1.1.21.10 |
| energy-intake-kcal | FH-1.1.1.1.1 |
| protein-intake-g | FH-1.5.3.1.1 |
| fat-intake-g | FH-1.5.1.1.1 |
| carbohydrate-intake-g | FH-1.5.5.1.1 |
| fluid-intake | FH-1.2.1.1.1 |
| meals-per-day | FH-1.2.2.3.1.1 |

## Left without a code

| What | Why |
| --- | --- |
| Urea | NCP has only BUN, which is another analyte. See [Urea and BUN](#urea-and-bun) |
| Glucose, when it is not known if fasting | NCP has only fasting, casual and other timed ones |
| Bilateral pitting oedema | NCP has +1 to +4 pitting edema. The plan is only told that it is there |
| Appetite rating (good, fair, poor) | NCP has findings such as a decrease in appetite, not a rating |
| Number of sites with fat or muscle loss | NCP has one term for each site |
| Medical conditions | NCP has one term for each body system, which someone must choose |
| Fluid balance, thiamin given | NCP has intake and urine volume, not the balance, and no term for a dose given |
| Exit from a programme, a full ration, laboratory values in general | Not one measurement |
| "Oral nutritional supplements or a locally available fortified blended food" | The advice leaves the choice open: a drink (ND-3.1.1) or a food (ND-3.1.2). Code the one that is given |
| F-75 and F-100 | The plan names them only as part of inpatient care by IMPOW |
| Managing by IMPOW or NCST, refeeding precautions, continued breastfeeding | No term of that meaning |
| Checks and medicines that are asked of the clinical team | The dietitian does not do them |

## Urea and BUN

They are related, and they are not the same analyte. Urea is the whole molecule. Blood urea nitrogen (BUN) is only
the nitrogen in it, so in mg/dL the same blood gives 2.14 times as much urea as BUN.

- **Two analytes.** `urea` and `bun` are separate in `/biochemistry`, care plans and the lists of analytes. A name that
  says both, such as "urea/BUN", is refused.
- **Codes.** A result sent as BUN gets BD-1.2.1. A result sent as urea gets no code, in any unit.
- **The result is never changed.** `input` and the care plan keep the analyte, value and unit that were sent.
- **Conversion only to compare.** The stored adult range is for urea and the paediatric one is for BUN. When a result
  meets the range of the other, the answer shows it beside the result: `conversion` has both values and the
  formula, `range_analyte` says what the range is for, and its text ends with "(as BUN)" or "(as urea)".

```text
BUN (mg/dL)   = Urea (mg/dL) / 2.14
Urea (mmol/L) = BUN (mg/dL) x 0.357
```

For example, urea of 40 mg/dL is BUN of 18.7 mg/dL, or 6.7 mmol/L of urea. The old API read every mg/dL as BUN, so it
took that urea for 14.3 mmol/L.

eNCPT allows BUN in mmol/L too. In mmol/L the two figures are equal, because each counts molecules of urea. cnr still
gives urea no code there, so that the code never depends on the unit.

## Open questions

- The Academy's sheet does not define "commercial food" and "modified food". Ask the Academy, or look in its
  electronic edition, whether RUTF and fortified blended foods are meant to be under ND-3.1.2.
- NCP has no term for serum urea.
- NCP has no term for a ready-to-use therapeutic food, or for a ration of an IMPOW or NCST programme.
