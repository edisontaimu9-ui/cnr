"""Puts NCP codes beside what a finished care plan found, planned and will monitor. Pure: no I/O.

Each coded item gets `ncp`, a list of {code, term} and sometimes `for`, which says what exactly is meant. The words of the plan stay as they are. What has no
code of exactly its meaning is counted and named under adime.ncp_coding, never forced into a near one.
"""

import re

from cnr_api.ncp import mapping as m

EDITION = "2020"
GOALS = {
    "Weight": (m.WEIGHT,), "Weight gain": (m.WEIGHT_GAIN,), "Energy intake": (m.ENERGY_INTAKE,),
    "Initial energy (starting target)": (m.ENERGY_INTAKE,), "Eventual energy goal": (m.ENERGY_INTAKE,),
    "Protein intake": (m.PROTEIN_INTAKE,),
}
# The start of an indicator's name -> its codes. The first that fits counts
INDICATORS = (
    ("Weight gain (g/kg/day)", (m.WEIGHT_GAIN,)), ("Weight trend", (m.WEIGHT_CHANGE,)),
    ("Weight (kg)", (m.WEIGHT,)), ("Daily weight (kg)", (m.WEIGHT,)), ("MUAC (mm)", (m.MUAC,)),
    ("Energy intake (kcal/day)", (m.ENERGY_INTAKE,)), ("Protein intake (g/day)", (m.PROTEIN_INTAKE,)),
    ("Potassium, phosphate, magnesium", tuple(m.LABS[x] for x in ("potassium", "phosphate", "magnesium"))),
    ("Vital signs", m.VITAL_SIGNS),
)


def growth_codes(indicator, months):
    """WHO measures length below 24 months and height from then on; NCP has a code for each."""
    young = months is not None and months < 24
    return {
        "weight_for_age": m.WEIGHT_FOR_AGE_Z, "bmi_for_age": m.BMI_FOR_AGE_Z,
        "hc_for_age": m.HEAD_FOR_AGE_Z, "muac_for_age": m.MUAC_FOR_AGE_Z,
        "length_height_for_age": m.LENGTH_FOR_AGE_Z if young else m.HEIGHT_FOR_AGE_Z,
        "weight_for_length_height": m.WEIGHT_FOR_LENGTH_Z if young else m.WEIGHT_FOR_HEIGHT_Z,
    }.get(indicator)


def _monitored(row, months):
    name = row["indicator"]
    if name.startswith("Weight-for-length/height"):
        return (growth_codes("weight_for_length_height", months),)
    if name.startswith("Weight-for-age, length/height-for-age, BMI-for-age"):
        return tuple(growth_codes(x, months) for x in (
            "weight_for_age", "length_height_for_age", "bmi_for_age"))
    if name.endswith(" (z-score)"):
        return (growth_codes(name.removesuffix(" (z-score)").replace(" ", "_"), months),)
    if name.startswith("Symptoms limiting intake: "):
        listed = re.sub(r" \(present or absent each day\)$", "", name.split(": ", 1)[1])
        return tuple(m.symptom(x) for x in listed.split(", "))
    found = next((codes for start, codes in INDICATORS if name.startswith(start)), None)
    if found is None and row["domain"] == "Biochemical":
        found = (m.lab(name) or m.lab(re.sub(r" \([^()]*\)$", "", name)),)
    return found or ()


def _assessed(a, months):
    """[(where the finding is, its code)] for the assessment."""
    body, history = a["anthropometric"], a["weight_history"] or {}
    out = [(f"anthropometric.{key}", code) for key, code in (
        ("weight_kg", m.WEIGHT), ("height_cm", m.HEIGHT), ("bmi", m.BMI), ("waist_cm", m.WAIST),
        ("muac_mm", m.MUAC), ("bilateral_pitting_oedema", None)) if body.get(key) is not None]
    for name, result in ((body.get("growth") or {}).get("indicators") or {}).items():
        if isinstance(result, dict) and result.get("z_score") is not None:
            out.append((f"anthropometric.growth.indicators.{name}", growth_codes(name, months)))
    out += [(f"weight_history.{key}", code) for key, code in (
        ("usual_weight_kg", m.USUAL_WEIGHT), ("loss_percent", m.WEIGHT_CHANGE_PERCENT),
        ("intentional", m.INTENT)) if history.get(key) is not None]
    for i, flag in enumerate((a["biochemical"] or {}).get("outside_range") or []):
        out.append((f"biochemical.outside_range[{i}]", m.lab(flag["analyte"])))
    for i, text in enumerate(a["client_history"]["symptoms"] or []):
        out.append((f"client_history.symptoms[{i}]", m.symptom(text)))
    diet = a["dietary"] or {}
    reported = diet.get("reported_intake") or {}
    if (diet.get("energy") or {}).get("average_intake_kcal") is not None:
        out.append(("dietary.energy", m.ENERGY_INTAKE))
    for key, code in (("energy_kcal", m.ENERGY_INTAKE), ("protein_g", m.PROTEIN_INTAKE)):
        if reported.get(key) is not None:
            out.append((f"dietary.reported_intake.{key}", code))
    for i, gap in enumerate(diet.get("priority_gaps") or []):
        out.append((f"dietary.priority_gaps[{i}]", (m.nutrient(gap.get("nutrient")) or [None])[0]))
    needs = a["requirements"]
    if needs["energy"]:
        out += [("requirements.energy.total_energy_estimate.kcal", m.ENERGY_NEEDS),
                ("requirements.energy.total_energy_estimate.basis", m.ENERGY_METHOD)]
    if needs["protein"]["g_per_kg"] is not None:
        out += [("requirements.protein.g_per_kg", m.PROTEIN_PER_KG),
                ("requirements.protein.basis", m.PROTEIN_METHOD)]
    return out


def add_codes(plan, terms, gaps=()):
    """Change `plan` in place. `terms` is {code: row} from the database."""
    months = plan["subject"]["age_months"]
    adime = plan["adime"]
    coded, without = 0, []

    def named(codes):
        return [{"code": c, "term": terms[c]["term"]} for c in dict.fromkeys(codes) if c in terms]

    def put(item, codes, label):
        nonlocal coded
        found = named(c for c in codes if c)
        if found:
            item["ncp"] = found
            coded += 1
        else:
            without.append(label)

    assessed = []
    for where, code in _assessed(adime["assessment"], months):
        entry = {"item": where}
        put(entry, (code,), f"assessment: {where}")
        if "ncp" in entry:
            assessed.append({"item": where, **entry["ncp"][0]})
    adime["assessment"]["ncp"] = assessed

    plans = adime["intervention"]
    put(plans["prescription"], (m.PRESCRIPTION,), "prescription")
    nutrients = [m.nutrient(g.get("nutrient")) for g in gaps]
    for goal in plans["goals"]:
        name = goal["indicator"]
        put(goal, [n[0] for n in nutrients if n] if name == "Micronutrient intake"
            else GOALS.get(name, ()), f"goal: {name}")
    for group in ("strategies", "education", "coordination"):
        for item in plans[group]:
            text = item["text"]
            put(item, [n[1] for n in nutrients if n] if text.startswith("Food-first for the intake gaps")
                else m.planned(text), f"{group}: {text[:60].rstrip()}")
            if "ncp" in item and m.meant(text):
                item["ncp"] = [{**x, "for": m.meant(text)} for x in item["ncp"]]
    for row in adime["monitoring_evaluation"]["indicators"]:
        put(row, _monitored(row, months), f"monitoring: {row['indicator']}")
    adime["ncp_coding"] = {
        "edition": EDITION, "status": "coded", "coded": coded, "without_code": without,
        "note": "Codes are added where a term means exactly the same. The items under without_code have "
                "none: choose one with GET /ncp/search if the record needs it. Diagnoses have their own "
                "code."}
