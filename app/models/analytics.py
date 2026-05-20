import uuid  # Import UUID helpers for surrogate keys.

from sqlalchemy import Boolean, Date, DateTime, Float, Integer, String, Text, UniqueConstraint, func  # Import SQLAlchemy column/constraint types.
from sqlalchemy.dialects.postgresql import JSONB, UUID  # Import PostgreSQL-specific JSONB and UUID types.
from sqlalchemy.orm import Mapped, mapped_column  # Import SQLAlchemy typed mapped column helpers.

from app.core.database import Base  # Import declarative base for model registration.


class EnrollmentFact(Base):  # Define analytics fact table for enrollment events.
    __tablename__ = "enrollment_fact"  # Set concrete table name.
    __table_args__ = (UniqueConstraint("enrollment_id", name="uq_enrollment_fact_enrollment_id"),)  # Enforce one fact row per enrollment.

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)  # Primary key UUID for fact rows.
    enrollment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)  # Cross-service enrollment identifier.
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)  # Student identifier from enrollment event.
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)  # Course identifier from enrollment event.
    instructor_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)  # Instructor identifier for course ownership analytics.
    enrolled_date: Mapped[Date] = mapped_column(Date, nullable=False)  # Calendar date dimension for enrollment.
    enrolled_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False)  # Exact enrollment timestamp for detailed reporting.


class CompletionFact(Base):  # Define analytics fact table for course completions.
    __tablename__ = "completion_fact"  # Set concrete table name.
    __table_args__ = (UniqueConstraint("enrollment_id", name="uq_completion_fact_enrollment_id"),)  # Enforce one completion record per enrollment.

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)  # Primary key UUID for completion facts.
    enrollment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)  # Enrollment identifier linked to completion.
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)  # Student identifier linked to completion.
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)  # Course identifier linked to completion.
    days_to_complete: Mapped[int] = mapped_column(Integer, nullable=False)  # Duration metric between enroll and completion dates.
    completed_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False)  # Exact completion timestamp.


class LessonActivityFact(Base):  # Define analytics fact table for lesson activity records.
    __tablename__ = "lesson_activity_fact"  # Set concrete table name.

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)  # Primary key UUID for lesson activity rows.
    enrollment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)  # Enrollment identifier for this activity event.
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)  # Student identifier for this activity event.
    lesson_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)  # Lesson identifier for activity granularity.
    time_spent_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # Time spent metric captured in seconds.
    activity_date: Mapped[Date] = mapped_column(Date, nullable=False)  # Calendar date dimension for activity rollups.


class AnalyticsFailedEventLog(Base):  # Define failed-event table for analytics consumer dead-letter style logging.
    __tablename__ = "failed_event_log"  # Set concrete table name.

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)  # Primary key UUID for failure log rows.
    kafka_topic: Mapped[str] = mapped_column(String(255), nullable=False)  # Kafka topic where the failure occurred.
    kafka_offset: Mapped[str] = mapped_column(String(255), nullable=False)  # Kafka offset of the failed message.
    error_type: Mapped[str] = mapped_column(String(255), nullable=False)  # Captured exception class name.
    error_message: Mapped[str] = mapped_column(Text, nullable=False)  # Captured exception message body.
    raw_payload: Mapped[dict | None] = mapped_column(JSONB, nullable=True)  # Raw event payload for investigation and replay.
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # Retry counter for manual retry workflows.
    resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)  # Resolution flag for operations tracking.
    failed_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False, server_default=func.now())  # Failure creation timestamp.


class PlatformMetricSnapshot(Base):  # Define periodic platform-level summary snapshot table.
    __tablename__ = "platform_metric_snapshot"  # Set concrete table name.

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)  # Primary key UUID for snapshot rows.
    snapshot_date: Mapped[Date] = mapped_column(Date, nullable=False)  # Snapshot calendar date.
    total_students: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # Total student count at snapshot time.
    total_instructors: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # Total instructor count at snapshot time.
    total_courses_published: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # Total published course count.
    new_enrollments: Mapped[int] = mapped_column(Integer, nullable=False, default=0)  # New enrollments count for the snapshot period.
    avg_completion_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)  # Average completion rate metric.
    avg_courses_per_student: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)  # Average courses-per-student metric.
    created_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False, server_default=func.now())  # Row creation timestamp.
