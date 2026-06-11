import asyncio
import logging
from uuid import UUID

from celery import Celery
from sqlalchemy import select

from app.core.config import settings

logger = logging.getLogger(__name__)

# Minimal Celery client for task dispatch only — no worker, no task registration.
_celery = Celery(broker=settings.celery_broker_url)

# How many times progress-service will re-dispatch the task if the certificate
# does not appear in the DB after each attempt.  This is an outer retry on top of
# the 3 internal Celery retries already configured on the generate_certificate task.
_MAX_OUTER_RETRIES = 3

# How long to wait (seconds) before checking the DB after each dispatch.
# Must exceed the Celery task's worst-case execution time including its internal
# retries: 3 retries × 15 s delay ≈ 45 s, so 90 s gives a comfortable buffer.
_WAIT_BEFORE_CHECK_SECONDS = 90


def dispatch_generate_certificate(enrollment_id: str, user_id: str, course_id: str) -> str:
    """Fire-and-forget: publish generate_certificate to RabbitMQ and return the task ID."""
    result = _celery.send_task(
        "generate_certificate",
        kwargs={"enrollment_id": enrollment_id, "user_id": user_id, "course_id": course_id},
        queue="orchestration.certificates",
    )
    return result.id


async def monitor_and_retry_certificate(
    enrollment_id: str,
    user_id: str,
    course_id: str,
) -> None:
    """Outer retry loop for certificate generation.

    Dispatches the Celery task, waits for it (plus its internal retries) to
    complete, then checks the progress DB for the certificate record.  If the
    record is absent the task is re-dispatched.  After _MAX_OUTER_RETRIES failed
    attempts a structured error is logged so that on-call / alerting can pick it up.
    """
    from app.core.database import SessionLocal
    from app.models.progress import Certificate

    enrollment_uuid = UUID(enrollment_id)

    for attempt in range(1, _MAX_OUTER_RETRIES + 1):
        task_id = dispatch_generate_certificate(enrollment_id, user_id, course_id)
        logger.info(
            "Certificate task dispatched task_id=%s enrollment_id=%s attempt=%d/%d",
            task_id,
            enrollment_id,
            attempt,
            _MAX_OUTER_RETRIES,
        )

        # Give the Celery task and its internal retries time to finish.
        await asyncio.sleep(_WAIT_BEFORE_CHECK_SECONDS)

        # Check the DB — the task writes a Certificate row on success.
        with SessionLocal() as db:
            cert = db.scalar(
                select(Certificate).where(Certificate.enrollment_id == enrollment_uuid)
            )

        if cert is not None:
            logger.info(
                "Certificate generated successfully for enrollment_id=%s on attempt %d/%d",
                enrollment_id,
                attempt,
                _MAX_OUTER_RETRIES,
            )
            return

        if attempt < _MAX_OUTER_RETRIES:
            logger.warning(
                "Certificate absent from DB for enrollment_id=%s after attempt %d/%d — re-dispatching",
                enrollment_id,
                attempt,
                _MAX_OUTER_RETRIES,
            )
        else:
            logger.error(
                "Certificate generation permanently failed for enrollment_id=%s after %d attempts. "
                "Manual intervention required.",
                enrollment_id,
                _MAX_OUTER_RETRIES,
            )
