"""
Background job workers for PostgreSQL-based job queue.
Uses LLM abstraction layer - easily switch between Claude, GPT-4, or Bedrock
"""

import logging
import json
import re
from sqlalchemy.orm import Session
from app.services.llm_provider import LLMFactory, Message
from app.core.config import settings

logger = logging.getLogger(__name__)


def _parse_llm_summary(raw_text: str) -> dict:
    """Extract the summary JSON from an LLM response, tolerant of model quirks.

    Different models wrap JSON differently — markdown ```json fences, a
    "Here is the analysis:" preamble, or trailing commentary. We try, in order:
    direct parse, fenced block, then the first {...} span. Falls back to using
    the whole text as a plain summary if nothing parses.

    Also normalizes alternate key names so summary/topics/actions are consistent
    regardless of provider (ollama / claude / openai / bedrock).
    """
    candidates = [raw_text]

    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw_text, re.DOTALL)
    if fenced:
        candidates.append(fenced.group(1))

    start, end = raw_text.find("{"), raw_text.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidates.append(raw_text[start : end + 1])

    data = None
    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                data = parsed
                break
        except (json.JSONDecodeError, TypeError):
            continue

    if data is None:
        logger.warning("LLM summary was not valid JSON; storing raw text as summary")
        return {"summary": raw_text.strip(), "topics": [], "actions": []}

    # Normalize alternate key names across providers.
    summary = data.get("summary") or data.get("overview") or ""
    topics = data.get("topics") or data.get("key_topics") or data.get("keyTopics") or []
    actions = data.get("actions") or data.get("action_items") or data.get("actionItems") or []

    # Coerce to lists in case a model returns a single string.
    if isinstance(topics, str):
        topics = [topics]
    if isinstance(actions, (str, dict)):
        actions = [actions]

    return {"summary": summary, "topics": topics, "actions": actions, "decisions": data.get("decisions", [])}

# Initialize LLM provider based on config (Claude, GPT-4, or Bedrock)
def get_llm_provider():
    """Get LLM provider from configuration"""
    try:
        # Use configured LLM provider
        provider = LLMFactory.create_from_config(settings)
        logger.info(f"Using LLM provider: {settings.LLM_PROVIDER} ({settings.LLM_MODEL})")
        return provider
    except Exception as e:
        logger.error(f"Failed to initialize LLM provider: {str(e)}")
        raise


def transcribe_meeting(meeting_id: str, s3_key: str, db_session: Session) -> dict:
    """
    Transcribe meeting audio using the configured transcription service.

    The active service is controlled by TRANSCRIPTION_SERVICE in .env:
        whisper         — local Whisper model (dev) or OpenAI Whisper API (prod)
        aws_transcribe  — AWS Transcribe (recommended for production)

    Args:
        meeting_id: Meeting database ID
        s3_key: S3 key of the audio file
        db_session: Database session

    Returns:
        {"success": bool, "transcript": str, "error": str}
    """
    try:
        from app.services.s3_factory import get_s3_instance
        from app.infrastructure.models import Meeting
        from app.services.transcription_factory import get_transcription_service

        logger.info(
            "Starting transcription for meeting %s using %s",
            meeting_id, settings.TRANSCRIPTION_SERVICE,
        )

        # Download file from S3
        s3 = get_s3_instance()
        result = s3.download_fileobj(s3_key)

        if not result["success"]:
            raise Exception(f"Failed to download file from S3: {result['error']}")

        file_data = result["data"]

        import tempfile
        import os

        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
            tmp.write(file_data)
            tmp_path = tmp.name

        try:
            transcription_svc = get_transcription_service()
            transcribe_result = transcription_svc.transcribe(tmp_path)

            if not transcribe_result["success"]:
                raise Exception(f"Transcription failed: {transcribe_result['error']}")

            transcript = transcribe_result["transcript"]
            transcription_cost = transcribe_result.get("cost", 0)

            # Update meeting record with transcript
            meeting = db_session.query(Meeting).filter(Meeting.id == meeting_id).first()
            if meeting:
                meeting.transcript = transcript
                # Stay "processing" — summarization is the final step that marks
                # the meeting "completed". Setting it here would make the client
                # stop polling before the summary exists.
                meeting.status = "processing"
                db_session.commit()

                # Log cost
                from app.services.cost_tracking_service import CostTrackingService
                cost_service = CostTrackingService(db_session)
                cost_service.log_cost(
                    workspace_id=str(meeting.workspace_id),
                    service=settings.TRANSCRIPTION_SERVICE,
                    operation="transcribe",
                    cost=transcription_cost,
                    quantity=len(transcript) / 200,  # Rough estimate of minutes
                )

            logger.info(f"Transcription completed for meeting {meeting_id}")
            return {
                "success": True,
                "transcript": transcript,
                "model": transcribe_result.get("model"),
                "cost": transcription_cost,
            }

        finally:
            # Cleanup temp file
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    except Exception as e:
        logger.error(f"Transcription failed for meeting {meeting_id}: {str(e)}")

        # Update meeting status to failed
        try:
            from app.infrastructure.models import Meeting

            meeting = db_session.query(Meeting).filter(Meeting.id == meeting_id).first()
            if meeting:
                meeting.status = "failed"
                db_session.commit()
        except Exception as db_error:
            logger.error(f"Failed to update meeting status: {str(db_error)}")

        return {
            "success": False,
            "error": str(e),
        }


def summarize_meeting(meeting_id: str, transcript: str, db_session: Session) -> dict:
    """
    Summarize meeting transcript using configured LLM provider (Claude, GPT-4, or Bedrock).

    Uses abstraction layer - can switch providers in config without code changes:
    - LLM_PROVIDER="claude"  → Claude API (87% cheaper than GPT-4)
    - LLM_PROVIDER="openai"  → GPT-4 (best quality)
    - LLM_PROVIDER="bedrock" → AWS Bedrock (Claude via AWS)

    Args:
        meeting_id: Meeting database ID
        transcript: Meeting transcript text
        db_session: Database session

    Returns:
        {"success": bool, "summary": dict, "error": str, "cost": float}
    """
    try:
        from app.infrastructure.models import Meeting

        logger.info(
            f"Starting summarization for meeting {meeting_id} "
            f"using {settings.LLM_PROVIDER} provider"
        )

        # Initialize LLM provider (Claude, GPT-4, or Bedrock)
        llm = get_llm_provider()

        # Create prompt for summarization
        system_prompt = Message(
            role="system",
            content="""You are a professional meeting analyst. Analyze the transcript and provide:
1. A concise 2-3 sentence summary of the meeting
2. Key topics discussed (as a list)
3. Action items with assigned owners
4. Key decisions made

Format your response as JSON with keys: summary, topics, actions, decisions

Example format:
{
    "summary": "The team discussed Q3 roadmap priorities and timeline.",
    "topics": ["Product roadmap", "Timeline", "Resource allocation"],
    "actions": [
        {"item": "Finalize Q3 requirements", "owner": "John", "deadline": "Friday"},
        {"item": "Schedule design review", "owner": "Sarah", "deadline": "Next week"}
    ],
    "decisions": ["Q3 focus on API improvements", "Hire 2 additional engineers"]
}

IMPORTANT: Respond with ONLY the raw JSON object. Do NOT wrap it in markdown
code fences (no ```), and do NOT add any text before or after the JSON.""",
        )

        user_prompt = Message(
            role="user",
            content=f"""Please analyze this meeting transcript and provide the requested information in JSON format:

TRANSCRIPT:
{transcript}

Provide the analysis in the JSON format specified above.""",
        )

        # Call LLM (works with Claude, GPT-4, or Bedrock - seamlessly switches based on config)
        llm_response = llm.complete(
            messages=[system_prompt, user_prompt],
            max_tokens=1500,
            temperature=0.5,  # Lower temperature = more focused/consistent
        )

        # Parse JSON response (tolerant of code fences / preamble / key variants)
        summary_data = _parse_llm_summary(llm_response.text)

        # Update meeting with summary
        meeting = db_session.query(Meeting).filter(Meeting.id == meeting_id).first()
        if meeting:
            meeting.summary = summary_data.get("summary")
            meeting.action_items = summary_data.get("actions", [])
            meeting.key_topics = summary_data.get("topics", [])
            meeting.status = "completed"
            db_session.commit()

            # Log cost
            from app.services.cost_tracking_service import CostTrackingService
            cost_service = CostTrackingService(db_session)
            cost_service.log_cost(
                workspace_id=str(meeting.workspace_id),
                service=settings.LLM_PROVIDER,
                operation="summarize",
                cost=llm_response.cost,
                quantity=llm_response.output_tokens,
                metadata=f"Model: {llm_response.model}",
            )

        logger.info(
            f"Summarization completed for meeting {meeting_id} "
            f"using {llm_response.provider.value} ({llm_response.model}), "
            f"cost: ${llm_response.cost:.6f}"
        )

        return {
            "success": True,
            "summary": summary_data,
            "provider": llm_response.provider.value,
            "model": llm_response.model,
            "cost": llm_response.cost,
            "tokens_used": llm_response.input_tokens + llm_response.output_tokens,
        }

    except Exception as e:
        logger.error(f"Summarization failed for meeting {meeting_id}: {str(e)}")

        # Mark the meeting failed so the client stops polling and surfaces an error
        # (transcription succeeded but the summary step did not).
        try:
            from app.infrastructure.models import Meeting

            meeting = db_session.query(Meeting).filter(Meeting.id == meeting_id).first()
            if meeting:
                meeting.status = "failed"
                db_session.commit()
        except Exception as db_error:
            logger.error(f"Failed to update meeting status: {str(db_error)}")

        return {
            "success": False,
            "error": str(e),
        }


def process_meeting_file(meeting_id: str, s3_key: str, db_session: Session) -> dict:
    """
    Complete processing pipeline: transcribe → summarize.
    Uses abstraction layer for LLM selection.

    Args:
        meeting_id: Meeting database ID
        s3_key: S3 key of the audio file
        db_session: Database session

    Returns:
        {"success": bool, "transcript": str, "summary": dict, "error": str}
    """
    try:
        logger.info(
            f"Starting file processing pipeline for meeting {meeting_id} "
            f"using {settings.LLM_PROVIDER} LLM provider"
        )

        # Step 1: Transcribe
        trans_result = transcribe_meeting(meeting_id, s3_key, db_session)
        if not trans_result["success"]:
            return trans_result

        transcript = trans_result["transcript"]
        transcription_cost = trans_result.get("cost", 0)

        # Step 2: Summarize
        summ_result = summarize_meeting(meeting_id, transcript, db_session)

        if summ_result["success"]:
            logger.info(
                f"Processing complete for meeting {meeting_id}. "
                f"Transcription cost: ${transcription_cost:.6f}, "
                f"Summarization cost: ${summ_result.get('cost', 0):.6f}"
            )

            return {
                "success": True,
                "transcript": transcript,
                "summary": summ_result["summary"],
                "provider": summ_result.get("provider"),
                "model": summ_result.get("model"),
                "total_cost": transcription_cost + summ_result.get("cost", 0),
            }
        else:
            return summ_result

    except Exception as e:
        logger.error(f"File processing pipeline failed: {str(e)}")
        return {
            "success": False,
            "error": str(e),
        }


def send_assignment_emails(meeting_id: str, db_session: Session) -> dict:
    """
    Send assignment emails for a meeting's pending ActionAssignment rows.

    Groups rows by recipient so each employee gets ONE email listing all
    their action items. Per-recipient failures are recorded on the rows
    (status "failed" + error) rather than raised — the queue only retries
    on exceptions, and the Send button doubles as the retry path.

    Args:
        meeting_id: Meeting database ID
        db_session: Database session

    Returns:
        {"success": bool, "sent": int, "failed": int, "error": str}
    """
    from datetime import datetime, timezone
    from app.domain.enums import AssignmentStatus
    from app.infrastructure.models import ActionAssignment, Meeting

    meeting = db_session.query(Meeting).filter(Meeting.id == meeting_id).first()
    pending = db_session.query(ActionAssignment).filter(
        ActionAssignment.meeting_id == meeting_id,
        ActionAssignment.status == AssignmentStatus.PENDING,
    ).order_by(ActionAssignment.action_index).all()

    if not meeting or not pending:
        return {"success": True, "sent": 0, "failed": 0}

    try:
        from app.services.email_factory import get_email_service
        email_svc = get_email_service()
    except Exception as e:
        logger.error(f"Email service unavailable for meeting {meeting_id}: {e}")
        for a in pending:
            a.status = AssignmentStatus.FAILED
            a.error = str(e)
        db_session.commit()
        return {"success": False, "error": str(e)}

    by_recipient: dict = {}
    for a in pending:
        by_recipient.setdefault(a.employee_email, []).append(a)

    sent = failed = 0
    for email_addr, rows in by_recipient.items():
        lines = []
        for a in rows:
            raw = (meeting.action_items or [])[a.action_index] if a.action_index < len(meeting.action_items or []) else None
            deadline = raw.get("deadline") or raw.get("due") if isinstance(raw, dict) else None
            lines.append(f"  - {a.action_text}" + (f" (deadline: {deadline})" if deadline else ""))

        body = (
            f"Hi {rows[0].employee_name},\n\n"
            f"You were assigned the following action item(s) in the meeting \"{meeting.title}\":\n\n"
            + "\n".join(lines)
            + "\n\nThis assignment was generated from the meeting summary by MeetingMind AI.\n"
        )

        result = email_svc.send(
            to=email_addr,
            subject=f"Action items from meeting: {meeting.title}",
            body_text=body,
        )

        now = datetime.now(timezone.utc)
        for a in rows:
            if result["success"]:
                a.status = AssignmentStatus.SENT
                a.sent_at = now
                a.error = None
                sent += 1
            else:
                a.status = AssignmentStatus.FAILED
                a.error = result.get("error")
                failed += 1
        # Commit per recipient so partial progress survives a crash mid-batch.
        db_session.commit()

    logger.info(f"Assignment emails for meeting {meeting_id}: {sent} sent, {failed} failed")
    return {"success": failed == 0, "sent": sent, "failed": failed}
