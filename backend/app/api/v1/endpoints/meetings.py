import os
import io
import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File, Form, status
from sqlalchemy.orm import Session

from app.api import deps
from app.api.v1.schemas.meetings import MeetingResponse
from app.api.v1.schemas.employees import AssignmentsResponse, SendResult
from app.api.v1.schemas.chat import ChatRequest, ChatResponse
from app.infrastructure.models import User, Workspace, Meeting
from app.services.meeting_service import meeting_service
from app.services.s3_factory import get_s3_instance
from app.services.db_job_queue import db_job_queue
from app.services.db_workers import process_meeting_file
from app.services.cost_tracking_service import CostTrackingService
from app.services.subscription_service import subscription_service
from app.services.assignment_service import assignment_service
from app.services.email_service import EmailNotConfiguredError
from app.services.chat_service import chat_with_transcript
from app.core.config import settings
from app.core.exceptions import EntityNotFoundException
from app.core.limiter import limiter

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/upload", response_model=MeetingResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("30/hour")
async def upload_meeting(
    request: Request,
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    active_workspace: Workspace = Depends(deps.get_active_workspace),
    db: Session = Depends(deps.get_db)
):
    # 1. Validate file format
    filename = file.filename or "unknown_file"
    _, ext = os.path.splitext(filename)
    clean_ext = ext.lower().lstrip(".")

    if clean_ext not in ["mp3", "wav", "m4a", "mp4"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file format. Supported formats: mp3, wav, m4a, mp4"
        )

    # 2. Read file + enforce the workspace's plan limits BEFORE creating any record
    #    (monthly meeting count + storage). Raises 402 if the plan is exceeded.
    file_contents = await file.read()
    subscription_service.assert_can_upload(db, active_workspace.id, len(file_contents))

    # 3. Create meeting metadata record
    meeting_title = title or os.path.splitext(filename)[0]
    meeting = meeting_service.create_meeting(
        db,
        title=meeting_title,
        original_filename=filename,
        workspace_id=active_workspace.id
    )

    # 4. Upload file to S3
    try:
        s3 = get_s3_instance()

        # Generate S3 key: workspace_id/meeting_id/filename
        s3_key = f"meetings/{active_workspace.id}/{meeting.id}/{filename}"

        file_obj = io.BytesIO(file_contents)

        # Upload to S3
        s3_result = s3.upload_fileobj(
            file_obj,
            s3_key,
            metadata={"meeting_id": str(meeting.id), "workspace_id": str(active_workspace.id)}
        )

        if not s3_result["success"]:
            raise Exception(f"S3 upload failed: {s3_result.get('error')}")

        # Store S3 key, URL and size in meeting record
        meeting.s3_key = s3_key
        meeting.s3_url = s3_result.get("url")
        meeting.file_size_bytes = len(file_contents)
        meeting.status = "uploaded"
        db.commit()

        # 4. Log S3 cost
        if settings.ENABLE_COST_TRACKING:
            cost_service = CostTrackingService(db)
            file_size_mb = len(file_contents) / (1024 * 1024)
            s3_cost = file_size_mb * 0.023 / 1000  # $0.023 per GB
            cost_service.log_cost(
                workspace_id=str(active_workspace.id),
                service="s3",
                operation="upload",
                cost=s3_cost,
                quantity=file_size_mb,
                metadata=f"File: {filename}"
            )

        # 5. Enqueue background processing job (transcription + summarization).
        #    Note: do NOT pass the DB session — queue args are JSON-serialized and
        #    the worker opens its own session (see _process_meeting_job in main.py).
        if settings.LLM_API_KEY:
            job_result = await db_job_queue.enqueue(
                "process_meeting_file",
                str(meeting.id),
                s3_key,
                job_id=f"process_meeting_{meeting.id}"
            )

            if job_result["success"]:
                meeting.job_id = job_result["job_id"]
                meeting.status = "processing"
                db.commit()

        return meeting

    except Exception as e:
        # Update meeting status to failed
        meeting.status = "failed"
        db.commit()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process meeting: {str(e)}"
        )

@router.get("/", response_model=List[MeetingResponse])
def list_meetings(
    active_workspace: Workspace = Depends(deps.get_active_workspace),
    db: Session = Depends(deps.get_db)
):
    return meeting_service.get_workspace_meetings(db, workspace_id=active_workspace.id)


@router.get("/{meeting_id}", response_model=MeetingResponse)
def get_meeting(
    meeting_id: str,
    active_workspace: Workspace = Depends(deps.get_active_workspace),
    db: Session = Depends(deps.get_db)
):
    """Get detailed information about a meeting"""
    meeting = db.query(Meeting).filter(
        Meeting.id == meeting_id,
        Meeting.workspace_id == active_workspace.id,
        Meeting.deleted_at.is_(None)
    ).first()

    if not meeting:
        raise EntityNotFoundException(f"Meeting {meeting_id} not found")

    return meeting


@router.get("/{meeting_id}/transcript")
def get_meeting_transcript(
    meeting_id: str,
    active_workspace: Workspace = Depends(deps.get_active_workspace),
    db: Session = Depends(deps.get_db)
):
    """Get the transcript of a meeting"""
    meeting = db.query(Meeting).filter(
        Meeting.id == meeting_id,
        Meeting.workspace_id == active_workspace.id,
        Meeting.deleted_at.is_(None)
    ).first()

    if not meeting:
        raise EntityNotFoundException(f"Meeting {meeting_id} not found")

    if not meeting.transcript:
        raise HTTPException(
            status_code=status.HTTP_202_ACCEPTED,
            detail="Transcript is still being generated. Check job status."
        )

    return {
        "meeting_id": str(meeting.id),
        "transcript": meeting.transcript,
        "status": meeting.status,
        "created_at": meeting.created_at,
        "completed_at": meeting.updated_at if meeting.status == "completed" else None
    }


@router.get("/{meeting_id}/summary")
def get_meeting_summary(
    meeting_id: str,
    active_workspace: Workspace = Depends(deps.get_active_workspace),
    db: Session = Depends(deps.get_db)
):
    """Get the summary of a meeting"""
    meeting = db.query(Meeting).filter(
        Meeting.id == meeting_id,
        Meeting.workspace_id == active_workspace.id,
        Meeting.deleted_at.is_(None)
    ).first()

    if not meeting:
        raise EntityNotFoundException(f"Meeting {meeting_id} not found")

    if not meeting.summary:
        raise HTTPException(
            status_code=status.HTTP_202_ACCEPTED,
            detail="Summary is still being generated. Check job status."
        )

    return {
        "meeting_id": str(meeting.id),
        "summary": meeting.summary,
        "action_items": meeting.action_items or [],
        "key_topics": meeting.key_topics or [],
        "status": meeting.status,
        "created_at": meeting.created_at,
        "completed_at": meeting.updated_at if meeting.status == "completed" else None
    }


@router.get("/{meeting_id}/job-status")
def get_meeting_job_status(
    meeting_id: str,
    active_workspace: Workspace = Depends(deps.get_active_workspace),
    db: Session = Depends(deps.get_db)
):
    """Get the processing status of a meeting"""
    meeting = db.query(Meeting).filter(
        Meeting.id == meeting_id,
        Meeting.workspace_id == active_workspace.id,
        Meeting.deleted_at.is_(None)
    ).first()

    if not meeting:
        raise EntityNotFoundException(f"Meeting {meeting_id} not found")

    if not meeting.job_id:
        return {
            "meeting_id": str(meeting.id),
            "status": meeting.status,
            "progress": 100 if meeting.status == "completed" else 0,
            "message": "No processing job associated with this meeting"
        }

    return {
        "meeting_id": str(meeting.id),
        "job_id": meeting.job_id,
        "status": meeting.status,
        "progress": 100 if meeting.status == "completed" else (50 if meeting.status == "processing" else 0),
        "has_transcript": bool(meeting.transcript),
        "has_summary": bool(meeting.summary),
        "created_at": meeting.created_at,
        "updated_at": meeting.updated_at
    }


@router.get("/{meeting_id}/assignments", response_model=AssignmentsResponse)
def get_meeting_assignments(
    meeting_id: str,
    active_workspace: Workspace = Depends(deps.get_active_workspace),
    db: Session = Depends(deps.get_db)
):
    """Match the meeting's action items against the employee directory.

    Proposals (matched/ambiguous/unmatched) are computed on demand; rows that
    were already queued or emailed come back as pending/sent/failed.
    """
    return assignment_service.get_assignments(
        db, workspace_id=active_workspace.id, meeting_id=meeting_id
    )


@router.post("/{meeting_id}/assignments/send", response_model=SendResult, status_code=status.HTTP_202_ACCEPTED)
@limiter.limit("10/minute")
async def send_meeting_assignments(
    request: Request,
    meeting_id: str,
    current_user: User = Depends(deps.get_current_user),
    active_workspace: Workspace = Depends(deps.get_active_workspace),
    db: Session = Depends(deps.get_db)
):
    """Queue assignment emails for all matched action items (owner/admin only).

    Re-clicking retries previously failed rows; already-sent rows are never re-emailed.
    """
    try:
        return await assignment_service.send_assignments(
            db,
            workspace_id=active_workspace.id,
            user_id=current_user.id,
            meeting_id=meeting_id,
        )
    except EmailNotConfiguredError as e:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e))


@router.delete("/{meeting_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_meeting(
    meeting_id: str,
    active_workspace: Workspace = Depends(deps.get_active_workspace),
    db: Session = Depends(deps.get_db)
):
    """Delete a meeting (soft delete) and remove from S3"""
    meeting = db.query(Meeting).filter(
        Meeting.id == meeting_id,
        Meeting.workspace_id == active_workspace.id,
        Meeting.deleted_at.is_(None)
    ).first()

    if not meeting:
        raise EntityNotFoundException(f"Meeting {meeting_id} not found")

    try:
        # Delete from S3
        if meeting.s3_key:
            s3 = get_s3_instance()
            s3_result = s3.delete_file(meeting.s3_key)
            if not s3_result["success"]:
                raise Exception(f"Failed to delete from S3: {s3_result.get('error')}")

        # Soft delete from database
        meeting.deleted_at = __import__('datetime').datetime.utcnow()
        db.commit()

        return None

    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete meeting: {str(e)}"
        )


@router.post("/{meeting_id}/chat", response_model=ChatResponse)
@limiter.limit("30/minute")
async def chat_with_meeting(
    request: Request,
    meeting_id: str,
    body: ChatRequest,
    active_workspace: Workspace = Depends(deps.get_active_workspace),
    db: Session = Depends(deps.get_db),
):
    """Ask a question about the meeting transcript using RAG.

    The question is answered using retrieval-augmented generation over
    the transcript — chunks are embedded, the most relevant ones are
    retrieved, and a local LLM generates the answer.
    """
    meeting = db.query(Meeting).filter(
        Meeting.id == meeting_id,
        Meeting.workspace_id == active_workspace.id,
        Meeting.deleted_at.is_(None),
    ).first()

    if not meeting:
        raise EntityNotFoundException(f"Meeting {meeting_id} not found")

    if not meeting.transcript:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This meeting has no transcript yet. Wait for processing to complete.",
        )

    # Convert history to plain dicts
    history = None
    if body.history:
        history = [{"role": m.role, "content": m.content} for m in body.history]

    try:
        result = await chat_with_transcript(
            transcript=meeting.transcript,
            question=body.question,
            history=history,
        )
        return result
    except Exception as e:
        logger.error(f"Chat RAG error for meeting {meeting_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to generate answer. Make sure Ollama is running. Error: {str(e)}",
        )

