"""
Transcription service factory.

Returns the configured transcription backend so callers never import
WhisperService or AWSTranscribeService directly.

Set TRANSCRIPTION_SERVICE in .env:
    TRANSCRIPTION_SERVICE=whisper           # default — local (dev) or OpenAI API (prod)
    TRANSCRIPTION_SERVICE=aws_transcribe    # AWS Transcribe (production)
"""

from app.core.config import settings


def get_transcription_service():
    """Return the active transcription service based on TRANSCRIPTION_SERVICE config."""
    if settings.TRANSCRIPTION_SERVICE == "aws_transcribe":
        from app.services.aws_transcribe_service import get_aws_transcribe_service
        return get_aws_transcribe_service()

    from app.services.whisper_service import get_whisper_service
    return get_whisper_service()
