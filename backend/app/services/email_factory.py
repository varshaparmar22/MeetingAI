"""
Email service factory.

Returns the configured email backend so callers never import
SMTPEmailService or SESEmailService directly.

Set EMAIL_SERVICE in .env:
    EMAIL_SERVICE=smtp   # default — any SMTP server (Gmail app password for dev/demo)
    EMAIL_SERVICE=ses    # AWS SES (production; reuses AWS credentials)

Raises EmailNotConfiguredError when the selected backend is missing settings —
endpoints translate that into HTTP 503 (same graceful degradation as Stripe).
"""

from app.core.config import settings


def get_email_service():
    """Return the active email service based on EMAIL_SERVICE config."""
    if settings.EMAIL_SERVICE == "ses":
        from app.services.email_service import SESEmailService
        return SESEmailService()

    from app.services.email_service import SMTPEmailService
    return SMTPEmailService()
