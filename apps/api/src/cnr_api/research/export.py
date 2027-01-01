"""POST /export/dataset and /export/verify, ported from datasetExport.js. Nothing is stored.

This measures re-identification risk. It does not certify that a dataset is anonymous.
"""

import hashlib
import hmac
import json
import math
import re
import secrets
import unicodedata
from datetime import UTC, date, datetime
from pathlib import Path

from cnr_api.research import export_formats as formats
from cnr_api.research import harmonise as h
from cnr_api.research import jsvalues as js
from cnr_api.research import variables as v

REFERENCE = json.loads((Path(__file__).parent / "export_reference.json").read_text("utf-8"))
SOURCE = REFERENCE["source"]
LIMITS = REFERENCE["limits"]
AGE_BANDS = REFERENCE["age_bands"]
DERIVED_META = REFERENCE["derived_meta"]
DROP_TEXT = REFERENCE["drop_text"]
PROVENANCE_SCHEMA = "chakudya-export-provenance/1"
DICTIONARY_SCHEMA = "chakudya-export-dictionary/1"
TOP_CODE_YEARS = 90
MAX_NAME, MAX_KEPT_TEXT, MAX_KEPT_WORDS = 32, 40, 4

STATA_RESERVED = {
    "_all", "_b", "byte", "_coef", "_cons", "double", "float", "if", "in", "int", "long", "_n",
    "_N", "_pi", "_pred", "_rc", "_skip", "strl", "using", "with", "_weight", "_se", "_id",
}
DIRECT_TOKENS = {
    "name", "names", "firstname", "lastname", "surname", "forename", "fullname", "initials",
    "phone", "telephone", "tel", "mobile", "msisdn", "email", "emails", "address", "street",
    "village", "hamlet", "postcode", "postal", "zip", "zipcode", "gps", "latitude", "longitude",
    "lat", "lon", "lng", "coordinates", "coords", "geolocation", "nid", "ssn", "passport", "mrn",
    "ip", "url", "photo", "image", "signature", "fingerprint", "biometric", "dob", "birthdate",
    "birthday",
}
DIRECT_PHRASE = re.compile(
    r"(^|_)(national_?id|id_?(number|no|num)|identity|medical_?record|hospital_?(number|no)|"
    r"health_?id|next_?of_?kin|home_?address|date_?of_?birth|mother_?name|father_?name|"
    r"caregiver_?name)(_|\Z)")
ID_LIKE = re.compile(r"(^|_)(id|ids|hhid|pid|uid|uuid|guid)(_|\Z)")
FREE_TEXT_TOKENS = {
    "note", "notes", "comment", "comments", "remark", "remarks", "memo", "narrative",
    "description", "details", "text", "specify", "observation", "observations",
}
EMAIL = re.compile(f"[^{js.SPACE}@]+@[^{js.SPACE}@]+\\.[^{js.SPACE}@]+")
PHONE = re.compile(f"\\+?[0-9][0-9{js.SPACE}().-]{{7,}}[0-9]")
URL = re.compile(r"\bhttps?://|\bwww\.", re.IGNORECASE | re.ASCII)
DATEISH = re.compile(r"[0-9]{1,4}[-/.][0-9]{1,2}[-/.][0-9]{1,4}(?:[T ].*)?")

BODY_KEYS = {*h.POOL_SHARED, "records", "studies", "study_id", "dataset", "deidentify", "include",
             "include_columns", "include_qc"} - {"keep"}
HARMONISE_KEYS = (*(k for k in h.POOL_SHARED if k != "keep"), "records", "studies", "study_id")
DEID_KEYS = REFERENCE["deidentify_keys"]
DATASET_KEYS = REFERENCE["dataset_keys"]
FILE_ROLES = ["data", "dictionary", "dictionary_json", "datapackage", "provenance", "r", "python",
              "stata"]
DOMAINS = ["demographic", "anthropometry", "biochemical", "dietary", "clinical", "nfpe", "outcome"]
CENSORED = {"<": "below the stated limit", "<=": "at or below the stated limit",
            ">": "above the stated limit", ">=": "at or above the stated limit"}


class Refused(ValueError):
    pass


def is_number(x):
    return isinstance(x, int | float) and not isinstance(x, bool) and math.isfinite(x)


def clip(value, limit=None):
    return js.trim(js.string(value))[:limit or LIMITS["max_text_length"]]


def missing(value):
    return value is None or (isinstance(value, str) and js.trim(value) == "")


def encoded(text):
    return js.well_formed(text).encode()


def sha256(text):
    return hashlib.sha256(encoded(text)).hexdigest()


def keyed(salt, message):
    return hmac.new(encoded(salt), encoded(message), hashlib.sha256).hexdigest()[:16]


def snake(value):
    text = unicodedata.normalize("NFKD", js.string(value))
    text = re.sub("[\u0300-\u036f]", "", text).lower()
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_") or "col"
    return f"x_{text}" if text[0] in "0123456789" else text


def fit_name(base, used, suffix=""):
    name = snake(base)[:MAX_NAME - len(suffix)].rstrip("_") + suffix
    if name in STATA_RESERVED or re.fullmatch(r"str[0-9]+", name):
        name += "_"
    first, i = name, 2
    while name in used:
        name, i = f"{first[:MAX_NAME - len(str(i)) - 1]}_{i}", i + 1
    used.add(name)
    return name


def identifier_reason(column):
    name = snake(column)
    tokens = name.split("_")
    if DIRECT_TOKENS.intersection(tokens) or DIRECT_PHRASE.search(name):
        return "direct_identifier"
    if ID_LIKE.search(name):
        return "looks_like_identifier"
    return "free_text_column" if FREE_TEXT_TOKENS.intersection(tokens) else None


def vet_kept(raw):
    """(type, values, None) for a column that may be copied through, else (None, None, reason)."""
    present = [x for x in raw if not missing(x)]
    if any(isinstance(x, dict | list) for x in present):
        return None, None, "not_a_single_value"
    if present and all(isinstance(x, bool) for x in present):
        return "boolean", [None if missing(x) else int(bool(x)) for x in raw], None
    if present and all(is_number(x) for x in present):
        whole = all(float(x).is_integer() for x in present)
        if whole and any(abs(x) >= 1e8 for x in present):
            return None, None, "long_number_looks_like_identifier"
        return ("integer" if whole else "number"), [None if missing(x) else x for x in raw], None
    texts = [None if missing(x) else js.trim(js.string(x)) for x in raw]
    s = [x for x in texts if x is not None]
    words = re.compile(f"[{js.SPACE}]+")
    if any(len(x) > MAX_KEPT_TEXT or len(words.split(x)) > MAX_KEPT_WORDS for x in s):
        return None, None, "free_text"
    if any(DATEISH.fullmatch(x) for x in s):  # before the phone pattern, which matches dates too
        return None, None, "contains_dates"
    if any(EMAIL.search(x) or URL.search(x) or PHONE.search(x) for x in s):
        return None, None, "contains_identifier_pattern"
    if len(s) >= 5 and len(set(s)) == len(s):
        return None, None, "unique_per_record"
    return "string", texts, None


def age_band(months):
    for limit, label in ((6, "<6m"), (12, "6-11m"), (24, "12-23m"), (60, "24-59m")):
        if months < limit:
            return label
    years = math.floor(months / 12)
    for limit, label in ((10, "5-9y"), (15, "10-14y"), (20, "15-19y")):
        if years < limit:
            return label
    if years >= TOP_CODE_YEARS:
        return "90+y"
    return f"{years // 10 * 10}-{years // 10 * 10 + 9}y"


def completed_months(start, end):
    y1, m1, d1 = (int(x) for x in start.split("-"))
    y2, m2, d2 = (int(x) for x in end.split("-"))
    return (y2 - y1) * 12 + (m2 - m1) - (d2 < d1)


def _strings(value, name, limit=None):
    limit = limit or LIMITS["max_list_items"]
    if not (isinstance(value, list) and len(value) <= limit
            and all(isinstance(x, str) and js.trim(x) for x in value)):
        raise Refused(f"'{name}' must be an array of up to {limit} non-empty texts.")


def _dataset(body):
    if "dataset" not in body:
        return {"id": "chakudya-dataset"}
    d = body["dataset"]
    if not isinstance(d, dict):
        raise Refused("'dataset' must be an object.")
    for k in d:
        if k not in DATASET_KEYS:
            raise Refused(f"dataset.{k} is not a known field. Known: {', '.join(DATASET_KEYS)}.")
    for k in ("id", "title", "licence", "version", "contact", "funding", "ethics_approval",
              "access_conditions"):
        if k in d and not (isinstance(d[k], str) and js.trim(d[k])):
            raise Refused(f"dataset.{k} must be a non-empty text.")
    if "description" in d and not isinstance(d["description"], str):
        raise Refused("dataset.description must be text.")
    for k in ("creators", "keywords"):
        if k in d:
            _strings(d[k], f"dataset.{k}")
    out = {k: clip(d[k]) for k in ("title", "licence", "version", "contact", "funding",
                                   "ethics_approval", "access_conditions") if k in d}
    if "description" in d:
        out["description"] = clip(d["description"], LIMITS["max_description_length"])
    if "creators" in d:
        out["creators"] = [clip(x) for x in d["creators"]]
    if "keywords" in d:
        out["keywords"] = [clip(x, 60) for x in d["keywords"]]
    out["id"] = snake(d["id"]).replace("_", "-")[:40] if "id" in d else "chakudya-dataset"
    return out


def _deidentify(body):
    d = body.get("deidentify", {})
    if not isinstance(d, dict):
        raise Refused("'deidentify' must be an object.")
    for k in d:
        if k not in DEID_KEYS:
            raise Refused(f"deidentify.{k} is not a known option. Known: {', '.join(DEID_KEYS)}.")
    for key, allowed in (("ids", ("pseudonymise", "drop")), ("dates", ("relative", "year", "drop")),
                         ("age", ("months", "years", "band", "exact", "drop")),
                         ("on_violation", ("report", "suppress"))):
        if key in d and d[key] not in allowed:
            raise Refused(f"'deidentify.{key}' must be one of: {', '.join(allowed)}")
    for key, limit in (("quasi_identifiers", "max_quasi_identifiers"),
                       ("pseudonymise_columns", "max_pseudonymise_columns")):
        if key in d:
            _strings(d[key], f"deidentify.{key}", LIMITS[limit])
    low, high = LIMITS["k_min"], LIMITS["k_max"]
    if "k" in d and not (is_number(d["k"]) and float(d["k"]).is_integer() and low <= d["k"] <= high):
        raise Refused(f"'deidentify.k' must be a whole number from {low} to {high}.")
    if "salt" in d and not (isinstance(d["salt"], str) and 16 <= len(d["salt"]) <= 200):
        raise Refused("'deidentify.salt' must be a text of 16 to 200 characters. It is a secret: "
                      "keep it, and it is never returned or stored.")
    if "id_column" in d and not (isinstance(d["id_column"], str) and js.trim(d["id_column"])):
        raise Refused("'deidentify.id_column' must be the name of a column.")
    return {
        "ids": d.get("ids", "pseudonymise"), "id_column": d.get("id_column"),
        "salt": d.get("salt"), "dates": d.get("dates", "relative"),
        "age": d.get("age", "years" if body.get("population") == "adult" else "months"),
        "k": int(d.get("k", LIMITS["k_default"])),
        "on_violation": d.get("on_violation", "report"),
        "quasi_identifiers": d.get("quasi_identifiers", []),
        "pseudonymise_columns": d.get("pseudonymise_columns", [])}


# ── k-anonymity ─────────────────────────────────────────────────────────────
# A row with every quasi-identifier empty carries nothing identifying and counts as protected.

def _classes(qis, n):
    keys = ["\u0001".join("\u2205" if q["values"][i] is None else js.string(q["values"][i])
                          for q in qis) for i in range(n)]
    sizes = {}
    for key in keys:
        sizes[key] = sizes.get(key, 0) + 1
    return keys, sizes


def _risk(qis, n, k):
    if not qis or not n:
        return None
    keys, sizes = _classes(qis, n)
    found = [sizes[keys[i]] for i in range(n) if any(q["values"][i] is not None for q in qis)]
    below, assessed = sum(s < k for s in found), len(found)
    return {"records_assessed": assessed, "min_class_size": min(found) if found else None,
            "records_below_k": below, "unique_records": sum(s == 1 for s in found),
            "percent_below_k": math.floor(below / assessed * 1000 + 0.5) / 10 if assessed else 0}


def _suppress(qis, n, k):
    """Blanks the most distinctive quasi-identifier first, only in groups smaller than k."""
    order = sorted(range(len(qis)),
                   key=lambda i: -len({x for x in qis[i]["values"] if x is not None}))
    cells = {q["name"]: 0 for q in qis}
    for i in order:
        keys, sizes = _classes(qis, n)
        for row in range(n):
            if all(q["values"][row] is None for q in qis):
                continue
            if sizes[keys[row]] < k and qis[i]["values"][row] is not None:
                qis[i]["values"][row] = None
                cells[qis[i]["name"]] += 1
    return cells


def _describe(numbers):
    if not numbers:
        return {}
    n, mean = len(numbers), sum(numbers) / len(numbers)
    sd = math.sqrt(sum((x - mean) ** 2 for x in numbers) / (n - 1)) if n > 1 else None

    def sig(x):
        return v.sig(x) if math.isfinite(x) else x

    return {"min": sig(min(numbers)), "max": sig(max(numbers)), "mean": sig(mean),
            "sd": None if sd is None else sig(sd)}


def _meta(name):
    found = v.VARIABLES.get(name) or v.lookup(name)
    if found:
        return {**found, "unit": v.show(found["canonical"]) if found.get("canonical") else None,
                "kind": "number" if found["kind"] == "quantity" else found["kind"]}
    derived = DERIVED_META.get(name)
    if not derived:
        return None
    levels = derived.get("levels")
    return {**derived, "unit": derived.get("unit"),
            "options": [{"code": c, "display": c} for c in levels] if levels else None}


# ── columns ─────────────────────────────────────────────────────────────────

def _cell(row, name):
    found = row["out"]["standardised"].get(name)
    return found if found is not None else row["out"]["derived"].get(name)


def _derived(rows, name):
    return any(name in r["out"]["derived"] and name not in r["out"]["standardised"] for r in rows)


def _age_column(rows, mode, used):
    cells = [_cell(r, "age-years") for r in rows]
    if mode == "drop" or not any(c and is_number(c.get("value")) for c in cells):
        return None, 0
    values, top_coded = [], 0
    for row, cell in zip(rows, cells, strict=True):
        if not cell or not is_number(cell.get("value")):
            values.append(None)
            continue
        standard = row["out"]["standardised"]
        origin = (row["out"]["derived"].get("age-years") or {}).get("derived_from")
        years = cell["value"]
        if (origin and origin[0] == "date-of-birth" and standard.get("date-of-birth")
                and standard.get(origin[1])):
            months = completed_months(standard["date-of-birth"]["value"],
                                      standard[origin[1]]["value"])
        else:
            months = math.floor(years * 12 + 0.05)
        top = years >= TOP_CODE_YEARS or months >= TOP_CODE_YEARS * 12
        top_coded += top
        if mode == "months":
            values.append(TOP_CODE_YEARS * 12 if top else months)
        elif mode == "years":
            values.append(TOP_CODE_YEARS if top else months // 12)
        elif mode == "band":
            values.append(age_band(TOP_CODE_YEARS * 12 if top else months))
        else:
            values.append(TOP_CODE_YEARS if top else math.floor(years * 100 + 0.5) / 100)
    spec = dict(REFERENCE["age_columns"][mode])
    spec["name"] = fit_name(spec["name"], used)
    spec |= {"role": "demographic", "variable": "age-years",
             "derived": _derived(rows, "age-years")}
    if mode == "exact":
        spec["plausible_range"] = {"min": 0, "max": 120}
    spec["notes"] = (
        "bands: <6m, 6-11m, 12-23m, 24-59m, 5-9y, 10-14y, 15-19y, then 10-year bands to 80-89y, "
        "90+y" if mode == "band" else
        "Where the age was worked out from a date of birth, months are completed calendar months "
        "between the dates.")
    return {"spec": spec, "values": values}, top_coded


def _series(rows, names, age, used, cols):
    inserted = False
    for name in names:
        meta = _meta(name)
        cells = [_cell(r, name) for r in rows]
        live = [c for c in cells if c and c.get("value") is not None]
        kind = meta and meta.get("kind")
        if not kind:
            if all(is_number(c["value"]) for c in live):
                kind = "number"
            elif all(isinstance(c["value"], bool) for c in live):
                kind = "boolean"
            else:
                kind = "category"
        export_name = fit_name(name, used)
        unit = None
        if kind in ("number", "integer"):
            unit = next((c["unit"] for c in live if c.get("unit")), None) or (
                meta and meta.get("unit"))
        domain = meta.get("domain") if meta else None
        role = domain if domain in ("demographic", "outcome") else (
            "derived" if _derived(rows, name) else "measurement")
        spec = {"name": export_name, "label": (meta or {}).get("label") or name, "type": kind,
                "role": role, "variable": name, "domain": domain or "derived",
                "derived": _derived(rows, name)}
        for key in ("loinc", "ncp_domain"):
            if meta and meta.get(key) is not None:
                spec[key] = meta[key]
        if unit:
            spec["unit"] = unit
        if kind == "number" and meta and is_number(meta.get("min")) and is_number(meta.get("max")):
            if unit == meta.get("unit"):
                spec["plausible_range"] = {"min": meta["min"], "max": meta["max"]}
            else:
                spec["notes"] = (f"Plausibility limits are defined in {meta.get('unit')}, not in "
                                 f"{unit}.")
        if meta and meta.get("rule"):
            spec["notes"] = " ".join(x for x in (spec.get("notes"), meta["rule"]) if x)
        if kind == "boolean":
            values = [int(c["value"]) if c and isinstance(c.get("value"), bool) else None
                      for c in cells]
        elif kind == "category":
            values = [js.string(c["value"]) if c and c.get("value") is not None else None
                      for c in cells]
            seen = list(dict.fromkeys(x for x in values if x is not None))
            options = (meta or {}).get("options") or []
            spec["levels"] = [{"code": o["code"], "label": o["display"]} for o in options] or [
                {"code": c, "label": c} for c in sorted(seen)]
            codes = {x["code"] for x in spec["levels"]}
            spec["levels"] += [{"code": s, "label": s} for s in seen if s not in codes]
        else:
            values = [c["value"] if c and is_number(c.get("value")) else None for c in cells]
        cols.append({"spec": spec, "values": values})
        if name == "sex" and age and not inserted:
            cols.append(age)
            inserted = True
        if kind in ("number", "integer"):
            censored = [(c or {}).get("censored") or None for c in cells]
            if any(censored):
                cols.append({"spec": {
                    "name": fit_name(name, used, "_cens"),
                    "label": f"Censoring of {(meta or {}).get('label') or name} (the value is the "
                             "stated limit)",
                    "type": "category", "role": "qc",
                    "levels": [{"code": k, "label": x} for k, x in CENSORED.items()
                               if k in censored],
                    "companion_of": export_name}, "values": censored})
    if age and not inserted:
        cols.append(age)


def _dates(rows, person, names, mode, used, cols):
    done, base = [], {}
    if not names:
        return done
    for i, row in enumerate(rows):
        for name in names:
            cell = row["out"]["standardised"].get(name)
            if name != "date-of-birth" and cell and cell.get("value"):
                day = date.fromisoformat(cell["value"]).toordinal()
                base[person[i]] = min(base.get(person[i], day), day)
    for name in names:
        if name == "date-of-birth":
            done.append({"variable": name, "action": "removed", "reason":
                         "an exact date of birth is a direct identifier; age is exported instead"})
            continue
        if mode == "drop":
            done.append({"variable": name, "action": "removed",
                         "reason": "deidentify.dates is 'drop'"})
            continue
        label, stem = _meta(name)["label"], re.sub(r"-date\Z", "", name)
        if mode == "year":
            spec = {"name": fit_name(stem, used, "_year"), "label": f"{label} (year only)",
                    "type": "integer", "unit": "calendar year"}
        else:
            spec = {"name": fit_name(stem, used, "_day"),
                    "label": f"{label} (days from the participant's baseline)", "type": "integer",
                    "unit": "days from baseline", "notes":
                    "Baseline (day 0) is the participant's earliest date in this export. Negative "
                    "values are before it."}
        values = []
        for i, row in enumerate(rows):
            value = (row["out"]["standardised"].get(name) or {}).get("value")
            if not value:
                values.append(None)
            elif mode == "year":
                values.append(int(value[:4]))
            else:
                values.append(date.fromisoformat(value).toordinal() - base[person[i]])
        if any(x is not None for x in values):
            spec |= {"role": "timeline", "variable": name, "domain": "timeline"}
            cols.append({"spec": spec, "values": values})
            done.append({"variable": name, "column": spec["name"], "action":
                         "reduced_to_year" if mode == "year" else "made_relative"})
            done[-1] = {k: done[-1][k] for k in ("variable", "action", "column")}
    return done


def _quasi(cols, age, kept, wanted):
    names = set()
    sex = next((c for c in cols if c["spec"].get("variable") == "sex"), None)
    if sex:
        names.add(sex["spec"]["name"])
    if age:
        names.add(age["spec"]["name"])
    for q in wanted:
        flat, variable = snake(q), (v.lookup(q) or {}).get("name")
        target = next((c for c in cols if c["spec"]["name"] == flat), None)
        target = target or (age if flat == "age" else None)
        target = target or next((c for c in cols if c["spec"].get("variable")
                                 and c["spec"].get("variable") == variable), None)
        if not target:
            exported = next((k["name"] for k in kept if k["column"] == q), None)
            target = next((c for c in cols if c["spec"]["name"] == exported), None)
        if not target:
            raise Refused(f"deidentify.quasi_identifiers: '{clip(q, 60)}' is not a column in the "
                          f"export. Exported columns: "
                          f"{', '.join(c['spec']['name'] for c in cols)}.")
        names.add(target["spec"]["name"])
    return [{"name": c["spec"]["name"], "values": c["values"]}
            for c in cols if c["spec"]["name"] in names]


# ── main ────────────────────────────────────────────────────────────────────

def _options(body):
    if not isinstance(body, dict):
        raise Refused("Send a JSON object with a 'records' array (or 'studies').")
    for k in body:
        if k not in BODY_KEYS:
            hint = ("Use 'include_columns' to copy columns through." if k == "keep"
                    else "See GET /export/reference.")
            raise Refused(f"'{clip(k, 60)}' is not a known field. {hint}")
    dataset, opt = _dataset(body), _deidentify(body)
    include = body.get("include", FILE_ROLES)
    if not isinstance(include, list) or any(r not in FILE_ROLES for r in include):
        raise Refused(f"'include' must be an array of: {', '.join(FILE_ROLES)}.")
    if "include_qc" in body and not isinstance(body["include_qc"], bool):
        raise Refused("'include_qc' must be true or false.")
    wanted = body.get("include_columns", [])
    limit = LIMITS["max_include_columns"]
    if not (isinstance(wanted, list) and len(wanted) <= limit
            and all(isinstance(c, str) and c for c in wanted)):
        raise Refused(f"'include_columns' must be an array of up to {limit} column names.")
    targets = body.get("target_units")
    if isinstance(targets, dict) and any(
            (v.lookup(k) or {}).get("name") == "age-years" for k in targets):
        raise Refused("target_units cannot set the unit of age: use deidentify.age (months, years, "
                      "band or exact).")
    return dataset, opt, {"data", *include}, wanted


def export_dataset(body, terms=None, terms_error=None, api_version=None, now=None):
    dataset, opt, roles, wanted = _options(body)

    # The raw records, grouped by study, for the identifier column and the columns copied through.
    if isinstance(body.get("studies"), list):
        raw_groups = [s.get("records") if isinstance(s, dict) else None for s in body["studies"]]
    else:
        raw_groups = [body.get("records")]
    raw_flat = [r for g in raw_groups if isinstance(g, list) for r in g]

    def present(column):
        return any(isinstance(r, dict) and column in r for r in raw_flat)

    id_column = opt["id_column"]
    if id_column is not None and not present(id_column):
        raise Refused(f"deidentify.id_column '{clip(id_column, 60)}' is not a column in the "
                      "records.")
    dropped, keep, pseudo_cols = [], [], []
    for c in opt["pseudonymise_columns"]:
        if not present(c):
            raise Refused(f"deidentify.pseudonymise_columns: '{clip(c, 60)}' is not a column in "
                          "the records.")
        pseudo_cols.append(c)
    for c in wanted:
        if c in pseudo_cols:  # listed in both: the pseudonym wins, the raw value is never copied
            continue
        reason = ("not_in_records" if not present(c) else
                  "is_id_column" if c == id_column else identifier_reason(c))
        if reason:
            dropped.append({"column": c, "reason": reason})
        else:
            keep.append(c)

    sent = {k: body[k] for k in HARMONISE_KEYS if k in body} | {"keep": keep[:20]}
    hd = h.harmonise(sent, terms, terms_error)
    pooled = "studies" in hd
    if pooled:
        groups = [{"study": d["study_id"], "d": d, "raw": raw_groups[i]}
                  for i, d in enumerate(hd["studies"])]
    else:
        groups = [{"study": hd.get("study_id"), "d": hd, "raw": raw_groups[0]}]
    rows = [{"study": g["study"], "out": out, "raw": g["raw"][out["index"]]}
            for g in groups for out in g["d"]["records"]]
    n = len(rows)
    warnings = [w for w in hd.get("warnings", [])
                if not re.search(r"column\(s\) were not recognised", w)]

    # Identifier pseudonyms
    salt_given = opt["salt"] is not None
    salt = opt["salt"] if salt_given else secrets.token_hex(32)

    def raw_id(row):
        value = row["raw"].get(id_column) if id_column is not None else row["out"].get("id")
        return None if missing(value) else js.trim(js.string(value))

    scoped = [None] * n
    if opt["ids"] == "pseudonymise":
        for i, row in enumerate(rows):
            value = raw_id(row)
            if value is not None:
                scoped[i] = f"{row['study'] or ''}\u0000{value}"
    pid = [None if s is None else "P" + keyed(salt, f"id\u0000{s}") for s in scoped]
    has_id = any(pid)
    if opt["ids"] == "pseudonymise" and not has_id:
        warnings.append(REFERENCE["no_id_warning"])
    participants = len({p for p in pid if p})
    if participants != len({s for s in scoped if s is not None}):
        raise Refused("Two different identifiers produced the same pseudonym. This should not "
                      "happen; retry with a different salt.")
    person = [f"{r['study'] or ''}\u0000{pid[i]}" if pid[i] else f"row\u0000{i}"
              for i, r in enumerate(rows)]

    # Columns
    used, cols = set(), []
    if has_id:
        cols.append({"spec": {
            "name": fit_name("participant_id", used),
            "label": "Participant pseudonym (keyed hash of the original identifier)",
            "type": "string", "role": "identifier",
            "notes": "HMAC-SHA-256 of the original identifier, first 16 hex characters, prefixed "
                     "P. Repeated visits of one participant share the pseudonym."}, "values": pid})
    if pooled:
        cols.append({"spec": {"name": fit_name("study_id", used), "label": "Study",
                              "type": "string", "role": "study"},
                     "values": [r["study"] for r in rows]})
    names = {k for r in rows for k in (*r["out"]["standardised"], *r["out"]["derived"])}
    date_names = [k for k in sorted(names) if (_meta(k) or {}).get("kind") == "date"]

    def rank(name):
        domain = (_meta(name) or {}).get("domain")
        return (DOMAINS.index(domain) if domain in DOMAINS else len(DOMAINS)), name

    series = sorted((k for k in names if k not in date_names and k != "age-years"), key=rank)
    age, top_coded = _age_column(rows, opt["age"], used)
    _series(rows, series, age, used, cols)
    date_changes = _dates(rows, person, date_names, opt["dates"], used, cols)

    if any("diagnoses" in r["out"] for r in rows):
        cols.append({"spec": {
            "name": fit_name("diagnosis_concepts", used),
            "label": "Nutrition-related diagnosis concepts (separated by ;). Free text is not "
                     "exported.",
            "type": "string", "role": "diagnosis", "variable": "diagnosis", "domain": "diagnosis"},
            "values": [";".join(sorted(r["out"].get("diagnosis_concepts") or [])) or None
                       for r in rows]})

    # Columns copied through, and pseudonymised columns
    kept, guarded = [], 0
    exported = {c["column"] for g in groups for c in g["d"]["columns"] if c.get("variable")}
    for c in keep:
        if c in exported:
            dropped.append({"column": c, "reason": "exported_as_variable"})
            continue
        kind, values, reason = vet_kept([r["raw"].get(c) for r in rows])
        if reason:
            dropped.append({"column": c, "reason": reason})
            continue
        if kind == "string":  # so a spreadsheet does not run the text as a formula
            risky = [s is not None and bool(re.match(r"[=+@]|-[^0-9.]", s)) for s in values]
            guarded += sum(risky)
            values = [f"'{s}" if r else s for s, r in zip(values, risky, strict=True)]
        spec = {"name": fit_name(c, used), "label": f"{clip(c, 80)} (copied through from the input)",
                "type": kind, "role": "kept",
                "notes": "Copied through unchanged after checks for identifiers and free text. Not "
                         "standardised."}
        kept.append({"column": c, "name": spec["name"]})
        cols.append({"spec": spec, "values": values})
    for c in pseudo_cols:
        values = [None if missing(r["raw"].get(c)) else
                  "H" + keyed(salt, f"col\u0000{c}\u0000{js.trim(js.string(r['raw'][c]))}")
                  for r in rows]
        spec = {"name": fit_name(c, used), "label": f"{clip(c, 80)} (pseudonym)", "type": "string",
                "role": "pseudonym",
                "notes": "HMAC-SHA-256 of the original value, first 16 hex characters, prefixed H. "
                         "Equal values give equal pseudonyms."}
        kept.append({"column": c, "name": spec["name"], "pseudonymised": True})
        cols.append({"spec": spec, "values": values})

    if body.get("include_qc") is not False:
        flags = []
        for r in rows:
            codes = {f"{snake(f.get('variable') or f.get('column') or 'record')}:{f['code']}"
                     for f in r["out"].get("flags", []) if f.get("severity") != "info"}
            flags.append(";".join(sorted(codes)) or None)
        if any(flags):
            cols.append({"spec": {
                "name": fit_name("qc_flags", used),
                "label": "Quality flags raised while standardising this row (variable:code, "
                         "separated by ;)",
                "type": "string", "role": "qc",
                "notes": "Flagged values are kept, not altered, unless implausible='null' was set. "
                         "Codes only; see GET /research/reference."}, "values": flags})

    # k-anonymity
    k = opt["k"]
    qis = _quasi(cols, age, kept, opt["quasi_identifiers"])
    before, suppressed, status = _risk(qis, n, k), None, "not_assessed"
    if before:
        if not before["records_below_k"]:
            status = "meets_k"
        elif opt["on_violation"] == "suppress":
            suppressed, status = _suppress(qis, n, k), "suppressed_to_meet_k"
        else:
            status = "below_k_reported"
    after = _risk(qis, n, k) if before else None
    qi_names = [q["name"] for q in qis]
    if status == "below_k_reported":
        warnings.append(
            f"{before['records_below_k']} of {before['records_assessed']} records are in a group "
            f"smaller than k={k} on {', '.join(qi_names)} (smallest group "
            f"{before['min_class_size']}). Nothing was changed. To reduce the risk: use "
            "deidentify.age 'band' or 'years', drop or coarsen the quasi-identifiers, or set "
            "deidentify.on_violation to 'suppress'.")
    if status == "suppressed_to_meet_k":
        detail = ", ".join(f"{name}: {x}" for name, x in suppressed.items() if x)
        warnings.append(f"To reach k={k}, {sum(suppressed.values())} quasi-identifier value(s) "
                        f"were removed ({detail}). They are empty in the data.")
    if not before:
        warnings.append("No quasi-identifiers were available (sex and age are both absent or "
                        "dropped), so re-identification risk was not assessed.")
    if n < k:
        warnings.append(f"The export has {n} record(s), fewer than k={k}. A dataset this small "
                        "cannot be made k-anonymous.")
    rare = []
    for c in cols:
        spec = c["spec"]
        if spec["type"] in ("category", "boolean") and spec["role"] != "qc":
            counts = {}
            for value in c["values"]:
                if value is not None:
                    counts[value] = counts.get(value, 0) + 1
            rare += [{"column": spec["name"], "level": js.string(x), "count": count}
                     for x, count in counts.items() if count < k]
    if rare:
        warnings.append(f"{len(rare)} category level(s) have fewer than {k} records (see "
                        "disclosure_risk.rare_categories). Rare values can identify people; "
                        "consider merging them.")
    if "date-of-birth" in date_names:
        warnings.append("date-of-birth was removed; age is exported instead.")

    # Dictionary
    for c in cols:
        spec, live = c["spec"], [x for x in c["values"] if x is not None]
        spec |= {"n_valid": len(live), "n_missing": n - len(live)}
        if spec["type"] in ("number", "integer"):
            spec |= _describe([x for x in live if is_number(x)])
    specs = [c["spec"] for c in cols]

    # Files
    data_rows = [[c["values"][i] for c in cols] for i in range(n)]
    prefix = dataset["id"].replace("-", "_")
    data_name = f"{prefix}_data.csv"
    data_text = js.well_formed(formats.to_csv([s["name"] for s in specs], data_rows))
    data_hash = sha256(data_text)
    generated = now or datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    export_id = f"exp_{sha256(f'{data_hash}|{generated}')[:16]}"
    files = []

    def add(role, name, media, text):
        text = js.well_formed(text)
        files.append({"name": name, "role": role, "media_type": media, "bytes": len(text.encode()),
                      "sha256": sha256(text), "content": text})

    def add_json(role, name, value):
        add(role, name, "application/json", js.dumps(value, 2) + "\n")

    add("data", data_name, "text/csv", data_text)
    common = (data_name, specs, dataset.get("title"), export_id, data_hash)
    if "dictionary" in roles:
        add("dictionary", f"{prefix}_dictionary.csv", "text/csv", formats.dictionary_csv(specs))
    if "dictionary_json" in roles:
        add_json("dictionary_json", f"{prefix}_dictionary.json", {
            "schema": DICTIONARY_SCHEMA, "dataset_id": dataset["id"], "export_id": export_id,
            "missing_value": "(empty field)", "boolean_coding": {"0": "No", "1": "Yes"},
            "columns": specs})
    for role, suffix, media, script in (("r", "R", "text/x-r-source", formats.r_script),
                                        ("python", "py", "text/x-python", formats.python_script),
                                        ("stata", "do", "text/plain", formats.stata_script)):
        if role in roles:
            add(role, f"{prefix}_load.{suffix}", media, script(*common))
    if "datapackage" in roles:
        add_json("datapackage", "datapackage.json", formats.data_package(
            dataset, data_name, files[0]["bytes"], data_hash, specs, REFERENCE["package_sources"]))

    # Provenance
    if isinstance(body.get("studies"), list):
        given = [{key: s[key] for key in ("study_id", "records") if key in s}
                 for s in body["studies"]]
    else:
        given = body["records"]
    summary = hd["summary"]
    identifier = {"step": "identifier", "mode": opt["ids"]}
    if has_id:
        identifier |= {
            "method": "HMAC-SHA-256 keyed with a secret salt; first 16 hex characters, prefixed P",
            "salt": REFERENCE["salt_given" if salt_given else "salt_random"],
            "distinct_participants": participants}
    if pseudo_cols:
        identifier["pseudonymised_columns"] = [snake(c) for c in pseudo_cols]
    anonymity = {"step": "k_anonymity", "k": k, "quasi_identifiers": qi_names,
                 "on_violation": opt["on_violation"], "status": status, "before": before}
    if status == "suppressed_to_meet_k":
        anonymity |= {"after": after, "suppressed_values": suppressed}
    transformations = [
        {"step": "standardise", "engine": "research engine (src/researchEngine.js)",
         "unit_system": summary.get("unit_system") or "conventional",
         "values_converted": summary.get("values_converted") or 0,
         "out_of_range_values": summary.get("out_of_range_values") or 0,
         "invalid_values": summary.get("invalid_values") or 0,
         "implausible": body.get("implausible") or "flag",
         "missing_codes": body.get("missing_codes") or []},
        identifier,
        {"step": "dates", "mode": opt["dates"], "variables": date_changes},
        {"step": "age", "mode": opt["age"], "top_coded_at_years": TOP_CODE_YEARS,
         "top_coded_records": top_coded},
        anonymity]
    mapped = [({"study": g["study"]} if pooled else {})
              | {"column": c["column"], "variable": c["variable"], "matched_by": c["matched_by"]}
              for g in groups for c in g["d"]["columns"] if c.get("variable")]
    handled = {*keep, *pseudo_cols, id_column}
    unmapped = [{"column": c["column"],
                 "reason": identifier_reason(c["column"]) or "not_a_registered_variable"}
                for g in groups for c in g["d"]["columns"]
                if c.get("role") == "unmapped" and c["column"] not in handled]
    first = {}
    for d in (*dropped, *unmapped):
        first.setdefault(d["column"], d)
    all_dropped = list(first.values())
    if all_dropped:
        warnings.append(
            f"{len(all_dropped)} input column(s) were not exported: "
            f"{', '.join(d['column'] for d in all_dropped)}. See columns_dropped for why. Add a "
            "column to include_columns to copy it through once it passes the checks.")
    output = {"rows": n, "columns": len(specs), "missing_value": "(empty field)",
              "encoding": "UTF-8", "line_ending": "LF"}
    if guarded:
        output["csv_formula_guard"] = (
            f"{guarded} text value(s) starting with = + - or @ were prefixed with ' so "
            "spreadsheets do not run them as formulas")
    study = {"study_id": hd["study_id"]} if hd.get("study_id") else {}
    provided = {"records": n}
    if pooled:
        provided["studies"] = [{"study_id": g["study"], "records": len(g["d"]["records"])}
                               for g in groups]
    provided |= {"columns_mapped": mapped,
                 "sha256_canonical_json": sha256(js.dumps(given, sort=True)),
                 "hash_method": REFERENCE["hash_method"]}
    provenance = {
        "schema": PROVENANCE_SCHEMA,
        "export": {"id": export_id, "generated_at": generated,
                   "engine": "Chakudya Research Dataset Export Engine", "api_version": api_version},
        "dataset": dataset | study, "input": provided, "transformations": transformations,
        "columns_dropped": all_dropped, "columns_kept": kept, "output": output,
        "sources": [{"name": "variable registry and standardisation", "reference": v.SOURCE}],
        "limitations": REFERENCE["limitations"],
        "files": [{key: f[key] for key in ("name", "role", "bytes", "sha256")} for f in files],
        "verify": REFERENCE["verify_hint"]}
    if "provenance" in roles:
        add_json("provenance", f"{prefix}_provenance.json", provenance)

    totals = {"records": n, "columns": len(specs)}
    if pooled:
        totals["studies"] = len(groups)
    if participants:
        totals["participants"] = participants
    totals |= {"columns_dropped": len(all_dropped), "files": len(files), "k_anonymity": status}
    risk = {"status": status, "k": k, "quasi_identifiers": qi_names, "before": before}
    if status == "suppressed_to_meet_k":
        risk |= {"after": after, "suppressed_values": suppressed}
    risk |= {"rare_categories": rare, "note":
             "Measured on the listed quasi-identifiers only. Not a guarantee of anonymity."}
    return {"export_id": export_id, "dataset_id": dataset["id"], "summary": totals,
            "disclosure_risk": risk,
            "columns_dropped": [d | {"why": DROP_TEXT.get(d["reason"], d["reason"])}
                                for d in all_dropped],
            "warnings": warnings, "files": files, "notes": REFERENCE["notes"], "source": SOURCE}


def verify(body):
    if not isinstance(body, dict):
        raise Refused("Send {files: [{name, content}], provenance?}.")
    files, most = body.get("files"), LIMITS["max_verify_files"]
    if not isinstance(files, list) or not 1 <= len(files) <= most:
        raise Refused(f"'files' must hold 1 to {most} items of {{name, content}}.")
    total = 0
    for i, f in enumerate(files):
        if not (isinstance(f, dict) and isinstance(f.get("name"), str) and f["name"]
                and isinstance(f.get("content"), str)):
            raise Refused(f"files[{i}] must be {{name, content}} with the file's text.")
        total += len(encoded(f["content"]))
    if total > LIMITS["max_verify_bytes"]:
        raise Refused(f"The files are {total} bytes together; the limit is "
                      f"{LIMITS['max_verify_bytes']}.")

    def read(text, refusal):
        try:
            return json.loads(text)
        except (ValueError, RecursionError):
            raise Refused(refusal) from None

    prov = body.get("provenance")
    if isinstance(prov, str):
        prov = read(prov, "'provenance' is not valid JSON.")
    if "provenance" not in body:
        found = next((f for f in files
                      if re.search(r"_provenance\.json\Z", f["name"], re.IGNORECASE)), None)
        if not found:
            raise Refused("Send the provenance file as 'provenance', or include a file named "
                          "*_provenance.json in 'files'.")
        prov = read(found["content"], f"{clip(found['name'], 80)} is not valid JSON.")
    if not (isinstance(prov, dict) and prov.get("schema") == PROVENANCE_SCHEMA
            and isinstance(prov.get("files"), list)):
        raise Refused(f"That is not a {PROVENANCE_SCHEMA} file.")
    by_name = {f["name"]: f for f in files}
    results = []
    for e in prov["files"]:
        if not (isinstance(e, dict) and isinstance(e.get("name"), str)
                and isinstance(e.get("sha256"), str)):
            continue
        f = by_name.get(e["name"])
        if not f:
            results.append({"name": e["name"], "status": "missing"})
            continue
        actual = sha256(f["content"])
        result = {"name": e["name"], "status": "match" if actual == e["sha256"] else "mismatch",
                  "expected_sha256": e["sha256"], "actual_sha256": actual}
        if is_number(e.get("bytes")):
            result |= {"expected_bytes": e["bytes"], "actual_bytes": len(encoded(f["content"]))}
        results.append(result)
    listed = [e.get("name") for e in prov["files"] if isinstance(e, dict)]
    results += [{"name": f["name"], "status": "not_listed"} for f in files
                if f["name"] not in listed
                and not re.search(r"_provenance\.json\Z", f["name"], re.IGNORECASE)]
    count = {s: sum(r["status"] == s for r in results)
             for s in ("match", "mismatch", "missing", "not_listed")}
    verified = not count["mismatch"] and not count["missing"] and count["match"] > 0
    export = prov.get("export")
    return {"verified": verified,
            "export_id": export.get("id") if isinstance(export, dict) else None,
            "matched": count["match"], "mismatched": count["mismatch"],
            "missing": count["missing"], "not_listed": count["not_listed"], "results": results,
            "note": "Every file listed in the provenance matches." if verified else
                    "At least one listed file is missing or differs from the provenance. Hashes "
                    "are of the exact bytes, so a changed line ending counts as a difference.",
            "source": SOURCE}
