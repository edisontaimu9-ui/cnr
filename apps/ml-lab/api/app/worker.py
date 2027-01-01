"""The laboratory's background worker: `python -m app.worker`, beside an API that has JOBS_IN_WORKER=true.

The API only queues jobs, so a long training run never slows it down, and restarting it loses nothing. Three loops run
side by side, as they did inside the API: heavy jobs one at a time, RAG evaluations, and the syncs with CNR."""
import json
import logging
import signal
import threading
from datetime import timedelta

from sqlalchemy import select

from . import surveillance_sync, training_sync
from .config import get_settings
from .db import SessionLocal
from .jobs import fail, fail_interrupted
from .models import Experiment, Exploration, HotspotAnalysis, LlmEvalRun, NlpTrainingRun, SyncState, utcnow
from .routers.experiments import run_experiment
from .routers.explorations import run_exploration
from .routers.hotspots import run_hotspot
from .routers.llm_eval import run_eval
from .routers.nlp_training import run_training

log = logging.getLogger("cnr-ml")
PAUSE_S = 2.0
HEAVY = {Experiment: run_experiment, Exploration: run_exploration, HotspotAnalysis: run_hotspot, NlpTrainingRun: run_training}
SYNCS = {"surveillance": (surveillance_sync, "surveillance_sync_interval_hours"), "training": (training_sync, "training_sync_interval_hours")}


def heavy_job() -> bool:
    """Runs the job that has waited longest. False when none is waiting."""
    with SessionLocal() as db:
        waiting = [row for table in HEAVY for row in db.scalars(select(table).where(table.status == "queued").order_by(table.id).limit(1))]
        if not waiting:
            return False
        job = min(waiting, key=lambda row: row.created_at)
        table, job_id = type(job), job.id
    _run(table, HEAVY[table], job_id)
    return True


def evaluation() -> bool:
    with SessionLocal() as db:
        job_id = db.scalar(select(LlmEvalRun.id).where(LlmEvalRun.status == "queued").order_by(LlmEvalRun.id).limit(1))
    if job_id is None:
        return False
    _run(LlmEvalRun, run_eval, job_id)
    return True


def _run(table, run, job_id: int) -> None:
    """A job that stops before it has even begun would be picked up again for ever, so it is closed here."""
    log.info("%s %s started", table.__name__, job_id)
    try:
        run(job_id)
    except Exception:
        log.exception("%s %s stopped", table.__name__, job_id)
    with SessionLocal() as db:
        row = db.get(table, job_id)
        if row is not None and row.status in ("queued", "running"):
            if table is LlmEvalRun:
                row.status, row.stop_reason, row.finished_at = "failed", "unexpected_error", utcnow()
            else:
                fail(row)
            db.commit()


def sync() -> bool:
    """Runs the first sync that was asked for, or whose time has come."""
    s = get_settings()
    for name, (module, hours) in SYNCS.items():
        if module.config_problem(s) is not None:
            continue
        every = timedelta(hours=max(1.0, float(getattr(s, hours))))
        with SessionLocal() as db:
            row = db.get(SyncState, name) or SyncState(name=name)
            asked, actor = row.requested_at is not None, row.requested_by
            if not asked and row.started_at is not None and utcnow() - row.started_at < every:
                continue
            row.started_at, row.running, row.requested_at, row.requested_by = utcnow(), True, None, None
            db.add(row)
            db.commit()
        done = None
        try:
            done = module.run_once(s, "manual" if asked else "schedule", actor)
        finally:
            with SessionLocal() as db:
                row = db.get(SyncState, name)
                row.running = False
                if done:
                    row.last_run_json = json.loads(json.dumps(done, default=lambda at: at.isoformat()))
                db.commit()
        return True
    return False


def loop(step, stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            if step():
                continue
        except Exception:
            log.exception("%s failed", step.__name__)
        stop.wait(PAUSE_S)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    with SessionLocal() as db:
        fail_interrupted(db, ["running"])   # what is queued still waits its turn
        for row in db.scalars(select(SyncState)):
            row.running = False
        db.commit()
    stop = threading.Event()
    for name in (signal.SIGTERM, signal.SIGINT):
        signal.signal(name, lambda *_: stop.set())
    for step in (heavy_job, evaluation, sync):
        threading.Thread(target=loop, args=(step, stop), name=step.__name__, daemon=True).start()
    log.info("The laboratory's worker is ready")
    stop.wait()


if __name__ == "__main__":
    main()
