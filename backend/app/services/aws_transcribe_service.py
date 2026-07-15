"""
AWS Transcribe transcription service.

Uploads the audio to S3, starts an async transcription job, polls until done,
downloads the result, and returns a speaker-labelled transcript in the same
format as WhisperService so the two are interchangeable.
"""

import json
import logging
import os
import time
import urllib.request
import uuid
from typing import Dict, Optional

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import settings

logger = logging.getLogger(__name__)

# AWS Transcribe pricing: $0.024 per minute (standard, us-east-1, 2024)
_COST_PER_MINUTE = 0.024

# Polling cadence and hard cap
_POLL_INTERVAL_S = 5
_MAX_WAIT_S = 3600  # 1 hour — large meeting files can take a while


class AWSTranscribeService:
    """
    Production transcription via AWS Transcribe.

    Keeps the same transcribe(audio_file_path) interface as WhisperService so
    the factory can swap them with no changes to callers.

    Speaker-labelling is enabled by default; if the job returns speaker data
    the transcript is formatted as "[Speaker 1]: text" paragraphs, which makes
    meeting summaries significantly more useful.
    """

    def __init__(self):
        session_kwargs = dict(
            region_name=settings.AWS_REGION,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        )
        self._transcribe = boto3.client("transcribe", **session_kwargs)
        self._s3 = boto3.client("s3", **session_kwargs)
        self._bucket = settings.AWS_S3_BUCKET_NAME
        self._language_code = settings.AWS_TRANSCRIBE_LANGUAGE_CODE
        self._language_options = [
            code.strip()
            for code in settings.AWS_TRANSCRIBE_LANGUAGE_OPTIONS.split(",")
            if code.strip()
        ]
        self._output_prefix = settings.AWS_TRANSCRIBE_OUTPUT_PREFIX

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def transcribe(self, audio_file_path: str) -> Dict[str, object]:
        """
        Transcribe a local audio file via AWS Transcribe.

        Returns:
            {
                "success": bool,
                "transcript": str,          # plain text or speaker-labelled
                "model": str,
                "cost": float,              # estimated USD
                "estimated_duration_minutes": float,
            }
        """
        job_name = f"meetingmind-{uuid.uuid4().hex}"
        ext = os.path.splitext(audio_file_path)[1] or ".mp3"
        input_key = f"transcribe-input/{job_name}{ext}"
        output_key = f"{self._output_prefix}/{job_name}.json"

        try:
            self._upload_audio(audio_file_path, input_key)
            self._start_job(job_name, input_key, output_key)
            transcript_text = self._await_job(job_name, output_key)

            file_size = os.path.getsize(audio_file_path)
            duration_min = (file_size / (128 * 1000)) / 60  # estimate from 128 kbps
            cost = round(duration_min * _COST_PER_MINUTE, 4)

            logger.info(
                "AWS Transcribe job %s complete: %d chars, estimated cost $%.4f",
                job_name, len(transcript_text), cost,
            )
            return {
                "success": True,
                "transcript": transcript_text,
                "model": "aws-transcribe",
                "cost": cost,
                "estimated_duration_minutes": round(duration_min, 2),
            }

        except (BotoCoreError, ClientError, TimeoutError, ValueError) as exc:
            logger.error("AWS Transcribe failed for job %s: %s", job_name, exc)
            return {"success": False, "error": str(exc)}
        except Exception as exc:
            logger.error("Unexpected error in AWS Transcribe for job %s: %s", job_name, exc)
            return {"success": False, "error": str(exc)}
        finally:
            self._cleanup(input_key)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _upload_audio(self, local_path: str, s3_key: str) -> None:
        logger.info("Uploading audio to s3://%s/%s", self._bucket, s3_key)
        self._s3.upload_file(local_path, self._bucket, s3_key)

    def _start_job(self, job_name: str, input_key: str, output_key: str) -> None:
        logger.info("Starting AWS Transcribe job: %s", job_name)
        job_kwargs: Dict[str, object] = dict(
            TranscriptionJobName=job_name,
            Media={"MediaFileUri": f"s3://{self._bucket}/{input_key}"},
            OutputBucketName=self._bucket,
            OutputKey=output_key,
            Settings={
                "ShowSpeakerLabels": True,
                "MaxSpeakerLabels": 10,
            },
        )
        if self._language_options:
            # Code-switched audio (e.g. Hindi+English): let Transcribe detect and
            # switch between the listed languages within the same recording.
            job_kwargs["IdentifyMultipleLanguages"] = True
            job_kwargs["LanguageOptions"] = self._language_options
        else:
            job_kwargs["LanguageCode"] = self._language_code
        self._transcribe.start_transcription_job(**job_kwargs)

    def _await_job(self, job_name: str, output_key: str) -> str:
        """Poll until the job completes, then return formatted transcript text."""
        elapsed = 0
        while elapsed < _MAX_WAIT_S:
            response = self._transcribe.get_transcription_job(
                TranscriptionJobName=job_name
            )
            job = response["TranscriptionJob"]
            status = job["TranscriptionJobStatus"]

            if status == "COMPLETED":
                return self._parse_result(output_key)
            if status == "FAILED":
                reason = job.get("FailureReason", "unknown reason")
                raise ValueError(f"AWS Transcribe job failed: {reason}")

            logger.debug("Job %s status: %s (elapsed %ds)", job_name, status, elapsed)
            time.sleep(_POLL_INTERVAL_S)
            elapsed += _POLL_INTERVAL_S

        raise TimeoutError(
            f"AWS Transcribe job {job_name} did not complete within {_MAX_WAIT_S}s"
        )

    def _parse_result(self, output_key: str) -> str:
        """Download the transcript JSON from S3 and build a readable string."""
        logger.info("Downloading transcript result from s3://%s/%s", self._bucket, output_key)
        obj = self._s3.get_object(Bucket=self._bucket, Key=output_key)
        data = json.loads(obj["Body"].read())

        try:
            self._s3.delete_object(Bucket=self._bucket, Key=output_key)
        except Exception:
            pass  # best-effort cleanup

        results = data.get("results", {})
        items = results.get("items", [])

        # If speaker labels were returned, build a speaker-formatted transcript.
        if results.get("speaker_labels") and items:
            return self._format_with_speakers(items)

        # Fallback: plain concatenated transcript.
        transcripts = results.get("transcripts", [{}])
        return transcripts[0].get("transcript", "")

    def _format_with_speakers(self, items: list) -> str:
        """
        Build a speaker-labelled transcript from per-word item metadata.

        Output format:
            [Speaker 1]: Hello, welcome to the meeting.
            [Speaker 2]: Thanks for having me.
        """
        segments: list[tuple[str, str]] = []  # (speaker_label, word)

        for item in items:
            if item.get("type") != "pronunciation":
                continue
            speaker = item.get("speaker_label", "spk_0")
            word = item.get("alternatives", [{}])[0].get("content", "")
            if word:
                segments.append((speaker, word))

        if not segments:
            return ""

        # Map spk_0, spk_1 … to human-readable names.
        speaker_map: dict[str, str] = {}

        lines: list[str] = []
        current_speaker: Optional[str] = None
        current_words: list[str] = []

        for speaker, word in segments:
            if speaker not in speaker_map:
                speaker_map[speaker] = f"Speaker {len(speaker_map) + 1}"

            if speaker != current_speaker:
                if current_speaker is not None and current_words:
                    label = speaker_map[current_speaker]
                    lines.append(f"[{label}]: {' '.join(current_words)}")
                current_speaker = speaker
                current_words = [word]
            else:
                current_words.append(word)

        # Flush the last segment.
        if current_speaker is not None and current_words:
            label = speaker_map[current_speaker]
            lines.append(f"[{label}]: {' '.join(current_words)}")

        return "\n".join(lines)

    def _cleanup(self, input_key: str) -> None:
        """Delete the uploaded audio from S3 — best effort."""
        try:
            self._s3.delete_object(Bucket=self._bucket, Key=input_key)
        except Exception:
            pass


# -----------------------------------------------------------------------
# Module-level singleton
# -----------------------------------------------------------------------

_service: Optional[AWSTranscribeService] = None


def get_aws_transcribe_service() -> AWSTranscribeService:
    global _service
    if _service is None:
        _service = AWSTranscribeService()
    return _service
