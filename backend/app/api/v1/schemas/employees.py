import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ── Employee directory ───────────────────────────────────────────────────────

class EmployeeCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    department: Optional[str] = Field(default=None, max_length=100)


class EmployeeResponse(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    name: str
    email: str
    department: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ImportRowError(BaseModel):
    row: int
    error: str


class ImportResult(BaseModel):
    imported: int
    skipped: int
    errors: List[ImportRowError]


# ── Action-item assignments ──────────────────────────────────────────────────

class EmployeeBrief(BaseModel):
    id: Optional[uuid.UUID] = None
    name: str
    email: str
    department: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class AssignmentItem(BaseModel):
    action_index: int
    item: str
    owner: Optional[str] = None
    deadline: Optional[str] = None
    # matched | ambiguous | unmatched | pending | sent | failed
    match_status: str
    employee: Optional[EmployeeBrief] = None
    candidates: List[EmployeeBrief] = []
    sent_at: Optional[datetime] = None
    error: Optional[str] = None


class AssignmentsResponse(BaseModel):
    meeting_id: uuid.UUID
    email_configured: bool
    items: List[AssignmentItem]


class SendResult(BaseModel):
    queued: int
    already_sent: int
    unmatched: int
    ambiguous: int
