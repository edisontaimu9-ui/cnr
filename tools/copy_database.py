"""Copy the live rows from Supabase into cnr, and check that they arrived unchanged.

    SOURCE_DATABASE_URL=... DATABASE_URL=... python tools/copy_database.py [options]

    --check     compare the two databases and change nothing
    --no-demo   leave out the made-up surveillance records (source "demo")
    --replace   go on even if cnr has rows of its own, and delete them

The source is only read, from one snapshot. The target changes in one transaction: either every
table matches the source, or nothing changes. It can run again and again until cnr is live, so do
it once to test and once more at the switch. Prints names and counts, never rows.
"""

import argparse
import os
import sys

import import_users
import psycopg
from psycopg import sql

# Emptied, then filled from the source
REPLACED = (
    "activity_energy_expenditure", "bmi_for_age", "drug_nutrient_interactions",
    "enteral_formulas", "exchange_lists", "external_foods_cache", "fenton_preterm_lms",
    "food_synonyms", "foods", "glycaemic_index_data", "renal_foods",
    "route_usage", "who_bmi_for_age_under_5", "who_hc_for_age", "who_hc_velocity",
    "who_length_height_for_age", "who_length_velocity", "who_muac_for_age",
    "who_weight_for_age", "who_weight_for_length_height", "who_weight_velocity")
# The same, but people add rows to these. A row that is only in cnr stops the copy
OWNED = {
    "api_keys": ("key_hash",), "assistant_memory": ("id", "created_at"),
    "favorites": ("user_id", "resource_type", "resource_id"),
    "food_log_entries": ("id", "created_at"), "nutrimind_feedback": ("id", "created_at"),
    "packaged_foods": ("id", "submitted_at"),
    "rag_knowledge_base": ("id", "created_at"), "surveillance_records": ("submission_id",),
    "view_history": ("user_id", "resource_type", "resource_id")}
# Added to what is here. A row with the same key is overwritten
MERGED = {"clinical_reference_values": ("condition", "topic", "item_key"),
          "fhir_audit_events": ("id",)}
LEFT = {
    "ncp_diagnosis_terms": "the source has the 2006 edition, and cnr uses 2020",
    "ncp_terms": "the source has none",
    "contributions": "cnr keeps its own", "food_changes": "cnr keeps its own",
    "health_checks": "cnr keeps its own", "request_log": "cnr keeps its own",
    "upstream_failures": "cnr keeps its own",
    "rag_ingest_jobs": "its files are in Supabase Storage; the chunks are copied"}
WHERE = {"external_foods_cache": "source <> 'fatsecret'"}  # its terms: a day at most
SETTINGS = ("set timezone = 'UTC'", "set datestyle = 'ISO, YMD'", "set extra_float_digits = 3",
            "set intervalstyle = 'postgres'", "set statement_timeout = 0")
COLUMNS = """select c.relname, array_agg(a.attname::text order by a.attnum)
             from pg_class c join pg_attribute a on a.attrelid = c.oid
             where c.relnamespace = 'public'::regnamespace and c.relkind in ('r', 'p')
               and a.attnum > 0 and not a.attisdropped
             group by 1"""


class Stop(Exception):
    pass


def name(table):
    return sql.Identifier("public", table)


def listed(columns):
    return sql.SQL(", ").join(map(sql.Identifier, columns))


def fill(text, **parts):
    return sql.SQL(text).format(**parts)


def fingerprint(conn, rows, columns):
    """(count, checksum) of a query's rows, whatever their order."""
    return conn.execute(fill(
        "select count(*), md5(string_agg(h, '' order by h collate \"C\")) from "
        "(select md5(row({columns})::text) as h from ({rows}) as r) as s",
        columns=listed(columns), rows=rows)).fetchone()


def transfer(old, new, rows, table, columns):
    with (old.cursor().copy(fill("copy ({rows}) to stdout", rows=rows)) as out,
          new.cursor().copy(fill("copy {table} ({columns}) from stdin", table=table,
                                 columns=listed(columns))) as into):
        for data in out:
            into.write(data)


def merge(old, new, table, rows, columns, write=True):
    """(columns compared, fingerprint of the rows the source has too). An "id" that is only a counter stays this database's own."""
    key = MERGED[table]
    kept = [c for c in columns if c != "id" or c in key]
    new.execute(fill("create temp table arriving on commit drop as select {c} from {t} limit 0",
                     c=listed(columns), t=name(table)))
    transfer(old, new, rows, sql.Identifier("arriving"), columns)
    same = sql.SQL(" and ").join(fill("t.{k} = a.{k}", k=sql.Identifier(k)) for k in key)
    if write:
        new.execute(fill("delete from {t} t using arriving a where {same}", t=name(table),
                         same=same))
        new.execute(fill("insert into {t} ({c}) select {c} from arriving", t=name(table),
                         c=listed(kept)))
    arrived = fill("select t.* from {t} t join arriving a on {same}", t=name(table), same=same)
    result = fingerprint(new, arrived, kept)
    new.execute("drop table arriving")
    return kept, result


def counter(conn, table):
    """The sequence behind "id", or None."""
    return conn.execute("select pg_get_serial_sequence(%s, 'id')", (f"public.{table}",)
                        ).fetchone()[0]


def move_counter(old, new, table):
    """New ids start after every id ever used. A reused key id would open a deleted key's data."""
    ours, theirs = counter(new, table), counter(old, table)
    if not ours:
        return
    used = new.execute(fill("select coalesce(max(id), 0) from {t}", t=name(table))).fetchone()[0]
    for conn, sequence in ((old, theirs), (new, ours)):
        if sequence:
            last, called = conn.execute(f"select last_value, is_called from {sequence}").fetchone()
            used = max(used, last if called else 0)
    if used:
        new.execute("select setval(%s, %s)", (ours, used))


def only_here(old, new, table):
    keys = listed(OWNED[table])
    query = fill("select {keys} from {t}", keys=keys, t=name(table))
    return len(set(new.execute(query)) - set(old.execute(query)))


def plan(old, new, replace):
    """{table: columns}, after every reason not to start."""
    theirs, ours = dict(old.execute(COLUMNS).fetchall()), dict(new.execute(COLUMNS).fetchall())
    problems, wanted = [], [*REPLACED, *OWNED, *MERGED]
    for table in wanted:
        if table not in theirs:
            problems.append(f"{table} is not in the source")
        elif table not in ours:
            problems.append(f"{table} is not in cnr: run `make tables` first")
        else:
            lost = set(theirs[table]) - set(ours[table])
            if lost:
                problems.append(f"{table} has columns that cnr lacks: {', '.join(sorted(lost))}")
            elif table in OWNED and not replace:
                extra = only_here(old, new, table)
                if extra:
                    problems.append(f"{table} has {extra} row(s) that are only in cnr. "
                                    "--replace deletes them")
    unknown = sorted(set(theirs) - set(wanted) - set(LEFT))
    if unknown:
        problems.append(f"the source has tables this script does not know: {', '.join(unknown)}")
    if problems:
        raise Stop("\n".join(f"  {p}" for p in problems))
    return {table: theirs[table] for table in wanted}


def chosen(table, columns, no_demo):
    """The source rows to copy, as a query."""
    where = WHERE.get(table, "true")
    if table == "surveillance_records" and no_demo:
        where = "source is distinct from 'demo'"
    return fill("select {c} from {t} where " + where, c=listed(columns), t=name(table))


def copy_all(old, new, options):
    """True if every table matches."""
    tables, differ = plan(old, new, options.replace), 0
    print(f"{'table':<30} {'source':>8} {'cnr':>8}")
    for table, columns in tables.items():
        rows, compared = chosen(table, columns, options.no_demo), columns
        if table in MERGED:
            compared, result = merge(old, new, table, rows, columns, not options.check)
        elif options.check:
            result = fingerprint(new, fill("select * from {t}", t=name(table)), columns)
        else:
            new.execute(fill("truncate {t}", t=name(table)))
            transfer(old, new, rows, name(table), columns)
            if "id" in columns:
                move_counter(old, new, table)
            result = fingerprint(new, fill("select * from {t}", t=name(table)), columns)
        expected = fingerprint(old, rows, compared)
        differ += expected != result
        print(f"{table:<30} {expected[0]:>8} {result[0]:>8}  "
              f"{'ok' if expected == result else 'DIFFERENT'}", flush=True)
    if not options.check:
        print("{} accounts found, {} added".format(*import_users.copy(old, new)))
    print("\nNot copied:")
    for table, why in LEFT.items():
        print(f"  {table}: {why}")
    return not differ


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Copy the live rows from Supabase into cnr.")
    for option in ("check", "no-demo", "replace"):
        parser.add_argument(f"--{option}", action="store_true")
    options = parser.parse_args(arguments)
    source, target = os.environ.get("SOURCE_DATABASE_URL"), os.environ.get("DATABASE_URL")
    if not source or not target:
        sys.exit("Set SOURCE_DATABASE_URL (Supabase) and DATABASE_URL (cnr).")
    if source == target:
        sys.exit("Both addresses are the same database.")
    try:
        with (psycopg.connect(source, prepare_threshold=None) as old,
              psycopg.connect(target, prepare_threshold=None) as new):
            for conn in (old, new):
                for setting in SETTINGS:
                    conn.execute(setting)
                conn.commit()
            old.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
            old.read_only = True
            same = copy_all(old, new, options)
            if options.check or not same:
                new.rollback()
    except Stop as reasons:
        sys.exit(f"Nothing was changed:\n{reasons}")
    except psycopg.Error as problem:
        # Only the kind of error: its text can hold a row, and a failed login the address
        sys.exit(f"Nothing was changed: {type(problem).__name__} "
                 f"{problem.sqlstate or '(could not connect)'}")
    if options.check:
        print("\nChecked only. Nothing was changed.")
    elif same:
        print("\nDone. Every table matches.")
    else:
        sys.exit("\nSome tables differ, so nothing was changed.")
    return same


if __name__ == "__main__":
    main()
