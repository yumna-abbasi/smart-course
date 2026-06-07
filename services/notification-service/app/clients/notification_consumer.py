import logging

from prometheus_client import Counter
from pymongo import ReturnDocument

from app.core.config import settings
from app.core.database import get_db
from app.models.notification import (
    new_dead_letter_doc,
    new_notification_doc,
    new_template_doc,
    new_workflow_execution_doc,
)
import asyncio

from app.clients.email_renderer import render_email
from app.clients.email_sender import send_email
from app.clients.kafka_consumer import KafkaEventMetadata, consume_events_forever
from smartcourse_shared.telemetry import get_tracer
from smartcourse_shared.events import COURSE_COMPLETED, COURSE_PUBLISHED, ENROLLMENT_CREATED

logger = logging.getLogger(__name__)
tracer = get_tracer("notification-service")

_notifications_processed = Counter(
    "smartcourse_notifications_processed_total",
    "Notification events processed by the Kafka consumer",
    ["event_type", "status"],
)
_dead_letters_total = Counter(
    "smartcourse_dead_letters_total",
    "Messages routed to the dead-letter store",
    ["source_queue"],
)

_TEMPLATE_DEFAULTS: dict[str, tuple[str, str]] = {
    ENROLLMENT_CREATED: ("Welcome to your course", "Your enrollment was created successfully."),
    COURSE_COMPLETED: ("Course completed", "Congratulations on completing your course."),
    COURSE_PUBLISHED: ("Course published", "Your course has been published successfully."),
}


def _resolve_recipient(event_type: str, payload: dict) -> str:
    if event_type == COURSE_PUBLISHED:
        recipient = payload.get("instructor_id")
    else:
        recipient = payload.get("user_id")
    if not recipient:
        raise ValueError(f"No recipient found in payload for event_type={event_type}")
    return str(recipient)


async def _get_or_create_template(event_type: str) -> dict:
    db = get_db()
    subject, body = _TEMPLATE_DEFAULTS.get(
        event_type, ("Platform notification", "You have a new event notification.")
    )
    template = await db.notification_templates.find_one_and_update(
        {"name": event_type},
        {"$setOnInsert": new_template_doc(event_type, subject, body)},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    return template


async def _record_dead_letter(
    event: dict | None,
    metadata: KafkaEventMetadata,
    error: Exception,
) -> None:
    _dead_letters_total.labels(source_queue=metadata.topic).inc()
    db = get_db()
    doc = new_dead_letter_doc(
        source_queue=metadata.topic,
        message_id=f"{metadata.partition}:{metadata.offset}",
        failure_reason=f"{error.__class__.__name__}: {error}",
        raw_message=event,
    )
    try:
        await db.dead_letters.insert_one(doc)
    except Exception:
        logger.exception(
            "Failed to write dead letter for topic=%s offset=%s",
            metadata.topic,
            metadata.offset,
        )


async def _handle_notification_event(event: dict, metadata: KafkaEventMetadata) -> None:
    event_type = event.get("event_type")
    payload = event.get("payload")
    if not isinstance(event_type, str) or not isinstance(payload, dict):
        return

    with tracer.start_as_current_span(
        f"notification.handle {event_type}",
        attributes={"event.type": event_type, "kafka.topic": metadata.topic},
    ) as span:
        try:
            db = get_db()
            template = await _get_or_create_template(event_type)
            recipient_user_id = _resolve_recipient(event_type, payload)

            notification_doc = new_notification_doc(
                template_id=template["_id"],
                recipient_user_id=recipient_user_id,
                trigger_event=event_type,
                context_data=payload,
            )
            await db.notifications.insert_one(notification_doc)

            await db.workflow_executions.insert_one(
                new_workflow_execution_doc(
                    workflow_type="notification.dispatch",
                    entity_id=notification_doc["_id"],
                    input_payload=payload,
                    result_payload={"notification_id": notification_doc["_id"]},
                )
            )

            try:
                to_address, subject, body = render_email(event_type, payload)

                async def _send_or_dead_letter(
                    _to: str = to_address,
                    _subj: str = subject,
                    _body: str = body,
                    _nid: str = str(notification_doc["_id"]),
                ) -> None:
                    try:
                        await send_email(
                            to_address=_to,
                            subject=_subj,
                            body=_body,
                            notification_id=_nid,
                        )
                    except Exception as exc:
                        logger.error(
                            "Permanent email failure — recording dead letter  notification_id=%s  error=%s",
                            _nid,
                            exc,
                        )
                        await _record_dead_letter(event, metadata, exc)

                asyncio.create_task(_send_or_dead_letter())
                logger.info(
                    "Email send scheduled  event=%s  to=%s  notification_id=%s",
                    event_type,
                    to_address,
                    notification_doc["_id"],
                )
            except Exception:
                logger.exception(
                    "Failed to schedule email for notification_id=%s",
                    notification_doc["_id"],
                )

            _notifications_processed.labels(event_type=event_type, status="success").inc()
        except Exception as exc:
            span.record_exception(exc)
            _notifications_processed.labels(event_type=event_type, status="error").inc()
            raise


async def run_notification_consumer() -> None:
    logger.info("Starting notification Kafka consumer")
    await consume_events_forever(
        topics=(ENROLLMENT_CREATED, COURSE_PUBLISHED, COURSE_COMPLETED),
        group_id=settings.kafka_notification_group_id,
        handler=_handle_notification_event,
        error_handler=_record_dead_letter,
    )
