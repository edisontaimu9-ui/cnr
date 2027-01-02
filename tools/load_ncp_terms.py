"""Load the NCP diagnosis terms (2020 edition) into the registry, in place of those that are there.

On the server, with the file as ncp-terms.csv in the cnr folder (git leaves it out):

    make ncp-terms                 # says what it would do, and changes nothing
    make ncp-terms ARGS=--load

The terms belong to the Academy of Nutrition and Dietetics. Make the file from the spreadsheet that
comes with its Developer Subscription (ncpro.org), and never put it in this repository. Its columns:

    code              NC-4.1.2.1
    term              the term as it is printed, without (specify) or (use with caution)
    class_name        Malnutrition Disorders
    class_definition  may be empty
    specify_required  yes where the term is marked (specify)
    use_with_caution  yes where the term is marked (use with caution)
    specify_options   may be empty; divided by ; such as Calcium; Iron; Zinc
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


def load(conn, rows):
    with conn.transaction(), conn.cursor() as cursor:
        cursor.execute("delete from public.ncp_diagnosis_terms")
        cursor.executemany(f"insert into public.ncp_diagnosis_terms ({', '.join(COLUMNS)}) "
                           f"values ({', '.join(['%s'] * len(COLUMNS))})", rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("file")
    parser.add_argument("--load", action="store_true", help="write them; without it, only check")
    args = parser.parse_args()
    with open(args.file, encoding="utf-8-sig", newline="") as lines:
        rows, problems = read(lines)
    for problem in problems:
        print(problem)
    if problems:
        sys.exit("Nothing was changed")
    if not args.load:
        print(f"{len(rows)} terms are ready. Nothing was changed; add --load to write them")
        return
    import psycopg
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as conn:
        load(conn, rows)
    print(f"{len(rows)} terms loaded")


if __name__ == "__main__":
    main()
