import uuid
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field, EmailStr

from app.domain.enums import WorkspaceRole

class WorkspaceBase(BaseModel):
    name: str = Field(..., max_length=100)
    slug: str = Field(..., max_length=100)

class WorkspaceCreate(WorkspaceBase):
    pass

class WorkspaceUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=100)
    slug: Optional[str] = Field(None, max_length=100, pattern=r"^[a-z0-9-]+$")

class WorkspaceResponse(WorkspaceBase):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)

class WorkspaceListResponse(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    role: WorkspaceRole

    model_config = ConfigDict(from_attributes=True)

class WorkspaceMemberResponse(BaseModel):
    user_id: uuid.UUID
    email: EmailStr
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    role: WorkspaceRole
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class MemberInvite(BaseModel):
    email: EmailStr
    role: WorkspaceRole = WorkspaceRole.MEMBER

class MemberRoleUpdate(BaseModel):
    role: WorkspaceRole
