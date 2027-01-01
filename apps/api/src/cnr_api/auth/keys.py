"""API keys in the api_keys table. Only a SHA-256 of each key is stored."""

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass, field

from psycopg.rows import dict_row

ROOT_ROLE_RANK = {"reviewer": 1, "admin": 2}
ROLES = tuple(ROOT_ROLE_RANK)
SCOPE = re.compile(r"system/(\*|[A-Z][A-Za-z]+)\.(read|write|\*)")


@dataclass(frozen=True)
class Caller:
    label: str
    role: str
    key_id: int | None = None
    is_root: bool = False
    scopes: tuple = field(default=())
    owner_id: str | None = None


def parse_scopes(value):
    """((type, level), ...), or None if any part is not a system scope."""
    if value is None:
        return ()
    parts = value if isinstance(value, list) else re.split(r"[\s,]+", str(value))
    out = []
    for part in (str(p).strip() for p in parts):
        if part:
            match = SCOPE.fullmatch(part)
            if not match:
                return None
            out.append((match[1], match[2]))
    return tuple(out)


def hashed(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


def is_root(token, root_key):
    return hmac.compare_digest(token.encode(), root_key.encode())


def find(conn, token):
    """The Caller for a live key, or None. Also records when the key was used."""
    row = conn.cursor(row_factory=dict_row).execute(
        "update public.api_keys set last_used_at = now() "
        "where key_hash = %s and revoked_at is null returning id, label, role, fhir_scopes, "
        "owner_user_id",
        (hashed(token),)).fetchone()
    if not row:
        return None
    scopes = parse_scopes(row["fhir_scopes"])
    if scopes is None:
        return None  # unreadable scopes must not widen a key's access
    return Caller(row["label"], row["role"] or "", row["id"], scopes=scopes,
                  owner_id=str(row["owner_user_id"]) if row.get("owner_user_id") else None)


COLUMNS = ("id, label, role, fhir_scopes, key_prefix, owner_email, created_at, last_used_at, "
           "revoked_at")


def listing(conn):
    return conn.cursor(row_factory=dict_row).execute(
        f"select {COLUMNS} from public.api_keys order by created_at desc limit 200").fetchall()


def create(conn, label, role, scopes, by=None):
    """(raw key, stored row). The raw key is never stored."""
    raw = f"cnr_{secrets.token_hex(32)}"
    row = conn.cursor(row_factory=dict_row).execute(
        "insert into public.api_keys (key_hash, label, role, fhir_scopes, key_prefix, created_by) "
        f"values (%s, %s, %s, %s, %s, %s) returning {COLUMNS}",
        (hashed(raw), label, role, scopes, raw[:12], by)).fetchone()
    return raw, row


def revoke(conn, key_id, by=None):
    """Revoking twice keeps who did it first, and when."""
    return conn.cursor(row_factory=dict_row).execute(
        "update public.api_keys set revoked_at = coalesce(revoked_at, now()), "
        "revoked_by = case when revoked_at is null then %s else revoked_by end where id = %s "
        f"returning {COLUMNS}", (by, key_id)).fetchone()
