"""The background worker: python -m cnr_api.worker

Turns uploaded documents into chunks as they arrive, and once an hour condenses each session's
memory and removes old counts. Every five minutes it checks that everything is working, and sends the
summary emails, the surveillance report and the DHIS2 totals when they are due. It also asks
PayChangu about payments that nobody came back from.
"""

import datetime
import logging
import signal
import sys
import threading
import time

import psycopg

from cnr_api import payments
from cnr_api.ai import jobs, routes, store
from cnr_api.core import health, monitoring, summary
from cnr_api.core.config import settings
from cnr_api.surveillance import dhis2, report

log = logging.getLogger("cnr_api.worker")
IDLE, TROUBLE = 5, 30


def consolidate_sessions():
    for session_id in store.sessions_to_consolidate(routes.MIN_FACTS):
        try:
            done, reason = routes.consolidate_session(session_id)
            log.info("memory: %s", "one session condensed" if done else reason)
        except Exception:
            log.exception("memory: a session could not be condensed")


def clean_up():
    try:
        with psycopg.connect(settings.database_url, connect_timeout=5, autocommit=True) as conn:
            monitoring.clean_up(conn)
    except psycopg.Error as error:
        log.warning("old request counts were not removed: %s", error)


def hour():
    return datetime.datetime.now(datetime.UTC).replace(minute=0, second=0, microsecond=0)


def step(last_hour):
    """Do what is due. Returns (the hour memory was last handled, whether there was a job)."""
    now = hour()
    if now != last_hour:
        consolidate_sessions()
        clean_up()
    job = jobs.take()
    if job:
        jobs.run(job)
    return now, bool(job)


def watch():
    """Runs for as long as the worker does, in its own thread, so a long job cannot delay it."""
    while True:
        for work in (health.probe, summary.send_due, report.send_due, dhis2.push_due,
                     payments.recheck_due):
            try:
                work()
            except Exception:
                log.exception("%s.%s failed", work.__module__, work.__name__)
        time.sleep(health.EVERY * 60 - time.time() % (health.EVERY * 60))


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    log.info("worker started")
    threading.Thread(target=watch, daemon=True).start()
    last_hour, trouble = hour(), None
    while True:
        wait = IDLE
        try:
            last_hour, busy = step(last_hour)
            wait, trouble = 0 if busy else IDLE, None
        except psycopg.Error as error:
            # Said once, not every 30 seconds: no database yet, or the tables are not made
            if str(error) != trouble:
                trouble = str(error)
                log.warning("waiting for the database: %s", trouble)
            wait = TROUBLE
        time.sleep(wait)


if __name__ == "__main__":
    main()
