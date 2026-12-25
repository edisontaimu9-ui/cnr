import logging

import psycopg
import redis

from cnr_api.core.config import settings

log = logging.getLogger(__name__)


def database_ok() -> bool:
    try:
        with psycopg.connect(settings.database_url, connect_timeout=2) as conn:
            conn.execute("select 1")
        return True
    except Exception:
        log.exception("database check failed")
        return False


def cache_ok() -> bool:
    try:
        with redis.from_url(settings.valkey_url, socket_connect_timeout=2, socket_timeout=2) as r:
            return bool(r.ping())
    except Exception:
        log.exception("cache check failed")
        return False
