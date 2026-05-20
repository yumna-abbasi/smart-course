import enum  # Import enum base class for status/channel enums.
import uuid  # Import UUID helpers for surrogate keys.

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String, Text, UniqueConstraint, func  # Import SQLAlchemy column and constraint primitives.
from sqlalchemy.dialects.postgresql import JSONB, UUID  # Import PostgreSQL-specific JSONB and UUID types.
from sqlalchemy.orm import Mapped, mapped_column  # Import typed ORM mapping helpers.

from app.core.database import Base  # Import declarative base for model registration.


class NotificationChannel(str, enum.Enum):  # Define channel enum for template routing.
    email = "email"  # Support email channel for now.


class NotificationStatus(str, enum.Enum):  # Define notification lifecycle states.
    pending = "pending"  # Notification is queued and not sent yet.
    sent = "sent"  # Notification dispatch succeeded.
    failed = "failed"  # Notification dispatch failed.
    skipped = "skipped"  # Notification was intentionally skipped.


class NotificationTemplate(Base):  # Define notification template table.
    __tablename__ = "notification_template"  # Set concrete table name.
    __table_args__ = (UniqueConstraint("name", name="uq_notification_template_name"),)  # Enforce unique template name.

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)  # Primary key UUID for template rows.
    name: Mapped[str] = mapped_column(String(255), nullable=False)  # Stable template name/key.
    channel: Mapped[NotificationChannel] = mapped_column(  # Map template delivery channel.
        Enum(NotificationChannel, name="notification_channel"),  # Persist enum using named DB enum type.
        nullable=False,  # Require a channel for every template.
        default=NotificationChannel.email,  # Default channel to email.
    )  # Close channel column declaration.
    subject_template: Mapped[str] = mapped_column(String(255), nullable=False)  # Subject template text.
    body_template: Mapped[str] = mapped_column(Text, nullable=False)  # Body template text.
    created_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False, server_default=func.now())  # Template creation timestamp.


class Notification(Base):  # Define notification instance table.
    __tablename__ = "notification"  # Set concrete table name.

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)  # Primary key UUID for notification rows.
    template_id: Mapped[uuid.UUID] = mapped_column(  # Reference template row used for rendering.
        UUID(as_uuid=True),  # Persist template identifier as UUID.
        ForeignKey("notification_template.id", ondelete="RESTRICT"),  # Prevent deleting in-use templates.
        nullable=False,  # Require template reference.
    )  # Close template_id column declaration.
    recipient_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)  # Cross-service recipient user identifier.
    trigger_event: Mapped[str] = mapped_column(String(255), nullable=False)  # Domain event name that triggered notification.
    context_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)  # Event context payload used for rendering.
    status: Mapped[NotificationStatus] = mapped_column(  # Persist notification lifecycle status.
        Enum(NotificationStatus, name="notification_status"),  # Persist enum using named DB enum type.
        nullable=False,  # Require status for each notification row.
        default=NotificationStatus.pending,  # Default lifecycle state at creation.
    )  # Close status column declaration.
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # Retry attempt counter.
    scheduled_at: Mapped[DateTime | None] = mapped_column(DateTime, nullable=True)  # Optional deferred scheduling timestamp.
    sent_at: Mapped[DateTime | None] = mapped_column(DateTime, nullable=True)  # Optional successful send timestamp.
    created_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False, server_default=func.now())  # Row creation timestamp.


class DeadLetterMessage(Base):  # Define dead-letter storage for failed notification processing.
    __tablename__ = "dead_letter_message"  # Set concrete table name.

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)  # Primary key UUID for dead-letter rows.
    source_queue: Mapped[str] = mapped_column(String(255), nullable=False)  # Source topic/queue name.
    message_id: Mapped[str] = mapped_column(String(255), nullable=False)  # Source message identifier.
    failure_reason: Mapped[str] = mapped_column(Text, nullable=False)  # Failure reason text.
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # Number of processing attempts made.
    raw_message: Mapped[dict | None] = mapped_column(JSONB, nullable=True)  # Raw failed payload for replay/debug.
    requeued: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)  # Indicates whether message was requeued.
    created_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False, server_default=func.now())  # Row creation timestamp.


class WorkflowExecution(Base):  # Define notification-service workflow execution audit table.
    __tablename__ = "workflow_execution"  # Set concrete table name.

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)  # Primary key UUID for workflow audit rows.
    temporal_workflow_id: Mapped[str | None] = mapped_column(String(255), nullable=True)  # Optional Temporal workflow id.
    temporal_run_id: Mapped[str | None] = mapped_column(String(255), nullable=True)  # Optional Temporal run id.
    workflow_type: Mapped[str] = mapped_column(String(255), nullable=False)  # Logical workflow category.
    entity_id: Mapped[str] = mapped_column(Text, nullable=False)  # Related business entity identifier.
    status: Mapped[str] = mapped_column(String(120), nullable=False)  # Execution status label.
    timed_out: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)  # Timeout indicator.
    input_payload: Mapped[dict | None] = mapped_column(JSONB, nullable=True)  # Captured workflow input payload.
    result_payload: Mapped[dict | None] = mapped_column(JSONB, nullable=True)  # Captured workflow result payload.
    created_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False, server_default=func.now())  # Row creation timestamp.
