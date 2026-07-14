import uuid

from sqlalchemy import Boolean, Date, DateTime, Float, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

_SCHEMA = "analytics"


class EnrollmentFact(Base):
    __tablename__ = "enrollment_fact"
    __table_args__ = (
        UniqueConstraint("enrollment_id", name="uq_enrollment_fact_enrollment_id"),
        {"schema": _SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    enrollment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    instructor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    enrolled_date: Mapped[Date] = mapped_column(Date, nullable=False)
    enrolled_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False)


class CompletionFact(Base):
    __tablename__ = "completion_fact"
    __table_args__ = (
        UniqueConstraint("enrollment_id", name="uq_completion_fact_enrollment_id"),
        {"schema": _SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    enrollment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    days_to_complete: Mapped[int] = mapped_column(Integer, nullable=False)
    completed_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False)


class LessonActivityFact(Base):
    __tablename__ = "lesson_activity_fact"
    __table_args__ = {"schema": _SCHEMA}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    enrollment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    lesson_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    time_spent_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    activity_date: Mapped[Date] = mapped_column(Date, nullable=False)


class AnalyticsFailedEventLog(Base):
    __tablename__ = "failed_event_log"
    __table_args__ = {"schema": _SCHEMA}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    kafka_topic: Mapped[str] = mapped_column(String(255), nullable=False)
    kafka_offset: Mapped[str] = mapped_column(String(255), nullable=False)
    error_type: Mapped[str] = mapped_column(String(255), nullable=False)
    error_message: Mapped[str] = mapped_column(Text, nullable=False)
    raw_payload: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    failed_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False, server_default=func.now())


class AIInteractionFact(Base):
    __tablename__ = "ai_interaction_fact"
    __table_args__ = {"schema": _SCHEMA}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    interaction_type: Mapped[str] = mapped_column(String(50), nullable=False)
    was_answered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    occurred_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False)
    recorded_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False, server_default=func.now())


class PlatformMetricSnapshot(Base):
    __tablename__ = "platform_metric_snapshot"
    __table_args__ = {"schema": _SCHEMA}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    snapshot_date: Mapped[Date] = mapped_column(Date, nullable=False)
    total_students: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_instructors: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_courses_published: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    new_enrollments: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    avg_completion_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    avg_courses_per_student: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False, server_default=func.now())
