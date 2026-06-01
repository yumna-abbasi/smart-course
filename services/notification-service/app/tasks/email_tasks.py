"""
Celery task: send a single email via SMTP.

Executed by the notification-celery-worker container; uses the fake-smtp
server in development so no real mail is delivered.
"""
import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from app.core.config import settings
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(
    name="tasks.send_email",
    bind=True,
    max_retries=3,
    default_retry_delay=15,
)
def send_email(
    self,
    to_address: str,
    subject: str,
    body: str,
    notification_id: str | None = None,
) -> None:
    """Send a plain-text email via SMTP.  Retries up to 3 times on failure."""
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = settings.smtp_from
    msg["To"] = to_address
    msg.attach(MIMEText(body, "plain", "utf-8"))

    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
            server.sendmail(settings.smtp_from, [to_address], msg.as_string())
        logger.info(
            "Email sent  to=%s  subject=%r  notification_id=%s",
            to_address,
            subject,
            notification_id,
        )
    except Exception as exc:
        logger.warning(
            "Email failed  to=%s  attempt=%d  error=%s",
            to_address,
            self.request.retries + 1,
            exc,
        )
        raise self.retry(exc=exc)
