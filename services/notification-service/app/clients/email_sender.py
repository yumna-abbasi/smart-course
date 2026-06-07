import asyncio
import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from app.core.config import settings

logger = logging.getLogger(__name__)

_MAX_ATTEMPTS = 3
_RETRY_DELAY_SECONDS = 15


def _smtp_send(to_address: str, subject: str, body: str) -> None:
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = settings.smtp_from
    msg["To"] = to_address
    msg.attach(MIMEText(body, "plain", "utf-8"))
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
        server.sendmail(settings.smtp_from, [to_address], msg.as_string())


async def send_email(
    to_address: str,
    subject: str,
    body: str,
    notification_id: str | None = None,
) -> None:
    last_exc: Exception | None = None
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        try:
            await asyncio.to_thread(_smtp_send, to_address, subject, body)
            logger.info(
                "Email sent  to=%s  subject=%r  notification_id=%s",
                to_address,
                subject,
                notification_id,
            )
            return
        except Exception as exc:
            last_exc = exc
            logger.warning(
                "Email failed  to=%s  attempt=%d/%d  error=%s",
                to_address,
                attempt,
                _MAX_ATTEMPTS,
                exc,
            )
            if attempt < _MAX_ATTEMPTS:
                await asyncio.sleep(_RETRY_DELAY_SECONDS)
    raise RuntimeError(
        f"Email delivery to {to_address} failed after {_MAX_ATTEMPTS} attempts"
    ) from last_exc
