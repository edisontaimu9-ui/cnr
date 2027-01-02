"""ADIME intervention: goals, strategies, education and coordination.

Ported from buildIntervention in chakudya-api src/carePlan.js. Pure: no I/O.
tests/fixtures/careplan_intervention.json holds the JavaScript's answers.
`ctx` uses the same key names as the old code.
"""

import re

from cnr_api.careplan.impow import EXIT, medicines, rutf_ration
from cnr_api.careplan.ncst import RATION, add_intervention, on_rutf_ration
from cnr_api.careplan.request import _plain

FOOD = "Food and/or nutrient delivery"
CARE = "Coordination of nutrition care"
EDUCATION = "Nutrition education"
COUNSELING = "Nutrition counseling"

FOOD_FIRST = {
    "iron": "amaranth leaves (bonongwe), cassava leaves, beans, small dried fish, with vitamin C "
            "foods at the same meal",
    "zinc": "meat, small fish, beans, groundnuts",
    "calcium": "small dried fish eaten whole (usipa), okra and pumpkin leaves, milk",
    "vita": "pumpkin leaves (nkhwani), orange-fleshed sweet potato, ripe mango, eggs",
    "vitc": "oranges, ripe mango, guava, tomatoes, leafy vegetables not overcooked",
    "folate": "beans, cowpeas, leafy greens",
    "vitb12": "fish, eggs, meat, milk (animal foods only)",
    "fib": "whole-maize nsima (mgaiwa), beans, vegetables, fruit with skin",
}
ALIASES = {"vita": re.compile(r"vit.?a|retinol"), "vitb12": re.compile(r"b12|cobalamin")}


def _label(gap):
    label = gap.get("label")
    return gap.get("nutrient") if label is None else label


def _food_first(gaps):
    out = []
    for gap in gaps:
        name = str(gap.get("nutrient")).lower()
        key = next((k for k in FOOD_FIRST
                    if k in name or (k in ALIASES and ALIASES[k].search(name))), None)
        if key:
            out.append(f"{_label(gap)}: {FOOD_FIRST[key]}")
    return out


def _first_sentence(text):
    return re.split(r"(?<=\.)\s", text)[0] if isinstance(text, str) else None


def _add(items, domain, text):
    if not any(x["text"] == text for x in items):
        items.append({"domain": domain, "text": text})


def build_intervention(ctx):
    req, prescription = ctx["req"], ctx["prescription"]
    diagnoses, gaps = ctx["diagnoses"], ctx.get("gaps") or []
    refeeding_risk, ncst = ctx.get("refeedingRisk"), ctx.get("ncst")
    child_acute, screen = ctx.get("childAcute"), ctx.get("screen")
    patient = req["patient"]
    child, months = patient.get("child"), patient.get("ageMonths")
    codes = {d["code"] for d in diagnoses}
    goals, strategies, education, coordination = [], [], [], []
    refeeding = prescription.get("refeeding")
    kcal = _plain(prescription.get("energy_kcal"))
    protein = _plain(prescription.get("protein_g"))
    provisional = prescription.get("energy_is_provisional")

    def goal_row(indicator, target, timeframe):
        goals.append({"indicator": indicator, "target": target, "timeframe": timeframe})

    def band(values):
        return f"{_plain(values[0])} to {_plain(values[1])} kcal/day"

    if child_acute:
        severe = req.get("severeAcute")
        _add(strategies, FOOD,
             "Manage severe wasting or nutritional oedema by the Malawi IMPOW guidelines: check "
             "for medical complications and do an appetite test. Outpatient care with RUTF if "
             "there are no complications and the test is passed; otherwise inpatient care, "
             "starting on F-75." if severe else
             "Manage moderate wasting by the Malawi IMPOW guidelines: supplementary food (RUSF "
             "or fortified blended food) with nutrition counselling.")
        _add(strategies, FOOD,
             "Continue breastfeeding for infants and young children, with extra energy- and "
             "protein-dense foods once recovering.")
        _add(coordination, CARE,
             "Refer to the nearest IMPOW site or the paediatric ward, and screen for HIV, TB and "
             "other illness per protocol.")
        if severe and 6 <= months < 180:
            goal_row("Exit from outpatient care", EXIT, "reviewed weekly")
            if patient.get("setting") != "hospital":
                weight = _plain(req["anthro"]["weightKg"])
                ration = rutf_ration(weight)
                if ration:
                    _add(strategies, FOOD,
                         f"RUTF if outpatient care applies: {ration['per_day']} sachets a day, "
                         f"{ration['per_week']} a week, for {weight} kg (IMPOW Table 21).")
                _add(coordination, CARE, medicines(months, weight))
        else:
            goal_row("Weight gain", "Steady gain to the IMPOW exit criteria, with no oedema",
                     "per protocol")
        _add(education, EDUCATION,
             "Teach the caregiver how to give RUTF (sip water, not shared, hygiene) and "
             "complementary feeding with local foods." if severe else
             "Teach the caregiver how to use the supplementary food (not shared, hygiene) and "
             "complementary feeding with local foods.")

    if (codes & {"NC-3.1", "NC-3.2", "NI-1.2", "NI-5.6.1"}
            or (ctx.get("malnourished") and not child_acute)):
        _add(strategies, FOOD, "Energy- and protein-dense meals and snacks, small and frequent "
                               "(about 6 eating times a day).")
        _add(strategies, FOOD, "Fortify nsima porridge, phala and relishes with groundnut "
                               "flour, soya flour, milk and cooking oil.")
        if not ncst:
            _add(strategies, FOOD, "Add oral nutritional supplements or a locally available "
                                   "fortified blended food when food alone does not meet the "
                                   "target.")
        initial = (refeeding or {}).get("initial")
        staged = (initial or {}).get("energy_kcal_range")
        if on_rutf_ration(ncst):
            if staged:
                goal_row("Initial energy (starting target)", band(staged), initial.get("window"))
            goal_row("Full ration", RATION,
                     "from the start of outpatient care" if refeeding is None
                     else "built up stepwise while stable")
        elif kcal and refeeding is not None:
            window = (initial or {}).get("window")
            goal_row("Initial energy (starting target)",
                     band(staged) if staged else "not set here: use POST /refeeding/initiation",
                     "before feeding starts" if window is None else window)
            advance = _first_sentence(refeeding.get("advancement"))
            goal_row("Eventual energy goal",
                     f"{kcal} kcal/day{' (provisional estimate)' if provisional else ''}",
                     "reached stepwise, as the clinician directs" if advance is None else advance)
        elif kcal:
            note = " (provisional estimate, confirm before relying on it)" if provisional else ""
            goal_row("Energy intake", f"{kcal} kcal/day{note}", "within 1 week")
        if protein:
            goal_row("Protein intake", f"{protein} g/day",
                     "within 1 week" if refeeding is None
                     else "reached as energy is advanced, not started in full")
        if not child:
            goal_row("Weight", "Stop the loss, then gain about 0.25 to 0.5 kg a week",
                     "4 to 8 weeks")
        _add(education, EDUCATION, "Explain why small frequent meals and fortified foods "
                                   "matter, and how to fortify home meals.")
        _add(coordination, CARE, "Look for and treat the cause with the clinical team "
                                 "(infection, HIV/TB, GI symptoms, depression, food access).")

    if ncst:
        add_intervention(req, ncst, bool(refeeding_risk), goals, strategies, coordination, _add)
    if "NC-3.3" in codes:
        _add(strategies, FOOD, "Energy-reduced healthful diet: smaller nsima portions, more "
                               "vegetables and legumes, less fried food, sugary drinks and "
                               "sweet snacks.")
        goal_row("Weight", "About 5 to 10% loss from baseline, 0.25 to 0.5 kg a week",
                 "6 months")
        if kcal:
            goal_row("Energy intake", f"about {kcal} kcal/day", "ongoing")
        _add(education, COUNSELING, "Set one or two behaviour goals at a time (portion size, "
                                    "drinks, activity) and self-monitor with a food or weight "
                                    "diary.")
        _add(strategies, "Physical activity", "Build up to 150 minutes a week of moderate "
                                              "activity as the patient can manage.")
    if "NC-2.2" in codes:
        _add(strategies, FOOD, "Correct the abnormal laboratory values through diet and, where "
                               "indicated, supplements prescribed by the clinician.")
        goal_row("Laboratory values", "Back inside the reference range for the abnormal "
                                      "analytes", "repeat in 4 to 12 weeks, by analyte")
    if gaps:
        food = _food_first(gaps)
        examples = f"{'. '.join(food)}." if food else ""
        _add(strategies, FOOD, f"Food-first for the intake gaps. {examples} Examples from the "
                               "Malawi food table; check season, price and availability.")
        goal_row("Micronutrient intake",
                 f"at or above the EAR for {', '.join(str(_label(g)) for g in gaps)}",
                 "4 weeks, recheck with a repeat dietary assessment")

    if refeeding_risk:
        _add(strategies, FOOD, f"Refeeding precautions. {refeeding_risk['advice']}")
        _add(coordination, CARE, "Tell the medical team about the refeeding risk before "
                                 "feeding starts.")
        thiamin = (refeeding or {}).get("thiamin")
        if isinstance(thiamin, list) and thiamin and thiamin[0]:
            _add(strategies, FOOD, f"Thiamin (ASPEN): {thiamin[0]}")
        for m in refeeding_risk["missing_information"]:
            if not child_acute and m["item"].startswith("baseline_"):
                item = m["item"].replace("baseline_", "baseline ", 1)
                _add(coordination, CARE,
                     f"Request {item} before nutrition starts. {m.get('action')}")
    elif (screen or {}).get("status") == "cannot_exclude":
        actions = " ".join(m["action"] for m in screen["missing_information"] if m.get("action"))
        _add(coordination, CARE, f"Refeeding risk could not be excluded. {actions}".strip())
    if not diagnoses:
        _add(strategies, FOOD, "No nutrition problem found. Give healthy-eating advice for age "
                               "and life stage, and rescreen if the situation changes.")
    if patient.get("pregnancy") is not None or patient.get("lactation") is not None:
        _add(coordination, CARE, "For pregnancy and lactation targets and weight-gain advice "
                                 "use POST /pregnancy/plan.")

    out = {"prescription": {**prescription, "goal": ctx.get("goal")}, "goals": goals,
           "strategies": strategies, "education": education, "coordination": coordination}
    if ctx.get("mealPlan") is not None:
        out["meal_plan"] = ctx["mealPlan"]
    return out
