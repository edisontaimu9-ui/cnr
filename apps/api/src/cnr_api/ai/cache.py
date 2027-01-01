"""A short query cache in Valkey. It fails open: no cache, but no breakage."""

import hashlib
import json

import redis

from cnr_api.auth import limits


def _key(prefix, parts):
    return f"{prefix}:{hashlib.sha256('|'.join(parts).encode(errors='replace')).hexdigest()}"


def normalised(text):
    return " ".join(text.lower().split())


def get(prefix, parts):
    try:
        found = limits.client().get(_key(prefix, parts))
        return json.loads(found) if found else None
    except (redis.RedisError, ValueError):
        return None


def put(prefix, parts, value, ttl):
    try:
        limits.client().set(_key(prefix, parts), json.dumps(value), ex=ttl)
    except redis.RedisError:
        pass
