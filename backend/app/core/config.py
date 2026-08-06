from typing import List, Union
from pydantic import AnyHttpUrl, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_ignore_empty=True, extra="ignore"
    )

    API_V1_STR: str = "/api/v1"
    PROJECT_NAME: str = "MeetingMind AI"

    # Environment
    ENVIRONMENT: str = "development"  # development or production
    DEBUG: bool = True

    # Security
    SECRET_KEY: str = "SUPER_SECRET_KEY_CHANGE_ME_IN_PRODUCTION"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_MINUTES: int = 10080  # 7 days

    # CORS
    BACKEND_CORS_ORIGINS: List[str] = ["http://localhost:3000", "http://127.0.0.1:3000", "http://192.168.0.127:3000"]

    # PostgreSQL
    POSTGRES_SERVER: str = "db"
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = "postgres"
    POSTGRES_DB: str = "meetingmind"
    POSTGRES_PORT: int = 5432
    DATABASE_URL: str | None = None

    # AWS S3
    AWS_ACCESS_KEY_ID: str | None = None
    AWS_SECRET_ACCESS_KEY: str | None = None
    AWS_S3_BUCKET_NAME: str | None = None
    AWS_REGION: str = "us-east-1"

    # Local storage fallback (dev mode, no AWS account needed).
    # When None (default), the factory auto-enables local storage in development
    # whenever AWS creds are absent. Set explicitly to force on/off.
    USE_LOCAL_STORAGE: bool | None = None
    LOCAL_STORAGE_DIR: str = "local_storage"

    # OpenAI API (Whisper transcription)
    OPENAI_API_KEY: str | None = None

    # LLM Provider Configuration
    # Options: "ollama" (local, free), "claude" (cheapest API), "openai" (best quality), "bedrock" (AWS)
    LLM_PROVIDER: str = "claude"
    LLM_API_KEY: str | None = None
    LLM_MODEL: str = "claude-3-sonnet-20240229"
    LLM_BASE_URL: str | None = None  # Only used by "ollama" (OpenAI-compatible endpoint)
    BEDROCK_REGION: str = "us-east-1"  # For AWS Bedrock

    # Claude API (Cost optimization - cheapest)
    CLAUDE_API_KEY: str | None = None
    CLAUDE_MODEL: str = "claude-3-sonnet-20240229"  # Fast + cheap

    # OpenAI API (GPT-4, GPT-3.5 - best quality but more expensive)
    OPENAI_API_KEY: str | None = None
    OPENAI_MODEL: str = "gpt-4"

    # Cost Tracking
    ENABLE_COST_TRACKING: bool = True
    MONTHLY_BUDGET_LIMIT: float = 1000.0  # Default budget per workspace

    # Stripe Billing
    STRIPE_SECRET_KEY: str | None = None
    STRIPE_WEBHOOK_SECRET: str | None = None
    # Billing currency (lowercase ISO). India individual Stripe accounts can only
    # accept domestic INR; USD (international) is blocked for them.
    STRIPE_CURRENCY: str = "usd"
    # Where Stripe Checkout / Customer Portal send the user back to.
    FRONTEND_URL: str = "http://localhost:3000"

    # Email sending (assignment notification emails)
    # "smtp" — Gmail app password (dev/demo default); "ses" — AWS SES (reuses AWS creds)
    EMAIL_SERVICE: str = "smtp"
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    EMAIL_FROM: str | None = None  # defaults to SMTP_USER; required (verified identity) for SES

    # Whisper Configuration
    USE_LOCAL_WHISPER_FOR_DEV: bool = True  # Use free local model in development
    WHISPER_LOCAL_MODEL: str = "base"  # base, small, medium, large

    # Transcription Service Selection
    # "whisper"        — local Whisper model in dev, OpenAI Whisper API in prod
    # "aws_transcribe" — AWS Transcribe (recommended for production; supports speaker labels)
    TRANSCRIPTION_SERVICE: str = "whisper"

    # AWS Transcribe settings (only used when TRANSCRIPTION_SERVICE=aws_transcribe)
    AWS_TRANSCRIBE_LANGUAGE_CODE: str = "en-US"
    # Comma-separated codes for code-switched audio (e.g. "hi-IN,en-IN" for Hindi+English
    # meetings). When set, jobs use IdentifyMultipleLanguages and LANGUAGE_CODE is ignored.
    AWS_TRANSCRIBE_LANGUAGE_OPTIONS: str = ""
    AWS_TRANSCRIBE_OUTPUT_PREFIX: str = "transcribe-output"  # S3 prefix for result JSON files

    # RAG Chat (meeting Q&A via Ollama)
    OLLAMA_BASE_URL: str = "http://localhost:11434"  # Ollama server address
    CHAT_EMBEDDING_MODEL: str = "nomic-embed-text:latest"  # embedding model for RAG retrieval
    CHAT_LLM_MODEL: str = "llama3.1:latest"  # chat model for RAG answer generation

    @property
    def SQLALCHEMY_DATABASE_URI(self) -> str:
        if self.DATABASE_URL:
            return self.DATABASE_URL
        return f"postgresql://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"

    @property
    def IS_PRODUCTION(self) -> bool:
        return self.ENVIRONMENT == "production"

    @property
    def IS_DEVELOPMENT(self) -> bool:
        return self.ENVIRONMENT == "development"

settings = Settings()
