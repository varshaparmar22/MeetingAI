from typing import Optional, List, Any
from sqlalchemy.orm import Session
from sqlalchemy import and_
from app.infrastructure.models import Employee
from app.infrastructure.repositories.base import CRUDBase


class CRUDEmployee(CRUDBase[Employee]):
    def get_by_workspace(self, db: Session, *, workspace_id: Any) -> List[Employee]:
        return db.query(self.model).filter(
            self.model.workspace_id == workspace_id
        ).order_by(self.model.name).all()

    def get_by_email(self, db: Session, *, workspace_id: Any, email: str) -> Optional[Employee]:
        return db.query(self.model).filter(
            and_(
                self.model.workspace_id == workspace_id,
                self.model.email == email.strip().lower(),
            )
        ).first()

    def get_in_workspace(self, db: Session, *, workspace_id: Any, employee_id: Any) -> Optional[Employee]:
        return db.query(self.model).filter(
            and_(
                self.model.workspace_id == workspace_id,
                self.model.id == employee_id,
            )
        ).first()


employee_repo = CRUDEmployee(Employee)
