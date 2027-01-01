"""Keeps each developer's user data separate, ported from userScope.js.

The id a client picks is stored with its owner in front, so another developer sending the same id
reaches a different row.
"""

from cnr_api.research import jsvalues as js

MAX_CLIENT_ID = 200


class Refused(ValueError):
    def __init__(self, message, status):
        super().__init__(message)
        self.status = status


def owner(caller):
    if not caller:
        return None
    if caller.is_root:
        return "root"
    if caller.owner_id:
        return f"u:{caller.owner_id}"
    return None if caller.key_id is None else f"k:{caller.key_id}"


def scoped_id(caller, given, field="user_id"):
    tag = owner(caller)
    if not tag:
        raise Refused("A valid API key is required for user data", 401)
    client_id = "" if given is None else js.trim(js.well_formed(js.string(given)))
    if not client_id:
        raise Refused(f"'{field}' is required", 400)
    if len(client_id) > MAX_CLIENT_ID:
        raise Refused(f"'{field}' must be {MAX_CLIENT_ID} characters or fewer", 400)
    return f"{tag}:{client_id}"


def unscoped(caller, row, field="user_id"):
    tag = owner(caller)
    value = row.get(field)
    if tag and isinstance(value, str) and value.startswith(f"{tag}:"):
        return row | {field: value[len(tag) + 1:]}
    return row
