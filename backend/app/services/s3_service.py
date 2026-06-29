import io
import logging
from datetime import datetime, timedelta
from typing import Optional
from pathlib import Path
import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)


class S3Service:
    """
    Reusable AWS S3 service for file operations.
    Handles upload, download, delete, list, and presigned URLs.
    """

    def __init__(
        self,
        access_key: str,
        secret_key: str,
        bucket_name: str,
        region: str = "us-east-1",
    ):
        self.bucket_name = bucket_name
        self.region = region
        self.s3_client = boto3.client(
            "s3",
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region,
        )

    def upload_file(
        self,
        file_path: str,
        s3_key: str,
        metadata: Optional[dict] = None,
    ) -> dict:
        """
        Upload file to S3.

        Args:
            file_path: Local file path
            s3_key: S3 object key (path in bucket)
            metadata: Optional metadata dict

        Returns:
            {"success": bool, "s3_key": str, "url": str, "error": str}
        """
        try:
            extra_args = {}
            if metadata:
                extra_args["Metadata"] = metadata

            self.s3_client.upload_file(
                file_path,
                self.bucket_name,
                s3_key,
                ExtraArgs=extra_args,
            )

            url = self.get_object_url(s3_key)
            logger.info(f"File uploaded to S3: {s3_key}")
            return {"success": True, "s3_key": s3_key, "url": url}

        except ClientError as e:
            logger.error(f"S3 upload failed: {str(e)}")
            return {"success": False, "error": str(e)}

    def upload_fileobj(
        self,
        file_obj: io.BytesIO,
        s3_key: str,
        metadata: Optional[dict] = None,
    ) -> dict:
        """
        Upload file object (bytes) to S3.

        Args:
            file_obj: File-like object (BytesIO)
            s3_key: S3 object key
            metadata: Optional metadata dict

        Returns:
            {"success": bool, "s3_key": str, "url": str, "error": str}
        """
        try:
            extra_args = {}
            if metadata:
                extra_args["Metadata"] = metadata

            file_obj.seek(0)
            self.s3_client.upload_fileobj(
                file_obj,
                self.bucket_name,
                s3_key,
                ExtraArgs=extra_args,
            )

            url = self.get_object_url(s3_key)
            logger.info(f"File object uploaded to S3: {s3_key}")
            return {"success": True, "s3_key": s3_key, "url": url}

        except ClientError as e:
            logger.error(f"S3 upload failed: {str(e)}")
            return {"success": False, "error": str(e)}

    def download_file(
        self,
        s3_key: str,
        file_path: str,
    ) -> dict:
        """
        Download file from S3 to local path.

        Args:
            s3_key: S3 object key
            file_path: Local file path to save to

        Returns:
            {"success": bool, "file_path": str, "error": str}
        """
        try:
            self.s3_client.download_file(
                self.bucket_name,
                s3_key,
                file_path,
            )
            logger.info(f"File downloaded from S3: {s3_key}")
            return {"success": True, "file_path": file_path}

        except ClientError as e:
            logger.error(f"S3 download failed: {str(e)}")
            return {"success": False, "error": str(e)}

    def download_fileobj(self, s3_key: str) -> dict:
        """
        Download file from S3 to bytes.

        Args:
            s3_key: S3 object key

        Returns:
            {"success": bool, "data": bytes, "error": str}
        """
        try:
            file_obj = io.BytesIO()
            self.s3_client.download_fileobj(
                self.bucket_name,
                s3_key,
                file_obj,
            )
            file_obj.seek(0)
            logger.info(f"File object downloaded from S3: {s3_key}")
            return {"success": True, "data": file_obj.getvalue()}

        except ClientError as e:
            logger.error(f"S3 download failed: {str(e)}")
            return {"success": False, "error": str(e)}

    def delete_file(self, s3_key: str) -> dict:
        """
        Delete file from S3.

        Args:
            s3_key: S3 object key

        Returns:
            {"success": bool, "error": str}
        """
        try:
            self.s3_client.delete_object(
                Bucket=self.bucket_name,
                Key=s3_key,
            )
            logger.info(f"File deleted from S3: {s3_key}")
            return {"success": True}

        except ClientError as e:
            logger.error(f"S3 delete failed: {str(e)}")
            return {"success": False, "error": str(e)}

    def delete_files(self, s3_keys: list) -> dict:
        """
        Delete multiple files from S3 (batch delete).

        Args:
            s3_keys: List of S3 object keys

        Returns:
            {"success": bool, "deleted": int, "error": str}
        """
        try:
            delete_objects = [{"Key": key} for key in s3_keys]
            response = self.s3_client.delete_objects(
                Bucket=self.bucket_name,
                Delete={"Objects": delete_objects},
            )
            deleted_count = len(response.get("Deleted", []))
            logger.info(f"Deleted {deleted_count} files from S3")
            return {"success": True, "deleted": deleted_count}

        except ClientError as e:
            logger.error(f"S3 batch delete failed: {str(e)}")
            return {"success": False, "error": str(e)}

    def list_files(self, prefix: str = "", max_keys: int = 100) -> dict:
        """
        List files in S3 bucket.

        Args:
            prefix: S3 key prefix to filter
            max_keys: Maximum number of keys to return

        Returns:
            {"success": bool, "files": list, "error": str}
        """
        try:
            response = self.s3_client.list_objects_v2(
                Bucket=self.bucket_name,
                Prefix=prefix,
                MaxKeys=max_keys,
            )

            files = []
            for obj in response.get("Contents", []):
                files.append(
                    {
                        "key": obj["Key"],
                        "size": obj["Size"],
                        "modified": obj["LastModified"].isoformat(),
                    }
                )

            logger.info(f"Listed {len(files)} files from S3")
            return {"success": True, "files": files}

        except ClientError as e:
            logger.error(f"S3 list failed: {str(e)}")
            return {"success": False, "error": str(e)}

    def get_object_url(self, s3_key: str) -> str:
        """
        Get public URL for S3 object (if bucket allows public access).

        Args:
            s3_key: S3 object key

        Returns:
            Public S3 URL
        """
        return f"https://{self.bucket_name}.s3.{self.region}.amazonaws.com/{s3_key}"

    def get_presigned_url(
        self,
        s3_key: str,
        expiration: int = 3600,
        http_method: str = "get_object",
    ) -> dict:
        """
        Generate presigned URL for temporary access.

        Args:
            s3_key: S3 object key
            expiration: URL expiration time in seconds (default: 1 hour)
            http_method: 'get_object', 'put_object', 'delete_object'

        Returns:
            {"success": bool, "url": str, "expires_at": datetime, "error": str}
        """
        try:
            url = self.s3_client.generate_presigned_url(
                http_method,
                Params={"Bucket": self.bucket_name, "Key": s3_key},
                ExpiresIn=expiration,
            )

            expires_at = datetime.utcnow() + timedelta(seconds=expiration)

            logger.info(f"Presigned URL generated for: {s3_key}")
            return {
                "success": True,
                "url": url,
                "expires_at": expires_at.isoformat(),
            }

        except ClientError as e:
            logger.error(f"Presigned URL generation failed: {str(e)}")
            return {"success": False, "error": str(e)}

    def get_presigned_upload_url(
        self,
        s3_key: str,
        expiration: int = 3600,
    ) -> dict:
        """
        Generate presigned POST URL for direct browser uploads.

        Args:
            s3_key: S3 object key
            expiration: URL expiration time in seconds

        Returns:
            {"success": bool, "url": str, "fields": dict, "error": str}
        """
        try:
            response = self.s3_client.generate_presigned_post(
                self.bucket_name,
                s3_key,
                ExpiresIn=expiration,
            )

            logger.info(f"Presigned POST URL generated for: {s3_key}")
            return {
                "success": True,
                "url": response["url"],
                "fields": response["fields"],
            }

        except ClientError as e:
            logger.error(f"Presigned POST URL generation failed: {str(e)}")
            return {"success": False, "error": str(e)}

    def file_exists(self, s3_key: str) -> bool:
        """
        Check if file exists in S3.

        Args:
            s3_key: S3 object key

        Returns:
            True if exists, False otherwise
        """
        try:
            self.s3_client.head_object(Bucket=self.bucket_name, Key=s3_key)
            return True
        except ClientError:
            return False

    def get_file_metadata(self, s3_key: str) -> dict:
        """
        Get file metadata from S3.

        Args:
            s3_key: S3 object key

        Returns:
            {"success": bool, "metadata": dict, "error": str}
        """
        try:
            response = self.s3_client.head_object(
                Bucket=self.bucket_name,
                Key=s3_key,
            )

            metadata = {
                "size": response["ContentLength"],
                "content_type": response.get("ContentType"),
                "modified": response["LastModified"].isoformat(),
                "etag": response["ETag"],
            }

            return {"success": True, "metadata": metadata}

        except ClientError as e:
            logger.error(f"Failed to get file metadata: {str(e)}")
            return {"success": False, "error": str(e)}
