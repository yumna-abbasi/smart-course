from datetime import UTC, datetime
import logging
import uuid
from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import get_current_user, require_instructor_or_admin
from app.core.database import get_db
from app.models import Course, CourseStatus, Enrollment, EnrollmentStatus, User, UserRole
from app.services.kafka_bus import (
    EVENT_ENROLLMENT_CANCELLED,
    EVENT_ENROLLMENT_CREATED,
    publish_domain_event,
)
from app.schemas import EnrollmentCreate, EnrollmentRead

router = APIRouter(tags=["enrollments"])
logger = logging.getLogger(__name__)


# Fetch enrollment by id and raise 404 when missing.
def _get_enrollment_or_404(db: Session, enrollment_id: UUID) -> Enrollment:
    enrollment = db.scalar(select(Enrollment).where(Enrollment.id == enrollment_id))
    if enrollment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Enrollment not found")
    return enrollment


# Restrict user enrollment creation to students only.
def _ensure_student(current_user: User) -> None:
    if current_user.role == UserRole.student:
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only students can enroll")


# Validate student and course constraints before creating enrollment.
def _validate_enrollment_creation(db: Session, student_id: UUID, course_id: UUID) -> None:
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")

    if course.status != CourseStatus.published:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Course must be published before enrollment",
        )

    existing = db.scalar(
        select(Enrollment.id).where(
            Enrollment.user_id == student_id,
            Enrollment.course_id == course_id,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Student is already enrolled in this course",
        )

    if course.max_enrollments is not None:
        active_enrollments = db.scalar(
            select(func.count(Enrollment.id)).where(
                Enrollment.course_id == course_id,
                Enrollment.status.in_([EnrollmentStatus.active, EnrollmentStatus.completed]),
            )
        )
        if (active_enrollments or 0) >= course.max_enrollments:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Enrollment limit reached for this course",
            )


# Restrict /users/{student_id}/enrollments to self or admin.
def _ensure_self_or_admin(actor: User, student_id: UUID) -> None:
    if actor.id == student_id or actor.role == UserRole.admin:
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")


# Ensure the target student exists.
def _ensure_student_exists(db: Session, student_id: UUID) -> None:
    user = db.get(User, student_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.role != UserRole.student:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Provided user is not a student")


@router.post("/enrollments", response_model=EnrollmentRead, status_code=status.HTTP_201_CREATED)
async def create_enrollment(
    payload: EnrollmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Enrollment:
    _ensure_student(current_user)
    _validate_enrollment_creation(db, current_user.id, payload.course_id)

    enrollment = Enrollment(
        user_id=current_user.id,
        course_id=payload.course_id,
        idempotency_key=str(uuid.uuid4()),
    )
    db.add(enrollment)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Enrollment already exists or idempotency key is duplicated",
        )
    db.refresh(enrollment)
    try:
        await publish_domain_event(
            event_type=EVENT_ENROLLMENT_CREATED,
            source_service="Enrollment Service",
            key=str(enrollment.id),
            payload={
                "enrollment_id": str(enrollment.id),
                "user_id": str(enrollment.user_id),
                "course_id": str(enrollment.course_id),
                "status": enrollment.status.value,
                "enrolled_at": enrollment.enrolled_at.isoformat() if enrollment.enrolled_at else None,
            },
        )
    except Exception:
        logger.exception("Failed to publish enrollment.created event for enrollment_id=%s", enrollment.id)
    return enrollment


@router.put("/enrollments/{enrollment_id}/cancel", response_model=EnrollmentRead)
async def cancel_enrollment(
    enrollment_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Enrollment:
    enrollment = _get_enrollment_or_404(db, enrollment_id)
    if current_user.role == UserRole.student and enrollment.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")
    if enrollment.status in (EnrollmentStatus.dropped, EnrollmentStatus.refunded):
        return enrollment
    enrollment.status = EnrollmentStatus.dropped
    enrollment.dropped_at = datetime.now(UTC).replace(tzinfo=None)
    db.commit()
    db.refresh(enrollment)
    try:
        await publish_domain_event(
            event_type=EVENT_ENROLLMENT_CANCELLED,
            source_service="Enrollment Service",
            key=str(enrollment.id),
            payload={
                "enrollment_id": str(enrollment.id),
                "user_id": str(enrollment.user_id),
                "course_id": str(enrollment.course_id),
                "status": enrollment.status.value,
                "dropped_at": enrollment.dropped_at.isoformat() if enrollment.dropped_at else None,
            },
        )
    except Exception:
        logger.exception("Failed to publish enrollment.cancelled event for enrollment_id=%s", enrollment.id)
    return enrollment


@router.get("/enrollments", response_model=List[EnrollmentRead])
def get_enrollments(
    db: Session = Depends(get_db),
    _: User = Depends(require_instructor_or_admin),
) -> List[Enrollment]:
    return list(db.scalars(select(Enrollment).order_by(Enrollment.enrolled_at.desc())).all())


@router.get("/enrollments/{enrollment_id}", response_model=EnrollmentRead)
def get_enrollment_by_id(
    enrollment_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Enrollment:
    enrollment = _get_enrollment_or_404(db, enrollment_id)

    if current_user.role == UserRole.student and enrollment.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")
    return enrollment


@router.get("/users/{student_id}/enrollments", response_model=List[EnrollmentRead])
def get_enrollments_for_student(
    student_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[Enrollment]:
    _ensure_self_or_admin(current_user, student_id)
    _ensure_student_exists(db, student_id)
    return list(
        db.scalars(
            select(Enrollment)
            .where(Enrollment.user_id == student_id)
            .order_by(Enrollment.enrolled_at.desc())
        ).all()
    )


@router.get("/courses/{course_id}/enrollments", response_model=List[EnrollmentRead])
def get_enrollments_for_course(
    course_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_instructor_or_admin),
) -> List[Enrollment]:
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")

    return list(
        db.scalars(
            select(Enrollment)
            .where(Enrollment.course_id == course_id)
            .order_by(Enrollment.enrolled_at.desc())
        ).all()
    )
