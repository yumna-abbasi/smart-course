import asyncio  # Import asyncio for top-level async service runner.
from datetime import UTC, datetime  # Import UTC/datetime helpers for sent timestamps.
import logging  # Import logging for service diagnostics.
from uuid import UUID  # Import UUID parser type.

from sqlalchemy import select  # Import SQLAlchemy select helper.

from app.core.config import settings  # Import runtime configuration values.
from app.core.database import SessionLocal, init_db  # Import DB session factory and schema initializer.
from app.models import (  # Import notification-side persistence models.
    DeadLetterMessage,  # Dead-letter table for failed messages.
    Notification,  # Notification instance table.
    NotificationChannel,  # Template channel enum.
    NotificationStatus,  # Notification lifecycle status enum.
    NotificationTemplate,  # Notification template table.
    WorkflowExecution,  # Notification workflow execution audit table.
)  # Close grouped model imports.
from app.services.kafka_bus import (  # Import Kafka event constants and generic consumer runner.
    EVENT_COURSE_COMPLETED,  # Completion event topic.
    EVENT_COURSE_PUBLISHED,  # Course published event topic.
    EVENT_ENROLLMENT_CREATED,  # Enrollment created event topic.
    KafkaEventMetadata,  # Metadata wrapper passed by consumer loop.
    consume_events_forever,  # Shared resilient Kafka consumer loop.
)  # Close grouped Kafka imports.

logger = logging.getLogger(__name__)  # Create module logger instance.


def _parse_uuid(value: str | None) -> UUID:  # Parse required UUID strings from event payloads.
    if value is None:  # Guard missing values early.
        raise ValueError("Missing UUID value")  # Raise clear parsing error for dead-letter capture.
    return UUID(value)  # Convert string to UUID object.


def _resolve_recipient_user_id(event_type: str, payload: dict) -> UUID:  # Resolve recipient from event payload based on event type.
    if event_type == EVENT_COURSE_PUBLISHED:  # Course published notifications target instructor.
        return _parse_uuid(payload.get("instructor_id"))  # Parse instructor id as recipient.
    return _parse_uuid(payload.get("user_id"))  # Parse student id as default recipient.


def _default_template_values(event_type: str) -> tuple[str, str]:  # Provide fallback template content per event type.
    if event_type == EVENT_ENROLLMENT_CREATED:  # Enrollment-created template variant.
        return ("Welcome to your course", "Your enrollment was created successfully.")  # Return subject/body template pair.
    if event_type == EVENT_COURSE_COMPLETED:  # Course-completed template variant.
        return ("Course completed", "Congratulations on completing your course.")  # Return subject/body template pair.
    if event_type == EVENT_COURSE_PUBLISHED:  # Course-published template variant.
        return ("Course published", "Your course has been published successfully.")  # Return subject/body template pair.
    return ("Platform notification", "You have a new event notification.")  # Return generic fallback template values.


def _get_or_create_template(db, event_type: str) -> NotificationTemplate:  # Lookup template by name or create default one.
    template = db.scalar(select(NotificationTemplate).where(NotificationTemplate.name == event_type))  # Query template by event name.
    if template is not None:  # Reuse existing template when found.
        return template  # Return existing template row.
    subject, body = _default_template_values(event_type)  # Compute default subject/body text.
    template = NotificationTemplate(  # Build new template row.
        name=event_type,  # Use event name as template key.
        channel=NotificationChannel.email,  # Default to email channel.
        subject_template=subject,  # Set subject template text.
        body_template=body,  # Set body template text.
    )  # Close template construction.
    db.add(template)  # Stage template insert.
    db.flush()  # Flush to obtain generated template id immediately.
    return template  # Return resolved template instance.


def _record_dead_letter(  # Persist failed notification events into dead-letter table.
    event: dict | None,  # Raw event payload if available.
    metadata: KafkaEventMetadata,  # Topic/offset metadata for failed message.
    error: Exception,  # Exception raised by business handler.
) -> None:  # Return after writing dead-letter row.
    db = SessionLocal()  # Open DB session for dead-letter persistence.
    try:  # Ensure session closes on all paths.
        db.add(  # Stage dead-letter insert row.
            DeadLetterMessage(  # Build dead-letter model instance.
                source_queue=metadata.topic,  # Store source topic/queue name.
                message_id=f"{metadata.partition}:{metadata.offset}",  # Build stable message id from partition/offset.
                failure_reason=f"{error.__class__.__name__}: {error}",  # Store error class/message details.
                attempt_count=1,  # Initialize attempt counter.
                raw_message=event,  # Store raw failed payload.
                requeued=False,  # Mark as not requeued by default.
            )  # Close dead-letter model construction.
        )  # Close add call.
        db.commit()  # Persist dead-letter transaction.
    finally:  # Always close DB session.
        db.close()  # Release DB connection.


async def _handle_notification_event(event: dict, _: KafkaEventMetadata) -> None:  # Process notification-relevant Kafka events.
    event_type = event.get("event_type")  # Extract event type from envelope.
    payload = event.get("payload")  # Extract payload object from envelope.
    if not isinstance(event_type, str) or not isinstance(payload, dict):  # Validate envelope shape.
        return  # Ignore malformed envelopes.

    db = SessionLocal()  # Open DB session for notification writes.
    try:  # Ensure session closes on all paths.
        template = _get_or_create_template(db, event_type)  # Resolve notification template for event type.
        recipient_user_id = _resolve_recipient_user_id(event_type, payload)  # Resolve recipient from payload.
        notification = Notification(  # Build notification instance row.
            template_id=template.id,  # Link to resolved template id.
            recipient_user_id=recipient_user_id,  # Set recipient user id.
            trigger_event=event_type,  # Store triggering event name.
            context_data=payload,  # Store raw context payload.
            status=NotificationStatus.sent,  # Mark status sent for current synchronous flow.
            retry_count=0,  # Initialize retry counter to zero.
            scheduled_at=None,  # No deferred scheduling in current flow.
            sent_at=datetime.now(UTC).replace(tzinfo=None),  # Record send time as naive UTC datetime.
        )  # Close notification construction.
        db.add(notification)  # Stage notification insert.
        db.flush()  # Flush to generate notification id for workflow audit row.
        db.add(  # Stage workflow execution audit insert.
            WorkflowExecution(  # Build workflow execution audit model instance.
                temporal_workflow_id=None,  # Temporal workflow id not used yet.
                temporal_run_id=None,  # Temporal run id not used yet.
                workflow_type="notification.dispatch",  # Store logical workflow type.
                entity_id=str(notification.id),  # Store related notification id.
                status="succeeded",  # Mark execution status as succeeded.
                timed_out=False,  # Mark timeout flag false.
                input_payload=payload,  # Store workflow input payload.
                result_payload={"notification_id": str(notification.id)},  # Store workflow result payload.
            )  # Close workflow execution construction.
        )  # Close add call.
        db.commit()  # Persist notification and workflow audit transaction.
    finally:  # Always close DB session.
        db.close()  # Release DB connection.


async def run_notification_service() -> None:  # Run notification consumer loop forever.
    logger.info("Starting notification consumer service")  # Emit service start log.
    await consume_events_forever(  # Start shared resilient Kafka consumer loop.
        topics=(EVENT_ENROLLMENT_CREATED, EVENT_COURSE_PUBLISHED, EVENT_COURSE_COMPLETED),  # Subscribe to notification-relevant topics.
        group_id=settings.kafka_notification_group_id,  # Use notification consumer group id.
        handler=_handle_notification_event,  # Register business event handler callback.
        error_handler=_record_dead_letter,  # Register dead-letter callback for failures.
    )  # Close consumer invocation.


def main() -> None:  # Entrypoint for standalone notification microservice process.
    init_db()  # Ensure database schema exists before consumer starts.
    asyncio.run(run_notification_service())  # Start async consumer runtime.


if __name__ == "__main__":  # Execute only when launched as a module/script.
    main()  # Run service entrypoint.
