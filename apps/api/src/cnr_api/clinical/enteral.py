"""Enteral (tube feeding) prescription calculator, ported from chakudya-api
(src/enteralNutrition.js and handleEnteralCalculate in src/index.js).

Pure: no I/O. Method and fixed numbers: Edge Nutrition, Tube Feeding Calculation Guide
(12 steps). Calculation aid only.
"""

import json
import math
import re
from pathlib import Path

from cnr_api.clinical.energy import js, num, present, round_to, whole
from cnr_api.clinical.muac import InputError

TEXT = json.loads(Path(__file__).with_name("enteral_text.json").read_text("utf-8"))
GUIDE = TEXT["guide"]
MODES = ("continuous", "cyclic", "bolus", "trophic", "volume_based")

# field -> (column, multiplier). Column names in enteral_formulas are not fixed.
_KCAL = (("kcal_per_ml", 1), ("energy_kcal_per_ml", 1), ("kcal_ml", 1),
         ("energy_density_kcal_ml", 1), ("calories_per_ml", 1), ("kcal_per_100ml", 0.01),
         ("energy_kcal_per_100ml", 0.01), ("kcal_per_l", 0.001), ("kcal_per_litre", 0.001),
         ("kcal_per_liter", 0.001), ("energy_kcal_per_l", 0.001), ("calories_per_liter", 0.001),
         ("calories_per_litre", 0.001), ("kcal_per_1000ml", 0.001))
_PROTEIN = (("protein_g_per_l", 1), ("protein_g_per_litre", 1), ("protein_g_per_liter", 1),
            ("protein_per_l", 1), ("protein_g_per_1000ml", 1), ("protein_g_per_100ml", 10),
            ("protein_per_100ml", 10))
_WATER = (("water_ml_per_l", 1), ("water_ml_per_litre", 1), ("water_ml_per_liter", 1),
          ("free_water_ml_per_l", 1), ("water_per_l", 1), ("water_ml_per_1000ml", 1),
          ("water_ml_per_100ml", 10), ("water_per_100ml", 10), ("water_percent", 10),
          ("water_pct", 10))
COLUMNS = {"kcal_per_ml": _KCAL, "protein_g_per_l": _PROTEIN, "water_ml_per_l": _WATER}
NAME_COLUMNS = ("formula", "formula_name", "name", "product_name", "product", "brand")


class NotFound(Exception):
    def __init__(self, message, status):
        super().__init__(message)
        self.status = status


def _read(data, key, low=None, high=None, above=False):
    if not present(data.get(key)):
        return None
    value = num(data[key])
    if not math.isfinite(value):
        raise InputError(f"'{key}' must be a number")
    if low is not None and (value <= low if above else value < low):
        raise InputError(f"'{key}' must be {'greater than' if above else 'at least'} {js(low)}")
    if high is not None and value > high:
        raise InputError(f"'{key}' must be at most {js(high)}")
    return value


def _flag(value):
    return value in (True, "true", 1, "1", "yes")


def row_name(row):
    return next((str(row[c]) for c in NAME_COLUMNS if present(row.get(c))), None)


def map_row(row):
    out = {"name": row_name(row), **dict.fromkeys(COLUMNS), "columns": {}}
    for field, candidates in COLUMNS.items():
        for column, multiplier in candidates:
            if not present(row.get(column)):
                continue
            value = num(row[column])
            if math.isfinite(value):
                out[field] = round_to(value * multiplier, 4)
                out["columns"][field] = column
                break
    return out


def pick_by_name(rows, name):
    """An exact name first, then a single "contains" match."""
    query = str(name).strip().lower()
    named = [((row_name(r) or "").lower(), r) for r in rows]
    exact = [r for n, r in named if n == query]
    if len(exact) == 1:
        return exact[0]
    part = [r for n, r in named if query in n]
    if len(part) == 1:
        return part[0]
    found = [row_name(r) for r in (exact or part)]
    if len(found) > 1:
        raise NotFound(f"'{name}' matches {len(found)} formulas: {'; '.join(map(str, found[:8]))}. "
                       "Send formula_id or the exact name.", 422)
    raise NotFound(f"No enteral formula named '{name}' was found.", 404)


def wants_row(body):
    """(has formula_id, has formula_name)."""
    name = body.get("formula_name")
    return present(body.get("formula_id")), isinstance(name, str) and bool(name.strip())


def with_row(body, row):
    """The body with the formula filled in from a row, and notes about it."""
    mapped = map_row(row)
    inline = body["formula"] if isinstance(body.get("formula"), dict) else {}
    merged = {}
    for key in COLUMNS:
        flat = body.get(f"formula_{key}")
        sent = inline.get(key)
        merged[key] = sent if present(sent) else flat if present(flat) else mapped[key]
    if merged["kcal_per_ml"] is None:
        label = mapped["name"] or body.get("formula_id") or body.get("formula_name")
        raise NotFound(
            f"Formula '{label}' was found but its energy density could not be read from the row "
            f"(columns: {', '.join(row)}). Send formula.kcal_per_ml in the body.", 422)
    notes = []
    density = num(merged["kcal_per_ml"])
    if merged["water_ml_per_l"] is None and density > 0:
        merged["water_ml_per_l"] = whole(1000 * (1 - 0.15 * density))
        notes.append(
            f"Formula water ({merged['water_ml_per_l']} ml/L) is an estimate from energy density "
            "because enteral_formulas has no water column. Confirm it on the formulary card or "
            "send formula.water_ml_per_l.")
    route = row.get("route")
    if re.search("oral|sip", "" if route is None else str(route), re.IGNORECASE):
        notes.append(f"This formula is listed as '{route}'. Check it is suitable for tube feeding.")
    columns = ", ".join(f"{f} from {c}" for f, c in mapped["columns"].items())
    source = "enteral_formulas row" + (f" ({columns})" if columns else "")
    return {**body, "formula": {**merged, "name": mapped["name"], "source": source}}, notes


def _tidy(value):
    """Whole floats as integers, as the old API's JSON had them."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, dict):
        return {k: _tidy(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_tidy(v) for v in value]
    return value


def compute(inp):
    if not isinstance(inp, dict):
        raise InputError("Body must be a JSON object")
    f = inp["formula"] if isinstance(inp.get("formula"), dict) else {}
    formula_in = {key: f[key] if present(f.get(key)) else inp.get(f"formula_{key}")
                  for key in COLUMNS}
    if not present(formula_in["kcal_per_ml"]):
        raise InputError("formula kcal_per_ml (or formula_id / formula_name) is required")
    try:
        per_ml = _read(formula_in, "kcal_per_ml", 0, 3, above=True)
    except InputError as error:
        raise InputError(str(error).replace(
            "'kcal_per_ml'", "formula kcal_per_ml (or formula_id / formula_name)")) from error
    protein_l = _read(formula_in, "protein_g_per_l", 0, 300)
    water_l = _read(formula_in, "water_ml_per_l", 0, 1000)

    weight = _read(inp, "weight_kg", 0, 500, above=True)
    goal = _read(inp, "kcal_needs", 0, 10000, above=True)
    need_protein = _read(inp, "protein_needs_g", 0, 500)
    need_fluid = _read(inp, "fluid_needs_ml", 0, 10000)
    medication = _read(inp, "medication_kcal", 0, 5000)
    hours_in = _read(inp, "hours_per_day", 0, 24, above=True)
    flush_every = _read(inp, "flush_every_hours", 1, 24)
    delivered_pct = _read(inp, "delivered_pct", 0, 100)
    feeds_in = _read(inp, "feeds_per_day", 1, 24)
    trophic_in = _read(inp, "trophic_rate_ml_hr", 0, 500, above=True)

    mode = "continuous"
    if present(inp.get("mode")):
        mode = re.sub("[- ]", "_", str(inp["mode"]).strip().lower())
    if mode not in MODES:
        raise InputError(f"'mode' must be one of: {', '.join(MODES)}")
    patient = inp.get("patient_type")
    child = present(patient) and bool(
        re.fullmatch("pa?ediatric", str(patient).strip(), re.IGNORECASE))
    refeeding = _flag(inp.get("refeeding_risk"))
    ventilated = _flag(inp.get("mechanically_ventilated"))
    tolerance = _flag(inp.get("high_risk_tolerance"))
    warnings, notes = [], []

    med = medication or 0
    low, high = GUIDE["refeeding_adult_kcal_per_kg"]
    info = None
    if refeeding:
        if child:
            if goal is None:
                raise InputError("'kcal_needs' is required for a paediatric patient (the start is "
                                 "40-50% of goal energy needs)")
            pct = _read(inp, "refeeding_start_pct", *GUIDE["refeeding_paediatric_pct_of_goal"])
            use = 45 if pct is None else pct
            target = goal * use / 100
            info = {"rule": "Paediatric: start at 40-50% of goal energy needs",
                    "start_pct_of_goal": use, "goal_kcal": goal}
        else:
            if weight is None:
                raise InputError("'weight_kg' is required when refeeding_risk is true "
                                 "(adults start at 10-20 kcal/kg)")
            per_kg = _read(inp, "refeeding_kcal_per_kg", low, high)
            use = 15 if per_kg is None else per_kg
            target = use * weight
            info = {"rule": "Adult: start at 10-20 kcal/kg", "start_kcal_per_kg": use,
                    "start_kcal_range": [round_to(low * weight), round_to(high * weight)],
                    "goal_kcal": goal}
            if per_kg is None:
                notes.append("No refeeding_kcal_per_kg sent, so the midpoint (15 kcal/kg) was "
                             "used. Send a value from 10 to 20.")
        info["monitoring"] = ("Monitor electrolytes and increase slowly to goal. Do not provide "
                              "too much fluid.")
        notes.append("Refeeding risk: this is the starting prescription. Protein needs cannot be "
                     "met at this energy level without exceeding the recommended calories.")
    else:
        if goal is None and mode != "trophic":
            raise InputError("'kcal_needs' is required")
        target = goal
    if target is not None:
        target = max(0, target - med)
    if target == 0 and mode != "trophic":
        raise InputError("Medication calories cover the whole energy target; there is nothing "
                         "left for formula")

    hours = 24 if hours_in is None else hours_in
    rate = per_feed = feeds = None
    prescribed = False
    if mode == "trophic":
        sent = 15 if trophic_in is None else trophic_in
        lo, hi = GUIDE["trophic_adult_rate_ml_per_hr"]
        if trophic_in is None:
            notes.append("Trophic rate defaults to 15 ml/hr (adult range 10-20 ml/hr). Send "
                         "trophic_rate_ml_hr to change it.")
        elif not child and not lo <= sent <= hi:
            warnings.append(f"Trophic feeds for adults are usually 10-20 ml/hr; {js(sent)} ml/hr "
                            "was sent.")
        rate = round_to(sent)
        volume = rate * hours
        prescribed = True
        notes.append("Trophic feeding: write for the rate plus free water flushes, and add "
                     "protein modulars if available.")
    elif mode == "volume_based":
        volume = whole(target / per_ml / 100) * 100 or 100
        notes.append("Volume-based order: prescribe the daily volume only. Nurses set the rate "
                     "and increase it to meet the volume goal. No rate is calculated.")
    elif mode == "bolus":
        feeds = whole(6 if feeds_in is None else feeds_in)
        if feeds_in is None:
            notes.append("feeds_per_day defaults to 6. Send feeds_per_day to change it.")
        per_feed = max(5, whole(target / per_ml / feeds / 5) * 5)
        volume = per_feed * feeds
    else:
        rate = max(1, whole(whole(target / per_ml) / hours))
        volume = rate * hours
        prescribed = True
        if mode == "cyclic" and hours_in is None:
            notes.append("Cyclic feeding with no hours_per_day: 24 hours was used. Send the cycle "
                         "length.")
    volume = round_to(volume)
    litres = volume / 1000

    kcal_formula = round_to(volume * per_ml)
    kcal_total = kcal_formula + med
    protein = None if protein_l is None else round_to(litres * protein_l, 1)
    formula_water = None if water_l is None else round_to(litres * water_l)

    modular = None
    sent_modular = inp.get("protein_modular")
    if isinstance(sent_modular, dict) and need_protein is not None and protein is not None:
        try:
            grams = _read(sent_modular, "protein_g_per_serving", 0, above=True)
            each = _read(sent_modular, "kcal_per_serving", 0)
        except InputError as error:
            raise InputError(f"protein_modular: {error}") from error
        if grams is None:
            raise InputError("protein_modular: 'protein_g_per_serving' is required")
        gap = max(0, need_protein - protein)
        servings = math.ceil(gap / grams) if gap > 0 else 0
        modular = {"servings_per_day": servings, "protein_g": round_to(servings * grams, 1),
                   "kcal": round_to(servings * (each or 0)),
                   "note": "Added on top of the formula. If the extra kcal push energy above "
                           "target, lower the formula volume (go back to the volume step) unless "
                           "refeeding guidelines apply."}
    protein_total = None if protein is None else round_to(
        protein + (modular["protein_g"] if modular else 0), 1)
    grand = kcal_total + (modular["kcal"] if modular else 0)

    fluid = need_fluid
    if fluid is None and weight is not None and not child:
        fluid = round_to(30 * weight)
        notes.append("No fluid_needs_ml sent, so 30 ml/kg/day was used as the educated guess. "
                     "Send fluid_needs_ml to override.")
    every = 4 if flush_every is None else flush_every
    per_day = 24 / every
    if fluid is None:
        notes.append("No fluid_needs_ml or weight_kg sent, so only the minimum free water flush "
                     "is shown.")
    if formula_water is None:
        warnings.append("The formula water content (water_ml_per_l) is unknown, so formula water "
                        "was not counted and the flush cannot be matched to fluid needs. Only the "
                        "minimum flush is shown.")
    remaining = None
    if fluid is not None and formula_water is not None:
        remaining = max(0, fluid - formula_water)
    smallest = GUIDE["min_flush_ml"]
    per_flush = smallest if remaining is None else whole(remaining / per_day / 5) * 5
    minimum_applied = per_flush < smallest
    per_flush = max(per_flush, smallest)
    flush_total = round_to(per_flush * per_day)
    flush = {"ml_per_flush": per_flush, "every_hours": every,
             "flushes_per_day": round_to(per_day, 1),
             "label": f"{js(per_flush)} ml free water flush Q{js(every)}",
             "total_ml_per_day": flush_total,
             "remaining_fluid_ml": None if remaining is None else round_to(remaining),
             "minimum_applied": minimum_applied}
    fluid_total = None if formula_water is None else round_to(formula_water + flush_total)

    def pct_of(x, need):
        return round_to(x / need * 100) if need else None

    adequacy = {
        "energy_pct_of_goal": pct_of(grand, goal),
        "energy_pct_of_target": pct_of(grand - med, target) if target else None,
        "protein_pct_of_needs": (None if protein_total is None
                                 else pct_of(protein_total, need_protein)),
        "fluid_pct_of_needs": None if fluid_total is None else pct_of(fluid_total, fluid),
    }

    def scenario(pct, label):
        vol = volume * pct / 100
        kcal = round_to(vol * per_ml + med + (modular["kcal"] * pct / 100 if modular else 0))
        prot = None
        if protein is not None:
            extra = modular["protein_g"] * pct / 100 if modular else 0
            prot = round_to(vol / 1000 * protein_l + extra, 1)
        return {"label": label, "pct_of_prescribed_delivered": pct, "volume_ml": round_to(vol),
                "energy_kcal": kcal, "energy_pct_of_goal": pct_of(kcal, goal), "protein_g": prot,
                "protein_pct_of_needs": None if prot is None else pct_of(prot, need_protein)}

    typical = GUIDE["typical_delivery_pct"]
    scenarios = [scenario(
        typical, "Typical delivery (studies estimate about 65% of prescribed EN is received)")]
    if delivered_pct is not None and delivered_pct != typical:
        scenarios.append(scenario(delivered_pct, "Your delivered_pct"))
    if present(inp.get("delivered_volume_ml")):
        given = _read(inp, "delivered_volume_ml", 0, 20000)
        if not volume:
            raise InputError("The prescribed volume is 0 ml, so delivered_volume_ml cannot be "
                             "compared with it")
        scenarios.append(scenario(round_to(given / volume * 100, 1), "Actual delivered_volume_ml"))

    buffer_rates = None
    if mode == "continuous" and target:
        daily = whole(target / per_ml)
        buffer_rates = [{"hours": h, "rate_ml_per_hr": max(1, whole(daily / h))}
                        for h in GUIDE["buffer_hours"]]
        notes.append("Ask your facility whether EN is calculated over 24 hours or fewer. "
                     "Calculating over 20-22 hours (see buffer_rates) leaves a cushion for the "
                     "times the pump is off.")

    if prescribed and not child and rate > GUIDE["max_adult_rate_ml_per_hr"]:
        warnings.append(f"Rate {js(rate)} ml/hr is above 150 ml/hr, the usual adult ceiling. Use "
                        "a more concentrated formula, more hours or another mode.")
    if child:
        notes.append("Paediatric patients tolerate much lower volumes. The adult 150 ml/hr and "
                     "flush limits were not applied.")
    if not child and per_flush > GUIDE["adult_flush_ml_per_flush_below"]:
        warnings.append(f"Flush of {js(per_flush)} ml is above 300 ml, the usual adult limit per "
                        "flush. Start with 100-150 ml per flush and use a shorter interval.")
    if refeeding and not child:
        if fluid_total is None:
            notes.append("Keep adult refeeding patients under 2 L/day total fluid.")
        elif fluid_total >= GUIDE["refeeding_adult_fluid_ml_per_day_below"]:
            warnings.append(f"Total fluid {js(fluid_total)} ml/day: keep adult refeeding patients "
                            "under 2 L/day.")
    if ventilated:
        notes.append("Mechanically ventilated: avoid overfeeding, which can prolong days on the "
                     "ventilator, particularly in patients with obese BMIs.")
        if goal and grand > goal * 1.05:
            warnings.append(f"Prescribed energy is {js(adequacy['energy_pct_of_goal'])}% of goal "
                            "in a ventilated patient. Avoid overfeeding.")
    if protein_total is not None and need_protein and protein_total < need_protein:
        gap = round_to(need_protein - protein_total, 1)
        if refeeding:
            notes.append(f"Protein is {js(gap)} g/day short of needs, expected at refeeding "
                         "energy levels.")
        elif not modular:
            notes.append(f"Protein is {js(gap)} g/day short of needs. Add a protein modular (send "
                         "protein_modular {protein_g_per_serving, kcal_per_serving}) or choose a "
                         "higher-protein formula.")
        if med > 0:
            notes.append("Calorie-containing medications reduce the room for formula, so protein "
                         "needs may be hard to meet in critically ill patients.")
    if protein_l is None:
        notes.append("Formula protein (protein_g_per_l) was not given, so protein was not "
                     "calculated.")

    advancement = None
    if tolerance and prescribed and not child and mode != "trophic":
        step = GUIDE["advancement_ml_per_step_adult"]
        advancement = {
            "start_rate_ml_per_hr": max(1, whole(rate / 2)), "goal_rate_ml_per_hr": rate,
            "increase_ml_per_hr": step, "every_hours": GUIDE["advancement_interval_hours"],
            "steps_to_goal": max(0, math.ceil((rate - whole(rate / 2)) / step)),
            "note": "Start at half rate for patients with intolerance, critical illness or "
                    "proning, then increase 10 ml every 4 hours until goal."}
    elif prescribed and mode != "trophic" and not refeeding:
        notes.append("Most patients can start at full rate. Send high_risk_tolerance: true for a "
                     "half-rate start (history of intolerance, critically ill, proned).")

    if mode == "volume_based":
        text = (f"{js(volume)} ml formula per day (volume-based; nursing to set and adjust the "
                "rate to meet the volume)")
    elif mode == "bolus":
        text = f"{per_feed} ml formula x {feeds} feeds/day ({js(volume)} ml/day)"
    else:
        lead = "Trophic: " if mode == "trophic" else ""
        text = f"{lead}{js(rate)} ml/hr x {js(hours)} hours ({js(volume)} ml/day)"
        text += ", cyclic" if mode == "cyclic" else ""
    text += f"; {flush['label']}"
    if modular and modular["servings_per_day"]:
        text += f"; protein modular {modular['servings_per_day']} serving(s)/day"

    label = inp.get("formula_label")
    source = f.get("source")
    return _tidy({
        "mode": mode,
        "patient_type": "paediatric" if child else "adult",
        "formula": {"kcal_per_ml": per_ml, "protein_g_per_l": protein_l,
                    "water_ml_per_l": water_l,
                    "name": str(label) if present(label) else f.get("name"),
                    "source": "request body" if source is None else source},
        "needs": {"kcal_goal": goal, "protein_g": need_protein, "fluid_ml": fluid,
                  "medication_kcal": med,
                  "formula_kcal_target": None if target is None else round_to(target)},
        "refeeding": info,
        "prescription": {
            "volume_ml_per_day": volume, "volume_litres_per_day": round_to(litres, 2),
            "rate_ml_per_hr": rate,
            "hours_per_day": None if mode == "volume_based" else hours,
            "bolus": {"feeds_per_day": feeds, "ml_per_feed": per_feed} if per_feed else None,
            "free_water_flush": flush, "protein_modular": modular, "text": text},
        "delivered_by_prescription": {
            "formula_kcal": kcal_formula, "medication_kcal": med,
            "modular_kcal": modular["kcal"] if modular else 0, "total_kcal": grand,
            "kcal_per_kg": round_to(grand / weight, 1) if weight else None,
            "protein_g": protein_total,
            "protein_g_per_kg": (round_to(protein_total / weight, 2)
                                 if weight and protein_total is not None else None),
            "formula_water_ml": formula_water, "flush_water_ml": flush_total,
            "total_fluid_ml": fluid_total},
        "adequacy": adequacy,
        "delivery_scenarios": scenarios,
        "buffer_rates": buffer_rates,
        "advancement": advancement,
        "warnings": warnings,
        "notes": notes,
        "source": TEXT["source"],
        "disclaimer": TEXT["disclaimer"],
    })


def reference_catalog(section=None):
    sections = TEXT["sections"]
    credit = {"source": TEXT["source"], "disclaimer": TEXT["disclaimer"]}
    if present(section):
        key = str(section).strip().lower()
        if key not in sections:
            raise InputError(f"Unknown section '{section}'. Use one of: {', '.join(sections)}.")
        return {"section": key, "data": sections[key], **credit}
    return {**sections, "sections": list(sections), **credit}
