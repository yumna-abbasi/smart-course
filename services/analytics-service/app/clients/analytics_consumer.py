import logging
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select

from app.core.cache import cache_invalidate_all_analytics
from app.core.config import settings
from app.core.database import SessionLocal
from app.models import AnalyticsFailedEventLog, CompletionFact, EnrollmentFact
from app.repository import analytics as analytics_repo
from app.clients.kafka_consumer import KafkaEventMetadata, consume_events_forever
from smartcourse_shared.events import AI_INTERACTION_LOGGED, COURSE_COMPLETED, ENROLLMENT_CANCELLED, ENROLLMENT_CREATED
from smartcourse_shared.telemetry import get_tracer

logger = logging.getLogger(__name__)
tracer = get_tracer("analytics-service")


def _parse_uuid(value: str | None) -> UUID:
    if value is None:
        raise ValueError("Missing UUID value")
    return UUID(value)


def _parse_timestamp(value: str | None) -> datetime:
    if value is None:
        raise ValueError("Missing timestamp value")
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC).replace(tzinfo=None)


def _record_failed_event(
    event: dict | None,
    metadata: KafkaEventMetadata,
    error: Exception,
) -> None:
    db = SessionLocal()
    try:
        db.add(
            AnalyticsFailedEventLog(
                kafka_topic=metadata.topic,
                kafka_offset=str(metadata.offset),
                error_type=error.__class__.__name__,
                error_message=str(error),
                raw_payload=event,
                retry_count=0,
                resolved=False,
            )
        )
        db.commit()
    finally:
        db.close()


async def _handle_event(event: dict, metadata: KafkaEventMetadata) -> None:
    event_type = event.get("event_type")
    payload = event.get("payload")
    if not isinstance(event_type, str) or not isinstance(payload, dict):
        return

    if event_type == ENROLLMENT_CANCELLED:
        return

    if event_type == AI_INTERACTION_LOGGED:
        occurred_at = _parse_timestamp(payload.get("occurred_at"))
        db = SessionLocal()
        try:
            analytics_repo.record_ai_interaction(
                db,
                user_id=payload.get("user_id", ""),
                course_id=payload.get("course_id", ""),
                interaction_type=payload.get("interaction_type", "unknown"),
                was_answered=bool(payload.get("was_answered", True)),
                occurred_at=occurred_at,
            )
        finally:
            db.close()
        return

    with tracer.start_as_current_span(
        f"analytics.handle {event_type}",
        attributes={"event.type": event_type, "kafka.topic": metadata.topic},
    ):
        db = SessionLocal()
        try:
            if event_type == ENROLLMENT_CREATED:
                enrollment_id = _parse_uuid(payload.get("enrollment_id"))
                user_id = _parse_uuid(payload.get("user_id"))
                course_id = _parse_uuid(payload.get("course_id"))
                enrolled_at = _parse_timestamp(payload.get("enrolled_at"))
                # instructor_id is optional — included when enrollment-service provides it
                raw_instructor_id = payload.get("instructor_id")
                instructor_id = UUID(raw_instructor_id) if raw_instructor_id else None

                existing = db.scalar(
                    select(EnrollmentFact).where(EnrollmentFact.enrollment_id == enrollment_id)
                )
                if existing is not None:
                    return

                db.add(
                    EnrollmentFact(
                        enrollment_id=enrollment_id,
                        user_id=user_id,
                        course_id=course_id,
                        instructor_id=instructor_id,
                        enrolled_date=enrolled_at.date(),
                        enrolled_at=enrolled_at,
                    )
                )
                db.commit()
                cache_invalidate_all_analytics()
                return

            if event_type == COURSE_COMPLETED:
                enrollment_id = _parse_uuid(payload.get("enrollment_id"))
                user_id = _parse_uuid(payload.get("user_id"))
                course_id = _parse_uuid(payload.get("course_id"))
                completed_at = _parse_timestamp(payload.get("completed_at"))

                enrollment_fact = db.scalar(
                    select(EnrollmentFact).where(EnrollmentFact.enrollment_id == enrollment_id)
                )
                if enrollment_fact is None:
                    raise ValueError("Enrollment fact missing for course.completed event")

                days_to_complete = (completed_at.date() - enrollment_fact.enrolled_date).days
                completion_fact = db.scalar(
                    select(CompletionFact).where(CompletionFact.enrollment_id == enrollment_id)
                )
                if completion_fact is None:
                    db.add(
                        CompletionFact(
                            enrollment_id=enrollment_id,
                            user_id=user_id,
                            course_id=course_id,
                            days_to_complete=max(days_to_complete, 0),
                            completed_at=completed_at,
                        )
                    )
                else:
                    completion_fact.days_to_complete = max(days_to_complete, 0)
                    completion_fact.completed_at = completed_at
                db.commit()
                cache_invalidate_all_analytics()
        finally:
            db.close()


async def run_analytics_consumer() -> None:
    logger.info("Starting analytics Kafka consumer")
    await consume_events_forever(
        topics=(ENROLLMENT_CREATED, ENROLLMENT_CANCELLED, COURSE_COMPLETED, AI_INTERACTION_LOGGED),
        group_id=settings.kafka_analytics_group_id,
        handler=_handle_event,
        error_handler=_record_failed_event,
    )
