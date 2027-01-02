"""Interpret laboratory results against stored ranges, ported from chakudya-api.

biochemistryInterpret (src/biochemistryInterpret.js). Pure: no I/O. The caller passes the
clinical_reference_values rows to index_rows. tests/fixtures/biochemistry.json holds the
JavaScript's answers for made-up ranges.
"""

import json
import math
import re
from decimal import ROUND_HALF_UP, Context

from cnr_api.clinical.analytes import ANALYTES

ADULT, PAED = "adult", "paediatric"
CONDITIONS = {ADULT: "biochemistry_adult", PAED: "biochemistry_paediatric"}
SQL_FILES = {
    ADULT: "sql/045_add_biochemistry_reference_values.sql",
    PAED: "sql/046_add_biochemistry_paediatric_reference_values.sql",
}
ADULT_AGE_DAYS = 6570
GAP_TOLERANCE_DAYS = 35
MAX_PANEL = 40
SOURCE = (
    "Adult: Ampath (South Africa) Desk Reference, 2nd ed. 2016 (SI units). Paediatric: PedSAP "
    "compilation of Harriet Lane Handbook 21st ed. 2018, Lexicomp Pediatric & Neonatal Dosage "
    "Handbook 21st ed. 2014 and others (conventional units). Rows live in "
    "clinical_reference_values."
)

NOTES = (
    ("Reference and educational use. The reference range printed on the patient's own lab report "
     "takes precedence, and results need clinical context."),
    ("No critical (panic) values are stored, so none are flagged. A value near a limit should be "
     "read with the lab's method, sample type and the clinical picture."),
)

UNIT_ALIAS = {
    "units/l": "u/l", "iu/l": "u/l", "mcg/dl": "ug/dl", "mcg/l": "ug/l", "mcg/ml": "ug/ml",
    "10^3cells/mm3": "10^9/l", "10^3/ul": "10^9/l", "10^3/mm3": "10^9/l", "x10^9/l": "10^9/l",
    "10e9/l": "10^9/l", "10^6cells/mm3": "10^12/l", "10^6/ul": "10^12/l", "x10^12/l": "10^12/l",
    "10e12/l": "10^12/l", "pg/cell": "pg", "mmol/kg": "mosm/kg", "mm/hr": "mm/h",
}
UREA_PER_BUN = 2.14
# mg/dl of the other one: when a urea result meets a BUN range, or a BUN result a urea range
AS_BUN, AS_UREA = "mg/dl as bun", "mg/dl as urea"
UNITLESS = (None, "ratio", "none")

# Factor to the first (base) unit, or a (to base, from base) pair for HbA1c.
UNIT_FAMILIES = {
    "mono": {"mmol/l": 1, "meq/l": 1},
    "crea": {"umol/l": 1, "mg/dl": 88.4},
    "glucose": {"mmol/l": 1, "mg/dl": 1 / 18.016},
    "calcium": {"mmol/l": 1, "mg/dl": 0.2495, "meq/l": 0.5},
    "phosphate": {"mmol/l": 1, "mg/dl": 0.3229},
    "magnesium": {"mmol/l": 1, "meq/l": 0.5, "mg/dl": 0.4114},
    # BUN counts only the nitrogen in urea: BUN (mg/dL) = urea (mg/dL) / 2.14
    "urea": {"mmol/l": 1, "mg/dl": 0.357 / UREA_PER_BUN, AS_BUN: 0.357},
    "bun": {"mmol/l": 1, "mg/dl": 0.357, AS_UREA: 0.357 / UREA_PER_BUN},
    "urate": {"mmol/l": 1, "umol/l": 0.001, "mg/dl": 0.05948},
    "protein": {"g/l": 1, "g/dl": 10},
    "fibrinogen": {"g/l": 1, "mg/dl": 0.01, "g/dl": 10},
    "prealb": {"mg/l": 1, "mg/dl": 10},
    "bili": {"umol/l": 1, "mg/dl": 17.104},
    "ammonia": {"umol/l": 1, "ug/dl": 0.5872},
    "hb": {"g/dl": 1, "g/l": 0.1},
    "crp": {"mg/l": 1, "mg/dl": 10},
    "chol": {"mmol/l": 1, "mg/dl": 1 / 38.67},
    "tg": {"mmol/l": 1, "mg/dl": 1 / 88.57},
    "iron": {"umol/l": 1, "ug/dl": 0.1791},
    "transferrin": {"g/l": 1, "mg/dl": 0.01},
    "ferritin": {"ng/ml": 1, "ug/l": 1},
    "b12": {"pmol/l": 1, "pg/ml": 0.7378, "ng/l": 0.7378},
    "folate": {"nmol/l": 1, "ng/ml": 2.266, "ug/l": 2.266},
    "vitd": {"ng/ml": 1, "nmol/l": 1 / 2.496},
    "pth": {"pmol/l": 1, "pg/ml": 0.106, "ng/l": 0.106},
    "tsh": {"miu/l": 1, "uiu/ml": 1},
    "ft4": {"pmol/l": 1, "ng/dl": 12.87},
    "ft3": {"pmol/l": 1, "pg/ml": 1.536},
    "hba1c": {"%": 1, "mmol/mol": (lambda v: v / 10.929 + 2.15, lambda v: (v - 2.15) * 10.929)},
}

# Day windows [min, max) for paediatric rows that carry only an age label.
LABEL_WINDOWS = (
    (r"all ages", (0, None)),
    (r"adolescent to adult", (4380, None)),
    (r"adolescent", (4380, ADULT_AGE_DAYS)),
    (r"child", (365, 4380)),
    (r"adult", (ADULT_AGE_DAYS, None)),
    (r"newborn to child", (0, 4380)),
    (r"newborn", (0, 28)),
    (r"premature", (0, 28)),
)
DIM_PARAM = {
    "sex": "sex", "method": "method", "altitude": "altitude", "sample": "sample",
    "risk": "cvd_risk", "target": "diabetes_target", "population": "elderly",
    "maturity": "premature",
}
SELECTOR_ENUMS = {
    "method": {"beckman": "beckman", "roche": "roche", "biorad": "biorad", "bio-rad": "biorad",
               "abbott": "abbott"},
    "altitude": {"inland": "inland", "sea_level": "sea_level", "sea level": "sea_level",
                 "sea-level": "sea_level", "sealevel": "sea_level"},
    "sample": {"arterial": "arterial", "capillary": "capillary", "venous": "venous"},
    "cvd_risk": {"low": "low", "moderate": "moderate", "high": "high"},
    "diabetes_target": {"general": "general", "strict": "strict", "relaxed": "relaxed",
                        "gdm": "gdm"},
}
DX_KEYS = ("dx_normal", "dx_ifg", "dx_diabetes")


def _present(value):
    return value is not None and value != ""


def _number(value):
    """JavaScript Number() for the values a JSON request can hold, else None."""
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return 0
        if "_" in text:
            return None
        try:
            value = float(text)
        except ValueError:
            return None
    if not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return value


def _sig(x):
    """Six significant figures, ties rounding up as JavaScript's toPrecision does."""
    if not math.isfinite(x):
        return x
    return float(Context(prec=6, rounding=ROUND_HALF_UP).create_decimal_from_float(x))


def _text(x):
    x = _sig(x)
    return str(int(x)) if float(x).is_integer() else str(x)


def _plain(value):
    """Print numbers as the old API does: 5, not 5.0."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    return value


def _norm(value):
    return re.sub(r"[^a-z0-9]+", "", str(value).lower())


ALIAS_INDEX = {
    _norm(name): d for d in ANALYTES for name in (d["id"], d["label"], *d["aliases"])
}


def canon_unit(unit):
    if not _present(unit):
        return None
    key = re.sub(r"\s+", "", str(unit).lower())
    key = key.translate(str.maketrans({"µ": "u", "μ": "u", "²": "2", "³": "3"}))
    return UNIT_ALIAS.get(key, key)


def convert_unit(family, value, from_unit, to_unit):
    if from_unit == to_unit:
        return value
    factors = UNIT_FAMILIES.get(family)
    if not factors or from_unit not in factors or to_unit not in factors:
        return None
    source, target = factors[from_unit], factors[to_unit]
    base = source[0](value) if isinstance(source, tuple) else value * source
    return target[1](base) if isinstance(target, tuple) else base / target


def _find_analyte(name):
    if not _present(name):
        return None, "'analyte' is required"
    query = _norm(name)
    if query in ALIAS_INDEX:
        return ALIAS_INDEX[query], None
    hints = [
        d["id"] for d in ANALYTES
        if len(query) >= 2 and (
            query in _norm(d["id"]) or query in _norm(d["label"])
            or any(query in _norm(a) for a in d["aliases"])
        )
    ][:6]
    did_you_mean = f" Did you mean: {', '.join(hints)}?" if hints else ""
    return None, (
        f"Unknown analyte '{str(name)[:60]}'.{did_you_mean} "
        "GET /biochemistry/analytes lists the analytes."
    )


def _parse_row(row, set_name):
    value = row.get("value")
    value = json.loads(value) if isinstance(value, str) else (value or {})
    key = row["item_key"]
    label = value.get("age_label")
    low = _number(value["age_min_days"]) if _present(value.get("age_min_days")) else None
    high = _number(value["age_max_days"]) if _present(value.get("age_max_days")) else None
    stored = low is not None or high is not None
    basis = "row" if set_name == PAED and stored else "none"
    if set_name == PAED and basis == "none" and label:
        for pattern, window in LABEL_WINDOWS:
            if re.fullmatch(pattern, label, re.IGNORECASE):
                (low, high), basis = window, "label_assumed"
                break

    def match(pattern):
        found = re.search(pattern, key)
        return found.group(1) if found else None

    maturity = None
    if label and label.lower().startswith("premature"):
        maturity = "premature"
    elif label and label.lower().startswith("full-term"):
        maturity = "fullterm"
    population = match(r"_(adult|elderly)$") if key.startswith("homocysteine_") else None
    return {
        "set": set_name, "topic": row.get("topic"), "item_key": key,
        "min": float(row["band_min"]) if _present(row.get("band_min")) else None,
        "max": float(row["band_max"]) if _present(row.get("band_max")) else None,
        "min_inclusive": row.get("min_inclusive") is not False,
        "max_inclusive": row.get("max_inclusive") is True,
        "value": value, "unit": row.get("unit"), "source": row.get("source"),
        "notes": row.get("notes"), "sort_order": _number(row.get("sort_order")) or 0,
        "age_label": label, "age_min": low, "age_max": high, "age_basis": basis,
        "cord": label is not None and label.lower() == "cord blood",
        "dims": {
            "sex": str(value["sex"]).lower() if value.get("sex") else None,
            "method": match(r"(?:^|_)(beckman|roche|biorad|abbott)(?:_|$)"),
            "altitude": match(r"_(inland|sea_level)(?:_|$)"),
            "sample": match(r"_(arterial|capillary|venous)$"),
            "risk": match(r"^goal_(low|moderate|high)_risk_"),
            "target": match(r"^hba1c_target_(general|strict|relaxed|gdm)$"),
            "population": population,
            "maturity": maturity,
        },
    }


def index_rows(rows):
    """Group clinical_reference_values rows for both biochemistry conditions."""
    sets, meta = {ADULT: [], PAED: []}, {}
    by_condition = {condition: name for name, condition in CONDITIONS.items()}
    for raw in rows:
        set_name = by_condition.get(raw.get("condition"))
        if not set_name:
            continue
        row = _parse_row(raw, set_name)
        if row["topic"] == "meta":
            if row["item_key"] == "disclaimer":
                meta[set_name] = row["value"].get("text")
            continue
        sets[set_name].append(row)
    for group in sets.values():
        group.sort(key=lambda r: (r["topic"] or "", r["sort_order"]))
    return {"sets": sets, "meta": meta}


def _rows_for(ref, analyte, set_name):
    pattern = analyte["adult" if set_name == ADULT else "paed"]
    if not pattern:
        return []
    return [r for r in ref["sets"][set_name] if re.search(pattern, r["item_key"])]


def _note_row(ref, set_name, key):
    return next((r for r in ref["sets"][set_name] if r["item_key"] == key), None)


def _other_analyte(analyte, row):
    """"bun" if the range is for BUN and the result is urea, "urea" the other way round, or None."""
    other = {"urea": "bun", "bun": "urea"}.get(analyte["id"])
    return other if other and row["item_key"].startswith(other) else None


def _row_unit(analyte, row):
    override = analyte.get("unit_override", {}).get(row["set"])
    unit = canon_unit(row["unit"] if override is None else override)
    other = _other_analyte(analyte, row)
    return {"bun": AS_BUN, "urea": AS_UREA}[other] if other and unit == "mg/dl" else unit


def _above_min(row, value):
    if row["min"] is None:
        return True
    return value >= row["min"] if row["min_inclusive"] else value > row["min"]


def _below_max(row, value):
    if row["max"] is None:
        return True
    return value <= row["max"] if row["max_inclusive"] else value < row["max"]


def _range_of(row, unit):
    low, high = row["min"], row["max"]
    suffix = f" {unit}" if unit else ""
    if low is not None and high is not None:
        low_text = _text(low) + ("" if row["min_inclusive"] else " (excl.)")
        high_text = _text(high) + ("" if row["max_inclusive"] else " (excl.)")
        display = f"{low_text} to {high_text}{suffix}"
    elif high is not None:
        display = f"{'<=' if row['max_inclusive'] else '<'} {_text(high)}{suffix}"
    elif low is not None:
        display = f"{'>=' if row['min_inclusive'] else '>'} {_text(low)}{suffix}"
    else:
        display = "no numeric limits stored"
    return {"min": low, "max": high, "min_inclusive": row["min_inclusive"],
            "max_inclusive": row["max_inclusive"], "display": display}


def _age_fit(row, age_days):
    low = 0 if row["age_min"] is None else row["age_min"]
    high = math.inf if row["age_max"] is None else row["age_max"]
    if age_days < low:
        return low - age_days
    if age_days >= high:
        return max(age_days - high, 0.0001)
    return 0


def _parse_bool(value):
    if value is True or value in ("true", "1", "yes"):
        return True
    if value is False or value in ("false", "0", "no"):
        return False
    return None


def _read_selectors(source):
    chosen = {}
    for key, allowed in SELECTOR_ENUMS.items():
        if not _present(source.get(key)):
            continue
        value = allowed.get(str(source[key]).lower().strip())
        if not value:
            return None, f"'{key}' must be one of: {', '.join(dict.fromkeys(allowed.values()))}"
        chosen[key] = value
    if _present(source.get("elderly")):
        flag = _parse_bool(source["elderly"])
        if flag is None:
            return None, "'elderly' must be true or false"
        chosen["elderly"] = flag
    return chosen, None


def _age_label(days):
    if days < 60:
        return f"{_text(days)} day{'' if days == 1 else 's'}"
    if days < 730:
        return f"{_text(days / 30)} months"
    return f"{_text(days / 365)} years"


def _parse_patient(body):
    keys = [k for k in ("age_years", "age_months", "age_days") if _present(body.get(k))]
    if len(keys) != 1:
        return None, "Send exactly one of age_years, age_months or age_days"
    key = keys[0]
    age = _number(body[key])
    cap = {"age_years": 120, "age_months": 1440, "age_days": 43800}[key]
    if age is None or age < 0 or age > cap:
        return None, f"'{key}' must be a number between 0 and {cap}"
    days = age * {"age_years": 365, "age_months": 30, "age_days": 1}[key]
    sex = None
    if _present(body.get("sex")):
        text = str(body["sex"]).lower().strip()
        sex = {"m": "male", "male": "male", "f": "female", "female": "female"}.get(text)
        if not sex:
            return None, "'sex' must be male or female"
    selectors, error = _read_selectors(body)
    if error:
        return None, error
    premature = None
    if _present(body.get("premature")):
        premature = _parse_bool(body["premature"])
        if premature is None:
            return None, "'premature' must be true or false"
    return {
        "age_days": days, "sex": sex, "premature": premature, "selectors": selectors,
        "set": ADULT if days >= ADULT_AGE_DAYS else PAED, "age_label": _age_label(days),
    }, None


def _selector_values(patient, item_selectors):
    chosen = {**patient["selectors"], **item_selectors}
    elderly, premature = chosen.get("elderly"), patient["premature"]
    return {
        "sex": patient["sex"], "method": chosen.get("method"),
        "altitude": chosen.get("altitude"), "sample": chosen.get("sample"),
        "risk": chosen.get("cvd_risk"), "target": chosen.get("diabetes_target"),
        "population": None if elderly is None else "elderly" if elderly else "adult",
        "maturity": None if premature is None else "premature" if premature else "fullterm",
    }


def _distinct(rows, dim):
    return list(dict.fromkeys(r["dims"][dim] for r in rows if r["dims"][dim] is not None))


def _none(message, code):
    return {"none": message, "code": code}


def _resolve_rows(ref, analyte, patient, selected):
    """The rows that apply to this patient, or why there are none."""
    set_name, fallback, label = patient["set"], False, analyte["label"]
    if not ref["sets"][set_name]:
        return _none(
            f"The {set_name} reference set is not loaded. Run {SQL_FILES[set_name]} in Supabase.",
            "reference_set_missing",
        )
    rows = [r for r in _rows_for(ref, analyte, set_name) if not r["cord"]]
    if not rows and set_name == ADULT:
        rows = [r for r in _rows_for(ref, analyte, PAED) if not r["cord"]]
        if rows:
            set_name, fallback = PAED, True
    if not rows:
        if set_name == ADULT:
            return _none(f"No adult reference range is stored for {label}.", "no_reference")
        return _none(
            f"No paediatric reference range is stored for {label}. The adult ranges do not "
            "apply to patients under 18 years.",
            "no_reference",
        )
    for dim, param in DIM_PARAM.items():
        values = _distinct(rows, dim)
        if not values or selected[dim] is None:
            continue
        kept = [r for r in rows if r["dims"][dim] in (None, selected[dim])]
        if not kept:
            return _none(
                f"No {label} range is stored for {param} = {selected[dim]} "
                f"(stored: {', '.join(values)}).",
                "no_reference",
            )
        rows = kept
    gap = False
    if set_name == PAED:
        fits = [(r, _age_fit(r, patient["age_days"])) for r in rows]
        exact = [r for r, fit in fits if fit == 0]
        if exact:
            rows = exact
        else:
            best = min(fit for _, fit in fits)
            if best > GAP_TOLERANCE_DAYS:
                bands = list(dict.fromkeys(r["age_label"] for r in rows if r["age_label"]))
                stored = f" Stored age bands: {'; '.join(bands)}." if bands else ""
                return _none(
                    f"No {label} range is stored for age {patient['age_label']}.{stored}",
                    "no_reference_for_age",
                )
            rows, gap = [r for r, fit in fits if fit == best], True
    needs = [
        param for dim, param in DIM_PARAM.items()
        if selected[dim] is None and len({r["dims"][dim] for r in rows}) > 1
    ]
    return {"rows": rows, "set": set_name, "fallback": fallback, "needs": needs, "gap": gap}


def _category(flags, default_status, bands, value):
    ordered = sorted(
        bands, key=lambda b: (-math.inf if b["min"] is None else b["min"], b["sort_order"])
    )
    chosen = None
    for band in ordered:
        if _above_min(band, value):
            chosen = band
    if chosen is None:
        note = "Below the stored cut-points." if default_status else "Below the lowest stored band."
        return {"status": default_status or "low", "band": None, "note": note}
    above = not _below_max(chosen, value)
    if chosen is ordered[-1] and above:
        shown = _range_of(chosen, chosen["unit"])["display"]
        return {"status": "high", "band": chosen,
                "note": f"Above the highest stored band ({shown})."}
    note = "Falls between two stored bands; reported against the lower band." if above else None
    return {"status": flags.get(chosen["item_key"], "normal"), "band": chosen, "note": note}


def _causes(rows, row, status):
    field = {"high": "raised_in", "low": "lowered_in"}.get(status)
    if not field:
        return None
    if row and row["value"].get(field) is not None:
        return row["value"][field]
    return next((r["value"][field] for r in rows if r["value"].get(field)), None)


def _match_of(row):
    match = {"item_key": row["item_key"], "topic": row["topic"]}
    if row["age_label"]:
        match["age_label"] = row["age_label"]
    renamed = {"risk": "cvd_risk", "target": "diabetes_target"}
    for dim, value in row["dims"].items():
        if value is not None:
            match[renamed.get(dim, dim)] = value
    if row["age_basis"] == "label_assumed":
        match["age_window_basis"] = "label_assumed"
    return match


def _describe(analyte, row):
    out = {"reference_set": row["set"], **_match_of(row), "range": _range_of(row, row["unit"]),
           "unit": row["unit"], "source": row["source"]}
    other = _other_analyte(analyte, row)
    if other:
        # So that nobody reads a BUN range as one for the urea result beside it
        out["range_analyte"] = other
        out["range"] = {**out["range"], "display": f"{out['range']['display']} "
                                                   f"(as {'BUN' if other == 'bun' else 'urea'})"}
    if row["notes"]:
        out["row_notes"] = row["notes"]
    if row["value"].get("text") and analyte["kind"] != "category":
        out["comment"] = row["value"]["text"]
    return out


def _to_row_unit(analyte, row, value, user_unit):
    """(value in the row's unit, converted?), or None when the unit cannot be used."""
    row_unit = _row_unit(analyte, row)
    if row_unit in UNITLESS:
        return value, False
    if not user_unit:
        return None
    if user_unit == row_unit:
        return value, False
    converted = convert_unit(analyte.get("u"), value, user_unit, row_unit)
    return None if converted is None else (converted, True)


def _accepted_units(analyte, rows):
    units = dict.fromkeys(u for u in (_row_unit(analyte, r) for r in rows) if u not in UNITLESS)
    units.update(dict.fromkeys(UNIT_FAMILIES.get(analyte.get("u"), {})))
    return list(dict.fromkeys("mg/dl" if u in (AS_BUN, AS_UREA) else u for u in units))


def _urea_and_bun(analyte, rows, in_unit, value, unit):
    """How a urea result was compared with a BUN range, or the other way round; else None."""
    ours, theirs = analyte["id"], _other_analyte(analyte, rows[0])
    if not theirs:
        return None
    a, b = ("Urea", "BUN") if ours == "urea" else ("BUN", "Urea")
    mass = (canon_unit(unit) == "mg/dl", canon_unit(rows[0]["unit"]) == "mg/dl")
    formula = {
        (True, True): "BUN (mg/dL) = Urea (mg/dL) / 2.14" if a == "Urea"
        else "Urea (mg/dL) = BUN (mg/dL) x 2.14",
        (False, True): f"{b} (mg/dL) = {a} (mmol/L) / 0.357" if b == "BUN"
        else "Urea (mg/dL) = BUN (mmol/L) / 0.357 x 2.14",
        (True, False): "Urea (mmol/L) = BUN (mg/dL) x 0.357" if a == "BUN"
        else "BUN (mmol/L) = Urea (mg/dL) / 2.14 x 0.357",
        (False, False): f"{b} (mmol/L) = {a} (mmol/L), since each counts molecules of urea",
    }[mass]
    return {"from": {"analyte": ours, "value": value, "unit": unit},
            "to": {"analyte": theirs, "value": _sig(in_unit), "unit": rows[0]["unit"]},
            "formula": formula,
            "note": "Only to compare with the stored range. The result that was sent is unchanged."}


def _fasting_category(analyte, ref, set_name, value):
    if analyte.get("augment") != "glucoseDx" or set_name != ADULT:
        return None
    bands = [row for row in (_note_row(ref, ADULT, k) for k in DX_KEYS) if row]
    if not bands:
        return None
    band = _category({}, None, bands, value)["band"]
    if not band:
        return None
    return {
        "key": band["item_key"],
        "label": re.sub(r"^Diagnostic category: ", "", band["value"]["analyte"]),
        "criteria": band["value"].get("text"),
    }


def _error(analyte, given, code, message, **extra):
    missing = ("no_reference", "no_reference_for_age", "reference_set_missing")
    return {
        "analyte": analyte["id"] if analyte else None,
        "label": analyte["label"] if analyte else None,
        "input": given, "status": "no_reference" if code in missing else "error",
        "code": code, "message": message, **extra,
    }


def _interpret_item(ref, patient, item):
    fields = item if isinstance(item, dict) else {}
    given = {key: fields.get(key) for key in ("analyte", "value", "unit")}
    if not isinstance(item, dict):
        return {"analyte": None, "input": given, "status": "error", "code": "invalid_item",
                "message": "Each result must be an object with analyte, value and unit"}
    analyte, problem = _find_analyte(item.get("analyte"))
    if problem:
        return {"analyte": None, "input": given, "status": "error", "code": "unknown_analyte",
                "message": problem}
    label = analyte["label"]
    if not _present(item.get("value")):
        return _error(analyte, given, "invalid_value", "'value' is required")
    value = _number(item["value"])
    if value is None or value < 0 or value > 1e9:
        return _error(analyte, given, "invalid_value", "'value' must be a number of 0 or more")
    selectors, problem = _read_selectors(item)
    if problem:
        return _error(analyte, given, "invalid_selector", problem)

    found = _resolve_rows(ref, analyte, patient, _selector_values(patient, selectors))
    if "none" in found:
        return _error(analyte, given, found["code"], found["none"])
    rows, set_name, needs = found["rows"], found["set"], found["needs"]
    user_unit = canon_unit(item.get("unit"))
    notes = []

    def add_note(note):
        if note and note not in notes:
            notes.append(note)

    # All candidate rows of one analyte share a unit family, so the first one decides.
    first = _to_row_unit(analyte, rows[0], value, user_unit)
    if first is None:
        accepted = _accepted_units(analyte, rows)
        listed = ", ".join(accepted)
        if user_unit:
            code = "unit_not_supported"
            message = f"Cannot convert '{item['unit']}' for {label}. Accepted units: {listed}"
        else:
            code = "unit_required"
            message = (f"'unit' is required for {label} (the API does not guess). "
                       f"Accepted units: {listed}")
        return _error(analyte, given, code, message, accepted_units=accepted)

    if analyte["kind"] == "category":
        in_unit, converted = first
        result = _category(analyte.get("flags", {}), analyte.get("default_status"), rows, in_unit)
        band = result["band"]
        candidate = {
            "reference_set": set_name, "status": result["status"],
            "value_in_reference_unit": _sig(in_unit), "reference_unit": rows[0]["unit"],
            "converted": converted, "category": None, "source": rows[0]["source"],
        }
        if band:
            name = band["value"].get("text")
            candidate["category"] = {
                "key": band["item_key"],
                "label": band["value"].get("analyte") if name is None else name,
                "range": _range_of(band, band["unit"]),
            }
        causes = _causes(rows, band, result["status"])
        if causes:
            candidate["possible_causes"] = causes
        candidates = [candidate]
        add_note(result["note"])
        add_note(band["notes"] if band else None)
    else:
        candidates = []
        for row in rows:
            in_unit, converted = _to_row_unit(analyte, row, value, user_unit)
            if analyte["kind"] == "lowzone":
                inside = _above_min(row, in_unit) and _below_max(row, in_unit)
                status = "low" if inside else "normal"
            elif not _above_min(row, in_unit):
                status = "low"
            else:
                status = "normal" if _below_max(row, in_unit) else "high"
            candidate = {**_describe(analyte, row), "status": status,
                         "value_in_reference_unit": _sig(in_unit),
                         "reference_unit": row["unit"], "converted": converted}
            if analyte.get("goal"):
                candidate["goal_status"] = "within_goal" if status == "normal" else "above_goal"
            limit = {"high": row["max"], "low": row["min"]}.get(status)
            if limit:
                candidate["deviation"] = {
                    "limit": limit, "direction": "above" if status == "high" else "below",
                    "percent": _sig(abs(in_unit - limit) / limit * 100),
                }
            causes = _causes(rows, row, status)
            if causes:
                candidate["possible_causes"] = causes
            candidates.append(candidate)

    for note_set, key, when in analyte.get("notes", ()):
        row = _note_row(ref, note_set, key)
        if row and row["value"].get("text") and (
            when == "always" or any(c["status"] != "normal" for c in candidates)
        ):
            add_note(row["value"]["text"])
    if found["fallback"]:
        add_note("No adult row is stored for this analyte; a paediatric-table row labelled for "
                 "adults or all ages was used (conventional units).")
    if found["gap"]:
        add_note("The age falls between two stored age bands; the nearest band was used.")
    if any(c.get("age_window_basis") == "label_assumed" for c in candidates):
        add_note("The age window for this row comes from its label (assumed: child = 1 to <12 "
                 "years, adolescent = 12 to <18 years), not from stored bounds.")
    if set_name == PAED and not found["fallback"]:
        add_note("Paediatric ranges are in conventional units and depend on age, sex and method; "
                 "use the range on the patient's lab report where one exists.")
    conversion = _urea_and_bun(analyte, rows, first[0], value, item.get("unit"))
    if analyte["id"] == "glucose" and set_name == ADULT:
        add_note("The adult range is for fasting glucose.")
    for candidate in candidates:
        diagnostic = _fasting_category(analyte, ref, set_name,
                                       candidate["value_in_reference_unit"])
        if diagnostic:
            candidate["diagnostic_category"] = diagnostic
            add_note("Fasting plasma glucose category only. One value does not diagnose "
                     "diabetes; the stored criteria call for confirmation.")

    statuses = {c["status"] for c in candidates}
    overall = candidates[0]["status"] if len(statuses) == 1 else "indeterminate"
    out = {"analyte": analyte["id"], "label": label,
           "input": {"value": value, "unit": item.get("unit")},
           "status": overall, "reference_set": set_name,
           **({"conversion": conversion} if conversion else {})}
    if analyte.get("goal") and overall != "indeterminate":
        out["goal_status"] = "within_goal" if overall == "normal" else "above_goal"
    if len(candidates) == 1:
        out.update(candidates[0])
    else:
        out["candidates"] = candidates
        if overall == "indeterminate":
            ask = f"; send {' and '.join(needs)} to settle it" if needs else ""
            out["needs"] = needs
            out["message"] = f"The stored ranges disagree{ask}."
        elif needs:
            add_note(f"All {len(candidates)} stored ranges give the same answer "
                     f"(they differ by {', '.join(needs)}).")
    if found["fallback"]:
        out["reference_set_note"] = "paediatric table (adult-labelled row)"
    if notes:
        out["notes"] = notes
    return out


def _fail(error):
    return {"ok": False, "error": error, "status": 400}


def interpret(body, ref):
    """One result or a panel: low, normal, high or a category."""
    if not isinstance(body, dict):
        return _fail("Body must be a JSON object")
    patient, problem = _parse_patient(body)
    if problem:
        return _fail(problem)
    if isinstance(body.get("results"), list):
        items = body["results"]
    elif _present(body.get("analyte")):
        items = [body]
    else:
        return _fail("Send 'results': [{analyte, value, unit}, ...] (up to 40), or analyte, "
                     "value and unit for one result")
    if not items:
        return _fail("'results' must not be empty")
    if len(items) > MAX_PANEL:
        return _fail(f"At most {MAX_PANEL} results per request")

    results = [_interpret_item(ref, patient, item) for item in items]

    def group(status):
        return [
            r["analyte"] if r["analyte"] is not None else r["input"]["analyte"]
            for r in results if r["status"] == status
        ]

    summary = {name: group(name)
               for name in ("low", "high", "normal", "indeterminate", "no_reference")}
    summary["errors"] = group("error")
    low, high = len(summary["low"]), len(summary["high"])
    headline = (f"{len(results)} result{'' if len(results) == 1 else 's'}: {low + high} outside "
                f"range ({low} low, {high} high), {len(summary['normal'])} within range")
    for name, words in (("indeterminate", "indeterminate"),
                        ("no_reference", "without a stored range"),
                        ("errors", "could not be read")):
        if summary[name]:
            headline += f", {len(summary[name])} {words}"
    summary["headline"] = headline + "."

    used = dict.fromkeys(r["reference_set"] for r in results if r.get("reference_set"))
    described = {"age_days": _sig(patient["age_days"]), "age": patient["age_label"],
                 "sex": patient["sex"], "reference_set": patient["set"]}
    if patient["premature"] is not None:
        described["premature"] = patient["premature"]
    return _plain({"ok": True, "data": {
        "patient": described, "count": len(results), "summary": summary, "results": results,
        "notes": list(NOTES),
        "disclaimers": {s: ref["meta"][s] for s in used if ref["meta"].get(s)},
        "source": SOURCE,
    }})


def _public_row(row):
    return _plain({"item_key": row["item_key"], "band_min": row["min"], "band_max": row["max"],
                   "min_inclusive": row["min_inclusive"], "max_inclusive": row["max_inclusive"],
                   "value": row["value"], "unit": row["unit"], "source": row["source"],
                   "notes": row["notes"]})


def lookup(ref, query):
    """The range or ranges that apply to one patient. Returns ok/data/error."""
    patient, problem = _parse_patient(query)
    if problem:
        return _fail(problem)
    analyte, problem = _find_analyte(query.get("analyte"))
    if problem:
        return _fail(problem)
    selectors, problem = _read_selectors(query)
    if problem:
        return _fail(problem)
    found = _resolve_rows(ref, analyte, patient, _selector_values(patient, selectors))
    named = {"analyte": analyte["id"], "label": analyte["label"]}
    described = {"age": patient["age_label"], "sex": patient["sex"]}
    if "none" in found:
        return _plain({"ok": True, "data": {
            **named, "patient": {**described, "reference_set": patient["set"]},
            "status": "no_reference", "message": found["none"], "source": SOURCE,
        }})

    unit = canon_unit(query.get("unit"))
    ranges = []
    for row in found["rows"]:
        shown = _describe(analyte, row)
        if analyte["kind"] == "category":
            label = row["value"].get("text")
            label = row["value"].get("analyte") if label is None else label
            if label is not None:
                shown["category_label"] = label
        if unit:
            row_unit = _row_unit(analyte, row)

            def convert(x, row_unit=row_unit):
                if x is None or row_unit in UNITLESS:
                    return x
                return convert_unit(analyte.get("u"), x, row_unit, unit)

            low, high = convert(row["min"]), convert(row["max"])
            if (row["min"] is not None and low is None) or (
                    row["max"] is not None and high is None):
                other = {"error": "cannot convert to that unit"}
            else:
                other = {"min": None if low is None else _sig(low),
                         "max": None if high is None else _sig(high)}
            shown["range_in_requested_unit"] = {"unit": query["unit"], **other}
        ranges.append(shown)

    notes = []
    if found["fallback"]:
        notes.append("No adult row is stored for this analyte; paediatric-table rows labelled "
                     "for adults or all ages are shown.")
    if found["gap"]:
        notes.append("The age falls between two stored age bands; the nearest band is shown.")
    if any(r.get("age_window_basis") == "label_assumed" for r in ranges):
        notes.append("The age window for some rows comes from their label (assumed: child = 1 "
                     "to <12 years, adolescent = 12 to <18 years).")
    for note_set, key, _when in analyte.get("notes", ()):
        row = _note_row(ref, note_set, key)
        if row and row["value"].get("text"):
            notes.append(row["value"]["text"])

    data = {**named, "patient": {**described, "reference_set": found["set"]},
            "kind": analyte["kind"], "count": len(ranges), "ranges": ranges}
    if found["needs"]:
        data["needs"] = found["needs"]
        data["message"] = (f"Several ranges apply; send {' and '.join(found['needs'])} "
                           "to narrow it.")
    if notes:
        data["notes"] = notes
    data |= {"disclaimer": ref["meta"].get(found["set"]), "source": SOURCE}
    return _plain({"ok": True, "data": data})


def analyte_list(ref, query):
    """The analytes that have stored rows. Returns ok/data/error."""
    wanted = str(query["set"]).lower() if _present(query.get("set")) else None
    if wanted and wanted not in (ADULT, PAED, "pediatric"):
        return _fail("'set' must be adult or paediatric")
    wanted = PAED if wanted == "pediatric" else wanted
    text = _norm(query["q"]) if _present(query.get("q")) else None
    found = []
    for analyte in ANALYTES:
        adult, paed = _rows_for(ref, analyte, ADULT), _rows_for(ref, analyte, PAED)
        every = adult + paed
        usable = [r for r in paed if not r["cord"]]
        count = len(adult) + len(usable)
        available = [name for name, rows in ((ADULT, adult), (PAED, usable)) if rows]
        words = f"{analyte['id']} {analyte['label']} {' '.join(analyte['aliases'])}"
        if not count or (wanted and wanted not in available) or (
                text and text not in _norm(words)):
            continue
        found.append({
            "id": analyte["id"], "label": analyte["label"], "aliases": list(analyte["aliases"]),
            "kind": analyte["kind"], "available_in": available,
            "accepted_units": _accepted_units(analyte, [r for r in every if not r["cord"]]),
            "selectors": [param for dim, param in DIM_PARAM.items() if _distinct(every, dim)],
            "rows": count,
        })
    return {"ok": True, "data": {
        "count": len(found), "analytes": found,
        "selectors": {
            "sex": "male | female",
            "method": "beckman | roche | biorad | abbott (assay platform)",
            "altitude": "inland | sea_level (adult haemoglobin, haematocrit, red cell count)",
            "sample": "arterial | capillary | venous (blood gases)",
            "cvd_risk": "low | moderate | high (cholesterol goals)",
            "diabetes_target": "general | strict | relaxed | gdm (HbA1c target)",
            "elderly": "true | false (homocysteine)",
            "premature": "true | false (newborn ranges)",
        },
        "note": "POST /biochemistry/interpret takes age_years | age_months | age_days, sex, and "
                "results [{analyte, value, unit}]. Ranges are chosen by age (18 or more = adult "
                "set). The unit is required.",
        "source": SOURCE,
    }}


def reference_catalog(ref, query):
    """The sets and their sections, or one section's rows. Returns ok/data/error."""
    wanted = None
    if _present(query.get("set")):
        wanted = str(query["set"]).lower().replace("pediatric", "paediatric", 1)
        if wanted not in (ADULT, PAED):
            return {"ok": False, "error": "'set' must be adult or paediatric"}
    sets = [wanted] if wanted else [ADULT, PAED]
    if _present(query.get("section")):
        section = str(query["section"])
        if not wanted:
            return {"ok": False, "error": "Send 'set' (adult or paediatric) together with 'section'"}
        rows = [r for r in ref["sets"][wanted] if r["topic"] == section]
        if not rows:
            names = ", ".join(dict.fromkeys(r["topic"] for r in ref["sets"][wanted]))
            return {"ok": False, "error": f"Unknown section '{section[:60]}' in the {wanted} set. "
                                          f"Sections: {names}"}
        return {"ok": True, "data": {"set": wanted, "section": section,
                                     "rows": [_public_row(r) for r in rows]}}
    out = {}
    for name in sets:
        rows = ref["sets"][name]
        topics = {}
        for row in rows:
            topics[row["topic"]] = topics.get(row["topic"], 0) + 1
        out[name] = {"condition": CONDITIONS[name], "loaded": bool(rows), "rows": len(rows),
                     "sections": topics, "disclaimer": ref["meta"].get(name)}
    return {"ok": True, "data": {"sets": out, "note": (
        "GET /biochemistry/reference?set=adult|paediatric&section=<name> returns the rows of one "
        "section. Rows live in clinical_reference_values and can be edited in Supabase.")}}
