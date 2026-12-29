"""Renal targets against the food lists, ported from chakudya-api (src/renalFoodLink.js). Pure."""

import math
import re

from cnr_api.clinical import renal
from cnr_api.clinical.biochemistry import _plain
from cnr_api.clinical.energy import present, round_to
from cnr_api.clinical.muac import InputError

NOT_ADVICE = ("Planning aid built from guideline tables and the registry's food lists. It does "
              "not replace a renal dietitian or nephrologist. Portion values are only as good as "
              "the list they come from, and every plan needs individual clinical judgement.")
METHOD_NOTE = ("Share-of-day figures, group averages, the share_flag_pct threshold and the name "
               "matching between exchange_lists and renal_foods are arithmetic added by this API. "
               "They are not from KDOQI 2020 or Krause.")
FIELD_CANDIDATES = {
    "name": ("food_item", "food_name", "name", "item", "food"),
    "group": ("exchange_type", "exchange_list", "exchange_group", "exchange", "category", "group",
              "list", "type"),
    "portion": ("portion", "portion_size", "serving", "serving_size", "measure",
                "household_measure", "amount"),
    "grams": ("weight_g", "portion_g", "serving_g", "grams", "amount_g"),
    "kcal": ("kcal", "calories", "energy_kcal"),
    "protein_g": ("protein_g", "protein"),
    "sodium_mg": ("sodium_mg", "sodium", "na_mg", "na"),
    "potassium_mg": ("potassium_mg", "potassium", "k_mg", "k"),
    "phosphorus_mg": ("phosphorus_mg", "phosphorus", "phosphate_mg", "p_mg", "po4"),
}
NUTRIENTS = ("kcal", "protein_g", "sodium_mg", "potassium_mg", "phosphorus_mg")
LIMITED = ("protein_g", "sodium_mg", "potassium_mg", "phosphorus_mg")
NAME_STOP = {"canned", "cooked", "raw", "fresh", "dried", "boiled", "with", "in", "and", "of",
             "the", "or", "a", "plain"}
HIDDEN = {"embedding", "created_at", "updated_at", "id"}


def to_number(value):
    """'150 mg' is 150; '' and 'n/a' are None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value if math.isfinite(value) else None
    if not isinstance(value, str):
        return None
    found = re.search(r"-?[0-9]+(\.[0-9]+)?", value.replace(",", ""))
    return float(found.group(0)) if found else None


def detect_fields(rows):
    """Which real column stands for each field, judged from the rows themselves."""
    keys = {key for row in rows for key in row}
    found = {}
    for field, candidates in FIELD_CANDIDATES.items():
        numeric = field in NUTRIENTS or field == "grams"
        for column in candidates:
            if column in keys and any(
                    to_number(row.get(column)) is not None if numeric
                    else present(row.get(column)) for row in rows):
                found[field] = column
                break
    return found


def _name(value):
    text = re.sub(r"[^a-z0-9 ]+", " ", "" if value is None else str(value).lower())
    return re.sub(r"s\b", "", re.sub(r"\s+", " ", text).strip())


def _words(value):
    return {w for w in _name(value).split(" ") if len(w) > 1 and w not in NAME_STOP}


def _match_strength(a, b):
    x, y = _name(a), _name(b)
    if not x or not y:
        return None
    if x == y or (min(len(x), len(y)) >= 4 and (x in y or y in x)):
        return "strong"
    small, big = sorted((_words(a), _words(b)), key=len)
    if not small or not small <= big:
        return None
    if len(small) >= 2:
        return "strong"
    return "weak" if len(next(iter(small))) >= 5 else None


def _read_row(row, columns):
    def text(field, fallback):
        column = columns.get(field)
        return str(row[column]) if column and present(row.get(column)) else fallback

    return {
        "id": row.get("id"), "name": text("name", ""), "group": text("group", "ungrouped"),
        "portion": text("portion", None),
        "grams": to_number(row.get(columns["grams"])) if "grams" in columns else None,
        "nutrients": {n: to_number(row.get(columns[n])) if n in columns else None
                      for n in NUTRIENTS},
    }


def _shown_fields(row):
    return {k: v for k, v in row.items() if k not in HIDDEN and present(v)}


def daily_budget(found, data):
    """The daily limits the foods are measured against, each with where it came from."""
    budget, targets = {}, found["targets"]
    for key, target, field in (("protein_g", "protein", "g_per_day"),
                               ("kcal", "energy", "kcal_per_day")):
        if targets[target].get(field):
            span = targets[target][field]
            budget[key] = {"min": span["min"], "max": span["max"],
                           "source": f"KDOQI 2020 {targets[target]['statement']}"}
    if targets["sodium"].get("mg_per_day_max"):
        budget["sodium_mg"] = {"max": targets["sodium"]["mg_per_day_max"],
                               "source": f"KDOQI 2020 {targets['sodium']['statement']}"}
    legacy = found["legacy_krause"][0] if found["legacy_krause"] else None
    use_legacy = data.get("legacy_krause_limits") is True or (
        data.get("legacy_krause_limits") == "true")
    old = "Krause Table 35.9 (KDOQI 2000), older than KDOQI 2020"
    for key, field in (("potassium_mg", "potassium_mg_per_day_max"),
                       ("phosphorus_mg", "phosphorus_mg_per_day_max")):
        own = to_number(data.get(field))
        if own is not None and own > 0:
            budget[key] = {"max": own, "source": f"clinician-set limit ({field})"}
            continue
        if not (use_legacy and legacy):
            continue
        if key == "potassium_mg":
            if legacy.get("potassium_g_per_day"):
                mg = legacy["potassium_g_per_day"][1] * 1000
            else:
                mg = legacy.get("totals_at_ibw", {}).get("potassium_mg_per_day")
            if mg:
                budget[key] = {"max": round_to(mg), "source": old}
        elif legacy.get("phosphorus_mg_per_day"):
            budget[key] = {"max": legacy["phosphorus_mg_per_day"][1], "source": old}
    return budget


def _group_summaries(items, budget):
    by_group = {}
    for item in items:
        by_group.setdefault(item["group"], []).append(item)
    groups = []
    for group, members in by_group.items():
        per_exchange = {}
        for n in NUTRIENTS:
            values = [m["nutrients"][n] for m in members if m["nutrients"][n] is not None]
            per_exchange[n] = round_to(sum(values) / len(values), 1) if values else None
        by_nutrient = {}
        for n in LIMITED:
            cap = budget.get(n, {}).get("max")
            if cap and per_exchange[n]:
                by_nutrient[n] = round_to(cap / per_exchange[n], 1)
        until = None
        if by_nutrient:
            binding = min(by_nutrient, key=by_nutrient.get)
            until = {"max_exchanges_per_day": by_nutrient[binding], "binding_nutrient": binding,
                     "by_nutrient": by_nutrient}
        groups.append({"group": group, "items": len(members), "per_exchange": per_exchange,
                       "exchanges_until_limit": until})
    return sorted(groups, key=lambda g: (g["group"].lower(), g["group"]))


def _item(row, renal_read, budget, flag_at):
    match = possible = None
    if row["name"]:
        for other in renal_read:
            strength = _match_strength(row["name"], other["name"])
            if strength == "strong":
                match = other
                break
            if strength == "weak" and not possible:
                possible = other
    nutrients, filled = dict(row["nutrients"]), {}
    if match:
        for n in NUTRIENTS:
            if nutrients[n] is None and match["nutrients"][n] is not None:
                nutrients[n] = match["nutrients"][n]
                filled[n] = "renal_foods"
    share, flags = {}, []
    for n in LIMITED:
        cap = budget.get(n, {}).get("max")
        if cap and nutrients[n] is not None:
            share[n] = round_to(nutrients[n] / cap * 100, 1)
            if share[n] >= flag_at:
                flags.append({"nutrient": n, "pct_of_daily_limit": share[n]})
    out = {k: row[k] for k in ("id", "name", "group", "portion", "grams")}
    out |= {"nutrients": nutrients, "pct_of_daily_limit": share, "high_share": flags,
            "renal_foods_match": None}
    if filled:
        out["filled_from_renal_foods"] = filled
    if match:
        out["renal_foods_match"] = {"id": match["id"], "name": match["name"],
                                    "fields": _shown_fields(match["raw"])}
    elif possible:
        out["renal_foods_possible_match"] = {
            "id": possible["id"], "name": possible["name"],
            "note": "One shared word only, so no values were copied. Check the name and the "
                    "portion before using it.",
            "fields": _shown_fields(possible["raw"])}
    return out


def _bounded(data, key, fallback, low, high):
    value = to_number(data[key]) if present(data.get(key)) else fallback
    if value is None or not low <= value <= high:
        raise InputError(f"'{key}' must be between {low} and {high}")
    return value


def link(data, exchange_rows, renal_rows, tables=None):
    """data: a /requirements body plus exchange_type, q, limit, share_flag_pct and own limits."""
    if not isinstance(data, dict):
        raise InputError("body must be a JSON object")
    found = renal.requirements(data, tables)
    flag_at = _bounded(data, "share_flag_pct", 25, 5, 100)
    limit = _bounded(data, "limit", 100, 1, 300)
    exchange = [r for r in exchange_rows if isinstance(r, dict)]
    foods = [r for r in renal_rows if isinstance(r, dict)]
    columns, renal_columns = detect_fields(exchange), detect_fields(foods)
    budget = daily_budget(found, data)

    read = [_read_row(r, columns) for r in exchange]
    if present(data.get("exchange_type")):
        wanted = str(data["exchange_type"]).strip().lower()
        read = [r for r in read if r["group"].lower() == wanted]
    if present(data.get("q")):
        query = _name(data["q"])
        read = [r for r in read if query in _name(r["name"])]
    renal_read = [{**_read_row(r, renal_columns), "raw": r} for r in foods]
    items = [_item(r, renal_read, budget, flag_at) for r in read]
    shown = items[:int(limit)]

    warnings, missing = [], {}
    if not exchange:
        warnings.append("exchange_lists returned no rows, so there are no portions to measure "
                        "against the targets.")
    elif "name" not in columns:
        warnings.append("No name column found in exchange_lists (looked for "
                        f"{', '.join(FIELD_CANDIDATES['name'])}).")
    for label, rows, found_columns in (("exchange_lists", exchange, columns),
                                       ("renal_foods", foods, renal_columns)):
        absent = [n for n in LIMITED if n not in found_columns]
        if rows and absent:
            missing[label] = absent
    for n in LIMITED:
        if n in budget and exchange and n not in columns and n not in renal_columns:
            warnings.append(f"Neither list has a {n} column, so {n} cannot be checked against its "
                            "daily limit.")
    if "potassium_mg" not in budget:
        warnings.append("No potassium budget: KDOQI 2020 gives no intake number. Send "
                        "potassium_mg_per_day_max (clinician-set) or legacy_krause_limits: true. "
                        "Use POST /renal-nutrition/labs for the serum result first.")
    if "phosphorus_mg" not in budget:
        warnings.append("No phosphorus budget: KDOQI 2020 gives no intake number. Send "
                        "phosphorus_mg_per_day_max (clinician-set) or legacy_krause_limits: true.")
    for key, target, label in (("protein_g", "protein", "protein"),
                               ("sodium_mg", "sodium", "sodium")):
        reason = found["targets"][target].get("reason")
        if key not in budget and reason:
            warnings.append(f"No {label} limit for this status: {reason}")

    return _plain({
        "status": found["status"], "status_label": found["status_label"],
        "weight": found["weight"], "daily_budget": budget, "share_flag_pct": flag_at,
        "field_map": {"exchange_lists": columns, "renal_foods": renal_columns},
        "missing_fields": missing,
        "counts": {
            "exchange_rows": len(exchange), "renal_rows": len(foods),
            "matched_to_renal_foods": sum(bool(i["renal_foods_match"]) for i in items),
            "possible_matches": sum("renal_foods_possible_match" in i for i in items),
            "returned": len(shown), "total_after_filters": len(items)},
        "groups": _group_summaries(items, budget), "items": shown,
        "requirements_steps": found["steps"], "requirements_warnings": found["warnings"],
        "warnings": warnings, "notes": [METHOD_NOTE],
        "sources": [renal.SOURCE, "exchange_lists and renal_foods (this registry)"],
        "disclaimer": NOT_ADVICE,
    })
