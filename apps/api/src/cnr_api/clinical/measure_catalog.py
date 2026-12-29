"""GET /measures and /measures/convert: the unit list and unit-to-unit conversion.

Ported from the old API's src/measures.js. Unit sizes and spellings come from `measures`. The
old API also returned the reference tables as printed in its sources; those are copied from
published books, so they are not part of this public repository.
"""

import math

from cnr_api.clinical import measures
from cnr_api.foods import convert

SOURCES = {
    "uct": ("University of Cape Town, Division of Human Nutrition. Household Measurements Guide "
            "('Measurements', p. 3)."),
    "kitchen": ("Kitchen Measurement Conversion Tables (liquid or volume measures and dry or "
                "weight measurements, approximate)."),
    "krause": ("Krause and Mahan's Food & the Nutrition Care Process, 16th ed., Appendix 2: "
               "Equivalents, Conversions, and Portion (Scoop) Sizes, pp. 1043-1044 (from North "
               "Carolina Dietetic Association, Nutrition Care Manual, 2011)."),
}
NOTE = ("'cup' is the 250 ml metric household cup (UCT guide); 'us cup' is the 240 ml nutrition "
        "cup (Krause). Calculations use the exact sizes in `units`. Weight-to-volume needs a "
        "food: use GET /foods/convert.")
CONVERT_NOTE = ("Volume converts to volume and weight to weight. For weight-to-volume (grams of "
                "rice to cups) use GET /foods/convert.")
SECTIONS = ("units", "scoop_sizes", "sources")

# id: (label, plural, source ids, note)
DETAILS = {
    "g": ("gram", "grams", "krause", None),
    "kg": ("kilogram", "kilograms", "kitchen krause", None),
    "mg": ("milligram", "milligrams", "", None),
    "oz": ("ounce (weight)", "ounces", "kitchen krause",
           "28.35 g exactly. Kitchen tables round this to 30 g; calculations use 28.35."),
    "lb": ("pound", "pounds", "kitchen krause", None),
    "ml": ("millilitre", "millilitres", "uct kitchen krause", None),
    "l": ("litre", "litres", "kitchen krause", None),
    "fl_oz": ("fluid ounce", "fluid ounces", "kitchen krause",
              "29.57 ml. Krause rounds to 30 ml in its equivalents list."),
    "pint": ("pint (US liquid)", "pints", "kitchen krause", None),
    "quart": ("quart (US liquid)", "quarts", "kitchen krause", None),
    "gallon": ("gallon (US liquid)", "gallons", "kitchen krause", None),
    "dry_pint": ("dry pint", "dry pints", "krause",
                 ("Half a dry quart (1.101 L). Dry pints and quarts are about 1/6 larger than "
                  "liquid ones.")),
    "dry_quart": ("dry quart", "dry quarts", "krause", None),
    "tsp": ("teaspoon", "teaspoons", "uct kitchen krause", None),
    "tbsp": ("tablespoon", "tablespoons", "uct kitchen krause", None),
    "dsp": ("dessertspoon", "dessertspoons", "uct", None),
    "hdsp": ("heaped dessertspoon", "heaped dessertspoons", "uct", None),
    "cup": ("cup", "cups", "uct",
            "250 ml metric household cup (UCT guide). Use 'us cup' for the 240 ml nutrition cup."),
    "us_cup": ("US cup", "US cups", "krause kitchen",
               "240 ml per Krause. Strict US customary is 237 ml."),
}


def _units():
    out = []
    for kind, table in (("mass", measures.MASS), ("volume", measures.VOLUME)):
        for unit_id, (amount, household, spellings) in table.items():
            if unit_id.startswith("scoop_"):
                continue
            label, _, sources, note = DETAILS[unit_id]
            out.append({
                "id": unit_id, "label": label, "kind": kind, "system": convert._system(unit_id),
                "ml" if kind == "volume" else "grams": amount, "household": household,
                "aliases": spellings,
                "sources": [{"id": s, "citation": SOURCES[s]} for s in sources.split()],
                "note": note,
            })
    return out


def _scoops():
    return [{"number": number, "fl_oz": fl_oz,
             "approx_ml": convert._plain(measures.VOLUME[f"scoop_{number}"][0]),
             "unit_id": f"scoop_{number}", "source": SOURCES["krause"]}
            for number, fl_oz in measures.SCOOPS.items()]


def _success(data, message, note=None):
    extra = {"note": note} if note else {}
    return 200, {"status": "success", "message": message, **extra, "data": data}


def _error(message, status=400):
    return status, {"status": "error", "message": message}


def catalog(section):
    data = {"note": NOTE, "units": _units(), "scoop_sizes": _scoops(), "sources": SOURCES}
    if not section:
        return _success(data, "Household and standard measures")
    if section not in SECTIONS:
        return _error(f"'section' must be one of: {', '.join(SECTIONS)}")
    return _success(data[section], f"Measures: {section}", NOTE)


def _label(unit_id):
    if unit_id.startswith("scoop_"):
        return f"#{unit_id.removeprefix('scoop_')} scoop"
    return DETAILS[unit_id][0]


def convert_units(params):
    """(HTTP status, body) for ?amount=&from=&to=."""
    raw = params.get("amount")
    amount = measures.parse_quantity("1" if raw is None else raw)
    if amount is None or not amount >= 0 or not math.isfinite(amount):
        return _error("'amount' must be a number, e.g. 3, 0.5 or 1/2")
    from_raw = params.get("from")
    if not from_raw:
        return _error("'from' is required, e.g. from=tbsp (see GET /measures for every unit)")
    source = measures.find_unit(from_raw)
    if not source:
        return _error(f"Unknown unit '{from_raw}' — see GET /measures for every unit")
    to_raw = params.get("to")
    targets = [to_raw] if to_raw else [
        unit_id for unit_id in (*measures.MASS, *measures.VOLUME)
        if unit_id != source["id"] and not unit_id.startswith(("scoop_", "dry_"))
        and measures.find_unit(unit_id)["kind"] == source["kind"]
    ]
    results = []
    for target_raw in targets:
        target = measures.find_unit(target_raw)
        if not target:
            return _error(f"Unknown unit '{target_raw}'", 422)
        if target["kind"] != source["kind"]:
            return _error(
                f"Cannot convert {source['kind']} ({source['id']}) to {target['kind']} "
                f"({target['id']}) without a food: use GET /foods/convert, which knows each "
                "food's weight per cup, spoon or serving.", 422)
        value = amount * source["amount"] / target["amount"]
        results.append({"unit": target["id"], "label": _label(target["id"]),
                        "quantity": convert._round(value, 3),
                        "display_quantity": convert._quantity_text(value)})
    data = {"amount": convert._plain(amount),
            "from": {"id": source["id"], "label": _label(source["id"]),
                     "system": convert._system(source["id"])},
            "results": results}
    return _success(data, "Unit conversion", CONVERT_NOTE)
