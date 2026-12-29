"""One food's quantity and unit to grams. Ported from the old API's src/measures.js and the
serving-size rules in src/index.js.

"cup" is the 250 ml metric household cup; "us cup" is 240 ml. A volume becomes grams only with a
density taken from the food's own serving sizes, otherwise 1 g/ml is assumed.
"""

import math
import re

# id: (amount in grams or millilitres, weight depends on the food, spellings)
MASS = {
    "g": (1, False, ["g", "gram", "grams", "gm"]),
    "kg": (1000, False, ["kg", "kilogram", "kilograms"]),
    "mg": (0.001, False, ["mg", "milligram", "milligrams"]),
    "oz": (28.35, False, ["oz", "ounce", "ounces"]),
    "lb": (453.6, False, ["lb", "lbs", "pound", "pounds"]),
}
VOLUME = {
    "ml": (1, False, ["ml", "milliliter", "milliliters", "millilitre", "millilitres", "cc"]),
    "l": (1000, False, ["l", "liter", "liters", "litre", "litres"]),
    "fl_oz": (29.57, False, ["fl oz", "floz", "fl_oz", "fluid ounce", "fluid ounces",
                             "fluidounce", "fluidounces"]),
    "pint": (473.2, False, ["pint", "pints"]),
    "quart": (946.2, False, ["quart", "quarts"]),
    "gallon": (3785, False, ["gallon", "gallons"]),
    "dry_pint": (550.5, False, ["dry pint", "dry pints", "dry_pint"]),
    "dry_quart": (1101, False, ["dry quart", "dry quarts", "dry_quart"]),
    "tsp": (5, True, ["tsp", "tsps", "teaspoon", "teaspoons"]),
    "tbsp": (15, True, ["tbsp", "tbsps", "tbs", "tablespoon", "tablespoons"]),
    "dsp": (20, True, ["dsp", "dessertspoon", "dessertspoons", "dessert spoon",
                       "dessert spoons"]),
    "hdsp": (30, True, ["h dsp", "hdsp", "heaped dsp", "heaped dessertspoon",
                        "heaped dessertspoons", "heaped dessert spoon", "heaped dessert spoons"]),
    "cup": (250, True, ["cup", "cups"]),
    "us_cup": (240, True, ["us cup", "us cups", "us_cup", "uscup", "american cup",
                           "american cups"]),
}
# Krause Appendix 2 scoops: number to printed fluid ounces (approximated at 30 ml).
SCOOPS = {6: 5, 8: 4, 10: 3.25, 12: 2 + 2 / 3, 16: 2, 20: 1.6, 24: 1 + 1 / 3, 30: 1, 40: 0.8,
          60: 0.5}
for _number, _fl_oz in SCOOPS.items():
    VOLUME[f"scoop_{_number}"] = (
        math.floor(_fl_oz * 30 * 10 + 0.5) / 10, True,
        [f"scoop {_number}", f"scoop{_number}", f"#{_number} scoop", f"#{_number} scoops",
         f"no {_number} scoop", f"size {_number} scoop"])

COUNT_UNIT_GRAMS = {"slice": 30, "slices": 30, "handful": 30, "handfuls": 30, "pinch": 0.5,
                    "pinches": 0.5}


def normalize_unit(raw):
    text = "" if raw is None else str(raw).lower()
    return re.sub(r"\s+", " ", re.sub(r"[._-]+", " ", text)).strip()


UNITS = {}
for _kind, _table in (("mass", MASS), ("volume", VOLUME)):
    for _id, (_amount, _household, _spellings) in _table.items():
        _unit = {"id": _id, "kind": _kind, "amount": _amount, "household": _household}
        for _spelling in (_id, *_spellings):
            UNITS[normalize_unit(_spelling)] = _unit


def find_unit(raw):
    return UNITS.get(normalize_unit(raw))


FRACTIONS = {"¼": 0.25, "½": 0.5, "¾": 0.75, "⅓": 1 / 3, "⅔": 2 / 3, "⅛": 0.125, "⅜": 0.375,
             "⅝": 0.625, "⅞": 0.875, "⅕": 0.2, "⅙": 1 / 6}


def parse_quantity(text):
    """"2", "1.5", "1/2", "1 1/2", "½" to a number, or None."""
    text = str(text).strip()
    match = re.fullmatch(r"([0-9]+)?\s*([¼½¾⅓⅔⅛⅜⅝⅞⅕⅙])", text)
    if match:
        return float(match[1] or 0) + FRACTIONS[match[2]]
    match = re.fullmatch(r"([0-9]+)\s+([0-9]+)/([0-9]+)", text)
    if match and float(match[3]):
        return float(match[1]) + float(match[2]) / float(match[3])
    match = re.fullmatch(r"([0-9]+)/([0-9]+)", text)
    if match and float(match[2]):
        return float(match[1]) / float(match[2])
    return float(text) if re.fullmatch(r"[0-9]*\.?[0-9]+", text) else None


LABEL_VOLUME = re.compile(
    r"^\s*((?:[0-9]+\s+[0-9]+/[0-9]+)|(?:[0-9]+/[0-9]+)|(?:[0-9]*\.?[0-9]+)|[¼½¾⅓⅔⅛⅜⅝⅞])?\s*"
    r"(cups?|tablespoons?|tbsps?|tbs|teaspoons?|tsps?|dessertspoons?|dsp)\b",
    re.IGNORECASE | re.ASCII)
PLAIN_MASS = re.compile(
    r"\s*[0-9]+(?:\.[0-9]+)?\s*(?:g|ml|kg|l)\s*(?:/\s*[0-9]+(?:\.[0-9]+)?\s*(?:g|ml))?\s*",
    re.IGNORECASE)


def serving_volume(label):
    """A serving label that is itself a volume ("1 cup ...", "(330ml)"), or None."""
    match = LABEL_VOLUME.match(label)
    if match:
        unit = find_unit(match[2])
        quantity = parse_quantity(match[1]) if match[1] else 1
        if unit and quantity and quantity > 0:
            return {"unit": unit["id"], "quantity": quantity, "ml": quantity * unit["amount"]}
    match = re.search(r"\(\s*([0-9]+(?:\.[0-9]+)?)\s*ml\s*\)", label, re.IGNORECASE)
    if match and float(match[1]) > 0:
        return {"unit": "ml", "quantity": float(match[1]), "ml": float(match[1])}
    return None


# Serving sizes. The first keyword match in the food's name wins.
KEYWORD_SERVINGS = [
    (["nsima"], "1 chipande (approx. 150-200g)", 175),
    (["likuni phala", "phala", "porridge", "csb", "corn soya blend"],
     "1 cup cooked porridge / chikombe (250g)", 250),
    (["rutf", "plumpy"], "1 sachet (92g)", 92),
    (["rice"], "1 cup cooked rice (150g)", 150),
    (["bean", "soya", "soy", "lentil", "pea", "chickpea"], "1 cup cooked (170g)", 170),
    (["groundnut", "peanut"], "1 tablespoon / dzankho (15g)", 15),
    (["cassava", "sweet potato", "irish potato", "potato"], "1 medium piece (150g)", 150),
    (["tea", "coffee"], "1 cup (250ml)", 250),
    (["milk"], "1 cup (250ml)", 250),
    (["cooking oil", " oil", "oil,", "margarine", "ghee", "lard"], "1 tablespoon (15g)", 15),
    (["sugar"], "1 tablespoon (12g)", 12),
    (["banana"], "1 medium banana (120g)", 120),
    (["egg"], "1 medium egg (50g)", 50),
    (["bread"], "1 slice (±42g)", 42),
    (["mango", "orange", "papaya", "guava", "apple"], "1 medium piece (150g)", 150),
    (["fish", "sardine", "tilapia", "salmon", "tuna", "chambo", "usipa", "kapenta", "matemba",
      "mbaba", "chisawasawa", "ntchila"], "1 medium piece (80g)", 80),
    (["chicken", "beef", "pork", "goat", "turkey", "meat", "liver", "mince"],
     "1 palm-sized portion (90g)", 90),
    (["rape", "mustard", "pumpkin leaves", "cabbage", "spinach", "kale"],
     "1 cup cooked relish (95g)", 95),
    (["tomato"], "1 medium tomato (90g)", 90),
    (["juice"], "1 cup (250ml)", 250),
    (["soda", "cola"], "1 can (330ml)", 330),
    (["biscuit", "cookie"], "1 piece (10g)", 10),
]
CATEGORY_SERVINGS = {
    "Grains": ("1 cup cooked (150g)", 150),
    "Legumes": ("1 cup cooked (170g)", 170),
    "Vegetables": ("1 cup cooked (95g)", 95),
    "Fruits": ("1 medium piece (120g)", 120),
    "Protein": ("1 palm-sized portion (90g)", 90),
    "Dairy": ("1 cup (250ml)", 250),
    "Fats & Oils": ("1 tablespoon (15g)", 15),
    "Beverages": ("1 cup (250ml)", 250),
    "Sweets & Snacks": ("1 piece (20g)", 20),
    "Nuts & Seeds": ("1 handful (30g)", 30),
}
CATEGORY_KEYWORDS = [
    ("Protein", ("chicken beef pork turkey lamb goat fish salmon tuna tilapia sardine shrimp prawn "
                "egg bacon sausage wagyu steak meat poultry mince liver chambo usipa kapenta "
                "matemba mbaba chisawasawa ntchila")),
    ("Dairy", "milk cheese yogurt yoghurt butter cream whey"),
    ("Grains", "rice maize wheat bread pasta oat cereal flour cornmeal nsima noodle barley"),
    ("Legumes", "bean soya soy lentil pea groundnut peanut chickpea"),
    ("Vegetables", ("tomato carrot spinach cabbage onion pepper broccoli lettuce potato pumpkin "
                   "okra cassava kale cucumber")),
    ("Fruits", ("apple banana orange mango pineapple grape papaya avocado watermelon lemon guava "
               "berry")),
    ("Fats & Oils", "oil margarine lard ghee"),
    ("Beverages", "juice soda beer wine gin cola tea coffee"),
    ("Sweets & Snacks", "chocolate candy cake cookie biscuit sugar marmalade jam sweet"),
    ("Nuts & Seeds", "almond cashew walnut seed nut"),
]


def category_of(food_name):
    name = (food_name or "").lower()
    return next((category for category, words in CATEGORY_KEYWORDS
                 if any(word in name for word in words.split())), None)


def _number(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def serving_sizes(food):
    """[{label, grams, source}] for one food row, most specific first."""
    name = (food.get("food_name") or food.get("product_name") or "").lower()
    found = []
    measure = food.get("measure")
    if measure:
        # The grams printed in the measure are trusted over weight_g.
        match = re.search(r"\(\s*([0-9.]+)\s*g\s*\)", str(measure), re.IGNORECASE)
        leading = re.match(r"[0-9]*\.?[0-9]+", match[1]) if match else None
        grams = float(leading[0]) if leading else _number(food.get("weight_g"))
        if grams is not None:
            found.append({"label": str(measure), "grams": grams, "source": "fct"})
    keyword = next((entry for entry in KEYWORD_SERVINGS if any(w in name for w in entry[0])), None)
    if keyword:
        found.append({"label": keyword[1], "grams": keyword[2], "source": "local_intelligence"})
    elif category_of(name) in CATEGORY_SERVINGS:
        label, grams = CATEGORY_SERVINGS[category_of(name)]
        found.append({"label": label, "grams": grams, "source": "category_estimate"})
    measured = food.get("kj") is not None or food.get("kcal") is not None
    found.append({"label": "100g" if measured else "100g / 100ml", "grams": 100,
                  "source": "reference"})
    kept = []
    for serving in found:
        if not any(abs(k["grams"] - serving["grams"]) < 5 for k in kept):
            kept.append(serving)
    return kept


def _density(servings):
    for serving in servings:
        if serving["source"] == "reference":
            continue
        volume = serving_volume(serving["label"])
        if not volume or not serving["grams"] > 0:
            continue
        per_ml = serving["grams"] / volume["ml"]
        if 0.05 <= per_ml <= 3:
            return per_ml, serving["label"]
    return None


def _two_places(value):
    number = math.floor(value * 100 + 0.5) / 100
    return int(number) if number.is_integer() else number


def to_grams(food, quantity, unit_raw):
    """(grams, how) or (None, why not)."""
    unit = normalize_unit(unit_raw or "g")
    known = find_unit(unit)
    if known and known["kind"] == "mass":
        return quantity * known["amount"], f"{unit} (direct mass conversion)"
    servings = serving_sizes(food)
    named = [s for s in servings if s["source"] != "reference"]
    if unit in ("serving", "servings"):
        best = next((s for s in named if not PLAIN_MASS.fullmatch(s["label"])),
                    named[0] if named else servings[0])
        return quantity * best["grams"], best["label"]
    if known:
        for serving in named:
            volume = serving_volume(serving["label"])
            if volume and volume["unit"] == known["id"] and serving["grams"] > 0:
                return quantity * serving["grams"] / volume["quantity"], serving["label"]
        density = _density(servings)
        if density:
            per_ml, source = density
            return (quantity * known["amount"] * per_ml,
                    (f"{unit} using this food's own density ({_two_places(per_ml)} g/ml, from "
                    f"'{source}')"))
        basis = (f"generic '{unit}' estimate (not food-specific; assumes 1 g/ml)"
                 if known["household"] else f"{unit} (direct volume conversion; assumes 1 g/ml)")
        return quantity * known["amount"], basis
    match = next((s for s in servings if unit in s["label"].lower()), None)
    if match:
        return quantity * match["grams"], match["label"]
    if unit in COUNT_UNIT_GRAMS:
        return quantity * COUNT_UNIT_GRAMS[unit], f"generic '{unit}' estimate (not food-specific)"
    return None, (f"unrecognized unit '{unit_raw}' — use g/kg/mg/oz/lb, ml/l/fl oz, a household "
                  "unit (tsp/tbsp/dsp/cup/us cup/scoop 16/slice/handful/piece/serving), or a "
                  "food-specific label such as chipande (see GET /measures for the full list)")
