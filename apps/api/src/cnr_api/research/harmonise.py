"""POST /research/harmonise, ported from researchEngine.js. Nothing is stored."""

import math

from cnr_api.research import cells, diagnoses
from cnr_api.research import variables as v
from cnr_api.research.derive import derive

MAX_RECORDS, MAX_COLUMNS, MAX_STUDIES = 500, 150, 10
CHOICES = (("unit_system", ("conventional", "si")), ("date_format", ("dmy", "mdy", "ymd")),
           ("population", ("adult", "paediatric", "mixed")),
           ("glim_bmi_cutoffs", ("default", "asian")),
           ("muac_scheme", ("impow", "cmam", "who_hiv_2008")), ("implausible", ("flag", "null")))
POOL_SHARED = ("columns", "units", "date_format", "missing_codes", "population",
               "glim_bmi_cutoffs", "muac_scheme", "implausible", "keep",
               "assume_alive_without_death_date", "unit_system", "target_units")
NOTES = [
    ("Values are standardised, not corrected: out-of-range values are flagged (or set to null if "
     "implausible='null') and are never altered. Units are never guessed; a column with no unit "
     "is reported as 'assumed_canonical'."),
    ("Derived values are shown only when every input is present. Screening and classification "
     "aids, not diagnoses."),
]
POOLED_NOTES = [
    ("Values are standardised, not corrected: out-of-range values are flagged and never altered. "
     "Units are never guessed."),
    "Variables with gaps cannot be pooled across every study; see pooled.coverage.gaps.",
]


class Refused(ValueError):
    pass


def needs_terms(body):
    """True when the request carries diagnoses, so the NCP terms are worth reading."""
    if not isinstance(body, dict):
        return False
    if isinstance(body.get("studies"), list):
        groups = [(s.get("records"), s.get("columns", body.get("columns")))
                  for s in body["studies"] if isinstance(s, dict)]
    else:
        groups = [(body.get("records"), body.get("columns"))]
    for records, columns in groups:
        if not isinstance(records, list):
            continue
        keys = dict.fromkeys(k for r in records[:MAX_RECORDS] if isinstance(r, dict) for k in r)
        for key in list(keys)[:MAX_COLUMNS]:
            mapped = columns.get(key) if isinstance(columns, dict) else None
            if isinstance(mapped, dict) and isinstance(mapped.get("variable"), str):
                found = v.lookup(mapped["variable"])
            else:
                found = cells.resolve_column(key).get("variable")
            if found and found["name"] == "diagnosis":
                return True
    return False


def _unit(prefix, name, unit):
    """A {variable: unit} entry from 'units' or 'target_units'."""
    variable = v.lookup(name)
    if not variable or variable["kind"] != "quantity":
        raise Refused(f"{prefix}.{name}: not a quantity variable. See GET /research/variables.")
    code = v.resolve_unit(variable, unit)
    if not code:
        raise Refused(f"{prefix}.{name}: '{v.clip(unit)}' is not accepted (accepted: "
                      f"{', '.join(v.accepted_units(variable))}).")
    return variable["name"], code


def _mapping(columns):
    found = {}
    for column, m in columns.items():
        if not isinstance(m, dict) or not isinstance(m.get("variable"), str):
            raise Refused(f"columns.{column} must be an object with a 'variable' name. See GET "
                          "/research/variables.")
        variable = v.lookup(m["variable"])
        if not variable:
            raise Refused(f"columns.{column}: unknown variable '{v.clip(m['variable'])}'. See GET "
                          "/research/variables.")
        quantity = variable["kind"] == "quantity"
        if "unit" in m and not (quantity and v.resolve_unit(variable, m["unit"])):
            accepted = f" (accepted: {', '.join(v.accepted_units(variable))})" if quantity else ""
            raise Refused(f"columns.{column}: unit '{v.clip(m['unit'])}' is not accepted for "
                          f"{variable['name']}{accepted}.")
        value_map = m.get("value_map")
        if "value_map" in m and not isinstance(value_map, dict):
            raise Refused(f"columns.{column}.value_map must be an object, for example "
                          '{"1": "male", "2": "female"}.')
        found[column] = {
            "variable": variable["name"], "unit": m.get("unit"),
            "value_map": {str(k).strip().lower(): x for k, x in value_map.items()}
            if value_map else None}
    return found


def _check(body):
    if not isinstance(body, dict):
        raise Refused("Send a JSON object with a 'records' array.")
    records = body.get("records")
    if not isinstance(records, list) or not records:
        raise Refused("'records' must be a non-empty array of objects, one per participant or "
                      "visit.")
    if len(records) > MAX_RECORDS:
        raise Refused(f"'records' is limited to {MAX_RECORDS} per request. Split larger "
                      "datasets.")
    if not all(isinstance(r, dict) for r in records):
        raise Refused("Every item in 'records' must be an object.")
    for name, allowed in CHOICES:
        if name in body and body[name] not in allowed:
            raise Refused(f"'{name}' must be one of: {', '.join(allowed)}")
    codes, keep = body.get("missing_codes", []), body.get("keep", [])
    if not isinstance(codes, list) or len(codes) > 20:
        raise Refused("'missing_codes' must be an array of up to 20 values, for example "
                      "[-99, 999].")
    if not isinstance(keep, list) or len(keep) > 20 or not all(isinstance(k, str) for k in keep):
        raise Refused("'keep' must be an array of up to 20 column names to copy through "
                      "unchanged.")
    for name in ("columns", "units", "target_units"):
        if name in body and not isinstance(body[name], dict):
            raise Refused(f"'{name}' must be an object.")
    return records, codes, set(keep)


def _describe(numbers):
    a = sorted(x for x in numbers if cells.is_number(x))
    if not a:
        return {}
    n, mean = len(a), sum(a) / len(a)
    sd = math.sqrt(sum((x - mean) ** 2 for x in a) / (n - 1)) if n > 1 else None
    mid = a[(n - 1) // 2] if n % 2 else (a[n // 2 - 1] + a[n // 2]) / 2
    return {"n": n, "mean": v.sig(mean, 4), "sd": None if sd is None else v.sig(sd, 4),
            "median": v.sig(mid, 4), "min": v.sig(a[0], 4), "max": v.sig(a[-1], 4)}


def _tally(variable, derived=False):
    return {"variable": variable, "n": 0, "converted": 0, "out_of_range": 0, "invalid": 0,
            "numbers": [], "counts": {}, "derived": derived}


def _count(tally, value):
    key = v.text_of(value)
    tally["counts"][key] = tally["counts"].get(key, 0) + 1


def _one(body, terms, terms_error):
    records, codes, keep = _check(body)
    unit_system = body.get("unit_system") or "conventional"
    keys = dict.fromkeys(k for r in records for k in r)
    if len(keys) > MAX_COLUMNS:
        raise Refused(f"Records have {len(keys)} distinct columns; the limit is {MAX_COLUMNS}.")

    mapping = _mapping(body.get("columns", {}))
    study_units = dict(_unit("units", n, u) for n, u in body.get("units", {}).items())
    targets = {name: (v.SI_UNITS.get(name) if unit_system == "si" else None) or x["canonical"]
               for name, x in v.VARIABLES.items() if x["kind"] == "quantity"}
    targets |= dict(_unit("target_units", n, u) for n, u in body.get("target_units", {}).items())

    plan = {key: cells.resolve_column(key, mapping) for key in keys}
    present = {p["variable"]["name"] for p in plan.values() if p["type"] == "var"}
    opts = {"population": body.get("population") or "mixed",
            "glim_bmi_cutoffs": body.get("glim_bmi_cutoffs") or "default",
            "muac_scheme": body.get("muac_scheme"),
            "assume_alive": body.get("assume_alive_without_death_date") is True,
            "has_death": "death-date" in present,
            "has_follow_up": "last-followup-date" in present}

    tallies, units_out, concept_counts, rows = {}, {}, {}, []
    use = {key: {"n": 0, "unit_sources": {}} for key in keys}
    for index, record in enumerate(records):
        out = {"index": index, "standardised": {}, "derived": {}, "flags": []}
        vals, dates, dx_raw = {}, {}, None
        for key, p in plan.items():
            raw = record.get(key)
            if p["type"] == "id":
                if "id" not in out and raw is not None and raw != "":
                    out["id"] = raw
                continue
            if p["type"] == "unmapped":
                if key in keep and key in record:
                    out.setdefault("kept", {})[key] = raw
                if not cells.is_missing(raw, codes):
                    use[key]["n"] += 1
                continue
            variable = p["variable"]
            name = variable["name"]
            if variable["kind"] == "diagnosis":
                if not cells.is_missing(raw, ()):
                    if dx_raw is None:
                        dx_raw = raw
                    else:
                        dx_raw = [*(dx_raw if isinstance(dx_raw, list) else [dx_raw]),
                                  *(raw if isinstance(raw, list) else [raw])]
                    use[key]["n"] += 1
                continue
            r = cells.standardise(
                variable, raw, unit=p.get("unit"), unit_source=p.get("unit_source"),
                study_unit=None if p.get("unit") else study_units.get(name),
                target=targets.get(name), value_map=p.get("value_map"),
                date_format=body.get("date_format"),
                null_implausible=body.get("implausible") == "null", missing_codes=codes)
            if key in keep and key in record:
                out.setdefault("kept", {})[key] = raw
            if r.get("missing"):
                continue
            tally = tallies.setdefault(name, _tally(variable))
            use[key]["n"] += 1
            out["flags"] += [{"column": key, **f} for f in r["flags"]]
            if r.get("unit_source"):
                sources = use[key]["unit_sources"]
                sources[r["unit_source"]] = sources.get(r["unit_source"], 0) + 1
            if r.get("invalid"):
                tally["invalid"] += 1
                continue
            if r.get("out_of_range"):
                tally["out_of_range"] += 1
            if name in out["standardised"]:
                out["flags"].append(v.flag(
                    variable, "duplicate_variable", f"{name} was found in more than one column; "
                    f"the first value was kept (column '{key}' ignored)."))
                continue
            cell = out["standardised"][name] = r["cell"]
            tally["n"] += 1
            tally["converted"] += bool(r.get("converted"))
            if cell.get("unit"):
                units_out[name] = cell["unit"]
            if "value" in r and cell["value"] is not None:
                vals[name] = r["value"]
                if r.get("date"):
                    dates[name] = r["date"]
                if variable["kind"] in ("quantity", "integer"):
                    tally["numbers"].append(cell["value"])
                elif variable["kind"] in ("boolean", "category"):
                    _count(tally, r["value"])

        out["derived"], derived_flags = derive(vals, dates, opts)
        out["flags"] += derived_flags
        for name, x in out["derived"].items():
            value = x["value"]
            kind = "quantity" if cells.is_number(value) else "category"
            variable = v.VARIABLES.get(name) or {"name": name, "kind": kind, "domain": "derived"}
            tally = tallies.setdefault(name, _tally(variable, derived=True))
            tally["n"] += 1
            if cells.is_number(value):
                tally["numbers"].append(value)
                if x.get("unit"):
                    units_out[name] = x["unit"]
            elif value is not None:
                _count(tally, value)

        if dx_raw is not None:
            found, dx_flags = diagnoses.normalise(dx_raw, terms)
            out["diagnoses"] = found
            out["flags"] += dx_flags
            out["diagnosis_concepts"] = list(dict.fromkeys(
                x["concept"] for x in found if x["concept"]))
            for x in found:
                label = x["concept"] or (
                    f"ncp:{x['ncp']['code']}" if x.get("ncp") else f"({x['status']})")
                concept_counts[label] = concept_counts.get(label, 0) + 1
                out["flags"] += x["flags"]
        if not out["flags"]:
            del out["flags"]
        rows.append(out)

    return _report(body, unit_system, plan, use, keep, tallies, units_out, concept_counts, rows,
                   terms_error)


def _report(body, unit_system, plan, use, keep, tallies, units_out, concept_counts, rows,
            terms_error):
    columns = []
    for column, p in plan.items():
        seen = use[column]
        if p["type"] == "id":
            columns.append({"column": column, "role": "identifier"})
        elif p["type"] == "unmapped":
            columns.append({"column": column,
                            "role": "kept_unchanged" if column in keep else "unmapped",
                            "records_with_value": seen["n"]})
        else:
            variable = p["variable"]
            entry = {"column": column, "variable": variable["name"], "matched_by": p["via"],
                     "records_with_value": seen["n"]}
            if variable["kind"] == "quantity":
                entry["unit_sources"] = seen["unit_sources"]
                assumed = seen["unit_sources"].get("assumed_canonical")
                if assumed and not variable.get("assumeOk"):
                    entry["warning"] = (
                        f"No unit was given for {assumed} value(s); the canonical unit "
                        f"({v.show(variable['canonical'])}) was assumed. Declare it in 'units' or "
                        "'columns' to make this explicit.")
            columns.append(entry)

    variables = []
    for tally in sorted(tallies.values(), key=lambda t: t["variable"]["name"]):
        variable = tally["variable"]
        row = {"variable": variable["name"], "domain": variable["domain"],
               "kind": variable["kind"], "n": tally["n"]}
        if tally["derived"]:
            row["derived"] = True
        problems = {"out_of_range": tally["out_of_range"], "invalid": tally["invalid"]}
        if variable["kind"] == "quantity":
            row |= {"unit": units_out.get(variable["name"]) or v.show(variable["canonical"])
                    if "canonical" in variable else units_out.get(variable["name"]),
                    "converted": tally["converted"], **problems, **_describe(tally["numbers"])}
            if row["unit"] is None:
                del row["unit"]
        elif tally["numbers"]:
            row |= {**problems, **_describe(tally["numbers"])}
        else:
            row |= {"invalid": tally["invalid"], "counts": tally["counts"]}
        variables.append(row)

    names = sorted({k for r in rows for k in (*r["standardised"], *r["derived"])})
    has_dx = any("diagnoses" in r for r in rows)
    table_rows = []
    for r in rows:
        line = [r.get("id")]
        line += [(r["standardised"].get(c) or r["derived"].get(c) or {}).get("value")
                 for c in names]
        if has_dx:
            line.append(";".join(r.get("diagnosis_concepts", [])) or None)
        table_rows.append(line)
    table = {"columns": ["id", *names, *(["diagnosis-concepts"] if has_dx else [])],
             "units": {c: units_out[c] for c in names if c in units_out}, "rows": table_rows}

    unmapped = [c["column"] for c in columns if c.get("role") == "unmapped"]
    warnings = [c["warning"] for c in columns if "warning" in c]
    if unmapped:
        warnings.append(
            f"{len(unmapped)} column(s) were not recognised and were left out: "
            f"{', '.join(unmapped)}. Map them in 'columns' (see GET /research/variables) or list "
            "them in 'keep'.")
    if terms_error and has_dx:
        warnings.append(f"NCP term names could not be read ({terms_error}); NCP codes are shown "
                        "without their term text and were not validated.")

    summary = {
        "records": len(rows), "unit_system": unit_system,
        "columns": {"total": len(plan), "mapped": sum("variable" in c for c in columns),
                    "unmapped": len(unmapped)},
        "values_converted": sum(x.get("converted", 0) for x in variables),
        "out_of_range_values": sum(x.get("out_of_range", 0) for x in variables),
        "invalid_values": sum(x.get("invalid", 0) for x in variables),
        "records_with_flags": sum(
            any(f.get("severity") != "info" for f in r.get("flags", [])) for r in rows),
    }
    if has_dx:
        summary["diagnosis_concepts"] = concept_counts
    study = {"study_id": v.clip(body["study_id"])} if "study_id" in body else {}
    return study | {"summary": summary, "warnings": warnings, "columns": columns,
                    "variables": variables, "records": rows, "table": table, "notes": NOTES,
                    "source": v.SOURCE}


def _studies(body, terms, terms_error):
    studies = body["studies"]
    if "records" in body:
        raise Refused("Send either 'records' (one study) or 'studies' (several), not both.")
    if not 1 <= len(studies) <= MAX_STUDIES:
        raise Refused(f"'studies' must hold 1 to {MAX_STUDIES} studies.")
    ids, total = set(), 0
    for i, s in enumerate(studies):
        if not isinstance(s, dict) or not isinstance(s.get("records"), list):
            raise Refused(f"studies[{i}] must be an object with a 'records' array.")
        if s.get("study_id") is None or not v.clip(s["study_id"]):
            raise Refused(f"studies[{i}].study_id is required.")
        study_id = v.clip(s["study_id"])
        if study_id in ids:
            raise Refused(f"study_id '{study_id}' is used twice.")
        ids.add(study_id)
        for name in ("unit_system", "target_units"):
            if name in s:
                raise Refused(f"studies[{i}].{name} cannot differ between studies. Set it once at "
                              "the top level so every study lands in the same units.")
        total += len(s["records"])
    if total > MAX_RECORDS:
        raise Refused(f"The studies hold {total} records together; the limit is {MAX_RECORDS} "
                      "per request.")

    shared = {k: body[k] for k in POOL_SHARED if k in body}
    results = []
    for i, s in enumerate(studies):
        study_id = v.clip(s["study_id"])
        try:
            results.append(_one(shared | s | {"study_id": study_id}, terms, terms_error))
        except Refused as error:
            raise Refused(f"studies[{i}] ({study_id}): {error}") from None

    names = sorted({c for d in results for c in d["table"]["columns"][1:]})
    units, warnings, pooled = {}, [], []
    for d in results:
        for column, unit in d["table"]["units"].items():
            if column in units and units[column] != unit:
                warnings.append(f"{column} is in {units[column]} in one study and {unit} in "
                                "another; check target_units.")
            units.setdefault(column, unit)
    for d in results:
        at = {c: j for j, c in enumerate(d["table"]["columns"])}
        pooled += [[d["study_id"], row[0], *(row[at[c]] if c in at else None for c in names)]
                   for row in d["table"]["rows"]]
    held = {d["study_id"]: {x["variable"] for x in d["variables"] if x["n"] > 0}
            for d in results}
    every = sorted(set().union(*held.values()))
    order = [d["study_id"] for d in results]
    gaps = [{"variable": name, "present_in": [s for s in order if name in held[s]],
             "absent_in": [s for s in order if name not in held[s]]}
            for name in every if any(name not in held[s] for s in order)]
    missing = {g["variable"] for g in gaps}
    for d in results:
        warnings += [f"{d['study_id']}: {w}" for w in d["warnings"]]
    slim = [{k: x for k, x in d.items() if k not in ("table", "source", "notes")}
            for d in results]
    return {
        "summary": {"studies": len(results), "records": total,
                    "unit_system": body.get("unit_system") or "conventional",
                    **{key: sum(d["summary"][key] for d in results) for key in (
                        "values_converted", "out_of_range_values", "invalid_values")}},
        "warnings": warnings,
        "pooled": {"table": {"columns": ["study_id", "id", *names], "units": units,
                             "rows": pooled},
                   "coverage": {"in_all_studies": [n for n in every if n not in missing],
                                "gaps": gaps}},
        "studies": slim,
        "notes": POOLED_NOTES,
        "source": v.SOURCE,
    }


def harmonise(body, terms=None, terms_error=None):
    several = isinstance(body, dict) and isinstance(body.get("studies"), list)
    return (_studies if several else _one)(body, terms, terms_error)
