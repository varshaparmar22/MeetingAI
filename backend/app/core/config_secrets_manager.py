# ============================================================
# config_secrets_manager.py — AWS Secrets Manager variant
# ============================================================
# NOT ACTIVE. To activate, replace the import in backend/app/main.py:
#   FROM: from app.core.config import settings
#   TO:   from app.core.config_secrets_manager import settings
#
# This file reads all sensitive credentials from AWS Secrets Manager
# at application startup instead of from a .env file on disk.
# Non-sensitive config (region, bucket name, log level, etc.) still
# comes from environment variables so the EC2 instance needs only a
# minimal .env (no passwords or API keys in it).
#
# ── AWS SECRETS MANAGER SETUP ──────────────────────────────────────
#
# 1. Open AWS Console → Secrets Manager → Store a new secret
#    Secret type : Other type of secret (plain JSON)
#    Secret name : meetingmind/production
#    Secret value (JSON — paste and fill in all values):
#
#    {
#      "SECRET_KEY":              "<64-char random hex>",
#      "POSTGRES_PASSWORD":       "<strong db password>",
#      "AWS_ACCESS_KEY_ID":       "<IAM access key for S3/Transcribe>",
#      "AWS_SECRET_ACCESS_KEY":   "<IAM secret key>",
#      "LLM_API_KEY":             "<claude/openai key, or 'bedrock' placeholder>",
#      "CLAUDE_API_KEY":          "<sk-ant-... or leave empty if using bedrock>",
#      "OPENAI_API_KEY":          "<sk-... or leave empty if not using OpenAI>",
#      "STRIPE_SECRET_KEY":       "<sk_live_... or sk_test_...>",
#      "STRIPE_WEBHOOK_SECRET":   "<whsec_...>"
#    }
#
# 2. IAM permission required on the EC2 instance role (or IAM user):
#    {
#      "Effect": "Allow",
#      "Action": [
#        "secretsmanager:GetSecretValue",
#        "secretsmanager:DescribeSecret"
#      ],
#      "Resource": "arn:aws:secretsmanager:us-east-1:*:secret:meetingmind/production*"
#    }
#    Easiest way: attach the managed policy "SecretsManagerReadWrite" to
#    your IAM user (meetingmind-deploy) or EC2 instance role.
#
# 3. The EC2 .env file only needs NON-SENSITIVE vars (safe to store on disk):
#    ENVIRONMENT=production
#    DEBUG=false
#    POSTGRES_SERVER=db
#    POSTGRES_USER=postgres
#    POSTGRES_DB=meetingmind
#    POSTGRES_PORT=5432
#    AWS_REGION=us-east-1
#    AWS_S3_BUCKET_NAME=meeting-mastermind-ai-22
#    BEDROCK_REGION=us-east-1
#    LLM_PROVIDER=bedrock
#    LLM_MODEL=anthropic.claude-3-sonnet-20240229-v1:0
#    TRANSCRIPTION_SERVICE=aws_transcribe
#    AWS_TRANSCRIBE_LANGUAGE_CODE=en-US
#    AWS_TRANSCRIBE_OUTPUT_PREFIX=transcribe-output
#    STRIPE_CURRENCY=inr
#    FRONTEND_URL=https://your-app.vercel.app
#    CORS_ORIGINS=["https://your-app.vercel.app"]
#    ENABLE_COST_TRACKING=true
#    MONTHLY_BUDGET_LIMIT=10.0
#    SECRETS_MANAGER_SECRET_NAME=meetingmind/production
#    SECRETS_MANAGER_REGION=us-east-1
#
# 4. Cost: AWS Secrets Manager charges $0.40/secret/month + $0.05 per
#    10,000 API calls. One secret = ~$0.40/month total (negligible).
#
# ────────────────────────────────────────────────────────────────────

import json
import logging
from functools import lru_cache
from typing import List

import boto3
from botocore.exceptions import ClientError, NoCredentialsError
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

SECRET_NAME_ENV_VAR = "SECRETS_MANAGER_SECRET_NAME"
SECRET_REGION_ENV_VAR = "SECRETS_MANAGER_REGION"


def _fetch_aws_secret(secret_name: str, region: str) -> dict:
    """
    Fetches the JSON secret from AWS Secrets Manager.
    Returns an empty dict on any failure so the app can still
    start (it will just lack the secret values and fail at runtime
    when those values are actually needed — better than crashing on boot
    in environments where Secrets Manager is not configured).
    """
    try:
        client = boto3.client("secretsmanager", region_name=region)
        response = client.get_secret_value(SecretId=secret_name)
        secret_string = response.get("SecretString", "{}")
        return json.loads(secret_string)
    except NoCredentialsError:
        logger.warning(
            "AWS credentials not found — Secrets Manager unavailable. "
            "Falling back to environment variables."
        )
        return {}
    except ClientError as e:
        error_code = e.response["Error"]["Code"]
        logger.warning(
            "Could not fetch secret '%s' from Secrets Manager (%s). "
            "Falling back to environment variables.",
            secret_name,
            error_code,
        )
        return {}
    except Exception as e:
        logger.warning(
            "Unexpected error fetching secret from Secrets Manager: %s. "
            "Falling back to environment variables.",
            str(e),
        )
        return {}


class Settings(BaseSettings):
    """
    Settings class that loads non-sensitive config from environment
    variables (.env) and overlays sensitive secrets from AWS Secrets Manager.
    """

    model_config = SettingsConfigDict(
        env_file=".env", env_ignore_empty=True, extra="ignore"
    )

    # ── App ──────────────────────────────────────────────────────────
    API_V1_STR: str = "/api/v1"
    PROJECT_NAME: str = "MeetingMind AI"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False

    # ── Secrets Manager location (set in .env on EC2, not in the secret itself) ──
    SECRETS_MANAGER_SECRET_NAME: str = "meetingmind/production"
    SECRETS_MANAGER_REGION: str = "us-east-1"

    # ── Security (overridden from Secrets Manager) ───────────────────
    SECRET_KEY: str = "REPLACE_VIA_SECRETS_MANAGER"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_MINUTES: int = 10080

    # ── CORS ─────────────────────────────────────────────────────────
    BACKEND_CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://192.168.0.127:3000",
    ]

    # ── PostgreSQL ───────────────────────────────────────────────────
    POSTGRES_SERVER: str = "db"
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = "REPLACE_VIA_SECRETS_MANAGER"
    POSTGRES_DB: str = "meetingmind"
    POSTGRES_PORT: int = 5432
    DATABASE_URL: str | None = None

    # ── AWS ──────────────────────────────────────────────────────────
    # These are overridden from Secrets Manager in production.
    # In development they can still be read from .env as usual.
    AWS_ACCESS_KEY_ID: str | None = None
    AWS_SECRET_ACCESS_KEY: str | None = None
    AWS_S3_BUCKET_NAME: str | None = None
    AWS_REGION: str = "us-east-1"
    USE_LOCAL_STORAGE: bool | None = None
    LOCAL_STORAGE_DIR: str = "local_storage"

    # ── LLM ──────────────────────────────────────────────────────────
    LLM_PROVIDER: str = "bedrock"
    LLM_API_KEY: str | None = None
    LLM_MODEL: str = "anthropic.claude-3-sonnet-20240229-v1:0"
    LLM_BASE_URL: str | None = None
    BEDROCK_REGION: str = "us-east-1"
    CLAUDE_API_KEY: str | None = None
    CLAUDE_MODEL: str = "claude-3-sonnet-20240229"
    OPENAI_API_KEY: str | None = None
    OPENAI_MODEL: str = "gpt-4"

    # ── Cost tracking ─────────────────────────────────────────────────
    ENABLE_COST_TRACKING: bool = True
    MONTHLY_BUDGET_LIMIT: float = 10.0

    # ── Stripe (overridden from Secrets Manager) ──────────────────────
    STRIPE_SECRET_KEY: str | None = None
    STRIPE_WEBHOOK_SECRET: str | None = None
    STRIPE_CURRENCY: str = "inr"
    FRONTEND_URL: str = "http://localhost:3000"

    # ── Whisper / Transcription ───────────────────────────────────────
    USE_LOCAL_WHISPER_FOR_DEV: bool = False
    WHISPER_LOCAL_MODEL: str = "base"
    TRANSCRIPTION_SERVICE: str = "aws_transcribe"
    AWS_TRANSCRIBE_LANGUAGE_CODE: str = "en-US"
    AWS_TRANSCRIBE_OUTPUT_PREFIX: str = "transcribe-output"

    def model_post_init(self, __context) -> None:
        """
        Called by pydantic after __init__. Fetches secrets from AWS
        Secrets Manager and overlays them onto the already-loaded settings.
        Only runs when ENVIRONMENT=production to avoid hitting AWS during
        local development and tests.
        """
        if self.ENVIRONMENT != "production":
            logger.debug(
                "Secrets Manager skipped (ENVIRONMENT=%s). "
                "Using environment variables / .env only.",
                self.ENVIRONMENT,
            )
            return

        secrets = _fetch_aws_secret(
            self.SECRETS_MANAGER_SECRET_NAME,
            self.SECRETS_MANAGER_REGION,
        )

        if not secrets:
            logger.warning(
                "No secrets loaded from Secrets Manager. "
                "App will use placeholder values — expect auth/DB/API failures."
            )
            return

        # Overlay each secret value if present in the fetched payload.
        # Using object.__setattr__ because pydantic models are normally immutable
        # after construction.
        _overlay = {
            "SECRET_KEY":            secrets.get("SECRET_KEY"),
            "POSTGRES_PASSWORD":     secrets.get("POSTGRES_PASSWORD"),
            "AWS_ACCESS_KEY_ID":     secrets.get("AWS_ACCESS_KEY_ID"),
            "AWS_SECRET_ACCESS_KEY": secrets.get("AWS_SECRET_ACCESS_KEY"),
            "LLM_API_KEY":           secrets.get("LLM_API_KEY"),
            "CLAUDE_API_KEY":        secrets.get("CLAUDE_API_KEY"),
            "OPENAI_API_KEY":        secrets.get("OPENAI_API_KEY"),
            "STRIPE_SECRET_KEY":     secrets.get("STRIPE_SECRET_KEY"),
            "STRIPE_WEBHOOK_SECRET": secrets.get("STRIPE_WEBHOOK_SECRET"),
        }

        for field, value in _overlay.items():
            if value is not None:
                object.__setattr__(self, field, value)

        logger.info(
            "Secrets loaded from AWS Secrets Manager: %s",
            self.SECRETS_MANAGER_SECRET_NAME,
        )

    # ── Computed properties (same as config.py) ───────────────────────

    @property
    def SQLALCHEMY_DATABASE_URI(self) -> str:
        if self.DATABASE_URL:
            return self.DATABASE_URL
        return (
            f"postgresql://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    @property
    def IS_PRODUCTION(self) -> bool:
        return self.ENVIRONMENT == "production"

    @property
    def IS_DEVELOPMENT(self) -> bool:
        return self.ENVIRONMENT == "development"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Returns a cached singleton. Use this instead of importing `settings` directly
    when you need to mock settings in tests."""
    return Settings()


# Drop-in replacement for `from app.core.config import settings`
settings = get_settings()
