"""Tests for the PostgreSQL job queue and background worker wiring."""
import asyncio
from tests.conftest import uid, minimal_wav

from app.services.db_job_queue import db_job_queue, DBJob
from app.infrastructure.database import SessionLocal


# ── worker registration ───────────────────────────────────────────────────────

def test_worker_registered(client):
    """The lifespan must register process_meeting_file before any request."""
    assert "process_meeting_file" in db_job_queue.workers


# ── job enqueue ───────────────────────────────────────────────────────────────

def test_enqueue_creates_job(client):
    job_id = f"pytest_{uid()}"
    result = asyncio.run(
        db_job_queue.enqueue("process_meeting_file", "mid-test", "s3/test.mp3", job_id=job_id)
    )
    assert result["success"] is True

    db = SessionLocal()
    try:
        job = db.query(DBJob).filter(DBJob.id == job_id).first()
        assert job is not None
    finally:
        if job:
            db.delete(job)
            db.commit()
        db.close()


def test_job_args_serialized_as_list(client):
    """Args must be stored as a JSON list, not a Session or other non-serializable type."""
    job_id = f"pytest_args_{uid()}"
    asyncio.run(
        db_job_queue.enqueue("process_meeting_file", "mid-456", "s3/key.mp3", job_id=job_id)
    )
    db = SessionLocal()
    try:
        job = db.query(DBJob).filter(DBJob.id == job_id).first()
        assert isinstance(job.args, list)
        assert job.args == ["mid-456", "s3/key.mp3"]
    finally:
        if job:
            db.delete(job)
            db.commit()
        db.close()


# ── meetings read path ────────────────────────────────────────────────────────

def test_meetings_endpoint_not_500(client, workspace, user):
    """GET /meetings must return 200, not a 500 from a missing migration column."""
    r = client.get(
        "/api/v1/meetings/",
        headers={**user["headers"], "X-Workspace-ID": workspace["id"]},
    )
    assert r.status_code == 200


def test_meetings_list_returns_list(client, workspace, user):
    r = client.get(
        "/api/v1/meetings/",
        headers={**user["headers"], "X-Workspace-ID": workspace["id"]},
    )
    assert isinstance(r.json(), list)


# ── upload → status round-trip ────────────────────────────────────────────────

def test_upload_enqueues_and_status_reflects_meeting_id(client, workspace, user):
    """After upload, job-status must report the correct meeting_id."""
    up = client.post(
        "/api/v1/meetings/upload",
        headers={**user["headers"], "X-Workspace-ID": workspace["id"]},
        files={"file": ("pipeline.wav", minimal_wav(), "audio/wav")},
        data={"title": "Pipeline"},
    )
    assert up.status_code == 201
    meeting_id = up.json()["id"]

    r = client.get(
        f"/api/v1/meetings/{meeting_id}/job-status",
        headers={**user["headers"], "X-Workspace-ID": workspace["id"]},
    )
    assert r.status_code == 200
    assert r.json()["meeting_id"] == meeting_id
