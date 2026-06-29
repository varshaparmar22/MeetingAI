"""
Storage Service Factory - returns the right storage backend for the environment.

In production (or whenever AWS creds are present) this returns the real
S3Service. In development with no AWS account, it returns a disk-backed
LocalStorageService that implements the same interface, so the full
upload -> transcribe -> summarize pipeline can run with local Whisper + Claude.

This is a reusable pattern for initializing AWS services across projects.
"""

from pathlib import Path

from app.services.s3_service import S3Service
from app.services.local_storage_service import LocalStorageService
from app.core.config import settings

# backend/ root = parents[3] of this file (app/services/s3_factory.py)
_BACKEND_ROOT = Path(__file__).resolve().parents[3]


def _has_aws_credentials() -> bool:
    return bool(
        settings.AWS_ACCESS_KEY_ID
        and settings.AWS_SECRET_ACCESS_KEY
        and settings.AWS_S3_BUCKET_NAME
    )


def _should_use_local_storage() -> bool:
    """
    Decide whether to use the local filesystem backend.

    - If USE_LOCAL_STORAGE is set explicitly, honor it.
    - Otherwise auto-enable in development whenever AWS creds are absent.
    """
    if settings.USE_LOCAL_STORAGE is not None:
        return settings.USE_LOCAL_STORAGE
    return settings.IS_DEVELOPMENT and not _has_aws_credentials()


def _local_storage_path() -> Path:
    base = Path(settings.LOCAL_STORAGE_DIR)
    if not base.is_absolute():
        base = _BACKEND_ROOT / base
    return base


def get_s3_service():
    """
    Initialize the storage service for the current environment.

    Returns:
        S3Service in production / when AWS creds exist, otherwise
        LocalStorageService for local dev.

    Raises:
        ValueError: If real S3 is required but AWS credentials are missing.
    """
    if _should_use_local_storage():
        return LocalStorageService(_local_storage_path())

    if not settings.AWS_ACCESS_KEY_ID:
        raise ValueError("AWS_ACCESS_KEY_ID not configured")
    if not settings.AWS_SECRET_ACCESS_KEY:
        raise ValueError("AWS_SECRET_ACCESS_KEY not configured")
    if not settings.AWS_S3_BUCKET_NAME:
        raise ValueError("AWS_S3_BUCKET_NAME not configured")

    return S3Service(
        access_key=settings.AWS_ACCESS_KEY_ID,
        secret_key=settings.AWS_SECRET_ACCESS_KEY,
        bucket_name=settings.AWS_S3_BUCKET_NAME,
        region=settings.AWS_REGION,
    )


# Global instance (lazy initialized)
_s3_service: S3Service | LocalStorageService | None = None


def init_s3_service():
    """Initialize global storage service instance."""
    global _s3_service
    if not _s3_service:
        _s3_service = get_s3_service()
    return _s3_service


def get_s3_instance():
    """Get the global storage service instance."""
    global _s3_service
    if not _s3_service:
        _s3_service = init_s3_service()
    return _s3_service
