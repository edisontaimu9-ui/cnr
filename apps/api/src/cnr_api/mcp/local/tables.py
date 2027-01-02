"""The printed tables behind these tools: growth standards, and tables from books and guidelines.

They never go in the repository. Each is one private row of clinical_reference_values, with the
condition 'bedside_tools', the table's name as its topic, and the whole table as its value.
"""

import logging

import psycopg

from cnr_api.core.config import settings
from cnr_api.mcp.results import Refused

log = logging.getLogger(__name__)


def table(name):
    try:
        with psycopg.connect(settings.database_url, connect_timeout=5, autocommit=True) as conn:
            row = conn.execute(
                "select value from public.clinical_reference_values "
                "where condition = 'bedside_tools' and topic = %s and active limit 1",
                (name,)).fetchone()
    except psycopg.Error:
        log.warning("could not read the table %s", name, exc_info=True)
        raise Refused("The reference tables cannot be read right now. Please try again.") from None
    if not row:
        raise Refused("The reference table that this needs is not loaded on this server yet.")
    return row[0]
