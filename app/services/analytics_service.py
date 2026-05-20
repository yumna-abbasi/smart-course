import asyncio  # Import asyncio for top-level async service runner.
from datetime import UTC, datetime  # Import UTC/datetime helpers for timestamp parsing.
import logging  # Import logging for service diagnostics.
from uuid import UUID  # Import UUID parser type.

from sqlalchemy import select  # Import SQLAlchemy select expression helper.

from app.core.config import settings  # Import runtime configuration values.
from app.core.database import SessionLocal, init_db  # Import DB session factory and schema initializer.
from app.models import AnalyticsFailedEventLog, CompletionFact, Enrollment, EnrollmentFact  # Import analytics/enrollment models used by consumer logic.
from app.services.kafka_bus import (  # Import Kafka event constants and generic consumer runner.
    EVENT_COURSE_COMPLETED,  # Completion event topic name.
    EVENT_ENROLLMENT_CANCELLED,  # Enrollment cancellation event topic name.
    EVENT_ENROLLMENT_CREATED,  # Enrollment creation event topic name.
    KafkaEventMetadata,  # Metadata wrapper passed from consumer loop.
    consume_events_forever,  # Shared resilient consumer loop.
)  # Close grouped Kafka imports.

logger = logging.getLogger(__name__)  # Create module logger instance.


def _parse_uuid(value: str | None) -> UUID:  # Parse required UUID strings from event payloads.
    if value is None:  # Guard missing values early.
        raise ValueError("Missing UUID value")  # Raise clear parsing error for dead-letter logging.
    return UUID(value)  # Convert string to UUID object.


def _parse_timestamp(value: str | None) -> datetime:  # Parse required ISO timestamp strings.
    if value is None:  # Guard missing timestamp value.
        raise ValueError("Missing timestamp value")  # Raise clear parsing error for dead-letter logging.
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC).replace(tzinfo=None)  # Normalize to naive UTC datetime for DB compatibility.


def _record_failed_event(  # Persist handler failures into analytics failed-event table.
    event: dict | None,  # Raw event payload if available.
    metadata: KafkaEventMetadata,  # Topic/offset metadata for failed message.
    error: Exception,  # Exception raised by business handler.
) -> None:  # Return after writing failure row.
    db = SessionLocal()  # Open DB session for failure logging.
    try:  # Ensure session is closed in all paths.
        db.add(  # Stage failed-event log row.
            AnalyticsFailedEventLog(  # Build failed-event model instance.
                kafka_topic=metadata.topic,  # Store source Kafka topic.
                kafka_offset=str(metadata.offset),  # Store source Kafka offset.
                error_type=error.__class__.__name__,  # Store exception class name.
                error_message=str(error),  # Store exception message text.
                raw_payload=event,  # Store raw failed payload.
                retry_count=0,  # Initialize retry counter to zero.
                resolved=False,  # Mark unresolved by default.
            )  # Close failed-event model construction.
        )  # Close add call.
        db.commit()  # Persist failure row transaction.
    finally:  # Always close DB session.
        db.close()  # Release DB connection.


async def _handle_analytics_event(event: dict, _: KafkaEventMetadata) -> None:  # Process analytics-relevant Kafka events.
    event_type = event.get("event_type")  # Extract event type from envelope.
    payload = event.get("payload")  # Extract payload object from envelope.
    if not isinstance(event_type, str) or not isinstance(payload, dict):  # Validate envelope shape.
        return  # Ignore malformed envelopes.

    if event_type == EVENT_ENROLLMENT_CANCELLED:  # Skip cancellation handling for this ERD pass.
        return  # Exit without writes.

    db = SessionLocal()  # Open DB session for fact-table writes.
    try:  # Ensure session closes on all paths.
        if event_type == EVENT_ENROLLMENT_CREATED:  # Handle enrollment-created facts.
            enrollment_id = _parse_uuid(payload.get("enrollment_id"))  # Parse enrollment UUID.
            user_id = _parse_uuid(payload.get("user_id"))  # Parse student UUID.
            course_id = _parse_uuid(payload.get("course_id"))  # Parse course UUID.
            enrolled_at = _parse_timestamp(payload.get("enrolled_at"))  # Parse enrollment timestamp.
            existing = db.scalar(select(EnrollmentFact).where(EnrollmentFact.enrollment_id == enrollment_id))  # Check idempotency for enrollment fact row.
            if existing is not None:  # Skip duplicate event reprocessing.
                return  # Exit early when fact already exists.
            enrollment_row = db.get(Enrollment, enrollment_id)  # Load enrollment row to resolve instructor id.
            if enrollment_row is None:  # Validate source enrollment exists.
                raise ValueError("Enrollment row missing for enrollment.created event")  # Raise for failed-event log capture.
            db.add(  # Stage new enrollment fact row.
                EnrollmentFact(  # Build enrollment fact model instance.
                    enrollment_id=enrollment_id,  # Set enrollment id.
                    user_id=user_id,  # Set student id.
                    course_id=course_id,  # Set course id.
                    instructor_id=enrollment_row.course.instructor_id,  # Set instructor id from course relation.
                    enrolled_date=enrolled_at.date(),  # Set date dimension value.
                    enrolled_at=enrolled_at,  # Set exact enrollment timestamp.
                )  # Close enrollment fact model construction.
            )  # Close add call.
            db.commit()  # Persist enrollment fact transaction.
            return  # Exit after handling created event.

        if event_type == EVENT_COURSE_COMPLETED:  # Handle course-completed facts.
            enrollment_id = _parse_uuid(payload.get("enrollment_id"))  # Parse enrollment UUID.
            user_id = _parse_uuid(payload.get("user_id"))  # Parse student UUID.
            course_id = _parse_uuid(payload.get("course_id"))  # Parse course UUID.
            completed_at = _parse_timestamp(payload.get("completed_at"))  # Parse completion timestamp.
            enrollment_fact = db.scalar(select(EnrollmentFact).where(EnrollmentFact.enrollment_id == enrollment_id))  # Load existing enrollment fact for duration math.
            if enrollment_fact is None:  # Ensure dependent enrollment fact exists first.
                raise ValueError("Enrollment fact missing for course.completed event")  # Raise for failed-event log capture.
            days_to_complete = (completed_at.date() - enrollment_fact.enrolled_date).days  # Compute completion duration metric.
            completion_fact = db.scalar(select(CompletionFact).where(CompletionFact.enrollment_id == enrollment_id))  # Load existing completion fact for upsert behavior.
            if completion_fact is None:  # Insert path for first completion event.
                completion_fact = CompletionFact(  # Build new completion fact model instance.
                    enrollment_id=enrollment_id,  # Set enrollment id.
                    user_id=user_id,  # Set student id.
                    course_id=course_id,  # Set course id.
                    days_to_complete=max(days_to_complete, 0),  # Clamp negative deltas to zero.
                    completed_at=completed_at,  # Set completion timestamp.
                )  # Close completion fact construction.
                db.add(completion_fact)  # Stage completion fact insert.
            else:  # Update path for duplicate/replayed completion events.
                completion_fact.days_to_complete = max(days_to_complete, 0)  # Refresh duration value.
                completion_fact.completed_at = completed_at  # Refresh completion timestamp.
            db.commit()  # Persist completion fact transaction.
    finally:  # Always close DB session.
        db.close()  # Release DB connection.


async def run_analytics_service() -> None:  # Run analytics consumer loop forever.
    logger.info("Starting analytics consumer service")  # Emit service start log.
    await consume_events_forever(  # Start shared resilient Kafka consumer loop.
        topics=(EVENT_ENROLLMENT_CREATED, EVENT_ENROLLMENT_CANCELLED, EVENT_COURSE_COMPLETED),  # Subscribe to analytics-relevant topics.
        group_id=settings.kafka_analytics_group_id,  # Use analytics consumer group id.
        handler=_handle_analytics_event,  # Register business event handler callback.
        error_handler=_record_failed_event,  # Register failed-event persistence callback.
    )  # Close consumer invocation.


def main() -> None:  # Entrypoint for standalone analytics microservice process.
    init_db()  # Ensure database schema exists before consumer starts.
    asyncio.run(run_analytics_service())  # Start async consumer runtime.


if __name__ == "__main__":  # Execute only when launched as a module/script.
    main()  # Run service entrypoint.
