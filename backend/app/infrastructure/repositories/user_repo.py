from typing import Optional
from sqlalchemy.orm import Session
from app.infrastructure.models import User
from app.infrastructure.repositories.base import CRUDBase

class CRUDUser(CRUDBase[User]):
    def get_by_email(self, db: Session, *, email: str) -> Optional[User]:
        return db.query(self.model).filter(self.model.email == email).first()

user_repo = CRUDUser(User)
