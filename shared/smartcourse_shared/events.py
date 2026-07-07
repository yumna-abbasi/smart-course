"""
Kafka event contracts for SmartCourse microservices.

This module is the single source of truth for:
  - Topic name constants  (used by both producers and consumers)
  - KafkaEventMetadata    (routing info passed to consumer handlers)
  - KafkaEnvelope         (the outer wrapper every producer sends)
  - Typed payload classes (the inner payload each event carries)

Producers build a payload dataclass, pass it to publish_domain_event(), and
consumers cast the inbound dict back to the same dataclass for type safety.
"""

from dataclasses import dataclass
from typing import Any

# ---------------------------------------------------------------------------
# Topic constants
# ---------------------------------------------------------------------------

COURSE_PUBLISHED = "course.published"
ENROLLMENT_CREATED = "enrollment.created"
ENROLLMENT_CANCELLED = "enrollment.cancelled"
PROGRESS_UPDATED = "progress.updated"
COURSE_COMPLETED = "course.completed"
AI_INTERACTION_LOGGED = "ai.interaction.logged"
CONTENT_CHUNKS_UPDATED = "content.chunks.updated"

# ---------------------------------------------------------------------------
# Transport types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class KafkaEventMetadata:
    """Routing metadata injected into every consumer handler call."""
    topic: str
    offset: int
    partition: int
    key: str | None


@dataclass(frozen=True)
class KafkaEnvelope:
    """
    The outer JSON structure every producer wraps its payload in.

    {
        "event_type":    "enrollment.created",
        "source_service": "enrollment-service",
        "occurred_at":   "2024-01-15T10:30:00Z",
        "payload":       { ... }
    }
    """
    event_type: str
    source_service: str
    occurred_at: str
    payload: dict[str, Any]

# ---------------------------------------------------------------------------
# Typed payload dataclasses — one per topic
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CoursePublishedPayload:
    """Payload for ``course.published`` — emitted by course-service."""
    course_id: str
    instructor_id: str
    title: str
    published_at: str


@dataclass(frozen=True)
class ContentChunksUpdatedPayload:
    """Payload for ``content.chunks.updated`` — emitted by orchestration-service
    after a single asset is re-chunked outside the full publish pipeline
    (e.g. a lesson content edit on an already-published course)."""
    course_id: str
    asset_id: str
    lesson_id: str
    module_id: str
    chunks_indexed: int


@dataclass(frozen=True)
class EnrollmentCreatedPayload:
    """Payload for ``enrollment.created`` — emitted by enrollment-service."""
    enrollment_id: str
    user_id: str
    course_id: str
    status: str
    enrolled_at: str | None
    instructor_id: str | None = None


@dataclass(frozen=True)
class EnrollmentCancelledPayload:
    """Payload for ``enrollment.cancelled`` — emitted by enrollment-service."""
    enrollment_id: str
    user_id: str
    course_id: str
    status: str
    dropped_at: str | None


@dataclass(frozen=True)
class ProgressUpdatedPayload:
    """Payload for ``progress.updated`` — emitted by progress-service."""
    progress_id: str
    enrollment_id: str
    user_id: str
    course_id: str
    status: str
    completion_percentage: float
    completed_at: str | None


@dataclass(frozen=True)
class CourseCompletedPayload:
    """
    Payload for ``course.completed`` — emitted by progress-service.

    Carries the same fields as ProgressUpdatedPayload because the completion
    event is fired on the same state transition that updates progress.
    """
    progress_id: str
    enrollment_id: str
    user_id: str
    course_id: str
    status: str
    completion_percentage: float
    completed_at: str | None
