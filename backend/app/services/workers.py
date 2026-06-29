"""
ARQ Background Job Workers for async processing.
These workers handle transcription, summarization, and other long-running tasks.
"""

import logging
import asyncio
from typing import Optional
import openai

logger = logging.getLogger(__name__)


# ===== Transcription Worker =====
async def transcribe_meeting(
    meeting_id: str,
    s3_key: str,
    db_session,
) -> dict:
    """
    Transcribe meeting audio using OpenAI Whisper.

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
        from app.core.config import settings

        logger.info(f"Starting transcription for meeting {meeting_id}")

        # Download file from S3
        s3 = get_s3_instance()
        result = s3.download_fileobj(s3_key)

        if not result["success"]:
            raise Exception(f"Failed to download file from S3: {result['error']}")

        file_data = result["data"]

        # Transcribe using OpenAI Whisper
        openai.api_key = settings.OPENAI_API_KEY
        transcript = await openai.Audio.atranscribe(
            model="whisper-1",
            file=("audio.mp3", file_data),
        )

        transcript_text = transcript["text"]

        # Update meeting record with transcript
        meeting = db_session.query(Meeting).filter(Meeting.id == meeting_id).first()
        if meeting:
            meeting.transcript = transcript_text
            meeting.status = "completed"
            db_session.commit()

        logger.info(f"Transcription completed for meeting {meeting_id}")
        return {
            "success": True,
            "transcript": transcript_text,
        }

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


# ===== Summarization Worker =====
async def summarize_meeting(
    meeting_id: str,
    transcript: str,
    db_session,
) -> dict:
    """
    Summarize meeting transcript and extract action items using Claude/OpenAI.

    Args:
        meeting_id: Meeting database ID
        transcript: Meeting transcript text
        db_session: Database session

    Returns:
        {"success": bool, "summary": dict, "error": str}
    """
    try:
        from app.infrastructure.models import Meeting
        from app.core.config import settings
        import openai

        logger.info(f"Starting summarization for meeting {meeting_id}")

        openai.api_key = settings.OPENAI_API_KEY

        # Create prompt for summarization
        prompt = f"""
        Analyze the following meeting transcript and provide:
        1. A concise summary (2-3 sentences)
        2. Key topics discussed
        3. Action items with owners
        4. Decisions made

        Format the response as JSON with keys: summary, topics, actions, decisions

        Transcript:
        {transcript}
        """

        # Call OpenAI API
        response = await openai.ChatCompletion.acreate(
            model="gpt-4",
            messages=[
                {"role": "system", "content": "You are a meeting analyst."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.5,
        )

        summary_text = response.choices[0].message.content

        # Parse JSON response
        import json

        try:
            summary_data = json.loads(summary_text)
        except json.JSONDecodeError:
            summary_data = {"summary": summary_text}

        # Update meeting with summary
        meeting = db_session.query(Meeting).filter(Meeting.id == meeting_id).first()
        if meeting:
            meeting.summary = summary_data.get("summary")
            meeting.action_items = summary_data.get("actions", [])
            meeting.key_topics = summary_data.get("topics", [])
            db_session.commit()

        logger.info(f"Summarization completed for meeting {meeting_id}")
        return {
            "success": True,
            "summary": summary_data,
        }

    except Exception as e:
        logger.error(f"Summarization failed for meeting {meeting_id}: {str(e)}")
        return {
            "success": False,
            "error": str(e),
        }


# ===== File Processing Pipeline =====
async def process_meeting_file(
    meeting_id: str,
    s3_key: str,
    db_session,
) -> dict:
    """
    Complete processing pipeline: transcribe -> summarize.

    Args:
        meeting_id: Meeting database ID
        s3_key: S3 key of the audio file
        db_session: Database session

    Returns:
        {"success": bool, "transcript": str, "summary": dict, "error": str}
    """
    try:
        logger.info(f"Starting file processing pipeline for meeting {meeting_id}")

        # Step 1: Transcribe
        trans_result = await transcribe_meeting(meeting_id, s3_key, db_session)
        if not trans_result["success"]:
            return trans_result

        transcript = trans_result["transcript"]

        # Step 2: Summarize
        summ_result = await summarize_meeting(meeting_id, transcript, db_session)

        if summ_result["success"]:
            return {
                "success": True,
                "transcript": transcript,
                "summary": summ_result["summary"],
            }
        else:
            return summ_result

    except Exception as e:
        logger.error(f"File processing pipeline failed: {str(e)}")
        return {
            "success": False,
            "error": str(e),
        }
