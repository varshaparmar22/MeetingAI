"""
Action-item assignment tests: on-demand matching, send flow (with a fake
email service), idempotency, role gating, unconfigured 503.
"""
import time

from app.infrastructure.database import SessionLocal
from app.infrastructure.models import Meeting

EMP_BASE = "/api/v1/employees"


def _seed_completed_meeting(workspace_id: str, action_items: list) -> str:
    """Insert a completed meeting directly (bypasses the slow Whisper pipeline)."""
    db = SessionLocal()
    try:
        meeting = Meeting(
            workspace_id=workspace_id,
            title="Sprint Sync",
            original_filename="sync.wav",
            status="completed",
            summary="Team synced on the sprint.",
            action_items=action_items,
            key_topics=["sprint"],
        )
        db.add(meeting)
        db.commit()
        db.refresh(meeting)
        return str(meeting.id)
    finally:
        db.close()


def _add_employee(client, ws_headers, name, email):
    r = client.post(EMP_BASE, headers=ws_headers, json={"name": name, "email": email})
    assert r.status_code == 201, r.text
    return r.json()


class FakeEmailService:
    """Records sends instead of talking SMTP. success flag is class-level."""
    sent: list = []
    succeed = True

    def send(self, *, to: str, subject: str, body_text: str) -> dict:
        FakeEmailService.sent.append({"to": to, "subject": subject, "body": body_text})
        if FakeEmailService.succeed:
            return {"success": True, "error": None}
        return {"success": False, "error": "boom"}


ACTIONS = [
    {"item": "Finalize Q3 requirements", "owner": "John Smith", "deadline": "Friday"},
    {"item": "Schedule design review", "owner": "Sarah", "deadline": "Next week"},
    {"item": "Update the runbook", "owner": "Nobody Known"},
]


# ── GET /assignments (proposals) ─────────────────────────────────────────────

def test_get_assignments_proposals(client, workspace):
    _add_employee(client, workspace["ws_headers"], "John Smith", "john@corp.com")
    _add_employee(client, workspace["ws_headers"], "Sarah Connor", "sarah@corp.com")
    meeting_id = _seed_completed_meeting(workspace["id"], ACTIONS)

    r = client.get(f"/api/v1/meetings/{meeting_id}/assignments", headers=workspace["ws_headers"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["meeting_id"] == meeting_id
    statuses = {i["action_index"]: i["match_status"] for i in body["items"]}
    assert statuses == {0: "matched", 1: "matched", 2: "unmatched"}
    assert body["items"][0]["employee"]["email"] == "john@corp.com"
    assert body["items"][1]["employee"]["email"] == "sarah@corp.com"


def test_get_assignments_ambiguous(client, workspace):
    _add_employee(client, workspace["ws_headers"], "John Smith", "js@corp.com")
    _add_employee(client, workspace["ws_headers"], "John Doe", "jd@corp.com")
    meeting_id = _seed_completed_meeting(
        workspace["id"], [{"item": "Do a thing", "owner": "John"}]
    )

    r = client.get(f"/api/v1/meetings/{meeting_id}/assignments", headers=workspace["ws_headers"])
    item = r.json()["items"][0]
    assert item["match_status"] == "ambiguous"
    assert len(item["candidates"]) == 2


def test_get_assignments_unknown_meeting_404(client, workspace):
    import uuid
    r = client.get(f"/api/v1/meetings/{uuid.uuid4()}/assignments", headers=workspace["ws_headers"])
    assert r.status_code == 404


# ── POST /assignments/send ───────────────────────────────────────────────────

def test_send_unconfigured_returns_503(client, workspace, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "EMAIL_SERVICE", "smtp")
    monkeypatch.setattr(settings, "SMTP_USER", None)
    monkeypatch.setattr(settings, "SMTP_PASSWORD", None)

    meeting_id = _seed_completed_meeting(workspace["id"], ACTIONS)
    r = client.post(f"/api/v1/meetings/{meeting_id}/assignments/send", headers=workspace["ws_headers"])
    assert r.status_code == 503


def test_send_flow_end_to_end(client, workspace, monkeypatch):
    monkeypatch.setattr("app.services.email_factory.get_email_service", lambda: FakeEmailService())
    FakeEmailService.sent = []
    FakeEmailService.succeed = True

    _add_employee(client, workspace["ws_headers"], "John Smith", "john2@corp.com")
    _add_employee(client, workspace["ws_headers"], "Sarah Connor", "sarah2@corp.com")
    meeting_id = _seed_completed_meeting(workspace["id"], ACTIONS)

    r = client.post(f"/api/v1/meetings/{meeting_id}/assignments/send", headers=workspace["ws_headers"])
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["queued"] == 2
    assert body["unmatched"] == 1
    assert body["already_sent"] == 0

    # The background worker polls every 5s — wait for both rows to flip to "sent".
    # Generous deadline: the shared queue may still be chewing through meeting-
    # processing jobs left over from other tests (or previous runs) before ours.
    deadline = time.time() + 90
    statuses = {}
    while time.time() < deadline:
        items = client.get(
            f"/api/v1/meetings/{meeting_id}/assignments", headers=workspace["ws_headers"]
        ).json()["items"]
        statuses = {i["action_index"]: i["match_status"] for i in items}
        if statuses.get(0) == "sent" and statuses.get(1) == "sent":
            break
        time.sleep(2)

    assert statuses.get(0) == "sent", f"statuses={statuses}"
    assert statuses.get(1) == "sent", f"statuses={statuses}"
    assert {m["to"] for m in FakeEmailService.sent} == {"john2@corp.com", "sarah2@corp.com"}
    assert all("Sprint Sync" in m["subject"] for m in FakeEmailService.sent)

    # Second send: nothing new queued, both already sent, no duplicate emails.
    sent_count = len(FakeEmailService.sent)
    r = client.post(f"/api/v1/meetings/{meeting_id}/assignments/send", headers=workspace["ws_headers"])
    assert r.status_code == 202
    body = r.json()
    assert body["queued"] == 0
    assert body["already_sent"] == 2
    time.sleep(6)  # give the worker a poll cycle to (not) act
    assert len(FakeEmailService.sent) == sent_count


def test_send_requires_manager(client, workspace, user, other_user, monkeypatch):
    monkeypatch.setattr("app.services.email_factory.get_email_service", lambda: FakeEmailService())

    r = client.post(
        f"/api/v1/workspaces/{workspace['id']}/members",
        headers=user["headers"],
        json={"email": other_user["email"], "role": "member"},
    )
    assert r.status_code == 201
    member_headers = {**other_user["headers"], "X-Workspace-ID": workspace["id"]}

    meeting_id = _seed_completed_meeting(workspace["id"], ACTIONS)

    # Members can view proposals…
    assert client.get(f"/api/v1/meetings/{meeting_id}/assignments", headers=member_headers).status_code == 200
    # …but not send.
    r = client.post(f"/api/v1/meetings/{meeting_id}/assignments/send", headers=member_headers)
    assert r.status_code == 403
