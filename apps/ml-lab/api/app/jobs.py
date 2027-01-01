"""The service is small, so only one heavy background job (training run, exploration, hotspot analysis or NLP training run) may run at a time."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .models import Exploration, Experiment, HotspotAnalysis, LlmEvalRun, NlpTrainingRun, utcnow

STALE_MINUTES = 30   # a job older than this is treated as dead (for example, lost in a restart)
INTERRUPTED = {"error": "Interrupted by a service restart. Start it again."}


def another_job_running(db: Session) -> bool:
    now = utcnow().replace(microsecond=0)
    for table in (Experiment, Exploration, HotspotAnalysis, NlpTrainingRun):
        for row in db.scalars(select(table).where(table.status.in_(["queued", "running"]))):
            if (now - row.created_at).total_seconds() < STALE_MINUTES * 60:
                return True
    return False


def start_job(background, run, job_id: int) -> None:
    """Runs the job after the reply is sent. With a worker, its "queued" row is enough: the worker finds it."""
    if not get_settings().jobs_in_worker:
        background.add_task(run, job_id)


def fail_interrupted(db: Session, statuses: list[str]) -> None:
    """A restart kills what was running. Say so instead of leaving it 'running' for ever."""
    for table in (Experiment, Exploration, HotspotAnalysis, NlpTrainingRun):
        for row in db.scalars(select(table).where(table.status.in_(statuses))):
            fail(row)
    for run in db.scalars(select(LlmEvalRun).where(LlmEvalRun.status.in_(statuses))):
        run.status, run.stop_reason, run.finished_at = "stopped", "restart", utcnow()    # results already saved are kept
    db.commit()


def fail(row) -> None:
    row.status, row.finished_at = "failed", utcnow()
    setattr(row, "metrics_json" if isinstance(row, Experiment) else "results_json", dict(INTERRUPTED))
