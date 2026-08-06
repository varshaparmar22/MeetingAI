"""
Whisper Transcription Service - Environment-aware
Uses local Whisper model for development
Uses OpenAI Whisper API for production
"""

import logging
import os
import hashlib
from typing import Optional, Dict
from app.core.config import settings

logger = logging.getLogger(__name__)

def _setup_ffmpeg_env():
    """Ensure ffmpeg.exe is available and added to PATH for Whisper on Windows."""
    try:
        import imageio_ffmpeg
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        ffmpeg_dir = os.path.dirname(ffmpeg_exe)

        # Whisper specifically executes `ffmpeg`, so ensure `ffmpeg.exe` alias exists
        ffmpeg_target = os.path.join(ffmpeg_dir, "ffmpeg.exe")
        if not os.path.exists(ffmpeg_target) and os.path.exists(ffmpeg_exe):
            import shutil
            shutil.copyfile(ffmpeg_exe, ffmpeg_target)

        if ffmpeg_dir not in os.environ["PATH"]:
            os.environ["PATH"] = ffmpeg_dir + os.path.pathsep + os.environ["PATH"]
    except Exception as e:
        logger.warning(f"Could not setup imageio-ffmpeg: {e}")


# Environment detection
USE_LOCAL_WHISPER = settings.ENVIRONMENT == "development"

if USE_LOCAL_WHISPER:
    try:
        _setup_ffmpeg_env()
        import whisper
        logger.info("Using local Whisper model (development mode)")
    except ImportError:
        logger.warning("whisper library not installed. Install with: pip install openai-whisper")
        logger.warning("Falling back to OpenAI API")
        USE_LOCAL_WHISPER = False
else:
    logger.info("Using OpenAI Whisper API (production mode)")


class WhisperService:
    """
    Transcription service that supports both local and API-based Whisper.

    Development: Uses local whisper-base model (fast, free, good accuracy)
    Production: Uses OpenAI Whisper API (best accuracy, paid)
    """

    def __init__(self):
        self.use_local = USE_LOCAL_WHISPER
        self.model = None

        if self.use_local:
            try:
                _setup_ffmpeg_env()
                # Model size from config — use "small" or larger for good Hindi/Hinglish accuracy
                self.model = whisper.load_model(settings.WHISPER_LOCAL_MODEL, device="cpu")
                logger.info(f"Loaded local Whisper {settings.WHISPER_LOCAL_MODEL} model")
            except Exception as e:
                logger.error(f"Failed to load local Whisper: {e}")
                self.use_local = False

    def transcribe(self, audio_file_path: str) -> Dict[str, any]:
        """
        Transcribe audio file using either local or API-based Whisper.

        Args:
            audio_file_path: Path to audio file

        Returns:
            {"success": bool, "transcript": str, "error": str}
        """
        try:
            if self.use_local:
                return self._transcribe_local(audio_file_path)
            else:
                return self._transcribe_api(audio_file_path)

        except Exception as e:
            logger.error(f"Transcription failed: {str(e)}")
            return {
                "success": False,
                "error": str(e),
            }

    def _transcribe_local(self, audio_file_path: str) -> Dict[str, any]:
        """Transcribe using local Whisper model."""
        try:
            logger.info(f"Transcribing locally: {audio_file_path}")

            # Transcribe
            result = self.model.transcribe(audio_file_path)
            transcript = result["text"]

            logger.info(f"Local transcription complete: {len(transcript)} chars")
            return {
                "success": True,
                "transcript": transcript,
                "model": f"whisper-{settings.WHISPER_LOCAL_MODEL} (local)",
                "cost": 0.0,  # Free!
            }

        except Exception as e:
            logger.error(f"Local transcription failed: {str(e)}")
            return {
                "success": False,
                "error": str(e),
            }

    def _transcribe_api(self, audio_file_path: str) -> Dict[str, any]:
        """Transcribe using OpenAI Whisper API."""
        try:
            import openai

            logger.info(f"Transcribing via API: {audio_file_path}")

            # Get file size for cost calculation
            file_size = os.path.getsize(audio_file_path)
            estimated_duration_min = (file_size / (128 * 1000)) / 60  # Estimate from bitrate

            client = openai.OpenAI(api_key=settings.OPENAI_API_KEY)
            with open(audio_file_path, "rb") as f:
                response = client.audio.transcriptions.create(
                    model="whisper-1",
                    file=f,
                )

            transcript = response.text
            cost = round(estimated_duration_min * 0.006, 4)

            logger.info(f"API transcription complete: {len(transcript)} chars, Cost: ${cost}")
            return {
                "success": True,
                "transcript": transcript,
                "model": "whisper-1 (OpenAI API)",
                "cost": cost,
                "estimated_duration_minutes": round(estimated_duration_min, 2),
            }

        except Exception as e:
            logger.error(f"API transcription failed: {str(e)}")
            return {
                "success": False,
                "error": str(e),
            }

    def get_file_hash(self, file_path: str) -> str:
        """Generate SHA256 hash of file for caching."""
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()


# Global instance
_whisper_service: Optional[WhisperService] = None


def get_whisper_service() -> WhisperService:
    """Get or create Whisper service instance."""
    global _whisper_service
    if _whisper_service is None:
        _whisper_service = WhisperService()
    return _whisper_service
