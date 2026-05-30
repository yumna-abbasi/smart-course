import enum
import uuid
from datetime import UTC, datetime


class NotificationChannel(str, enum.Enum):
    email = "email"


class NotificationStatus(str, enum.Enum):
    pending = "pending"
    sent = "sent"
    failed = "failed"
    skipped = "skipped"


def new_template_doc(name: str, subject: str, body: str) -> dict:
    return {
        "_id": str(uuid.uuid4()),
        "name": name,
        "channel": NotificationChannel.email.value,
        "subject_template": subject,
        "body_template": body,
        "created_at": datetime.now(UTC).isoformat(),
    }


def new_notification_doc(
    template_id: str,
    recipient_user_id: str,
    trigger_event: str,
    context_data: dict | None,
) -> dict:
    return {
        "_id": str(uuid.uuid4()),
        "template_id": template_id,
        "recipient_user_id": recipient_user_id,
        "trigger_event": trigger_event,
        "context_data": context_data,
        "status": NotificationStatus.sent.value,
        "retry_count": 0,
        "scheduled_at": None,
        "sent_at": datetime.now(UTC).isoformat(),
        "created_at": datetime.now(UTC).isoformat(),
    }


def new_dead_letter_doc(
    source_queue: str,
    message_id: str,
    failure_reason: str,
    raw_message: dict | None,
) -> dict:
    return {
        "_id": str(uuid.uuid4()),
        "source_queue": source_queue,
        "message_id": message_id,
        "failure_reason": failure_reason,
        "attempt_count": 1,
        "raw_message": raw_message,
        "requeued": False,
        "created_at": datetime.now(UTC).isoformat(),
    }


def new_workflow_execution_doc(
    workflow_type: str,
    entity_id: str,
    input_payload: dict | None,
    result_payload: dict | None,
) -> dict:
    return {
        "_id": str(uuid.uuid4()),
        "temporal_workflow_id": None,
        "temporal_run_id": None,
        "workflow_type": workflow_type,
        "entity_id": entity_id,
        "status": "succeeded",
        "timed_out": False,
        "input_payload": input_payload,
        "result_payload": result_payload,
        "created_at": datetime.now(UTC).isoformat(),
    }
