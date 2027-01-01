"""Telegram messages about API keys and new accounts, from keyNotify.js and signupNotify.js.

The key itself, its prefix, the person's address and their id are never sent.
"""

from cnr_api.core.notify import notify

KEY_QUIET, PERSON_QUIET = 6 * 3600, 30 * 86400


def key_made(key_id, label, role, owner):
    notify("key.created", {"id": key_id, "owner": owner, "label": label, "role": role},
           f"key.created:{key_id}", KEY_QUIET)


def key_revoked(key_id, owner):
    notify("key.revoked", {"id": key_id, "owner": owner}, f"key.revoked:{key_id}", KEY_QUIET)


def first_key(user_id, label):
    notify("user.new", {"via": "first API key", "label": label}, f"user.new:{user_id}",
           PERSON_QUIET)


def joined(user_id, method):
    notify("user.signup", {"method": method, "confirmed": "yes"}, f"user.signup:{user_id}",
           PERSON_QUIET)
