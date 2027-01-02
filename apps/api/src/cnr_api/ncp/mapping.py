"""Which NCP code says the same as something that cnr already measures, finds or plans.

Only codes are here, never the Academy's terms. A thing with no code of exactly its meaning is left out,
and docs/ncp-codes.md says which those are. Change a code here only with a dietitian's agreement.
"""

import re

from cnr_api.clinical.biochemistry import ALIAS_INDEX, _norm
from cnr_api.ncp.terms import american

ENERGY_INTAKE, PROTEIN_INTAKE = "FH-1.1.1.1.1", "FH-1.5.3.1.1"
WEIGHT, WEIGHT_CHANGE, WEIGHT_GAIN, MUAC = "AD-1.1.2", "AD-1.1.4", "AD-1.1.4.1", "AD-1.1.7.19"
USUAL_WEIGHT, WEIGHT_CHANGE_PERCENT, INTENT = "AD-1.1.2.5", "AD-1.1.4.3", "AD-1.1.4.8"
HEIGHT, BMI, WAIST = "AD-1.1.1", "AD-1.1.5.1", "AD-1.1.7.14"
WEIGHT_FOR_AGE_Z, BMI_FOR_AGE_Z, HEAD_FOR_AGE_Z = "AD-1.1.6.14", "AD-1.1.6.2", "AD-1.1.6.6"
LENGTH_FOR_AGE_Z, HEIGHT_FOR_AGE_Z = "AD-1.1.6.8", "AD-1.1.6.10"
WEIGHT_FOR_LENGTH_Z, WEIGHT_FOR_HEIGHT_Z = "AD-1.1.6.12", "AD-1.1.6.16"
MUAC_FOR_AGE_Z = "AD-1.1.7.21"
ENERGY_NEEDS, ENERGY_METHOD = "CS-1.1.1", "CS-1.1.2"
PROTEIN_PER_KG, PROTEIN_METHOD = "CS-2.2.2", "CS-2.2.3"
PRESCRIPTION = "NP-1.1"
# Food given to supplement energy and protein (ND-3.1, "commercial or prepared foods"). What decides is
# who made the product: a factory, as with RUTF, RUSF and packaged likuni phala, or the household, which
# enriches its own food. A packaged product stays commercial as an ingredient; the enriched meal is modified
COMMERCIAL_FOOD, MODIFIED_FOOD = "ND-3.1.2", "ND-3.1.4"
VITAL_SIGNS = ("PD-1.1.21.5", "PD-1.1.21.1", "PD-1.1.21.2", "PD-1.1.21.9", "PD-1.1.21.10")

# Urea is not here. NCP has only BUN, another analyte: BUN (mg/dL) = urea (mg/dL) / 2.14
LABS = {
    "sodium": "BD-1.2.5", "potassium": "BD-1.2.7", "chloride": "BD-1.2.6", "bun": "BD-1.2.1",
    "creatinine": "BD-1.2.2", "egfr": "BD-1.2.4", "osmolality": "BD-1.2.12", "calcium": "BD-1.2.9",
    "calcium_ionized": "BD-1.2.10", "magnesium": "BD-1.2.8", "phosphate": "BD-1.2.11",
    "pth": "BD-1.2.13", "urate": "BD-1.4.45", "vitamin_d": "BD-1.13.3", "albumin": "BD-1.11.1",
    "prealbumin": "BD-1.11.2", "transferrin": "BD-1.11.3", "ck": "BD-1.11.50",
    "bilirubin_total": "BD-1.4.6", "alp": "BD-1.4.1", "alt": "BD-1.4.2", "ast": "BD-1.4.3",
    "ggt": "BD-1.4.4", "ammonia": "BD-1.4.7", "pt": "BD-1.4.9", "aptt": "BD-1.4.10",
    "amylase": "BD-1.4.12", "lipase": "BD-1.4.13", "faecal_elastase": "BD-1.4.19",
    "crp": "BD-1.6.1", "hba1c": "BD-1.5.3", "tsh": "BD-1.5.9", "total_cholesterol": "BD-1.7.1",
    "hdl": "BD-1.7.2", "ldl": "BD-1.7.3", "triglycerides": "BD-1.7.7", "haemoglobin": "BD-1.10.1",
    "haematocrit": "BD-1.10.2", "mcv": "BD-1.10.3", "rbc_folate": "BD-1.10.4", "rdw": "BD-1.10.5",
    "vitamin_b12": "BD-1.10.6", "serum_folate": "BD-1.10.8", "homocysteine": "BD-1.10.9",
    "ferritin": "BD-1.10.10", "serum_iron": "BD-1.10.11", "transferrin_saturation": "BD-1.10.13",
}
SYMPTOMS = {
    "nausea": "PD-1.1.5.24", "vomiting": "PD-1.1.5.27", "diarrhea": "PD-1.1.5.11",
    "constipation": "PD-1.1.5.9", "early satiety": "PD-1.1.5.12", "abdominal pain": "PD-1.1.5.4",
    "heartburn": "PD-1.1.5.18", "dysphagia": "PD-1.1.19.3", "difficulty swallowing": "PD-1.1.19.3",
}
# A nutrient of the DRI table -> (its estimated intake, a diet with more of it)
NUTRIENTS = {
    "vita": ("FH-1.6.1.1(1)", "ND-1.2.10.1.1"), "vitc": ("FH-1.6.1.1(2)", "ND-1.2.10.2.1"),
    "vitd": ("FH-1.6.1.1(3)", "ND-1.2.10.3.1"), "vite": ("FH-1.6.1.1(4)", "ND-1.2.10.4.1"),
    "vitk": ("FH-1.6.1.1(5)", "ND-1.2.10.5.1"), "thiamin": ("FH-1.6.1.1(6)", "ND-1.2.10.6.1"),
    "riboflavin": ("FH-1.6.1.1(7)", "ND-1.2.10.7.1"), "niacin": ("FH-1.6.1.1(8)", "ND-1.2.10.8.1"),
    "folate": ("FH-1.6.1.1(9)", "ND-1.2.10.9.1"), "vitb6": ("FH-1.6.1.1(10)", "ND-1.2.10.10.1"),
    "vitb12": ("FH-1.6.1.1(11)", "ND-1.2.10.11.1"),
    "pantothenic": ("FH-1.6.1.1(12)", "ND-1.2.10.12.1"), "biotin": ("FH-1.6.1.1(13)", "ND-1.2.10.13.1"),
    "calcium": ("FH-1.6.2.1(1)", "ND-1.2.11.1.1"), "iron": ("FH-1.6.2.1(3)", "ND-1.2.11.3.1"),
    "magnesium": ("FH-1.6.2.1(4)", "ND-1.2.11.4.1"), "potassium": ("FH-1.6.2.1(5)", "ND-1.2.11.5.1"),
    "phosphorus": ("FH-1.6.2.1(6)", "ND-1.2.11.6.1"), "zinc": ("FH-1.6.2.1(8)", "ND-1.2.11.8.1"),
    "copper": ("FH-1.6.2.1(11)", "ND-1.2.11.11.1"), "iodine": ("FH-1.6.2.1(12)", "ND-1.2.11.12.1"),
    "fiber": ("FH-1.5.6.1.1", "ND-1.2.7.1"),
}
# What starts a text that careplan/intervention.py writes -> the codes of what it asks for
PLANNED = (
    ("RUTF if outpatient care applies", (COMMERCIAL_FOOD,)),
    ("Outpatient, if the appetite test is passed", (COMMERCIAL_FOOD,)),
    ("Supplementary food: 300 g likuni phala", (COMMERCIAL_FOOD,)),
    ("Pregnant or breastfeeding: give likuni phala", (COMMERCIAL_FOOD,)),
    ("Manage moderate wasting", (COMMERCIAL_FOOD,)),
    ("Fortify nsima porridge, phala and relishes", (MODIFIED_FOOD,)),
    ("Energy- and protein-dense meals", ("ND-1.2.2.1", "ND-1.2.3.2", "ND-1.3")),
    ("Energy-reduced healthful diet", ("ND-1.2.2.2",)),
    ("Thiamin (ASPEN)", ("ND-3.2.3(6)",)),
    ("Build up to 150 minutes", ("E-1.3",)),
    ("Explain why small frequent meals", ("E-1.1", "E-2.2")),
    ("Teach the caregiver", ("E-2.2",)),
    ("Set one or two behaviour goals", ("C-2.2", "C-2.3")),
    ("Refer to the nearest IMPOW site", ("RC-1.5",)),
    ("Look for and treat the cause with the clinical team", ("RC-1.4",)),
    ("Tell the medical team", ("RC-1.4",)),
)
# What exactly the code is for, where the text names more than one thing
MEANT = {
    "RUTF if outpatient care applies": "the RUTF",
    "Outpatient, if the appetite test is passed": "the RUTF and the packaged likuni phala or Vitameal, not the "
                                                  "family meals",
    "Supplementary food: 300 g likuni phala": "the packaged likuni phala or Vitameal, not the porridge made "
                                              "from it or the local foods",
    "Pregnant or breastfeeding: give likuni phala": "the packaged likuni phala or other supplementary food",
    "Manage moderate wasting": "the RUSF or packaged fortified blended food, not the counselling",
    "Fortify nsima porridge, phala and relishes": "the home-cooked food that the household enriches, not the "
                                                  "ingredients",
}
# What fhir/measurements.json calls a measurement -> its code
MEASUREMENTS = {
    "weight": WEIGHT, "height": HEIGHT, "length": "AD-1.1.1.2", "hc": "AD-1.1.6.3", "muac": MUAC,
    "weight-change-percent": WEIGHT_CHANGE_PERCENT, "waist": WAIST,
    "hemoglobin": LABS["haemoglobin"], "hematocrit": LABS["haematocrit"], "albumin": LABS["albumin"],
    "glucose-fasting": "BD-1.5.1", "hba1c": LABS["hba1c"], "creatinine": LABS["creatinine"],
    "sodium": LABS["sodium"], "potassium": LABS["potassium"], "ferritin": LABS["ferritin"],
    "crp": LABS["crp"], "cholesterol-total": LABS["total_cholesterol"], "ldl": LABS["ldl"],
    "hdl": LABS["hdl"], "triglycerides": LABS["triglycerides"], "vitamin-b12": LABS["vitamin_b12"],
    "folate": LABS["serum_folate"], "heart-rate": VITAL_SIGNS[0], "systolic-bp": VITAL_SIGNS[1],
    "diastolic-bp": VITAL_SIGNS[2], "respiratory-rate": VITAL_SIGNS[3], "temperature": VITAL_SIGNS[4],
    "energy-intake-kcal": ENERGY_INTAKE, "protein-intake-g": PROTEIN_INTAKE,
    "fat-intake-g": "FH-1.5.1.1.1", "carbohydrate-intake-g": "FH-1.5.5.1.1",
    "fluid-intake": "FH-1.2.1.1.1", "meals-per-day": "FH-1.2.2.3.1.1",
}


def lab(name):
    """The code for a laboratory result under any of its names, or None."""
    analyte = ALIAS_INDEX.get(_norm(str(name)))
    return LABS.get(analyte["id"]) if analyte else None


def symptom(text):
    return SYMPTOMS.get(re.sub(r"\s+", " ", american(str(text))).strip())


def nutrient(name):
    """(intake, diet) for a nutrient such as vita_rae_mcg, or None."""
    return NUTRIENTS.get(str(name).lower().split("_")[0])


def planned(text):
    return next((codes for start, codes in PLANNED if text.startswith(start)), ())


def meant(text):
    return next((what for start, what in MEANT.items() if text.startswith(start)), None)


def every_code():
    """All the codes that are named here."""
    named = [v for k, v in globals().items() if k.isupper() and isinstance(v, str)]
    return {*named, *VITAL_SIGNS, *LABS.values(), *SYMPTOMS.values(), *MEASUREMENTS.values(),
            *(c for pair in NUTRIENTS.values() for c in pair), *(c for _, codes in PLANNED for c in codes)}
