"""Micronutrient assessment, ported from chakudya-api (src/micronutrientAssessment.js).

Pure: no I/O. The DRI values and the adequacy rules are the ones in dietary.py.
"""

from cnr_api.clinical import dietary, energy
from cnr_api.clinical.biochemistry import _number, _plain, _present
from cnr_api.clinical.muac import InputError

SOURCE = ("NASEM Dietary Reference Intakes (EAR, RDA, AI, UL, sodium CDRR) from src/dri_data.js; "
          "adequacy rules from src/dietaryAssessment.js")
NOT_MICRO = {"protein_g", "carbs_g", "fiber_g"}
VITAMINS = {
    "vita_rae_mcg", "vitc_mg", "vitd_mcg", "vite_mg", "vitk_mcg", "thiamin_mg", "riboflavin_mg",
    "niacin_mg", "vitb6_mg", "folate_mcg", "vitb12_mcg", "pantothenic_acid_mg", "biotin_mcg",
    "choline_mg",
}
# Context that helps read a gap. General reference notes, not computed from the request.
CONTEXT = {
    "iron_mg": (
        "The RDA assumes a mixed diet. Non-heme iron from plants is absorbed less well "
        "(phytate lowers it, vitamin C and animal protein raise it), so a plant-based "
        "diet needs more."
    ),
    "zinc_mg": (
        "Absorption falls with phytate (unrefined cereals, legumes). Strict vegetarian "
        "diets may need up to 50% more zinc than the RDA."
    ),
    "calcium_mg": (
        "Absorption is lowered by oxalate (for example spinach) and phytate. Vitamin D "
        "status also matters."
    ),
    "vitb12_mcg": (
        "Found naturally only in animal foods. Plant-based diets without fortified foods "
        "or a supplement are a high-risk pattern."
    ),
    "vita_rae_mcg": (
        "Plant sources give provitamin A carotenoids, which convert less efficiently than "
        "preformed retinol. The RAE value already allows for that conversion."
    ),
    "vitd_mcg": (
        "Sun exposure is not counted, so low dietary intake does not by itself mean low "
        "vitamin D status."
    ),
    "iodine_mcg": (
        "Intake depends mostly on iodised salt and the iodine in local soil and water. "
        "Food table values vary widely."
    ),
    "folate_mcg": (
        "The DRI is in dietary folate equivalents (DFE). Folic acid from fortified foods "
        "and supplements counts more than natural food folate."
    ),
    "riboflavin_mg": (
        "Dairy and eggs are the main sources. Cereal-and-vegetable diets with little "
        "animal food are often low."
    ),
    "magnesium_mg": (
        "Whole grains, legumes, nuts and green vegetables supply most of it. Refining "
        "cereals removes much of the magnesium."
    ),
}
PLANT_BASED_NOTES = [{"nutrient": k, "note": CONTEXT[k]} for k in (
    "iron_mg", "zinc_mg", "vitb12_mcg", "calcium_mg", "vita_rae_mcg", "iodine_mcg")]
REQUIREMENT_NOTES = [
    ("EAR is the intake that meets the needs of half of a group. RDA covers about 97% of a group. "
     "Where no RDA exists the AI is the target. The UL is the highest intake unlikely to cause "
     "harm."),
    "Sodium is a limit (the chronic disease risk reduction intake, CDRR), not a target.",
    ("Some ULs apply only to supplements or fortified foods (for example folic acid, magnesium, "
     "vitamin E)."),
]
ASSESS_NOTES = [
    ("Screening against DRI reference values, not a diagnosis. It does not replace clinical, "
     "dietary history or biochemical assessment."),
    ("EAR-based adequacy is strictly valid for groups. For one person, read 'likely inadequate' "
     "as a high chance of inadequate intake and 'borderline' as a lower chance."),
    "A nutrient you did not send is not assessed (see not_provided); it is not treated as zero.",
    ("Supplements, fortified foods, cooking losses and bioavailability are only as good as the "
     "intake numbers you send."),
]


def _micro_keys():
    return [k for k in dietary.assessable_nutrients() if k not in NOT_MICRO]


def _group(key):
    return "vitamin" if key in VITAMINS else "mineral"


def _requirement_row(stage, age, key):
    meta = dietary.NUTRIENTS.get(key)
    value = dietary.VALUES.get(stage["code"], {}).get(key)
    if not meta or not value:
        return None
    head = {"nutrient": key, "label": meta["label"], "group": _group(key), "unit": meta["unit"]}
    if key == "sodium_mg":
        cdrr = None if age is None else dietary._sodium_cdrr(age)
        return {**head, "ear": None, "rda": None, "ai": value.get("ai"), "ul": None,
                "cdrr": cdrr, "target_type": "limit", "target": cdrr}
    ear, rda, ai, ul = (value.get(k) for k in ("ear", "rda", "ai", "ul"))
    if ear is None and rda is None and ai is None and ul is None:
        return None
    kind = "rda" if rda is not None else "ai" if ai is not None else None
    return {**head, "ear": ear, "rda": rda, "ai": ai, "ul": ul, "target_type": kind,
            "target": rda if rda is not None else ai}


def _resolve_stage(query):
    code = query.get("life_stage")
    if _present(code):
        stage = next((s for s in dietary.LIFE_STAGES if s["code"] == code), None)
        if not stage:
            raise InputError(f"Unknown life_stage '{code}'. See GET /dri/life-stages for the "
                             "valid codes")
        return stage, stage.get("age_min")
    if not _present(query.get("age")):
        raise InputError("Provide either 'life_stage' or 'age' (plus 'sex' if age is 9 or more)")
    age = _number(query["age"])
    if age is None or not 0 <= age <= 120:
        raise InputError("'age' must be a number between 0 and 120 (years)")
    kind = query.get("life_stage_type") or "normal"
    if kind not in ("normal", "pregnancy", "lactation"):
        raise InputError("'life_stage_type' must be one of: normal, pregnancy, lactation")
    sex = query.get("sex")
    stage = dietary.life_stage(age, energy.normalize_sex(sex) or sex, kind)
    if not stage:
        raise InputError("Could not resolve a life stage from that age, sex and life_stage_type. "
                         "Send 'sex' (male or female) for age 9 or more; pregnancy and lactation "
                         "apply to females only.")
    return stage, age


def requirements(query):
    stage, age = _resolve_stage(query)
    rows = [r for r in (_requirement_row(stage, age, k) for k in _micro_keys()) if r]
    wanted = str(query["group"]).lower() if _present(query.get("group")) else None
    if wanted and wanted not in ("vitamin", "mineral"):
        raise InputError("'group' must be 'vitamin' or 'mineral'")
    if wanted:
        rows = [r for r in rows if r["group"] == wanted]
    return _plain({"life_stage": stage["code"], "life_stage_label": stage["label"],
                   "count": len(rows), "requirements": rows, "notes": REQUIREMENT_NOTES,
                   "source": SOURCE})


def assess(body):
    if not isinstance(body, dict):
        raise InputError("Body must be a JSON object")
    days_in = body.get("days") if isinstance(body.get("days"), list) else []
    if any(d.get(k) is not None for d in [body, *days_in] if isinstance(d, dict)
           for k in ("meals", "ingredients")):
        raise InputError("This route takes nutrient totals as 'intake' (or days: [{intake}]). "
                         "To assess foods, use POST /dietary-assessment.")
    try:
        request = dietary.parse_request(body)
    except dietary.Refused as error:
        raise InputError(str(error)) from error

    days = [{"date": d["date"], "totals": d["intake"], "groups": None} for d in request["days"]]
    micro = _micro_keys()
    supplied = {k for d in days for k in d["totals"] if k in micro}
    if not supplied:
        raise InputError("'intake' has no micronutrient values. Send fields such as iron_mg, "
                         "calcium_mg, vitc_mg, vitb12_mcg, folate_mcg (see GET "
                         "/micronutrients/reference).")
    stage, age = request["stage"], request["age"]
    result = dietary.assess(stage, age, None, request["weight"], days, None)

    nutrients = []
    for entry in result["nutrients"]:
        key = entry["nutrient"]
        if key in micro:
            extra = [CONTEXT[key]] if entry["gap_level"] and key in CONTEXT else []
            nutrients.append({**entry, "group": _group(key),
                              "notes": [*entry["notes"], *extra]})

    def gap_view(e):
        keys = ("nutrient", "label", "group", "gap_level", "average_intake", "target", "ear",
                "unit", "percent_of_target", "percent_of_ear", "days_below_target")
        return {k: e[k] for k in keys}

    def closeness(e):
        for k in ("percent_of_ear", "percent_of_target"):
            if e[k] is not None:
                return e[k]
        return 100

    gaps = sorted((e for e in nutrients if e["gap_level"]),
                  key=lambda e: (dietary.GAP_RANK[e["gap_level"]], closeness(e)))
    excesses = [e for e in nutrients if e.get("exceeds_ul") or e.get("exceeds_limit")]
    counts = {level: sum(g["gap_level"] == level for g in gaps) for level in dietary.GAP_RANK}
    words = (("likely_inadequate", "likely inadequate"), ("borderline", "borderline"),
             ("possibly_low", "possibly low (below AI)"))
    found = [f"{counts[level]} {text}" for level, text in words if counts[level]]
    n = len(days)
    days_text = f"{n} day{'' if n == 1 else 's'}"
    headline = (f"{len(nutrients)} micronutrients assessed over {days_text}: "
                f"{', '.join(found) or 'no gaps found'}")
    if excesses:
        headline += f"; {len(excesses)} above a safe limit"

    wanted = [r for r in (_requirement_row(stage, age, k) for k in micro) if r]
    missing = [{k: r[k] for k in ("nutrient", "label", "group", "unit", "target")}
               for r in wanted if r["nutrient"] not in supplied]
    notes = list(ASSESS_NOTES)
    if n < 3:
        notes.insert(0, f"Only {days_text} of intake. Day-to-day intake varies a lot, so 3 or "
                        "more days gives a better picture of usual intake.")
    plant = body.get("plant_based_diet") in (True, "true")
    return _plain({
        "life_stage": stage["code"], "life_stage_label": stage["label"], "days_assessed": n,
        "summary": {"headline": headline + ".", "nutrients_assessed": len(nutrients),
                    "gap_counts": counts, "above_limit_count": len(excesses),
                    "priority_gaps": [gap_view(e) for e in gaps[:5]]},
        "potential_inadequacies": [gap_view(e) for e in gaps],
        "excesses": [{
            "nutrient": e["nutrient"], "label": e["label"], "group": e["group"],
            "average_intake": e["average_intake"], "unit": e["unit"],
            "limit": e["ul"] if e.get("ul") is not None else e.get("limit"),
            "limit_type": "ul" if e.get("exceeds_ul") else "cdrr", "notes": e["notes"],
        } for e in excesses],
        "adequate": [e["nutrient"] for e in nutrients
                     if e["type"] == "target" and not e["gap_level"]],
        "nutrients": nutrients, "requirements": wanted, "not_provided": missing,
        **({"plant_based_diet_notes": PLANT_BASED_NOTES} if plant else {}),
        "notes": notes, "source": SOURCE,
    })


def reference_catalog():
    return {
        "nutrients": [{"nutrient": k, "label": dietary.NUTRIENTS[k]["label"],
                       "unit": dietary.NUTRIENTS[k]["unit"], "group": _group(k)}
                      for k in _micro_keys()],
        "request_fields": {
            "who": ("age + sex (sex for age 9 or more), or life_stage code; life_stage_type "
                    "normal|pregnancy|lactation"),
            "intake": ("intake {nutrient: amount}, or days: [{date?, intake}] for up to 7 days "
                       "(averaged)"),
            "options": ("plant_based_diet: true adds absorption notes for iron, zinc, B12, "
                        "calcium, vitamin A and iodine"),
        },
        "judgement": {
            "rda_and_ear": ("below EAR = likely inadequate; EAR to RDA = borderline; RDA or more "
                            "= adequate"),
            "ai_only": "below AI = possibly low (not proof of inadequacy)",
            "ul": "average intake above the UL is flagged",
            "sodium": "a limit (CDRR), not a target",
        },
        "related": ["GET /dri", "POST /dri/compare",
                    "POST /dietary-assessment (foods, macronutrients and energy)"],
        "source": SOURCE,
    }
