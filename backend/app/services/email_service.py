"""
Email sending services (assignment notification emails).

Two interchangeable backends behind email_factory.get_email_service():
    SMTPEmailService — any SMTP server; defaults target Gmail + app password (dev/demo)
    SESEmailService  — AWS SES v2, reuses the existing AWS credentials (production)

Both expose send(to=..., subject=..., body_text=...) returning
{"success": bool, "error": str | None} — the project's result-dict convention.
"""

import logging
import smtplib
from email.message import EmailMessage

from app.core.config import settings

logger = logging.getLogger(__name__)


class EmailNotConfiguredError(Exception):
    """Raised when the selected email backend is missing required settings."""


class SMTPEmailService:
    def __init__(self):
        if not (settings.SMTP_USER and settings.SMTP_PASSWORD):
            raise EmailNotConfiguredError(
                "Email sending is not configured. Set SMTP_USER and SMTP_PASSWORD "
                "(e.g. a Gmail address and app password) in the backend .env."
            )
        self.from_addr = settings.EMAIL_FROM or settings.SMTP_USER

    def send(self, *, to: str, subject: str, body_text: str) -> dict:
        try:
            msg = EmailMessage()
            msg["From"] = self.from_addr
            msg["To"] = to
            msg["Subject"] = subject
            msg.set_content(body_text)

            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=30) as server:
                server.starttls()
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.send_message(msg)

            logger.info("Email sent via SMTP to %s", to)
            return {"success": True, "error": None}
        except Exception as e:
            logger.error("SMTP send to %s failed: %s", to, e)
            return {"success": False, "error": str(e)}


class SESEmailService:
    def __init__(self):
        if not (settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY and settings.EMAIL_FROM):
            raise EmailNotConfiguredError(
                "SES email is not configured. Set AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY "
                "and EMAIL_FROM (a verified SES identity) in the backend .env."
            )
        import boto3

        self.client = boto3.client(
            "sesv2",
            region_name=settings.AWS_REGION,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        )
        self.from_addr = settings.EMAIL_FROM

    def send(self, *, to: str, subject: str, body_text: str) -> dict:
        try:
            self.client.send_email(
                FromEmailAddress=self.from_addr,
                Destination={"ToAddresses": [to]},
                Content={
                    "Simple": {
                        "Subject": {"Data": subject},
                        "Body": {"Text": {"Data": body_text}},
                    }
                },
            )
            logger.info("Email sent via SES to %s", to)
            return {"success": True, "error": None}
        except Exception as e:
            logger.error("SES send to %s failed: %s", to, e)
            return {"success": False, "error": str(e)}
