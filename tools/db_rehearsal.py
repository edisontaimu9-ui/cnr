"""Rehearse moving the public schema from Supabase into a throwaway Postgres.

Prints table names, row counts and match results only, never rows.
SRC_PSQL, SRC_DUMP and DST_PSQL are the commands used to reach each database.
"""

import os
import re
import shlex
import subprocess
import sys

SRC_PSQL = shlex.split(os.environ["SRC_PSQL"])
SRC_DUMP = shlex.split(os.environ["SRC_DUMP"])
DST_PSQL = shlex.split(os.environ["DST_PSQL"])
QUIET = ["-X", "-qAt"]

PREPARE = """
create schema if not exists extensions;
create extension if not exists vector with schema public;
create extension if not exists pg_trgm with schema public;
create extension if not exists fuzzystrmatch with schema public;
create extension if not exists pgcrypto with schema extensions;
create extension if not exists "uuid-ossp" with schema extensions;
do $$ declare r text; begin
  foreach r in array array['anon','authenticated','service_role'] loop
    if not exists (select 1 from pg_roles where rolname = r) then
      execute format('create role %I nologin', r);
    end if;
  end loop;
end $$;
"""

# One row per check: kind|name|count|checksum
FINGERPRINT = r"""
set timezone = 'UTC';
set datestyle = 'ISO, YMD';
set extra_float_digits = 3;
set search_path = '';
select format(
  'select %L, %L, count(*), coalesce(md5(string_agg(h, %L order by h collate "C")), %L)
   from (select md5(t::text) h from public.%I t) s', 'table', relname, '', '-', relname)
from pg_class
where relnamespace = 'public'::regnamespace and relkind in ('r', 'p')
order by relname
\gexec
select 'objects', 'indexes', count(*), '-' from pg_indexes where schemaname = 'public';
select 'objects', 'constraints', count(*), '-' from pg_constraint
  where connamespace = 'public'::regnamespace and contype in ('p', 'f', 'u', 'c');
select 'objects', 'functions', count(*), '-' from pg_proc p
  where p.pronamespace = 'public'::regnamespace
  and not exists (select 1 from pg_depend d where d.objid = p.oid and d.deptype = 'e');
select 'objects', 'views', count(*), '-' from pg_views where schemaname = 'public';
select 'objects', 'policies', count(*), '-' from pg_policies where schemaname = 'public';
select 'sequence', sequencename, coalesce(last_value, 0), '-' from pg_sequences
  where schemaname = 'public' order by sequencename;
"""


SEQUENCES = """
set search_path = '';
select 'sequence', sequencename, coalesce(last_value, 0), '-' from pg_sequences
  where schemaname = 'public';
"""


def matches(key, old, new, before):
    """Sequences ignore snapshots, so the copy may land anywhere the source passed through."""
    if key[0] == "sequence" and old and new and key in before:
        return before[key][0] <= new[0] <= old[0]
    return old == new


def redact(errors):
    """Keep ERROR lines only, without quoted values: they can contain row data."""
    lines = [line for line in errors.splitlines() if "ERROR" in line or "error:" in line]
    return [re.sub(r': ".*', ': "<hidden>"', line)[:200] for line in lines]


def run(command, sql):
    return subprocess.run(command, input=sql, capture_output=True, text=True, check=False)


def parse(output):
    rows = (line.split("|") for line in output.splitlines() if line.count("|") == 3)
    return {(kind, name): (int(count), digest) for kind, name, count, digest in rows}


def read_source():
    """Dump and fingerprint the source from one snapshot, so live writes cannot skew counts."""
    session = subprocess.Popen(
        SRC_PSQL + QUIET + ["-v", "ON_ERROR_STOP=1"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    session.stdin.write(
        "set statement_timeout = 0;\nset idle_in_transaction_session_timeout = 0;\n"
        "begin isolation level repeatable read read only;\nselect pg_export_snapshot();\n"
    )
    session.stdin.flush()
    snapshot = session.stdout.readline().strip()
    if not snapshot:
        _, errors = session.communicate()
        sys.exit("Cannot connect to the source:\n" + "\n".join(redact(errors)))
    dump = run(
        SRC_DUMP + ["--schema=public", "--no-owner", "--no-privileges", f"--snapshot={snapshot}"],
        None,
    )
    if dump.returncode:
        session.kill()
        sys.exit("pg_dump failed:\n" + "\n".join(redact(dump.stderr)))
    output, errors = session.communicate(FINGERPRINT + "commit;\n")
    if session.returncode:
        sys.exit("Source checks failed:\n" + "\n".join(redact(errors)))
    return dump.stdout, parse(output)


def main():
    early = run(SRC_PSQL + QUIET + ["-v", "ON_ERROR_STOP=1"], SEQUENCES)
    if early.returncode:
        sys.exit("Cannot read the source sequences:\n" + "\n".join(redact(early.stderr)))
    before = parse(early.stdout)
    dump, source = read_source()
    prepared = run(DST_PSQL + QUIET + ["-v", "ON_ERROR_STOP=1"], PREPARE)
    if prepared.returncode:
        sys.exit("Cannot prepare the target:\n" + "\n".join(redact(prepared.stderr)))
    dump = re.sub(r"(?m)^CREATE SCHEMA public;$", "", dump)
    restore_errors = redact(run(DST_PSQL + QUIET, dump).stderr)
    checked = run(DST_PSQL + QUIET, FINGERPRINT)
    target = parse(checked.stdout)

    failed = 0
    print(f"{'check':<9} {'name':<30} {'source':>8} {'copy':>8}  result")
    for key in sorted(set(source) | set(target)):
        old, new = source.get(key), target.get(key)
        ok = matches(key, old, new, before)
        failed += not ok
        print(
            f"{key[0]:<9} {key[1]:<30} {old[0] if old else '-':>8} "
            f"{new[0] if new else '-':>8}  {'ok' if ok else 'DIFFERENT'}"
        )
    print(f"\n{len(restore_errors)} restore errors")
    for line in restore_errors[:40]:
        print(" ", line)
    print(f"{failed} checks differ")
    sys.exit(1 if failed or restore_errors or not source else 0)


if __name__ == "__main__":
    main()
