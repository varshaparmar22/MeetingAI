from datetime import datetime, timezone
from typing import Optional, List, Any
from sqlalchemy.orm import Session
from sqlalchemy import and_
from app.infrastructure.models import Meeting
from app.infrastructure.repositories.base import CRUDBase

class CRUDMeeting(CRUDBase[Meeting]):
    def get(self, db: Session, id: Any) -> Optional[Meeting]:
        return db.query(self.model).filter(
            and_(self.model.id == id, self.model.deleted_at.is_(None))
        ).first()

    def get_multi_by_workspace(self, db: Session, *, workspace_id: Any, skip: int = 0, limit: int = 100) -> List[Meeting]:
        return db.query(self.model).filter(
            and_(
                self.model.workspace_id == workspace_id,
                self.model.deleted_at.is_(None)
            )
        ).offset(skip).limit(limit).all()

    def soft_remove(self, db: Session, *, id: Any) -> Optional[Meeting]:
        db_obj = db.query(self.model).filter(self.model.id == id).first()
        if db_obj:
            db_obj.deleted_at = datetime.now(timezone.utc)
            db.add(db_obj)
            db.commit()
            db.refresh(db_obj)
        return db_obj

meeting_repo = CRUDMeeting(Meeting)
