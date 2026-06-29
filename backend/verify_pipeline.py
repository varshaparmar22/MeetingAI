"""Verify the Sprint 2 pipeline wiring: migration (read path) + worker startup + enqueue fix."""
import asyncio
import time
from fastapi.testclient import TestClient
from app.main import app
from app.services.db_job_queue import db_job_queue, DBJob

passes = fails = 0
def check(label, cond, detail=""):
    global passes, fails
    if cond:
        passes += 1; print(f"[PASS] {label}")
    else:
        fails += 1; print(f"[FAIL] {label} :: {detail}")

S = str(int(time.time()))
EMAIL = f"pipe_{S}@example.com"

# `with TestClient` runs the lifespan -> init_db (creates async_jobs) + registers worker
with TestClient(app) as client:
    check("worker 'process_meeting_file' registered", "process_meeting_file" in db_job_queue.workers)

    r = client.post("/api/v1/auth/register", json={"email": EMAIL, "password": "Password123!", "first_name": "Pipe", "last_name": "Line"})
    token = r.json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}

    r = client.post("/api/v1/workspaces", headers=h, json={"name": "Pipe WS", "slug": f"pipe-{S}"})
    ws_id = r.json()["id"]

    # The key fix: this used to 500 (column meetings.s3_key does not exist)
    r = client.get("/api/v1/meetings", headers={**h, "X-Workspace-ID": ws_id})
    check("GET /meetings -> 200 (read path fixed by migration)", r.status_code == 200, r.text)
    check("meetings list is empty []", r.json() == [], r.text)

# async_jobs table exists (created by lifespan init_db); enqueue with 2 string args must serialize
res = asyncio.run(db_job_queue.enqueue("process_meeting_file", "mid-123", "s3/key.mp3", job_id=f"verify_{S}"))
check("enqueue (2 string args) -> success", res.get("success"), str(res))

sess = db_job_queue.SessionLocal()
job = sess.query(DBJob).filter(DBJob.id == f"verify_{S}").first()
check("async_jobs row created", job is not None)
check("args serialized as JSON list (no Session)", job is not None and job.args == ["mid-123", "s3/key.mp3"], str(job.args if job else None))
# cleanup the synthetic job so the worker never tries to process a fake meeting
if job:
    sess.delete(job); sess.commit()
sess.close()

print(f"\n==== RESULT: {passes} passed, {fails} failed ====")
import sys; sys.exit(1 if fails else 0)
