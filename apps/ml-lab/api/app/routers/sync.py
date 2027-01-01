"""Status and manual trigger for the automatic CNR surveillance sync (see app/surveillance_sync.py). Admin only."""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .. import audit, surveillance_sync, training_sync
from ..config import get_settings
from ..db import get_db
from ..models import SyncState, utcnow
from ..security import Principal, require

router = APIRouter(prefix="/v1/sync", tags=["sync"])


def _worker_state(db: Session, name: str, module) -> bool | None:
    """With a worker, the last run is kept in the database: load it, and say whether one is running or waiting to."""
    if not get_settings().jobs_in_worker:
        return None
    row = db.get(SyncState, name)
    module.LAST_RUN.clear()
    module.LAST_RUN.update((row and row.last_run_json) or {})
    return bool(row and (row.running or row.requested_at))


def _start(db: Session, background: BackgroundTasks, name: str, module, actor: str) -> None:
    if not get_settings().jobs_in_worker:
        background.add_task(module.run_once, get_settings(), "manual", actor)
        return
    row = db.get(SyncState, name) or SyncState(name=name)
    row.requested_at, row.requested_by = utcnow(), actor
    db.add(row)
    db.commit()


@router.get("/surveillance", dependencies=[Depends(require("read:integration"))])
def surveillance_status(db: Session = Depends(get_db)):
    running = _worker_state(db, "surveillance", surveillance_sync)
    out = surveillance_sync.status(get_settings())
    return out if running is None else {**out, "running": running}


@router.post("/surveillance/run", status_code=202)
def surveillance_run(request: Request, background: BackgroundTasks,
                     p: Principal = Depends(require("manage:sync")), db: Session = Depends(get_db)):
    """Starts a sync now (the same work the schedule does). Poll GET /v1/sync/surveillance for the outcome."""
    s = get_settings()
    bad = surveillance_sync.config_problem(s)
    if bad:
        raise HTTPException(409, bad)
    if surveillance_sync._lock.locked() or _worker_state(db, "surveillance", surveillance_sync):
        raise HTTPException(409, "A sync is already running.")
    audit.record(db, "surveillance_sync.started", principal=p, request=request, detail={"trigger": "manual"})
    _start(db, background, "surveillance", surveillance_sync, p.name)
    return {"status": "started"}


@router.get("/training", dependencies=[Depends(require("read:integration"))])
def training_status(db: Session = Depends(get_db)):
    """Every catalogue model with what CNR can feed it (or why not), the dataset it fills and the last run."""
    running = _worker_state(db, "training", training_sync)
    out = training_sync.status(get_settings(), db)
    return out if running is None else {**out, "running": running}


@router.post("/training/run", status_code=202)
def training_run(request: Request, background: BackgroundTasks,
                 p: Principal = Depends(require("manage:sync")), db: Session = Depends(get_db)):
    """Starts a training-data sync now (the same work the schedule does). Poll GET /v1/sync/training for the outcome."""
    s = get_settings()
    bad = training_sync.config_problem(s)
    if bad:
        raise HTTPException(409, bad)
    if training_sync._lock.locked() or _worker_state(db, "training", training_sync):
        raise HTTPException(409, "A training-data sync is already running.")
    audit.record(db, "training_sync.started", principal=p, request=request, detail={"trigger": "manual"})
    _start(db, background, "training", training_sync, p.name)
    return {"status": "started"}
