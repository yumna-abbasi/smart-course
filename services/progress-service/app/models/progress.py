import enum
import uuid

from sqlalchemy import Boolean, DateTime, Enum, Float, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

_SCHEMA = "progress"


class EnrollmentStatus(str, enum.Enum):
    active = "active"
    completed = "completed"
    dropped = "dropped"
    refunded = "refunded"


class LearnerProgress(Base):
    __tablename__ = "learner_progress"
    __table_args__ = {"schema": _SCHEMA}

    # Cross-service reference to enrollments.enrollments.id; intentionally not a FK.
    enrollment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    # Cross-service references — plain UUIDs, no FK constraints.
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    # Denormalized enrollment state — progress-service owns its local copy.
    enrollment_status: Mapped[EnrollmentStatus] = mapped_column(
        Enum(EnrollmentStatus, name="enrollment_status", schema=_SCHEMA),
        nullable=False,
        default=EnrollmentStatus.active,
    )
    started_at: Mapped[DateTime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[DateTime | None] = mapped_column(DateTime, nullable=True)
    # Progress tracking fields.
    total_lessons: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_lessons: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completion_percentage: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_time_spent_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_activity_at: Mapped[DateTime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[DateTime | None] = mapped_column(
        DateTime,
        nullable=True,
        server_default=func.now(),
        onupdate=func.now(),
    )

    lesson_completions: Mapped[list["LessonCompletion"]] = relationship(
        back_populates="learner_progress",
        cascade="all, delete-orphan",
    )
    quiz_attempts: Mapped[list["QuizAttempt"]] = relationship(
        back_populates="learner_progress",
        cascade="all, delete-orphan",
    )
    certificates: Mapped[list["Certificate"]] = relationship(
        back_populates="learner_progress",
        cascade="all, delete-orphan",
    )


class LessonCompletion(Base):
    __tablename__ = "lesson_completion"
    __table_args__ = (
        UniqueConstraint(
            "enrollment_id",
            "lesson_id",
            name="uq_lesson_completion_enrollment_lesson",
        ),
        {"schema": _SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    enrollment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{_SCHEMA}.learner_progress.enrollment_id", ondelete="CASCADE"),
        nullable=False,
    )
    # Cross-service reference to courses.lessons.id; intentionally not a FK.
    lesson_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    completed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    time_spent_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    watch_position_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completed_at: Mapped[DateTime | None] = mapped_column(DateTime, nullable=True)

    learner_progress: Mapped[LearnerProgress] = relationship(back_populates="lesson_completions")


class QuizAttempt(Base):
    __tablename__ = "quiz_attempt"
    __table_args__ = {"schema": _SCHEMA}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    enrollment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{_SCHEMA}.learner_progress.enrollment_id", ondelete="CASCADE"),
        nullable=False,
    )
    # Cross-service reference to courses.lessons.id; intentionally not a FK.
    lesson_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    answers: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    attempted_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False, server_default=func.now())

    learner_progress: Mapped[LearnerProgress] = relationship(back_populates="quiz_attempts")


class Certificate(Base):
    __tablename__ = "certificate"
    __table_args__ = {"schema": _SCHEMA}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    enrollment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{_SCHEMA}.learner_progress.enrollment_id", ondelete="CASCADE"),
        nullable=False,
    )
    # Cross-service references — plain UUIDs, no FK constraints.
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    certificate_number: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    s3_key: Mapped[str] = mapped_column(String(255), nullable=False)
    issued_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False, server_default=func.now())

    learner_progress: Mapped[LearnerProgress] = relationship(back_populates="certificates")
