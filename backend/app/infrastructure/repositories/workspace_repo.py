from datetime import datetime, timezone
from typing import Optional, List, Any
from sqlalchemy.orm import Session
from sqlalchemy import and_
from app.infrastructure.models import Workspace, WorkspaceMember
from app.infrastructure.repositories.base import CRUDBase
from app.domain.enums import WorkspaceRole

class CRUDWorkspace(CRUDBase[Workspace]):
    def get(self, db: Session, id: Any) -> Optional[Workspace]:
        return db.query(self.model).filter(
            and_(self.model.id == id, self.model.deleted_at.is_(None))
        ).first()

    def get_multi(self, db: Session, *, skip: int = 0, limit: int = 100) -> List[Workspace]:
        return db.query(self.model).filter(
            self.model.deleted_at.is_(None)
        ).offset(skip).limit(limit).all()

    def get_by_slug(self, db: Session, *, slug: str) -> Optional[Workspace]:
        return db.query(self.model).filter(
            and_(self.model.slug == slug, self.model.deleted_at.is_(None))
        ).first()

    def soft_remove(self, db: Session, *, id: Any) -> Optional[Workspace]:
        db_obj = db.query(self.model).filter(self.model.id == id).first()
        if db_obj:
            db_obj.deleted_at = datetime.now(timezone.utc)
            db.add(db_obj)
            db.commit()
            db.refresh(db_obj)
        return db_obj

    # WorkspaceMember operations
    def add_member(self, db: Session, *, workspace_id: Any, user_id: Any, role: WorkspaceRole) -> WorkspaceMember:
        member = WorkspaceMember(workspace_id=workspace_id, user_id=user_id, role=role)
        db.add(member)
        db.commit()
        db.refresh(member)
        return member

    def get_memberships_by_user(self, db: Session, *, user_id: Any) -> List[WorkspaceMember]:
        return db.query(WorkspaceMember).join(Workspace).filter(
            and_(
                WorkspaceMember.user_id == user_id,
                Workspace.deleted_at.is_(None)
            )
        ).all()

    def get_membership(self, db: Session, *, workspace_id: Any, user_id: Any) -> Optional[WorkspaceMember]:
        return db.query(WorkspaceMember).filter(
            and_(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.user_id == user_id
            )
        ).first()

    def get_members(self, db: Session, *, workspace_id: Any) -> List[WorkspaceMember]:
        return db.query(WorkspaceMember).filter(
            WorkspaceMember.workspace_id == workspace_id
        ).all()

    def count_by_role(self, db: Session, *, workspace_id: Any, role: WorkspaceRole) -> int:
        return db.query(WorkspaceMember).filter(
            and_(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.role == role
            )
        ).count()

    def update_member_role(self, db: Session, *, member: WorkspaceMember, role: WorkspaceRole) -> WorkspaceMember:
        member.role = role
        db.add(member)
        db.commit()
        db.refresh(member)
        return member

    def remove_member(self, db: Session, *, member: WorkspaceMember) -> None:
        db.delete(member)
        db.commit()

workspace_repo = CRUDWorkspace(Workspace)
