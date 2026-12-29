"""Food energy, ported from chakudya-api (src/foodEnergy.js). Pure: no I/O.

Atwater values (protein 4, fat 9, carbohydrate 4, alcohol 7 kcal/g) and alcoholic drinks as
ounces x proof x 0.8. Fibre is not added. 1 kcal = 4.184 kJ.
"""

from cnr_api.clinical import muac
from cnr_api.clinical.biochemistry import _plain

SOURCE = ("Krause and Mahan's Food and the Nutrition Care Process, 16th ed., ch. 2 "
          "(Calculating Food Energy)")
KCAL_PER_GRAM = {"protein": 4, "fat": 9, "carbohydrate": 4, "alcohol": 7}
KJ_PER_KCAL = 4.184
KCAL_PER_PROOF_OZ = 0.8


class Refused(muac.InputError):
    pass


def _energy():
    # energy.py imports this module for its catalogue, so its helpers are imported late.
    from cnr_api.clinical import energy

    return energy


def _drink(alcohol):
    h = _energy()
    fields = alcohol if isinstance(alcohol, dict) else {}
    ounces = h.num(fields.get("volume_oz"))
    if not 0 < ounces <= 200:
        raise Refused("alcohol.volume_oz must be above 0 and at most 200 (US fluid ounces)")
    has_proof = h.present(fields.get("proof"))
    has_abv = h.present(fields.get("abv_percent"))
    if has_proof and has_abv:
        raise Refused("give alcohol.proof or alcohol.abv_percent, not both")
    if not has_proof and not has_abv:
        raise Refused("alcohol needs proof or abv_percent")
    proof = h.num(fields["proof"]) if has_proof else h.num(fields["abv_percent"]) * 2
    if not 0 < proof <= 200:
        raise Refused("alcohol proof must be above 0 and at most 200 (abv_percent at most 100)")
    return ounces, proof, ounces * proof * KCAL_PER_PROOF_OZ


def _grams(data):
    """(grams per macronutrient or None, food weight or None, were percents sent?)."""
    h = _energy()
    percent = any(h.present(data.get(f"{m}_pct")) for m in KCAL_PER_GRAM)
    in_grams = any(h.present(data.get(f"{m}_g")) for m in KCAL_PER_GRAM)
    if percent and in_grams:
        raise Refused("use grams (protein_g, fat_g, ...) or percent of weight (weight_g with "
                      "protein_pct, ...), not both")
    grams, weight = dict.fromkeys(KCAL_PER_GRAM), None
    if percent:
        weight = h.num(data.get("weight_g"))
        if not 0 < weight <= 100000:
            raise Refused("weight_g is required with percent values (food weight in grams)")
        total = 0
        for name in grams:
            raw = data.get(f"{name}_pct")
            if not h.present(raw):
                grams[name] = 0
                continue
            share = h.num(raw)
            if not 0 <= share <= 100:
                raise Refused(f"{name}_pct must be 0-100")
            total += share
            grams[name] = share / 100 * weight
        if total > 100.0001:
            raise Refused("the percentages add up to more than 100")
    elif in_grams:
        for name in grams:
            raw = data.get(f"{name}_g")
            if not h.present(raw):
                grams[name] = 0
                continue
            amount = h.num(raw)
            if not 0 <= amount <= 100000:
                raise Refused(f"{name}_g must be 0-100000 grams")
            grams[name] = amount
        if h.present(data.get("weight_g")):
            weight = h.num(data["weight_g"])
            if not 0 < weight <= 100000:
                raise Refused("weight_g must be above 0")
            if sum(grams.values()) > weight * 1.0001:
                raise Refused("the macronutrient grams add up to more than weight_g")
    return grams, weight, percent


def compute(data):
    """Energy of a food or drink from grams, percent of weight, or an alcoholic drink."""
    if not isinstance(data, dict):
        raise Refused("body must be a JSON object")
    h = _energy()
    notes = []
    grams, weight, percent = _grams(data)

    lines = []  # (nutrient, grams, kcal per gram, unrounded kcal, working)
    for name, factor in KCAL_PER_GRAM.items():
        amount = grams[name]
        if amount is None:
            continue
        if (name == "alcohol" and amount == 0 and not h.present(data.get("alcohol_g"))
                and not h.present(data.get("alcohol_pct"))):
            continue
        shown = h.round_to(amount, 2)
        lines.append((name, shown, factor, amount * factor,
                      f"{h.js(shown)} g x {factor} kcal/g"))

    drink = None
    if isinstance(data.get("alcohol"), (dict, list)):
        if any(line[0] == "alcohol" for line in lines):
            raise Refused("give alcohol as grams/percent or as a drink {volume_oz, proof}, "
                          "not both")
        ounces, proof, kcal = _drink(data["alcohol"])
        working = (f"{h.js(ounces)} oz x {h.js(proof)} proof x {KCAL_PER_PROOF_OZ} "
                   "kcal/proof/oz")
        drink = {"volume_oz": ounces, "proof": proof, "abv_percent": proof / 2,
                 "kcal": h.round_to(kcal, 1), "steps": working, "kcal_unrounded": kcal}
        lines.append(("alcohol", None, None, kcal, working))

    if not lines:
        raise Refused("nothing to calculate. Send grams (protein_g, fat_g, carbohydrate_g, "
                      "alcohol_g), percent of weight_g, or an alcohol drink {volume_oz, proof}")

    total = sum(line[3] for line in lines)
    breakdown = [
        {"nutrient": name, "grams": amount, "kcal_per_gram": factor,
         "kcal": h.round_to(kcal, 1),
         "percent_of_energy": h.round_to(kcal / total * 100, 1) if total > 0 else 0,
         "steps": working}
        for name, amount, factor, kcal, working in lines
    ]

    if h.present(data.get("fiber_g")):
        if not h.num(data["fiber_g"]) >= 0:
            raise Refused("fiber_g must be 0 or more")
        notes.append("Fiber is an unavailable carbohydrate with minimal energy, so fiber_g is "
                     "not added. Send available carbohydrate in carbohydrate_g.")
    if percent and "carbohydrate_pct" in data:
        notes.append("Percent values are percent of the food's weight (not percent of energy).")

    per_100g = None
    if weight:
        per_100g = {"weight_g": h.round_to(weight, 2),
                    "kcal": h.round_to(total / weight * 100, 1),
                    "kj": h.round_to(total * KJ_PER_KCAL / weight * 100)}
    return _plain({
        "total": {"kcal": h.whole(total), "kj": h.round_to(total * KJ_PER_KCAL),
                  "kcal_unrounded": h.round_to(total, 2)},
        "breakdown": breakdown, "per_100g": per_100g, "alcohol_drink": drink,
        "factors": {**KCAL_PER_GRAM, "alcohol_per_proof_oz": KCAL_PER_PROOF_OZ,
                    "kj_per_kcal": KJ_PER_KCAL},
        "warnings": [], "notes": notes, "sources": [SOURCE],
    })


def catalog():
    return {
        "kcal_per_gram": KCAL_PER_GRAM,
        "alcohol_drink_formula": "kcal = volume (oz) x proof x 0.8 kcal/proof/oz. US proof = 2 x "
                                 "percent alcohol by volume.",
        "kj_per_kcal": KJ_PER_KCAL,
        "fiber": "Unavailable carbohydrate, minimal energy. Not added.",
        "source": SOURCE,
    }
