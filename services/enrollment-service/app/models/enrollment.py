import enum
import uuid

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

_SCHEMA = "enrollments"


class EnrollmentStatus(str, enum.Enum):
    active = "active"
    completed = "completed"
    dropped = "dropped"
    refunded = "refunded"


class EnrollmentEventType(str, enum.Enum):
    enrolled = "enrolled"
    completed = "completed"
    dropped = "dropped"


class Enrollment(Base):
    __tablename__ = "enrollments"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_enrollments_idempotency_key"),
        UniqueConstraint("user_id", "course_id", name="uq_enrollments_user_course"),
        {"schema": _SCHEMA},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Cross-service reference to users.users.id; intentionally not a FK.
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    # Cross-service reference to courses.courses.id; intentionally not a FK.
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    status: Mapped[EnrollmentStatus] = mapped_column(
        Enum(EnrollmentStatus, name="enrollment_status", schema=_SCHEMA),
        nullable=False,
        default=EnrollmentStatus.active,
    )
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False)
    enrolled_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    completed_at: Mapped[DateTime | None] = mapped_column(DateTime, nullable=True)
    dropped_at: Mapped[DateTime | None] = mapped_column(DateTime, nullable=True)

    events: Mapped[list["EnrollmentEvent"]] = relationship(
        back_populates="enrollment",
        cascade="all, delete-orphan",
    )
    # Cross-service relationships (user, course, learner_progress) removed.


class EnrollmentEligibilityCheck(Base):
    __tablename__ = "enrollment_eligibility_checks"
    __table_args__ = {"schema": _SCHEMA}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Cross-service references — plain UUIDs, no FK constraints.
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    prerequisites_met: Mapped[bool] = mapped_column(Boolean, nullable=False)
    capacity_available: Mapped[bool] = mapped_column(Boolean, nullable=False)
    already_enrolled: Mapped[bool] = mapped_column(Boolean, nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    checked_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False, server_default=func.now())


class EnrollmentEvent(Base):
    __tablename__ = "enrollment_events"
    __table_args__ = {"schema": _SCHEMA}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    enrollment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{_SCHEMA}.enrollments.id", ondelete="CASCADE"),
        nullable=False,
    )
    kafka_topic: Mapped[str] = mapped_column(String(255), nullable=False)
    kafka_offset: Mapped[str] = mapped_column(String(255), nullable=False)
    event_type: Mapped[EnrollmentEventType] = mapped_column(
        Enum(EnrollmentEventType, name="enrollment_event_type", schema=_SCHEMA),
        nullable=False,
    )
    published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False, server_default=func.now())

    enrollment: Mapped[Enrollment] = relationship(back_populates="events")
