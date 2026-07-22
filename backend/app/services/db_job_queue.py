"""
PostgreSQL-based async job queue.
Uses the existing database instead of Redis.
Simpler, no external dependencies, perfect for moderate scale.
"""

import json
import logging
import asyncio
from datetime import datetime, timedelta
from typing import Optional, Callable, Any
from uuid import uuid4
from enum import Enum
from sqlalchemy import create_engine, Column, String, DateTime, Enum as SQLEnum, JSON, Integer, Text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.ext.declarative import declarative_base

logger = logging.getLogger(__name__)

Base = declarative_base()


class JobStatusEnum(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class DBJob(Base):
    """Job record in PostgreSQL database."""
    __tablename__ = "async_jobs"

    # 255 (not 36) so descriptive idempotency keys like
    # "process_meeting_<uuid>" fit, not just bare UUIDs.
    id = Column(String(255), primary_key=True, default=lambda: str(uuid4()))
    function_name = Column(String(255), nullable=False, index=True)
    args = Column(JSON, nullable=True)
    kwargs = Column(JSON, nullable=True)
    result = Column(JSON, nullable=True)
    error = Column(Text, nullable=True)
    status = Column(
        SQLEnum(JobStatusEnum, native_enum=False),
        default=JobStatusEnum.PENDING,
        nullable=False,
        index=True
    )
    progress = Column(Integer, default=0, nullable=False)
    retries = Column(Integer, default=0, nullable=False)
    max_retries = Column(Integer, default=3, nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=datetime.utcnow, nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "function_name": self.function_name,
            "status": self.status.value if isinstance(self.status, JobStatusEnum) else self.status,
            "progress": self.progress,
            "result": self.result,
            "error": self.error,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }


class DBJobQueue:
    """
    PostgreSQL-based async job queue.

    No Redis dependency. Uses your existing PostgreSQL database.
    Perfect for moderate scale (up to ~1000 concurrent jobs).
    """

    def __init__(self, database_url: str):
        self.database_url = database_url
        self.engine = create_engine(database_url)
        self.SessionLocal = sessionmaker(bind=self.engine)
        self.workers = {}
        self.is_running = False

    def init_db(self):
        """Create job table if it doesn't exist."""
        Base.metadata.create_all(self.engine)
        logger.info("Job queue database initialized")

    def register_worker(self, function_name: str, function: Callable):
        """Register a worker function to handle jobs."""
        self.workers[function_name] = function
        logger.info(f"Registered worker: {function_name}")

    async def enqueue(
        self,
        function_name: str,
        *args,
        job_id: Optional[str] = None,
        max_retries: int = 3,
        **kwargs,
    ) -> dict:
        """
        Enqueue a job to be processed.

        Args:
            function_name: Name of registered worker function
            *args: Positional arguments
            job_id: Optional custom job ID
            max_retries: Max retry attempts on failure
            **kwargs: Keyword arguments

        Returns:
            {"success": bool, "job_id": str, "error": str}
        """
        try:
            db = self.SessionLocal()
            job_id = job_id or str(uuid4())

            job = DBJob(
                id=job_id,
                function_name=function_name,
                args=list(args) if args else None,
                kwargs=kwargs if kwargs else None,
                status=JobStatusEnum.PENDING,
                max_retries=max_retries,
            )

            db.add(job)
            db.commit()
            db.close()

            logger.info(f"Job enqueued: {job_id} ({function_name})")
            return {
                "success": True,
                "job_id": job_id,
            }

        except Exception as e:
            logger.error(f"Job enqueue failed: {str(e)}")
            return {"success": False, "error": str(e)}

    async def get_job_status(self, job_id: str) -> dict:
        """Get job status and progress."""
        try:
            db = self.SessionLocal()
            job = db.query(DBJob).filter(DBJob.id == job_id).first()
            db.close()

            if not job:
                return {
                    "success": False,
                    "error": f"Job {job_id} not found",
                }

            return {
                "success": True,
                "status": job.status.value if isinstance(job.status, JobStatusEnum) else job.status,
                "progress": job.progress,
                "result": job.result,
                "error": job.error,
            }

        except Exception as e:
            logger.error(f"Failed to get job status: {str(e)}")
            return {"success": False, "error": str(e)}

    async def get_job_result(self, job_id: str) -> dict:
        """Get completed job result."""
        try:
            db = self.SessionLocal()
            job = db.query(DBJob).filter(DBJob.id == job_id).first()
            db.close()

            if not job:
                return {
                    "success": False,
                    "error": f"Job {job_id} not found",
                }

            status = job.status.value if isinstance(job.status, JobStatusEnum) else job.status

            if status == JobStatusEnum.COMPLETED.value:
                return {
                    "success": True,
                    "result": job.result,
                    "status": status,
                }
            elif status == JobStatusEnum.FAILED.value:
                return {
                    "success": False,
                    "error": job.error,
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
        """Cancel a pending or running job."""
        try:
            db = self.SessionLocal()
            job = db.query(DBJob).filter(DBJob.id == job_id).first()

            if not job:
                db.close()
                return {
                    "success": False,
                    "error": f"Job {job_id} not found",
                }

            if job.status in (JobStatusEnum.COMPLETED, JobStatusEnum.FAILED):
                db.close()
                return {
                    "success": False,
                    "error": f"Cannot cancel {job.status.value} job",
                }

            job.status = JobStatusEnum.CANCELLED
            job.updated_at = datetime.utcnow()
            db.commit()
            db.close()

            logger.info(f"Job cancelled: {job_id}")
            return {"success": True}

        except Exception as e:
            logger.error(f"Failed to cancel job: {str(e)}")
            return {"success": False, "error": str(e)}

    async def process_pending_jobs(self, batch_size: int = 10):
        """
        Process pending jobs. Call this from a background task or cron.

        Args:
            batch_size: Max jobs to process in one batch
        """
        try:
            db = self.SessionLocal()

            # Get pending jobs ordered by creation time
            pending_jobs = db.query(DBJob).filter(
                DBJob.status == JobStatusEnum.PENDING
            ).order_by(DBJob.created_at).limit(batch_size).all()

            logger.info(f"Processing {len(pending_jobs)} jobs")

            for job in pending_jobs:
                try:
                    # Check if worker exists
                    if job.function_name not in self.workers:
                        job.status = JobStatusEnum.FAILED
                        job.error = f"Worker '{job.function_name}' not registered"
                        db.commit()
                        logger.error(f"Worker not found: {job.function_name}")
                        continue

                    # Mark as running
                    job.status = JobStatusEnum.RUNNING
                    job.started_at = datetime.utcnow()
                    db.commit()

                    # Get worker function
                    worker_func = self.workers[job.function_name]

                    # Prepare args/kwargs
                    args = job.args or []
                    kwargs = job.kwargs or {}

                    # Execute worker
                    logger.info(f"Executing job: {job.id}")
                    if asyncio.iscoroutinefunction(worker_func):
                        result = await worker_func(*args, **kwargs)
                    else:
                        from starlette.concurrency import run_in_threadpool
                        result = await run_in_threadpool(worker_func, *args, **kwargs)

                    # Mark as completed
                    job.status = JobStatusEnum.COMPLETED
                    job.result = result
                    job.completed_at = datetime.utcnow()
                    db.commit()

                    logger.info(f"Job completed: {job.id}")

                except Exception as e:
                    logger.error(f"Job execution failed: {job.id} - {str(e)}")

                    job.retries += 1
                    if job.retries < job.max_retries:
                        # Retry: reset to pending
                        job.status = JobStatusEnum.PENDING
                        job.error = str(e)
                        logger.info(f"Retrying job: {job.id} (attempt {job.retries})")
                    else:
                        # Max retries exceeded
                        job.status = JobStatusEnum.FAILED
                        job.error = f"Max retries exceeded: {str(e)}"
                        job.completed_at = datetime.utcnow()

                    db.commit()

            db.close()

        except Exception as e:
            logger.error(f"Error in job processing: {str(e)}")
            if db:
                db.close()

    async def start_worker(self, poll_interval: int = 5, batch_size: int = 10):
        """
        Start background worker that continuously processes jobs.

        Args:
            poll_interval: Seconds between job checks
            batch_size: Max jobs to process per batch
        """
        self.is_running = True
        logger.info(f"Job worker started (polling every {poll_interval}s)")

        try:
            while self.is_running:
                await self.process_pending_jobs(batch_size)
                await asyncio.sleep(poll_interval)
        except Exception as e:
            logger.error(f"Worker error: {str(e)}")
            self.is_running = False

    def stop_worker(self):
        """Stop the background worker."""
        self.is_running = False
        logger.info("Job worker stopped")

    def cleanup_old_jobs(self, days: int = 7):
        """
        Delete completed/failed jobs older than N days.
        Call this periodically to avoid table bloat.
        """
        try:
            db = self.SessionLocal()
            cutoff = datetime.utcnow() - timedelta(days=days)

            deleted = db.query(DBJob).filter(
                DBJob.completed_at < cutoff,
                DBJob.status.in_([JobStatusEnum.COMPLETED, JobStatusEnum.FAILED])
            ).delete()

            db.commit()
            db.close()

            logger.info(f"Cleaned up {deleted} old jobs")
            return deleted

        except Exception as e:
            logger.error(f"Cleanup failed: {str(e)}")
            return 0


# Global instance for use throughout the app
from app.core.config import settings

db_job_queue = DBJobQueue(settings.SQLALCHEMY_DATABASE_URI)
