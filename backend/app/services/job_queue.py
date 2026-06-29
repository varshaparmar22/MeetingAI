import logging
import json
from typing import Any, Optional, Callable
from datetime import datetime
from arq import create_pool
from arq.jobs import JobStatus

logger = logging.getLogger(__name__)


class JobQueue:
    """
    Reusable async job queue service using ARQ + Redis.
    Handles job enqueueing, status checking, and result retrieval.
    """

    def __init__(self, redis_url: str = "redis://localhost"):
        self.redis_url = redis_url
        self.pool = None

    async def init(self):
        """Initialize Redis connection pool."""
        if not self.pool:
            self.pool = await create_pool(self.redis_url)
            logger.info("Job queue initialized")

    async def close(self):
        """Close Redis connection pool."""
        if self.pool:
            await self.pool.close()
            self.pool = None
            logger.info("Job queue closed")

    async def enqueue(
        self,
        job_func: Callable,
        *args,
        job_id: Optional[str] = None,
        **kwargs,
    ) -> dict:
        """
        Enqueue a job to be processed asynchronously.

        Args:
            job_func: The async function to execute
            *args: Positional arguments for the function
            job_id: Optional custom job ID
            **kwargs: Keyword arguments for the function

        Returns:
            {"success": bool, "job_id": str, "error": str}
        """
        try:
            if not self.pool:
                await self.init()

            job = await self.pool.enqueue(
                job_func,
                *args,
                job_id=job_id,
                **kwargs,
            )

            logger.info(f"Job enqueued: {job.job_id} ({job_func.__name__})")
            return {
                "success": True,
                "job_id": job.job_id,
            }

        except Exception as e:
            logger.error(f"Job enqueue failed: {str(e)}")
            return {"success": False, "error": str(e)}

    async def get_job_status(self, job_id: str) -> dict:
        """
        Get the status of a job.

        Args:
            job_id: Job ID

        Returns:
            {"success": bool, "status": str, "progress": int, "error": str}
        """
        try:
            if not self.pool:
                await self.init()

            job = await self.pool.job(job_id)
            if not job:
                return {
                    "success": False,
                    "error": f"Job {job_id} not found",
                }

            return {
                "success": True,
                "status": job.get_status(),
                "progress": job.get_progress(),
            }

        except Exception as e:
            logger.error(f"Failed to get job status: {str(e)}")
            return {"success": False, "error": str(e)}

    async def get_job_result(self, job_id: str) -> dict:
        """
        Get the result of a completed job.

        Args:
            job_id: Job ID

        Returns:
            {"success": bool, "result": any, "status": str, "error": str}
        """
        try:
            if not self.pool:
                await self.init()

            job = await self.pool.job(job_id)
            if not job:
                return {
                    "success": False,
                    "error": f"Job {job_id} not found",
                }

            status = job.get_status()

            if status == JobStatus.complete:
                return {
                    "success": True,
                    "result": await job.result(),
                    "status": status,
                }
            elif status == JobStatus.failed:
                return {
                    "success": False,
                    "error": await job.result(),
                    "status": status,
                }
            else:
                return {
                    "success": False,
                    "error": f"Job is {status}, result not available yet",
                    "status": status,
                }

        except Exception as e:
            logger.error(f"Failed to get job result: {str(e)}")
            return {"success": False, "error": str(e)}

    async def cancel_job(self, job_id: str) -> dict:
        """
        Cancel a job.

        Args:
            job_id: Job ID

        Returns:
            {"success": bool, "error": str}
        """
        try:
            if not self.pool:
                await self.init()

            job = await self.pool.job(job_id)
            if not job:
                return {
                    "success": False,
                    "error": f"Job {job_id} not found",
                }

            await job.cancel()
            logger.info(f"Job cancelled: {job_id}")
            return {"success": True}

        except Exception as e:
            logger.error(f"Failed to cancel job: {str(e)}")
            return {"success": False, "error": str(e)}


# Global job queue instance
job_queue = JobQueue(redis_url="redis://localhost")
