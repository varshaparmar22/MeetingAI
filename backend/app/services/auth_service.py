from typing import Optional
from sqlalchemy.orm import Session
from app.infrastructure.models import User
from app.infrastructure.repositories.user_repo import user_repo
from app.api.v1.schemas.auth import UserCreate, UserUpdate
from app.core.security import get_password_hash, verify_password
from app.core.exceptions import UserAlreadyExistsException, InvalidCredentialsException

class AuthService:
    def register_user(self, db: Session, *, user_in: UserCreate) -> User:
        db_user = user_repo.get_by_email(db, email=user_in.email)
        if db_user:
            raise UserAlreadyExistsException("A user with this email address already exists.")
        
        hashed_password = get_password_hash(user_in.password)
        user_data = user_in.model_dump()
        user_data["hashed_password"] = hashed_password
        del user_data["password"]
        
        return user_repo.create(db, obj_in=user_data)

    def authenticate_user(self, db: Session, *, email: str, password: str) -> Optional[User]:
        db_user = user_repo.get_by_email(db, email=email)
        if not db_user or not db_user.is_active:
            return None
        if not verify_password(password, db_user.hashed_password):
            return None
        return db_user

    def update_profile(self, db: Session, *, user: User, user_in: UserUpdate) -> User:
        update_data = user_in.model_dump(exclude_unset=True, exclude_none=True)

        new_email = update_data.get("email")
        if new_email and new_email != user.email:
            if user_repo.get_by_email(db, email=new_email):
                raise UserAlreadyExistsException("A user with this email address already exists.")

        if not update_data:
            return user
        return user_repo.update(db, db_obj=user, obj_in=update_data)

    def change_password(self, db: Session, *, user: User, current_password: str, new_password: str) -> None:
        if not verify_password(current_password, user.hashed_password):
            raise InvalidCredentialsException("Current password is incorrect.")
        user_repo.update(db, db_obj=user, obj_in={"hashed_password": get_password_hash(new_password)})

auth_service = AuthService()
