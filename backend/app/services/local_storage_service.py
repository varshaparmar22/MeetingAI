"""
Local filesystem storage service - a drop-in dev replacement for S3Service.

Implements the same interface S3Service exposes to callers (upload_fileobj,
download_fileobj, upload_file, download_file, delete_file, delete_files,
file_exists, get_object_url) so the rest of the app is storage-agnostic.

Used in development (no AWS account required) so the full
upload -> transcribe -> summarize pipeline can be exercised end-to-end with
local Whisper + Claude. Selected by s3_factory.get_s3_instance().
"""

import io
import logging
import shutil
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class LocalStorageService:
    """
    Disk-backed stand-in for S3Service. Stores bytes under base_dir/<s3_key>,
    preserving the key's directory structure. Returns the same dict shapes the
    callers expect from S3Service.
    """

    def __init__(self, base_dir: str | Path):
        self.base_dir = Path(base_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)
        logger.info(f"LocalStorageService using base dir: {self.base_dir}")

    def _path_for(self, s3_key: str) -> Path:
        # Normalize and prevent path traversal outside base_dir.
        target = (self.base_dir / s3_key).resolve()
        if not str(target).startswith(str(self.base_dir)):
            raise ValueError(f"Invalid storage key (path traversal): {s3_key}")
        return target

    def upload_file(
        self,
        file_path: str,
        s3_key: str,
        metadata: Optional[dict] = None,
    ) -> dict:
        try:
            target = self._path_for(s3_key)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file_path, target)
            logger.info(f"File written to local storage: {s3_key}")
            return {"success": True, "s3_key": s3_key, "url": self.get_object_url(s3_key)}
        except OSError as e:
            logger.error(f"Local storage upload failed: {str(e)}")
            return {"success": False, "error": str(e)}

    def upload_fileobj(
        self,
        file_obj: io.BytesIO,
        s3_key: str,
        metadata: Optional[dict] = None,
    ) -> dict:
        try:
            target = self._path_for(s3_key)
            target.parent.mkdir(parents=True, exist_ok=True)
            file_obj.seek(0)
            with open(target, "wb") as f:
                f.write(file_obj.read())
            logger.info(f"File object written to local storage: {s3_key}")
            return {"success": True, "s3_key": s3_key, "url": self.get_object_url(s3_key)}
        except OSError as e:
            logger.error(f"Local storage upload failed: {str(e)}")
            return {"success": False, "error": str(e)}

    def download_file(self, s3_key: str, file_path: str) -> dict:
        try:
            source = self._path_for(s3_key)
            if not source.exists():
                return {"success": False, "error": f"Key not found: {s3_key}"}
            shutil.copyfile(source, file_path)
            logger.info(f"File read from local storage: {s3_key}")
            return {"success": True, "file_path": file_path}
        except OSError as e:
            logger.error(f"Local storage download failed: {str(e)}")
            return {"success": False, "error": str(e)}

    def download_fileobj(self, s3_key: str) -> dict:
        try:
            source = self._path_for(s3_key)
            if not source.exists():
                return {"success": False, "error": f"Key not found: {s3_key}"}
            with open(source, "rb") as f:
                data = f.read()
            logger.info(f"File object read from local storage: {s3_key}")
            return {"success": True, "data": data}
        except OSError as e:
            logger.error(f"Local storage download failed: {str(e)}")
            return {"success": False, "error": str(e)}

    def delete_file(self, s3_key: str) -> dict:
        try:
            target = self._path_for(s3_key)
            if target.exists():
                target.unlink()
                logger.info(f"File deleted from local storage: {s3_key}")
            return {"success": True}
        except OSError as e:
            logger.error(f"Local storage delete failed: {str(e)}")
            return {"success": False, "error": str(e)}

    def delete_files(self, s3_keys: list) -> dict:
        deleted = 0
        try:
            for key in s3_keys:
                target = self._path_for(key)
                if target.exists():
                    target.unlink()
                    deleted += 1
            return {"success": True, "deleted": deleted}
        except OSError as e:
            logger.error(f"Local storage batch delete failed: {str(e)}")
            return {"success": False, "error": str(e), "deleted": deleted}

    def file_exists(self, s3_key: str) -> bool:
        try:
            return self._path_for(s3_key).exists()
        except ValueError:
            return False

    def get_object_url(self, s3_key: str) -> str:
        """Return a file:// URL for the locally stored object."""
        return self._path_for(s3_key).as_uri()
