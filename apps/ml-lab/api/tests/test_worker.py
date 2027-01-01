"""The worker beside the API: the API queues, the worker runs. Made-up data."""
import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_tmp}/test.db")
os.environ.setdefault("BOOTSTRAP_ADMIN_KEY", "x" * 40)

import io  # noqa: E402
import json  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import surveillance_sync, worker  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.main import app, settings  # noqa: E402
from app.models import Exploration, SyncState, utcnow  # noqa: E402

ADMIN = {"Authorization": "Bearer " + os.environ["BOOTSTRAP_ADMIN_KEY"]}
ROWS = "age,weight,group\n" + "\n".join(f"{20 + i % 40},{50 + i % 30},{'ab'[i % 2]}" for i in range(120))


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(get_settings(), "jobs_in_worker", True)
    assert settings is get_settings()
    with TestClient(app) as c:
        yield c
        while worker.heavy_job():
            pass


def explore(client):
    made = client.post("/v1/datasets", json={"name": f"Worker {utcnow()}", "description": "", "sensitivity": "internal"}, headers=ADMIN).json()
    plan = {"drop_duplicates": False, "columns": [{"name": n, "action": "keep"} for n in ("age", "weight", "group")]}
    done = client.post(f"/v1/datasets/{made['id']}/versions", headers=ADMIN, files={"file": ("a.csv", io.BytesIO(ROWS.encode()))},
                       data={"plan": json.dumps(plan), "approval_ref": "Made-up data, no approval needed"})
    assert done.status_code == 201, done.text
    asked = client.post("/v1/explorations", headers=ADMIN, json={"dataset_id": made["id"], "version": 1, "methods": ["clustering"]})
    assert asked.status_code in (201, 202), asked.text
    return asked.json()["id"]


def state(client, job):
    return client.get(f"/v1/explorations/{job}", headers=ADMIN).json()["status"]


def test_the_api_queues_and_the_worker_runs(client):
    job = explore(client)
    assert state(client, job) == "queued"
    assert worker.heavy_job() is True
    assert state(client, job) == "completed"
    assert worker.heavy_job() is False


def test_a_restart_of_the_api_keeps_what_is_queued(client):
    job = explore(client)
    with TestClient(app):   # starts up again
        assert state(client, job) == "queued"


def test_a_job_that_breaks_at_once_is_not_run_for_ever(client, monkeypatch):
    def broken(_):
        raise RuntimeError("made up")
    monkeypatch.setitem(worker.HEAVY, Exploration, broken)
    job = explore(client)
    assert worker.heavy_job() is True
    assert state(client, job) == "failed"
    assert worker.heavy_job() is False


def test_a_sync_runs_when_asked_or_due_and_tells_the_api(client, monkeypatch):
    runs = []

    def run_once(_, trigger, actor):
        runs.append((trigger, actor))
        return {"state": "completed", "trigger": trigger, "started_at": utcnow(), "results": []}
    monkeypatch.setattr(surveillance_sync, "config_problem", lambda s: None)
    monkeypatch.setattr(surveillance_sync, "run_once", run_once)
    with SessionLocal() as db:
        for row in db.query(SyncState):
            db.delete(row)
        db.commit()
    assert worker.sync() is True and worker.sync() is False   # due at first, then not for a day
    url = "/v1/sync/surveillance"
    assert client.post(url + "/run", headers=ADMIN).status_code == 202
    assert client.get(url, headers=ADMIN).json()["running"] is True
    assert client.post(url + "/run", headers=ADMIN).status_code == 409   # already waiting
    assert worker.sync() is True
    found = client.get(url, headers=ADMIN).json()
    assert found["running"] is False and found["last_run"]["trigger"] == "manual"
    assert runs == [("schedule", None), ("manual", "bootstrap-admin")]
    surveillance_sync.LAST_RUN.clear()


def test_http_is_allowed_only_inside_docker():
    from app import integration
    from app.config import Settings
    def asked(url):
        return integration.config_problem(Settings(environment="production", cnr_api_base_url=url))
    assert asked("http://api:8000") is None
    assert "https" in asked("http://api.example.org")
