"""CSV, loader scripts and the Data Package, ported from datasetExportScripts.js.

Text from the caller is cleaned before it goes into a script, so a title cannot start a line of code.
"""

import re

from cnr_api.research import jsvalues as js

ASCII_MAP = {"µ": "u", "μ": "u", "°": "deg ", "²": "2", "³": "3", "≥": ">=", "≤": "<=", "–": "-",
             "—": "-", "’": "'", "‘": "'", "“": "'", "”": "'", "×": "x", "é": "e", "è": "e",
             "ï": "i"}
CONTROLS = re.compile("[\u0000-\u001f\u007f\u0085\u2028\u2029]+")
SPACES = re.compile(f"[{js.SPACE}]+")
DICTIONARY_COLUMNS = [
    "name", "label", "type", "role", "unit", "levels", "variable", "derived", "loinc",
    "plausible_min", "plausible_max", "n_valid", "n_missing", "min", "max", "mean", "sd", "notes"]
R_CLASS = {"string": "character", "category": "character", "number": "numeric",
           "integer": "integer", "boolean": "integer"}
PY_DTYPE = {"string": "string", "category": "string", "number": "float64", "integer": "Int64",
            "boolean": "Int64"}
TS_TYPE = {"string": "string", "category": "string", "number": "number", "integer": "integer",
           "boolean": "boolean"}


def csv_field(value):
    if value is None:
        return ""
    text = js.string(value)
    if re.search(r'[",\r\n]', text) or text != js.trim(text):
        return '"' + text.replace('"', '""') + '"'
    return text


def to_csv(header, rows):
    return "".join(",".join(map(csv_field, row)) + "\n" for row in (header, *rows))


def safe_text(value, limit=200):
    text = CONTROLS.sub(" ", "" if value is None else js.string(value))
    text = re.sub(r'["`\\$]', "'", text)
    text = re.sub(r"/\*|\*/|//", "/", text)
    return js.trim(SPACES.sub(" ", text))[:limit]


def ascii_text(value, limit=80):
    mapped = "".join(ASCII_MAP.get(ch, ch) for ch in safe_text(value, 400))
    kept = re.sub(r"[^\x20-\x7e]", "", mapped)
    return js.trim(SPACES.sub(" ", kept))[:limit]


def lit(text):
    return js.dumps(js.string(text))


def label_with_unit(column, limit=80):
    label = ascii_text(column["label"], 400)
    if not column.get("unit"):
        return label[:limit]
    tail = f" [{ascii_text(column['unit'], 40)}]"
    if len(label) + len(tail) <= limit:
        return label + tail
    return f"{label[:max(10, limit - len(tail) - 3)].rstrip()}...{tail}"


def dictionary_csv(columns):
    rows = []
    for c in columns:
        levels = "|".join(f"[{x['code']}] {x['label']}" for x in c.get("levels") or [])
        limits = c.get("plausible_range") or {}
        row = {**c, "unit": c.get("unit"), "levels": levels,
               "derived": "yes" if c.get("derived") else "no",
               "plausible_min": limits.get("min"), "plausible_max": limits.get("max")}
        rows.append([row.get(name) for name in DICTIONARY_COLUMNS])
    return to_csv(DICTIONARY_COLUMNS, rows)


def _header(mark, data_file, title, export_id, sha256, clean, widths):
    first = (f"{mark} Loader for {clean(data_file, widths[0])} (Chakudya Research Dataset Export "
             f"Engine, export {clean(export_id, widths[1])})")
    lines = [first]
    if title:
        lines.append(f"{mark} Dataset: {clean(title, widths[2])}")
    lines.append(f"{mark} data file SHA-256: {sha256}")
    return lines


def r_script(data_file, columns, title, export_id, sha256):
    out = _header("#", data_file, title, export_id, sha256, safe_text, (200, 200, 200))
    out += [("# Run with the working directory set to the folder that holds the data file. Base R "
             "only, no packages needed."),
            "# Missing values are empty fields in the file and NA in R.", ""]
    out += ["col_classes <- c(", ",\n".join(
        f"  {lit(c['name'])} = {lit(R_CLASS[c['type']])}" for c in columns), ")", ""]
    out += [(f'dat <- read.csv({lit(data_file)}, colClasses = col_classes, na.strings = "", '
             'stringsAsFactors = FALSE, fileEncoding = "UTF-8", check.names = FALSE)'), ""]
    factors = [c for c in columns if c["type"] == "category"]
    if factors:
        out.append("# Coded variables become factors; the levels are the codes stored in the file "
                   "(see the data dictionary for their meaning).")
        out += [f"dat[[{lit(c['name'])}]] <- factor(dat[[{lit(c['name'])}]], levels = c("
                f"{', '.join(lit(x['code']) for x in c['levels'])}))" for c in factors]
        out.append("")
    booleans = [c for c in columns if c["type"] == "boolean"]
    if booleans:
        out.append("# Yes/no variables are stored as 1 / 0 in the file.")
        out += [f"dat[[{lit(c['name'])}]] <- as.logical(dat[[{lit(c['name'])}]])"
                for c in booleans]
        out.append("")
    out.append('# Variable labels and units are kept as attributes (read with attr(dat$weight, '
               '"label")).')
    out += ["var_labels <- c(", ",\n".join(
        f"  {lit(c['name'])} = {lit(safe_text(c['label'], 300))}" for c in columns), ")"]
    out += ["var_units <- c(", ",\n".join(
        f"  {lit(c['name'])} = {lit(safe_text(c['unit'], 120))}"
        for c in columns if c.get("unit")), ")"]
    out.append('for (v in names(var_labels)) attr(dat[[v]], "label") <- var_labels[[v]]')
    out += ['for (v in names(var_units)) attr(dat[[v]], "units") <- var_units[[v]]', ""]
    out += ["str(dat)", ""]
    return "\n".join(out)


def python_script(data_file, columns, title, export_id, sha256):
    out = _header("#", data_file, title, export_id, sha256, safe_text, (200, 200, 200))
    out += [("# Run from the folder that holds the data file. Needs a pandas with nullable dtypes "
             "(1.0 or later); tested with 3.0."), ""]
    out += ["import pandas as pd", ""]
    out += ["DTYPES = {", *(f"    {lit(c['name'])}: {lit(PY_DTYPE[c['type']])}," for c in columns),
            "}", ""]
    out += [(f'df = pd.read_csv({lit(data_file)}, dtype=DTYPES, na_values=[""], '
             'keep_default_na=False, encoding="utf-8")'), ""]
    categories = [c for c in columns if c["type"] == "category"]
    if categories:
        out.append("# Coded variables become categoricals; the categories are the codes stored in "
                   "the file.")
        out += ["CATEGORIES = {", *(
            f"    {lit(c['name'])}: [{', '.join(lit(x['code']) for x in c['levels'])}],"
            for c in categories), "}"]
        out += ["for name, levels in CATEGORIES.items():",
                "    df[name] = pd.Categorical(df[name], categories=levels)", ""]
    booleans = [c for c in columns if c["type"] == "boolean"]
    if booleans:
        out.append("# Yes/no variables are stored as 1 / 0 in the file.")
        out += [f"for name in [{', '.join(lit(c['name']) for c in booleans)}]:",
                '    df[name] = df[name].astype("boolean")', ""]
    out += ["VARIABLE_LABELS = {", *(
        f"    {lit(c['name'])}: {lit(safe_text(c['label'], 300))}," for c in columns), "}"]
    out += ["UNITS = {", *(f"    {lit(c['name'])}: {lit(safe_text(c['unit'], 120))},"
                           for c in columns if c.get("unit")), "}"]
    out += ['df.attrs["variable_labels"] = VARIABLE_LABELS', 'df.attrs["units"] = UNITS', ""]
    out += ["print(df.dtypes)", ""]
    return "\n".join(out)


def label_name(name, used):
    base = f"{name}_lbl"
    if len(base) > 32:
        base = f"{name[:28]}_lbl"
    found, i = base, 2
    while found in used:
        found, i = f"{base[:32 - len(str(i))]}{i}", i + 1
    used.add(found)
    return found


def stata_script(data_file, columns, title, export_id, sha256):
    out = _header("*", data_file, title, export_id, sha256, ascii_text, (120, 40, 150))
    out += [("* Run with the working directory set to the folder that holds the data file. Needs "
             "Stata 14 or later (import delimited with encoding())."),
            "* Missing values are empty fields in the file and . in Stata.", ""]
    texts = [str(i) for i, c in enumerate(columns, 1) if c["type"] in ("string", "category")]
    numbers = [str(i) for i, c in enumerate(columns, 1)
               if c["type"] in ("number", "integer", "boolean")]
    command = f'import delimited using "{ascii_text(data_file, 120)}", varnames(1) '
    command += 'encoding("UTF-8") clear'
    if texts:
        command += f" stringcols({' '.join(texts)})"
    if numbers:
        command += f" numericcols({' '.join(numbers)})"
    out += [command, ""]
    if any(c["type"] == "boolean" for c in columns):
        out += ['label define yesno 0 "No" 1 "Yes"', ""]
    used = set()
    categories = [c for c in columns if c["type"] == "category"]
    if categories:
        out.append("* Coded variables become numeric with value labels. The label text is the code "
                   "stored in the file.")
    for c in categories:
        label, name = label_name(c["name"], used), c["name"]
        pairs = " ".join(f'{i} "{ascii_text(x["code"], 60)}"' for i, x in enumerate(c["levels"], 1))
        out.append(f"label define {label} {pairs}")
        out += [f"encode {name}, generate(_enc) label({label})", f"order _enc, after({name})",
                f"drop {name}", f"rename _enc {name}"]
    if categories:
        out.append("")
    out.append("* Variable labels (80 characters at most in Stata) and units.")
    out += [f'label variable {c["name"]} "{label_with_unit(c, 80)}"' for c in columns]
    out += [f"label values {c['name']} yesno" for c in columns if c["type"] == "boolean"]
    out += [f"notes {c['name']}: unit: {ascii_text(c['unit'], 100)}"
            for c in columns if c.get("unit")]
    saved = ascii_text(re.sub(r"\.csv$", ".dta", data_file, flags=re.IGNORECASE), 120)
    out += ["", "describe", f'* save "{saved}", replace', ""]
    return "\n".join(out)


def data_package(dataset, data_file, size, sha256, columns, sources):
    """Plausibility limits are not constraints: values outside them are kept and flagged."""
    fields = []
    for c in columns:
        words = [c["label"], f"Unit: {c['unit']}." if c.get("unit") else "", c.get("notes") or ""]
        field = {"name": c["name"], "title": c["label"], "type": TS_TYPE[c["type"]],
                 "description": " ".join(w for w in words if w)}
        if c["type"] == "boolean":
            field |= {"trueValues": ["1"], "falseValues": ["0"]}
        if c["type"] == "category" and c.get("levels"):
            field["constraints"] = {"enum": [x["code"] for x in c["levels"]]}
        field |= {k: c[k] for k in ("unit", "plausible_range", "loinc") if c.get(k)}
        fields.append(field)
    package = {"profile": "tabular-data-package", "name": dataset["id"],
               "title": dataset.get("title", dataset["id"])}
    package |= {k: dataset[k] for k in ("description", "version") if dataset.get(k)}
    if dataset.get("licence"):
        package["licenses"] = [{"name": dataset["licence"]}]
    if dataset.get("keywords"):
        package["keywords"] = dataset["keywords"]
    package["resources"] = [{
        "name": "data", "path": data_file, "profile": "tabular-data-resource", "format": "csv",
        "mediatype": "text/csv", "encoding": "utf-8", "bytes": size, "hash": f"sha256:{sha256}",
        "dialect": {"delimiter": ",", "header": True, "lineTerminator": "\n", "quoteChar": '"',
                    "doubleQuote": True},
        "schema": {"fields": fields, "missingValues": [""]}}]
    package["sources"] = sources
    return package
