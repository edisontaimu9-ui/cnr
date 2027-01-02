"""Load the NCP terms (2020 edition) into the registry, in place of those that are there.

On the server, with ncp-terms.csv (the diagnoses) and ncp-terms-other.csv (all the others) in the cnr
folder, which git leaves out:

    make ncp-terms                 # says what it would do, and changes nothing
    make ncp-terms ARGS=--load     # all of them or, if anything is wrong, none

The terms belong to the Academy of Nutrition and Dietetics. Its Developer Subscription
(ncpro.org) lets software use them. Never put a file of them in this repository. The diagnoses:

    code              NC-4.1.2.1
    term              the term as it is printed, without (specify) or (use with caution)
    class_name        Malnutrition Disorders
    class_definition  may be empty
    specify_required  yes where the term is marked (specify)
    use_with_caution  yes where the term is marked (use with caution)
    specify_options   may be empty; divided by ; such as Calcium; Iron; Zinc

The others, which are told apart by the column anduid:

    code              FH-1.1.1.1, or FH-1.6.1.1(3) where the book prints only the (3)
    term              as above
    class_name        Energy intake
    parent_code       the term it belongs under, or empty
    anduid            the Academy's own number, 5 digits
    specify_required  as above
"""

import argparse
import csv
import os
import re
import sys

EDITION = "2020"
DOMAINS = {"NI": "intake", "NC": "clinical", "NB": "behavioral-environmental", "NO": "other"}
CODE = re.compile(r"(N[ICBO])-(\d{1,2}(?:\.\d{1,2}){1,3})")
NEEDED = ("code", "term", "class_name")
COLUMNS = ("code", "term", "domain", "domain_prefix", "class_number", "class_name",
           "class_definition", "parent_class_number", "specify_required", "use_with_caution",
           "specify_options", "edition")
# What the care plan names by itself, and a word that each must have. A file of the 2006 edition has
# these codes for other things, or not at all
OTHER_PREFIXES = ("FH", "AD", "BD", "PD", "CH", "AT", "CS", "EY", "EV", "CG", "NP", "ND", "E", "C", "RC", "P")
OTHER_CODE = re.compile(rf"({'|'.join(OTHER_PREFIXES)})-\d{{1,2}}(?:\.\d{{1,3}}){{1,7}}(?:\(\d{{1,2}}\))?",
                        re.ASCII)
OTHER_COLUMNS = ("code", "term", "class_name", "parent_code", "anduid", "specify_required", "edition")
EXPECTED = {"NC-4.1": "malnutrition", "NI-1.2": "inadequate energy", "NI-5.6.1": "protein",
            "NI-5.9.1": "vitamin", "NI-5.10.1": "mineral", "NI-5.8.5": "fiber", "NC-3.1": "underweight",
            "NC-3.2": "weight loss", "NC-3.3": "overweight", "NC-2.2": "laboratory"}


def yes(row, name, problems, line):
    said = (row.get(name) or "").strip().lower()
    if said not in ("", "yes", "no", "true", "false", "1", "0"):
        problems.append(f"line {line}: {name} must be yes or no, not {said!r}")
    return said in ("yes", "true", "1")


def read(lines):
    """(rows for the table, problems)"""
    table, problems, seen = csv.DictReader(lines), [], set()
    missing = [n for n in NEEDED if n not in (table.fieldnames or [])]
    if missing:
        return [], [f"the file has no column {', '.join(missing)}"]
    rows = []
    for line, row in enumerate(table, 2):
        given = {name: " ".join((row.get(name) or "").split()) for name in (
            *NEEDED, "class_definition", "specify_options")}
        found = CODE.fullmatch(given["code"].upper())
        if not found or not given["term"] or not given["class_name"]:
            problems.append(f"line {line}: needs a code such as NC-4.1, a term and a class_name")
            continue
        prefix, number = found.groups()
        code = found[0]
        if code in seen:
            problems.append(f"line {line}: {code} is there twice")
        seen.add(code)
        # NI-5.6.1 is in class 5.6, which is in class 5; NC-4.1.2.1 is in class 4
        group = number.rsplit(".", 1)[0] if prefix == "NI" and number.startswith("5.") \
            and number.count(".") == 2 else number.split(".")[0]
        rows.append((code, given["term"], DOMAINS[prefix], prefix, group, given["class_name"],
                     given["class_definition"] or None, group.split(".")[0] if "." in group else None,
                     yes(row, "specify_required", problems, line),
                     yes(row, "use_with_caution", problems, line),
                     [o.strip() for o in given["specify_options"].split(";") if o.strip()] or None,
                     EDITION))
    terms = {row[0]: row[1].lower() for row in rows}
    problems += [f"{code} must be there, and say {word!r}. Is this the {EDITION} edition?"
                 for code, word in EXPECTED.items() if word not in terms.get(code, "").replace("fibre", "fiber")]
    return rows, problems


def read_other(lines):
    """The same for the terms that are not diagnoses."""
    table, problems, codes, numbers = csv.DictReader(lines), [], set(), set()
    missing = [n for n in OTHER_COLUMNS[:-1] if n not in (table.fieldnames or [])]
    if missing:
        return [], [f"the file has no column {', '.join(missing)}"]
    rows = []
    for line, row in enumerate(table, 2):
        code, term, group, parent, number = (" ".join((row.get(n) or "").split())
                                             for n in OTHER_COLUMNS[:5])
        if not OTHER_CODE.fullmatch(code) or not term or not group:
            problems.append(f"line {line}: needs a code such as FH-1.1.1.1, a term and a class_name")
            continue
        if not re.fullmatch(r"[0-9]{5}", number):
            problems.append(f"line {line}: the anduid of {code} must be 5 digits")
        if code in codes or number in numbers:
            problems.append(f"line {line}: {code} or its anduid {number} is there twice")
        codes.add(code)
        numbers.add(number)
        rows.append((code, term, group, parent or None, number,
                     yes(row, "specify_required", problems, line), EDITION))
    problems += [f"{row[0]} is under {row[3]}, which is not in the file" for row in rows
                 if row[3] and row[3] not in codes]
    lost = [p for p in OTHER_PREFIXES if not any(c.startswith(f"{p}-") for c in codes)]
    if lost:
        problems.append(f"there is no term at all for {', '.join(lost)}")
    return rows, problems


TABLES = {"ncp_diagnosis_terms": (COLUMNS, read), "ncp_terms": (OTHER_COLUMNS, read_other)}


def load(conn, rows, table="ncp_diagnosis_terms"):
    columns = TABLES[table][0]
    with conn.transaction(), conn.cursor() as cursor:
        cursor.execute(f"delete from public.{table}")
        cursor.executemany(f"insert into public.{table} ({', '.join(columns)}) "
                           f"values ({', '.join(['%s'] * len(columns))})", rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("files", nargs="+")
    parser.add_argument("--load", action="store_true", help="write them; without it, only check")
    args = parser.parse_args()
    found, wrong = {}, False
    for name in args.files:
        with open(name, encoding="utf-8-sig", newline="") as lines:
            text = lines.read().splitlines()
        table = "ncp_terms" if "anduid" in (text[0] if text else "") else "ncp_diagnosis_terms"
        rows, problems = TABLES[table][1](text)
        if table in found:
            problems.append("another file has the same kind of terms")
        found[table], wrong = rows, wrong or bool(problems)
        print(f"{os.path.basename(name)}: {len(rows)} terms for {table}")
        for problem in problems:
            print(f"  {problem}")
    if wrong:
        sys.exit("Nothing was changed")
    if not args.load:
        print("All is well. Nothing was changed; add ARGS=--load to write them")
        return
    import psycopg
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        for table, rows in found.items():
            load(conn, rows, table)
    print("Loaded")


if __name__ == "__main__":
    main()
