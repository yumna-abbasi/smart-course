import logging
from uuid import UUID

from sqlalchemy.dialects.postgresql import insert

from app.core.config import settings
from app.core.database import SessionLocal
from app.models import EnrollmentStatus, LearnerProgress
from app.services.kafka_consumer import KafkaEventMetadata, consume_events_forever
from smartcourse_shared.events import ENROLLMENT_CREATED

logger = logging.getLogger(__name__)


def _parse_uuid(value: str | None) -> UUID:
    if value is None:
        raise ValueError("Missing UUID value")
    return UUID(value)


def _log_failed_event(event: dict | None, metadata: KafkaEventMetadata, error: Exception) -> None:
    logger.error(
        "Failed to process event topic='%s' offset=%s error=%s payload=%s",
        metadata.topic,
        metadata.offset,
        error,
        event,
    )


async def _handle_event(event: dict, metadata: KafkaEventMetadata) -> None:
    event_type = event.get("event_type")
    payload = event.get("payload")
    if not isinstance(event_type, str) or not isinstance(payload, dict):
        return

    if event_type != ENROLLMENT_CREATED:
        return

    enrollment_id = _parse_uuid(payload.get("enrollment_id"))
    user_id = _parse_uuid(payload.get("user_id"))
    course_id = _parse_uuid(payload.get("course_id"))
    raw_status = payload.get("status", "active")
    enrollment_status = EnrollmentStatus(raw_status)

    db = SessionLocal()
    try:
        stmt = (
            insert(LearnerProgress)
            .values(
                enrollment_id=enrollment_id,
                user_id=user_id,
                course_id=course_id,
                enrollment_status=enrollment_status,
                completion_percentage=0.0,
                total_lessons=0,
                completed_lessons=0,
                started_at=None,
                completed_at=None,
            )
            .on_conflict_do_nothing(index_elements=["enrollment_id"])
        )
        db.execute(stmt)
        db.commit()
        logger.info("Seeded LearnerProgress for enrollment_id=%s", enrollment_id)
    finally:
        db.close()


async def run_progress_consumer() -> None:
    logger.info("Starting progress Kafka consumer")
    await consume_events_forever(
        topics=(ENROLLMENT_CREATED,),
        group_id=settings.kafka_progress_group_id,
        handler=_handle_event,
        error_handler=_log_failed_event,
    )
