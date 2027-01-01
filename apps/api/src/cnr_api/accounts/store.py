"""Accounts, sessions and email links in Postgres. Tokens are stored only as hashes."""

import secrets

import bcrypt
from psycopg.rows import dict_row

from cnr_api.auth.keys import hashed
from cnr_api.core.config import settings

SESSION_DAYS = 30
ADMIN_HOURS = 12  # the admin pages ask for a new sign-in after this
LINK_MINUTES = 60
# Compared against when there is no such account, so both answers take as long.
_NOBODY = bcrypt.hashpw(b"nobody", bcrypt.gensalt())


def hash_password(password):
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def matches(password, stored):
    try:
        same = bcrypt.checkpw(password.encode()[:72], stored.encode() if stored else _NOBODY)
    except ValueError:
        return False
    return same and bool(stored)


def _rows(conn):
    return conn.cursor(row_factory=dict_row)


def by_email(conn, email):
    return _rows(conn).execute(
        "select id, email, password_hash, confirmed_at from public.cnr_users where email = %s",
        (email,)).fetchone()


def account_for(conn, email):
    """The account for an address, made (with no password yet) if there is none."""
    conn.execute("insert into public.cnr_users (email) values (%s) on conflict (email) "
                 "do nothing", (email,))
    return by_email(conn, email)


def new_link(conn, user_id):
    """A one-use token for setting the password. Replaces any earlier one."""
    token = secrets.token_urlsafe(32)
    conn.execute("delete from public.cnr_email_links where user_id = %s", (user_id,))
    conn.execute(
        "insert into public.cnr_email_links (token_hash, user_id, expires_at) "
        "values (%s, %s, now() + make_interval(mins => %s))",
        (hashed(token), user_id, LINK_MINUTES))
    return token


def set_password(conn, link, password):
    """Use a link: set the password, confirm the address, sign out everywhere else."""
    with conn.transaction():
        row = conn.execute(
            "delete from public.cnr_email_links where token_hash = %s and expires_at > now() "
            "returning user_id", (hashed(link),)).fetchone()
        if not row:
            return None
        conn.execute(
            "update public.cnr_users set password_hash = %s, "
            "confirmed_at = coalesce(confirmed_at, now()) where id = %s",
            (hash_password(password), row[0]))
        conn.execute("delete from public.cnr_sessions where user_id = %s", (row[0],))
        return row[0]


def just_joined(conn, user_id):
    """Whether the address was first confirmed in the last minute."""
    return conn.execute("select confirmed_at > now() - interval '1 minute' from public.cnr_users "
                        "where id = %s", (user_id,)).fetchone()[0]


def new_session(conn, user_id):
    token = f"cnrs_{secrets.token_hex(32)}"
    conn.execute("delete from public.cnr_sessions where expires_at < now()")
    conn.execute(
        "insert into public.cnr_sessions (token_hash, user_id, expires_at) "
        "values (%s, %s, now() + make_interval(days => %s))",
        (hashed(token), user_id, SESSION_DAYS))
    return token


def session_user(conn, token):
    return _rows(conn).execute(
        "select u.id, u.email, u.confirmed_at from public.cnr_sessions s "
        "join public.cnr_users u on u.id = s.user_id "
        "where s.token_hash = %s and s.expires_at > now()", (hashed(token),)).fetchone()


def admin_of(conn, token):
    """(email, whether the sign-in is recent enough) for an address in ADMIN_EMAILS, or None."""
    listed = {e.strip().lower() for e in settings.admin_emails.split(",") if e.strip()}
    if not listed:
        return None
    row = conn.execute(
        "select u.email, s.expires_at > now() + make_interval(days => %s, hours => %s) "
        "from public.cnr_sessions s join public.cnr_users u on u.id = s.user_id "
        "where s.token_hash = %s and s.expires_at > now() and u.confirmed_at is not null",
        (SESSION_DAYS, -ADMIN_HOURS, hashed(token))).fetchone()
    return row if row and row[0] in listed else None


def end_session(conn, token):
    conn.execute("delete from public.cnr_sessions where token_hash = %s", (hashed(token),))


def new_login_code(conn, user_id):
    """Carries a social sign-in to the account page. Works once, for two minutes."""
    code = secrets.token_urlsafe(32)
    conn.execute("delete from public.cnr_login_codes where expires_at < now()")
    conn.execute(
        "insert into public.cnr_login_codes (code_hash, user_id, expires_at) "
        "values (%s, %s, now() + interval '2 minutes')", (hashed(code), user_id))
    return code


def use_login_code(conn, code):
    """(user id, email), or None."""
    return conn.execute(
        "with used as (delete from public.cnr_login_codes where code_hash = %s "
        "and expires_at > now() returning user_id) "
        "select u.id, u.email from used join public.cnr_users u on u.id = used.user_id",
        (hashed(code),)).fetchone()
