"""Copy accounts from Supabase Auth into cnr_users, keeping ids so keys stay attached.

    SOURCE_DATABASE_URL=... DATABASE_URL=... python tools/import_users.py

Password hashes go straight from one database to the other, never to a file. People who
only ever used Google or Facebook arrive without a password and set one by email link.
Safe to run again: accounts already here are left alone.
"""

import os
import sys

import psycopg

READ = """select id, lower(email), nullif(encrypted_password, ''), email_confirmed_at,
                 created_at
          from auth.users
          where email is not null and email <> '' and deleted_at is null
          order by email_confirmed_at is null, created_at"""
WRITE = """insert into public.cnr_users (id, email, password_hash, confirmed_at, created_at)
           values (%s, %s, %s, %s, coalesce(%s, now())) on conflict do nothing"""


def copy(old, new):
    """(accounts found, accounts added)."""
    users = old.execute(READ).fetchall()
    return len(users), sum(new.execute(WRITE, user).rowcount for user in users)


def main():
    source, target = os.environ.get("SOURCE_DATABASE_URL"), os.environ.get("DATABASE_URL")
    if not source or not target:
        sys.exit("Set SOURCE_DATABASE_URL (Supabase) and DATABASE_URL (cnr).")
    with psycopg.connect(source) as old, psycopg.connect(target) as new:
        old.read_only = True
        print("{} accounts found, {} added.".format(*copy(old, new)))


if __name__ == "__main__":
    main()
