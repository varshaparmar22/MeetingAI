"""
Action-item assignment service.

Matches a completed meeting's action items against the workspace employee
directory (assignment_matcher) and manages the review-then-send email flow:
proposals are computed on demand and never stored; only pending/sent/failed
send records live in action_assignments.
"""

import logging
import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.core.exceptions import EntityNotFoundException
from app.domain.enums import AssignmentStatus
from app.infrastructure.models import ActionAssignment, Meeting
from app.infrastructure.repositories.employee_repo import employee_repo
from app.services.assignment_matcher import match_owner, normalize_action
from app.services.db_job_queue import db_job_queue
from app.services.workspace_service import workspace_service

logger = logging.getLogger(__name__)


def _employee_brief(emp) -> dict:
    return {"id": emp.id, "name": emp.name, "email": emp.email, "department": emp.department}


class AssignmentService:
    def _get_meeting_or_404(self, db: Session, *, workspace_id: Any, meeting_id: Any) -> Meeting:
        meeting = db.query(Meeting).filter(
            Meeting.id == meeting_id,
            Meeting.workspace_id == workspace_id,
            Meeting.deleted_at.is_(None),
        ).first()
        if not meeting:
            raise EntityNotFoundException(f"Meeting {meeting_id} not found")
        return meeting

    def _email_configured(self) -> bool:
        from app.services.email_factory import get_email_service
        try:
            get_email_service()
            return True
        except Exception:
            return False

    def get_assignments(self, db: Session, *, workspace_id: Any, meeting_id: Any) -> dict:
        meeting = self._get_meeting_or_404(db, workspace_id=workspace_id, meeting_id=meeting_id)
        employees = employee_repo.get_by_workspace(db, workspace_id=workspace_id)

        persisted = {
            a.action_index: a
            for a in db.query(ActionAssignment).filter(ActionAssignment.meeting_id == meeting.id).all()
        }

        items = []
        for index, raw in enumerate(meeting.action_items or []):
            action = normalize_action(raw)
            record = persisted.get(index)
            if record:
                items.append({
                    "action_index": index,
                    "item": action["item"],
                    "owner": action["owner"],
                    "deadline": action["deadline"],
                    "match_status": record.status.value if hasattr(record.status, "value") else str(record.status),
                    "employee": {
                        "id": record.employee_id,
                        "name": record.employee_name,
                        "email": record.employee_email,
                        "department": None,
                    },
                    "candidates": [],
                    "sent_at": record.sent_at,
                    "error": record.error,
                })
            else:
                match = match_owner(action["owner"], employees)
                items.append({
                    "action_index": index,
                    "item": action["item"],
                    "owner": action["owner"],
                    "deadline": action["deadline"],
                    "match_status": match["status"],
                    "employee": _employee_brief(match["employee"]) if match["employee"] else None,
                    "candidates": [_employee_brief(e) for e in match["candidates"]] if match["status"] == "ambiguous" else [],
                    "sent_at": None,
                    "error": None,
                })

        return {
            "meeting_id": meeting.id,
            "email_configured": self._email_configured(),
            "items": items,
        }

    async def send_assignments(self, db: Session, *, workspace_id: Any, user_id: Any, meeting_id: Any) -> dict:
        workspace_service._require_manager(db, workspace_id=workspace_id, user_id=user_id)
        meeting = self._get_meeting_or_404(db, workspace_id=workspace_id, meeting_id=meeting_id)

        # Probe configuration up front so the endpoint can 503 before queuing anything.
        from app.services.email_factory import get_email_service
        get_email_service()  # raises EmailNotConfiguredError when unconfigured

        employees = employee_repo.get_by_workspace(db, workspace_id=workspace_id)
        persisted = {
            a.action_index: a
            for a in db.query(ActionAssignment).filter(ActionAssignment.meeting_id == meeting.id).all()
        }

        queued = already_sent = unmatched = ambiguous = 0

        for index, raw in enumerate(meeting.action_items or []):
            record = persisted.get(index)
            if record:
                if record.status == AssignmentStatus.FAILED:
                    # Re-clicking Send retries previously failed rows.
                    record.status = AssignmentStatus.PENDING
                    record.error = None
                    queued += 1
                else:
                    already_sent += 1
                continue

            action = normalize_action(raw)
            match = match_owner(action["owner"], employees)
            if match["status"] == "matched":
                emp = match["employee"]
                db.add(ActionAssignment(
                    meeting_id=meeting.id,
                    action_index=index,
                    employee_id=emp.id,
                    employee_name=emp.name,
                    employee_email=emp.email,
                    action_text=action["item"],
                    status=AssignmentStatus.PENDING,
                ))
                queued += 1
            elif match["status"] == "ambiguous":
                ambiguous += 1
            else:
                unmatched += 1

        db.commit()

        if queued:
            job_result = await db_job_queue.enqueue(
                "send_assignment_emails",
                str(meeting.id),
                job_id=f"send_assignments_{meeting.id}_{uuid.uuid4().hex[:8]}",
            )
            if not job_result.get("success"):
                logger.error("Failed to enqueue assignment emails for meeting %s: %s",
                             meeting.id, job_result.get("error"))

        return {"queued": queued, "already_sent": already_sent,
                "unmatched": unmatched, "ambiguous": ambiguous}


assignment_service = AssignmentService()
