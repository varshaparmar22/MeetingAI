"""Tests for /api/v1/meetings/* endpoints."""
import uuid
from tests.conftest import minimal_wav, uid

BASE = "/api/v1/meetings"


def _ws_headers(user, workspace):
    return {**user["headers"], "X-Workspace-ID": workspace["id"]}


# ── list ──────────────────────────────────────────────────────────────────────

def test_list_meetings_empty(client, workspace, user):
    r = client.get(f"{BASE}/", headers=_ws_headers(user, workspace))
    assert r.status_code == 200
    assert r.json() == []


def test_list_meetings_requires_workspace_header(client, user):
    r = client.get(f"{BASE}/", headers=user["headers"])
    assert r.status_code == 422


def test_list_meetings_requires_auth(client, workspace):
    r = client.get(f"{BASE}/", headers={"X-Workspace-ID": workspace["id"]})
    assert r.status_code == 401


# ── upload ────────────────────────────────────────────────────────────────────

def test_upload_meeting(client, workspace, user):
    r = client.post(
        f"{BASE}/upload",
        headers=_ws_headers(user, workspace),
        files={"file": ("meeting.wav", minimal_wav(), "audio/wav")},
        data={"title": "Standup"},
    )
    assert r.status_code == 201
    data = r.json()
    assert data["title"] == "Standup"
    assert data["original_filename"] == "meeting.wav"
    assert "id" in data
    assert data["status"] in ("uploaded", "processing")


def test_upload_meeting_default_title(client, workspace, user):
    r = client.post(
        f"{BASE}/upload",
        headers=_ws_headers(user, workspace),
        files={"file": ("my_recording.wav", minimal_wav(), "audio/wav")},
    )
    assert r.status_code == 201
    assert r.json()["title"] == "my_recording"


def test_upload_invalid_format_400(client, workspace, user):
    r = client.post(
        f"{BASE}/upload",
        headers=_ws_headers(user, workspace),
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert r.status_code == 400


def test_upload_case_insensitive_extension(client, workspace, user):
    r = client.post(
        f"{BASE}/upload",
        headers=_ws_headers(user, workspace),
        files={"file": ("meeting.MP3", minimal_wav(), "audio/mpeg")},
        data={"title": "Upper"},
    )
    assert r.status_code == 201


def test_upload_workspace_scoped(client, user, workspace):
    """Meeting uploaded to ws-A should not appear in ws-B."""
    ws_b = client.post("/api/v1/workspaces", headers=user["headers"],
                       json={"name": "WS2", "slug": f"ws2-{uid()}"}).json()
    client.post(
        f"{BASE}/upload",
        headers=_ws_headers(user, workspace),
        files={"file": ("scoped.wav", minimal_wav(), "audio/wav")},
        data={"title": "ScopedMeeting"},
    )
    r = client.get(f"{BASE}/", headers={**user["headers"], "X-Workspace-ID": ws_b["id"]})
    assert r.status_code == 200
    assert all(m["title"] != "ScopedMeeting" for m in r.json())


def test_upload_sets_correct_workspace_id(client, workspace, user):
    r = client.post(
        f"{BASE}/upload",
        headers=_ws_headers(user, workspace),
        files={"file": ("ws.wav", minimal_wav(), "audio/wav")},
        data={"title": "WsCheck"},
    )
    assert r.json()["workspace_id"] == workspace["id"]


def test_upload_requires_auth(client, workspace):
    r = client.post(
        f"{BASE}/upload",
        headers={"X-Workspace-ID": workspace["id"]},
        files={"file": ("x.wav", minimal_wav(), "audio/wav")},
    )
    assert r.status_code == 401


def test_upload_requires_workspace_header(client, user):
    r = client.post(
        f"{BASE}/upload",
        headers=user["headers"],
        files={"file": ("x.wav", minimal_wav(), "audio/wav")},
    )
    assert r.status_code == 422


# ── get ───────────────────────────────────────────────────────────────────────

def test_get_meeting(client, workspace, user):
    up = client.post(
        f"{BASE}/upload",
        headers=_ws_headers(user, workspace),
        files={"file": ("get_test.wav", minimal_wav(), "audio/wav")},
        data={"title": "GetMe"},
    )
    meeting_id = up.json()["id"]
    r = client.get(f"{BASE}/{meeting_id}", headers=_ws_headers(user, workspace))
    assert r.status_code == 200
    assert r.json()["id"] == meeting_id


def test_get_meeting_not_found_404(client, workspace, user):
    r = client.get(f"{BASE}/{uuid.uuid4()}", headers=_ws_headers(user, workspace))
    assert r.status_code == 404


def test_get_meeting_wrong_workspace_404(client, user, other_user):
    """Meeting from ws-A must not be accessible via ws-B."""
    ws_a = client.post("/api/v1/workspaces", headers=user["headers"],
                       json={"name": "A", "slug": f"a-{uid()}"}).json()
    ws_b = client.post("/api/v1/workspaces", headers=other_user["headers"],
                       json={"name": "B", "slug": f"b-{uid()}"}).json()

    up = client.post(
        f"{BASE}/upload",
        headers={**user["headers"], "X-Workspace-ID": ws_a["id"]},
        files={"file": ("x.wav", minimal_wav(), "audio/wav")},
    )
    meeting_id = up.json()["id"]
    r = client.get(f"{BASE}/{meeting_id}",
                   headers={**other_user["headers"], "X-Workspace-ID": ws_b["id"]})
    assert r.status_code == 404


def test_upload_appears_in_list(client, workspace, user):
    client.post(
        f"{BASE}/upload",
        headers=_ws_headers(user, workspace),
        files={"file": ("listed.wav", minimal_wav(), "audio/wav")},
        data={"title": "Listed"},
    )
    r = client.get(f"{BASE}/", headers=_ws_headers(user, workspace))
    titles = [m["title"] for m in r.json()]
    assert "Listed" in titles


# ── transcript / summary (before processing) ─────────────────────────────────
# Seed the meeting directly (no job enqueued) so the background worker can't
# race the assertion by finishing transcription/summarization first.

def _seed_processing_meeting(workspace_id):
    from app.infrastructure.database import SessionLocal
    from app.infrastructure.models import Meeting

    db = SessionLocal()
    try:
        meeting = Meeting(
            workspace_id=workspace_id,
            title="Not Ready Yet",
            original_filename="pending.wav",
            status="processing",
        )
        db.add(meeting)
        db.commit()
        db.refresh(meeting)
        return str(meeting.id)
    finally:
        db.close()


def test_get_transcript_before_ready_202(client, workspace, user):
    meeting_id = _seed_processing_meeting(workspace["id"])
    r = client.get(f"{BASE}/{meeting_id}/transcript", headers=_ws_headers(user, workspace))
    assert r.status_code == 202


def test_get_summary_before_ready_202(client, workspace, user):
    meeting_id = _seed_processing_meeting(workspace["id"])
    r = client.get(f"{BASE}/{meeting_id}/summary", headers=_ws_headers(user, workspace))
    assert r.status_code == 202


# ── job status ────────────────────────────────────────────────────────────────

def test_get_job_status(client, workspace, user):
    up = client.post(
        f"{BASE}/upload",
        headers=_ws_headers(user, workspace),
        files={"file": ("job.wav", minimal_wav(), "audio/wav")},
    )
    meeting_id = up.json()["id"]
    r = client.get(f"{BASE}/{meeting_id}/job-status", headers=_ws_headers(user, workspace))
    assert r.status_code == 200
    data = r.json()
    assert data["meeting_id"] == meeting_id
    assert "status" in data
    assert "progress" in data


# ── delete ────────────────────────────────────────────────────────────────────

def test_delete_meeting(client, workspace, user):
    up = client.post(
        f"{BASE}/upload",
        headers=_ws_headers(user, workspace),
        files={"file": ("del.wav", minimal_wav(), "audio/wav")},
    )
    meeting_id = up.json()["id"]
    r = client.delete(f"{BASE}/{meeting_id}", headers=_ws_headers(user, workspace))
    assert r.status_code == 204


def test_deleted_meeting_not_in_list(client, workspace, user):
    up = client.post(
        f"{BASE}/upload",
        headers=_ws_headers(user, workspace),
        files={"file": ("soft.wav", minimal_wav(), "audio/wav")},
        data={"title": "SoftDel"},
    )
    meeting_id = up.json()["id"]
    client.delete(f"{BASE}/{meeting_id}", headers=_ws_headers(user, workspace))
    meetings = client.get(f"{BASE}/", headers=_ws_headers(user, workspace)).json()
    assert all(m["id"] != meeting_id for m in meetings)


def test_delete_meeting_not_found_404(client, workspace, user):
    r = client.delete(f"{BASE}/{uuid.uuid4()}", headers=_ws_headers(user, workspace))
    assert r.status_code == 404
