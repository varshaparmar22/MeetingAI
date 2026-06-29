import uuid
from typing import Generator
from fastapi import Depends, HTTPException, Header, status
from fastapi.security import OAuth2PasswordBearer
from jose import jwt
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decode_token
from app.infrastructure.database import SessionLocal
from app.infrastructure.models import User, Workspace, WorkspaceMember
from app.infrastructure.repositories.user_repo import user_repo
from app.infrastructure.repositories.workspace_repo import workspace_repo

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.API_V1_STR}/auth/login-oauth2") # standard fallback, but we'll use custom JSON login endpoint

def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_current_user(
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme)
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    payload = decode_token(token)
    token_type = payload.get("type")
    user_id = payload.get("sub")
    if token_type != "access" or user_id is None:
        raise credentials_exception
    
    try:
        user_uuid = uuid.UUID(user_id)
    except ValueError:
        raise credentials_exception

    user = user_repo.get(db, id=user_uuid)
    if not user or not user.is_active:
        raise credentials_exception
    return user

def get_active_workspace(
    x_workspace_id: uuid.UUID = Header(..., alias="X-Workspace-ID"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Workspace:
    # 1. Query membership mapping
    membership = workspace_repo.get_membership(db, workspace_id=x_workspace_id, user_id=current_user.id)
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access to workspace denied or workspace not found"
        )
    
    # 2. Fetch workspace entity
    workspace = workspace_repo.get(db, id=x_workspace_id)
    if not workspace:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found"
        )
    return workspace
