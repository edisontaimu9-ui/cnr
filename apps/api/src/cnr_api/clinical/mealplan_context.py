"""Seasons, regions, dietary rules and labels for the meal plan generator.

Ported from chakudya-api src/mealPlanContext.js. The foods table has no season column, so the
calendar is an approximation compiled from published sources, not measured data:
FEWS NET Malawi seasonal calendar; Starfish Malawi, "Everyday food in Malawi"; IITA Bulletin
2012; CorpsAfrica Malawi; The Nation (Malawi) on the mango season. Review it with local knowledge.
"""

import math
import re

MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def parse_month(value):
    """A month number 1-12 from a number, "11", "nov" or "November". None when it is not one."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value) if math.isfinite(value) and value == int(value) and 1 <= value <= 12 else None
    if not isinstance(value, str):
        return None
    text = value.strip().lower()
    if re.fullmatch(r"[0-9]{1,2}", text):
        return int(text) if 1 <= int(text) <= 12 else None
    for index, name in enumerate(MONTH_NAMES):
        if len(text) >= 3 and name.lower().startswith(text):
            return index + 1
    return None


def season_of_month(m):
    if m in (11, 12, 1, 2, 3, 4):
        season = "rainy (hot, wet)"
    else:
        season = "cool dry" if m in (5, 6, 7, 8) else "hot dry"
    if m in (1, 2, 3):
        lean = "peak lean season"
    elif m in (11, 12):
        lean = "lean season"
    else:
        lean = "lean season starts early in poor years" if m == 10 else "not lean season"
    if m == 3:
        harvest = "new harvest starts late in the month"
    elif m in (4, 5, 6):
        harvest = "harvest and good stocks"
    else:
        harvest = "stocks from the harvest" if m in (7, 8, 9) else "stocks running down"
    return {"month": m, "month_name": MONTH_NAMES[m - 1], "season": season,
            "lean_season": lean, "harvest": harvest}


def _rule(rule_id, pattern, confidence, **extra):
    rule = {"id": rule_id, "re": re.compile(pattern, re.ASCII), "confidence": confidence,
            "hard": None, "peak": None, "not": None, "year_round": False, "note": None}
    return rule | extra


RAINY = [11, 12, 1, 2, 3, 4]
HARVEST = [3, 4, 5, 6, 7, 8]
LEAVES = re.compile(r"leaves?")

# First matching rule wins, so specific rules come first. hard: months the food is available
# (left out otherwise, unless preserved). peak: months it is best (a soft preference).
SEASONAL_RULES = [
    _rule("mango", r"\bmango(es)?\b", "medium", hard=[9, 10, 11, 12, 1], peak=[10, 11, 12],
          note="Mango season is about mid-October to mid-December, from September to January in "
               "some places."),
    _rule("masuku", r"\b(masuku|uapaca)\b", "medium", hard=[10, 11, 12], peak=[10, 11, 12],
          note="Wild fruit in season in the hot dry months before the rains."),
    _rule("amaranth_leaves", r"\b(amaranth\w*|bonongwe)\b", "medium", hard=RAINY,
          peak=[12, 1, 2, 3],
          note="Normally a rainy-season vegetable; in the dry season only where irrigated, or "
               "dried."),
    _rule("pumpkin_leaves", r"leaves?,?\s*pumpkin|pumpkin\s+leaves|\b(nkhwani|mkhwani)\b",
          "medium", peak=RAINY,
          note="Most plentiful in the rains; also found in the dry season."),
    _rule("cassava_leaves", r"leaves?,?\s*cassava|cassava\s+leaves|\b(ntapasha|chigwada)\b",
          "medium", peak=RAINY),
    _rule("bean_leaves",
          r"leaves?,?\s*(bean|cowpea)|(bean|cowpea)\s+leaves|\b(nkhwanya|khwanya)\b", "medium",
          peak=[12, 1, 2, 3, 4]),
    _rule("okra", r"\b(okra|thelele|therere)\b", "medium", peak=[12, 1, 2, 3, 4],
          note="A rainy-season crop."),
    _rule("mustard_chinese_cabbage", r"\b(mustard|mpiru|chinese cabbage|chayinizi)\b", "medium",
          peak=[5, 6, 7, 8, 9, 10], note="Common in dry-season gardens."),
    _rule("green_maize", r"\b(green maize|maize,?\s*green|fresh maize|sweet corn)\b", "medium",
          hard=[3, 4, 5, 6], peak=[3, 4, 5], note="Fresh maize from the new harvest."),
    _rule("fresh_groundnuts", r"groundnuts?,?\s*(fresh|boiled|green)", "medium", peak=HARVEST,
          note="Fresh groundnuts follow the harvest; roasted and dried groundnuts keep all year."),
    _rule("termites", r"\b(flying termites?|termites?|ngumbi|inswa)\b", "medium",
          peak=[11, 12, 1], note="Appear with the first rains and are stored dried."),
    _rule("insects", r"\b(caterpillars?|mphalabungu|crickets?|grasshoppers?|insects?)\b", "low",
          peak=[11, 12, 1, 2, 3], note="Rainy-season foods that are dried and stored."),
    _rule("mushrooms", r"\b(mushrooms?|bowa)\b", "low", peak=[12, 1, 2, 3],
          note="Wild mushrooms come with the rains."),
    _rule("pumpkin", r"\b(pumpkin|squash|dzungu)\b", "medium", peak=HARVEST,
          note="New harvest from late March."),
    _rule("potatoes", r"\b(sweet potato(es)?|irish potato(es)?|potato(es)?|mbatata)\b", "medium",
          peak=HARVEST, **{"not": LEAVES},
          note="New harvest from late March; stored or dry-season crops are found at other times."),
    _rule("cassava_root", r"\b(cassava|chinangwa|kondowole)\b", "medium", year_round=True,
          **{"not": LEAVES}),
    _rule("banana_tomato_onion", r"\b(banana|tomato|tomatoes|onion|onions)\b", "medium",
          year_round=True, note="Grown in dambos and gardens all year."),
]

PRESERVED = re.compile(r"\b(dried|sun-dried|smoked|flour|powder|stored)\b", re.ASCII)


def availability(food_name, month):
    """peak, in_season, available or out_of_season. Foods with no rule are "available"."""
    name = str(food_name or "").lower()
    unlisted = {"status": "available", "listed": False, "rule": None}
    if not month:
        return unlisted
    rule = next((r for r in SEASONAL_RULES
                 if r["re"].search(name) and not (r["not"] and r["not"].search(name))), None)
    if not rule:
        return unlisted
    base = {"listed": True, "rule": rule["id"], "confidence": rule["confidence"],
            "note": rule["note"]}
    hard, peak = rule["hard"], rule["peak"]
    if hard and month not in hard and not PRESERVED.search(name):
        return base | {"status": "out_of_season"}
    if peak and month in peak:
        return base | {"status": "peak"}
    if hard and month in hard:
        return base | {"status": "in_season"}
    return base | {"status": "available"}


REGIONS = {
    "north": {"staples": ["cassava", "maize"], "fish_first": True,
              "note": "Cassava (kondowole) and maize nsima are both common in the north, and "
                      "kondowole is usually eaten with fish."},
    "lakeshore": {"staples": ["cassava", "maize"], "fish_first": True,
                  "note": "Along the lake, cassava (kondowole) and maize nsima are both eaten, "
                          "with lake fish as the usual relish."},
    "central": {"staples": ["maize"], "fish_first": False,
                "note": "Maize nsima is the usual staple in the central region."},
    "south": {"staples": ["maize"], "fish_first": False,
              "note": "Maize nsima is the usual staple in the south; cassava, sweet potato and "
                      "sorghum or millet are eaten in some areas."},
}

STAPLE_PREFERENCES = ["maize", "cassava", "sorghum_millet", "mixed"]
STAPLE_PATTERNS = {
    "maize": re.compile(r"\b(maize|ufa|mgaiwa|galamilu|chimanga)\b", re.ASCII | re.IGNORECASE),
    "cassava": re.compile(r"\b(cassava|kondowole|chinangwa)\b", re.ASCII | re.IGNORECASE),
    "sorghum_millet": re.compile(r"\b(sorghum|millet|mapira|mawere)\b", re.ASCII | re.IGNORECASE),
}

DIETARY_RULES = {
    "halal": {
        "re": re.compile(
            r"\b(pork|pig|ham|bacon|lard|warthog|gelatin|gelatine|alcohol|beer|wine|blood)\b",
            re.ASCII),
        "note": "Pork, alcohol, gelatine and blood are left out. The food table cannot show how "
                "an animal was slaughtered, so confirm that meat and fish sources are halal with "
                "the household."},
    "no_pork": {"re": re.compile(r"\b(pork|pig|ham|bacon|lard|warthog)\b", re.ASCII),
                "note": "Pork and pig products are left out."},
    "no_beef": {"re": re.compile(r"\b(beef|veal|oxtail|tripe|ng'ombe)\b", re.ASCII),
                "note": "Beef is left out. Milk is still used."},
}

WEEKDAYS = ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"]

# Have a Chichewa speaker check these before they reach patients.
MEAL_LABELS = {
    "en": {"breakfast": "Breakfast", "morning_snack": "Morning snack", "lunch": "Lunch",
           "afternoon_snack": "Afternoon snack", "dinner": "Dinner",
           "suhoor": "Suhoor (before dawn)", "iftar": "Iftar (breaking the fast)",
           "late_snack": "Late snack"},
    "ny": {"breakfast": "Chakudya cha m'mawa",
           "morning_snack": "Zokhwasula-khwasula (m'mawa)", "lunch": "Chakudya cha masana",
           "afternoon_snack": "Zokhwasula-khwasula (masana)", "dinner": "Chakudya cha madzulo",
           "suhoor": "Suhoor (chakudya cha m'bandakucha)", "iftar": "Iftar (kutsiriza kusala)",
           "late_snack": "Zokhwasula-khwasula (usiku)"},
}


def local_name(food_name):
    """The local name in the last pair of brackets of a foods row name."""
    text = "" if food_name is None else str(food_name)
    groups = [g.strip() for g in re.findall(r"\(([^()]+)\)", text) if g.strip()]
    if not groups or re.fullmatch(r"calculated", groups[-1], re.IGNORECASE):
        return None
    return groups[-1]


ASK_THE_PERSON = [
    ("Which staple does your household usually eat (maize nsima, cassava kondowole, sorghum or "
    "millet, rice), and how often a day?"),
    ("Are there foods you avoid for religion, custom, health beliefs, or because of pregnancy or "
    "childhood customs?"),
    "Do you fast at certain times (for example Ramadan, Lent or on set days)?",
    ("What can you grow, find or afford this month, and are there relief foods or supplements in "
    "the household?"),
    ("Who cooks, and do children share a plate? Make sure the youngest children get enough of the "
    "protein and vegetable relish."),
]

CULTURE_NOTES = [
    ("Nsima is the centre of the meal at lunch and supper for most households, so the plan keeps "
    "nsima with a relish (ndiwo) at both unless staple_pattern is set to varied."),
    ("Cassava, sorghum, millet, sweet potato and indigenous vegetables are nutritious local foods. "
    "The plan treats them as equal choices, not as second best."),
    ("Regional staple defaults are broad tendencies, not rules about any person. The person's own "
    "answer always comes first."),
]
