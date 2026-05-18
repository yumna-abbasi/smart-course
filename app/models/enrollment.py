import enum
import uuid

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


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
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("courses.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[EnrollmentStatus] = mapped_column(
        Enum(EnrollmentStatus, name="enrollment_status"),
        nullable=False,
        default=EnrollmentStatus.active,
    )
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False)
    enrolled_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    completed_at: Mapped[DateTime | None] = mapped_column(DateTime, nullable=True)
    dropped_at: Mapped[DateTime | None] = mapped_column(DateTime, nullable=True)

    user: Mapped["User"] = relationship(back_populates="enrollments")
    course: Mapped["Course"] = relationship(back_populates="enrollments")
    learner_progress: Mapped["LearnerProgress | None"] = relationship(
        back_populates="enrollment",
        uselist=False,
        cascade="all, delete-orphan",
    )
    events: Mapped[list["EnrollmentEvent"]] = relationship(
        back_populates="enrollment",
        cascade="all, delete-orphan",
    )


class EnrollmentEligibilityCheck(Base):
    __tablename__ = "enrollment_eligibility_checks"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("courses.id", ondelete="CASCADE"),
        nullable=False,
    )
    prerequisites_met: Mapped[bool] = mapped_column(Boolean, nullable=False)
    capacity_available: Mapped[bool] = mapped_column(Boolean, nullable=False)
    already_enrolled: Mapped[bool] = mapped_column(Boolean, nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    checked_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False, server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="eligibility_checks")
    course: Mapped["Course"] = relationship(back_populates="eligibility_checks")


class EnrollmentEvent(Base):
    __tablename__ = "enrollment_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    enrollment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("enrollments.id", ondelete="CASCADE"),
        nullable=False,
    )
    kafka_topic: Mapped[str] = mapped_column(String(255), nullable=False)
    kafka_offset: Mapped[str] = mapped_column(String(255), nullable=False)
    event_type: Mapped[EnrollmentEventType] = mapped_column(
        Enum(EnrollmentEventType, name="enrollment_event_type"),
        nullable=False,
    )
    published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False, server_default=func.now())

    enrollment: Mapped[Enrollment] = relationship(back_populates="events")
