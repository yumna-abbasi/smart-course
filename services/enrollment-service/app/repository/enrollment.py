import uuid
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Enrollment, EnrollmentStatus


def get_by_id(db: Session, enrollment_id: UUID) -> Enrollment | None:
    return db.scalar(select(Enrollment).where(Enrollment.id == enrollment_id))


def get_by_student_course(db: Session, student_id: UUID, course_id: UUID) -> Enrollment | None:
    return db.scalar(
        select(Enrollment).where(
            Enrollment.user_id == student_id,
            Enrollment.course_id == course_id,
        )
    )


def count_active(db: Session, course_id: UUID) -> int:
    return db.scalar(
        select(func.count(Enrollment.id)).where(
            Enrollment.course_id == course_id,
            Enrollment.status.in_([EnrollmentStatus.active, EnrollmentStatus.completed]),
        )
    ) or 0


def get_all(db: Session) -> list[Enrollment]:
    return list(db.scalars(select(Enrollment).order_by(Enrollment.enrolled_at.desc())).all())


def get_by_student(db: Session, student_id: UUID) -> list[Enrollment]:
    return list(
        db.scalars(
            select(Enrollment)
            .where(Enrollment.user_id == student_id)
            .order_by(Enrollment.enrolled_at.desc())
        ).all()
    )


def get_by_course(db: Session, course_id: UUID) -> list[Enrollment]:
    return list(
        db.scalars(
            select(Enrollment)
            .where(Enrollment.course_id == course_id)
            .order_by(Enrollment.enrolled_at.desc())
        ).all()
    )


def create(db: Session, user_id: UUID, course_id: UUID) -> Enrollment:
    enrollment = Enrollment(
        user_id=user_id,
        course_id=course_id,
        idempotency_key=str(uuid.uuid4()),
    )
    db.add(enrollment)
    db.commit()
    db.refresh(enrollment)
    return enrollment


def set_dropped(db: Session, enrollment: Enrollment) -> Enrollment:
    enrollment.status = EnrollmentStatus.dropped
    enrollment.dropped_at = datetime.now(UTC).replace(tzinfo=None)
    db.commit()
    db.refresh(enrollment)
    return enrollment
