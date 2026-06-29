from typing import List, Any
from sqlalchemy.orm import Session
from app.infrastructure.models import Meeting
from app.infrastructure.repositories.meeting_repo import meeting_repo
from app.domain.enums import MeetingStatus

class MeetingService:
    def create_meeting(self, db: Session, *, title: str, original_filename: str, workspace_id: Any) -> Meeting:
        meeting_data = {
            "title": title,
            "original_filename": original_filename,
            "workspace_id": workspace_id,
            "status": MeetingStatus.UPLOADED
        }
        return meeting_repo.create(db, obj_in=meeting_data)

    def get_workspace_meetings(self, db: Session, *, workspace_id: Any) -> List[Meeting]:
        return meeting_repo.get_multi_by_workspace(db, workspace_id=workspace_id)

meeting_service = MeetingService()
