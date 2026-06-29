import uuid
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, ConfigDict

from app.domain.enums import MeetingStatus

class MeetingBase(BaseModel):
    title: str

class MeetingResponse(MeetingBase):
    id: uuid.UUID
    workspace_id: uuid.UUID
    original_filename: str

    # S3 Storage
    s3_key: Optional[str] = None
    s3_url: Optional[str] = None

    # Processing
    status: MeetingStatus
    job_id: Optional[str] = None

    # Transcript & Summarization
    transcript: Optional[str] = None
    summary: Optional[str] = None
    action_items: Optional[List] = None
    key_topics: Optional[List] = None

    # Timestamps
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)
