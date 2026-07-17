import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.core.config import settings
from app.core.limiter import limiter
from app.core.exceptions import (
    MeetingMindException, UserAlreadyExistsException,
    EntityNotFoundException, WorkspaceAccessDeniedException,
    InvalidCredentialsException
)
from app.api.v1.router import api_router
from app.services.db_job_queue import db_job_queue
from app.services.db_workers import process_meeting_file, send_assignment_emails
from app.infrastructure.database import SessionLocal

logger = logging.getLogger(__name__)


def _process_meeting_job(meeting_id: str, s3_key: str) -> dict:
    """Worker entrypoint for the meeting pipeline.

    Opens its own DB session — a Session cannot be passed through the
    (JSON-serialized) job queue, so the worker creates a fresh one per job.
    """
    db = SessionLocal()
    try:
        return process_meeting_file(meeting_id, s3_key, db)
    finally:
        db.close()


def _send_assignment_emails_job(meeting_id: str) -> dict:
    """Worker entrypoint for assignment emails (opens its own DB session)."""
    db = SessionLocal()
    try:
        return send_assignment_emails(meeting_id, db)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: ensure the async_jobs table exists, register workers, start the poller.
    db_job_queue.init_db()
    db_job_queue.register_worker("process_meeting_file", _process_meeting_job)
    db_job_queue.register_worker("send_assignment_emails", _send_assignment_emails_job)
    worker_task = asyncio.create_task(
        db_job_queue.start_worker(poll_interval=5, batch_size=10)
    )
    logger.info("Background job worker started")
    try:
        yield
    finally:
        # Shutdown: stop the poll loop and cancel the task.
        db_job_queue.stop_worker()
        worker_task.cancel()
        logger.info("Background job worker stopped")


app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS Middleware Configuration
if settings.BACKEND_CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[str(origin).rstrip("/") for origin in settings.BACKEND_CORS_ORIGINS],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# Exception Handler Registration
@app.exception_handler(UserAlreadyExistsException)
def user_already_exists_handler(request: Request, exc: UserAlreadyExistsException):
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"detail": str(exc) or "User with this email already exists"},
    )

@app.exception_handler(EntityNotFoundException)
def entity_not_found_handler(request: Request, exc: EntityNotFoundException):
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": str(exc) or "Entity not found"},
    )

@app.exception_handler(WorkspaceAccessDeniedException)
def workspace_access_denied_handler(request: Request, exc: WorkspaceAccessDeniedException):
    return JSONResponse(
        status_code=status.HTTP_403_FORBIDDEN,
        content={"detail": str(exc) or "Access to this workspace is denied"},
    )

@app.exception_handler(InvalidCredentialsException)
def invalid_credentials_handler(request: Request, exc: InvalidCredentialsException):
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content={"detail": str(exc) or "Invalid credentials"},
    )

@app.exception_handler(MeetingMindException)
def generic_meetingmind_handler(request: Request, exc: MeetingMindException):
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"detail": str(exc) or "An error occurred"},
    )

# API Router Registration
app.include_router(api_router, prefix=settings.API_V1_STR)

# Healthcheck
@app.get("/health", status_code=status.HTTP_200_OK, tags=["system"])
def health_check():
    return {"status": "healthy", "project": settings.PROJECT_NAME}
