import logging
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.clients.course_client import get_course
from app.clients.kafka_producer import publish_domain_event
from app.clients.user_client import get_user_email
from app.core.auth import CurrentUser, UserRole
from app.core.cache import (
    cache_delete,
    cache_get,
    cache_set,
    enrollment_key,
    enrollment_student_course_key,
)
from app.models import Enrollment, EnrollmentStatus
from app.repository import enrollment as enrollment_repo
from app.schemas import EnrollmentCreate, EnrollmentRead
from smartcourse_shared.events import ENROLLMENT_CANCELLED, ENROLLMENT_CREATED

logger = logging.getLogger(__name__)


async def create_enrollment(db: Session, payload: EnrollmentCreate, current_user: CurrentUser) -> Enrollment:
    if current_user.role != UserRole.student:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only students can enroll")

    course = await get_course(payload.course_id)
    if course.get("status") != "published":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Course must be published before enrollment",
        )

    sc_key = enrollment_student_course_key(str(current_user.id), str(payload.course_id))
    cached_status = cache_get(sc_key)
    if cached_status is not None and cached_status.get("active"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Student is already enrolled in this course")

    existing = enrollment_repo.get_by_student_course(db, current_user.id, payload.course_id)
    if existing is not None:
        cache_set(sc_key, {"active": True})
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Student is already enrolled in this course")

    max_enrollments = course.get("max_enrollments")
    if max_enrollments is not None:
        if enrollment_repo.count_active(db, payload.course_id) >= max_enrollments:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Enrollment limit reached for this course")

    try:
        enrollment = enrollment_repo.create(db, current_user.id, payload.course_id)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Enrollment already exists or idempotency key is duplicated",
        )

    cache_set(sc_key, {"active": True})
    cache_set(enrollment_key(str(enrollment.id)), EnrollmentRead.model_validate(enrollment).model_dump(mode="json"))

    user_email = await get_user_email(enrollment.user_id)
    try:
        await publish_domain_event(
            event_type=ENROLLMENT_CREATED,
            source_service="enrollment-service",
            key=str(enrollment.id),
            payload={
                "enrollment_id": str(enrollment.id),
                "user_id": str(enrollment.user_id),
                "course_id": str(enrollment.course_id),
                "status": enrollment.status.value,
                "enrolled_at": enrollment.enrolled_at.isoformat() if enrollment.enrolled_at else None,
                "instructor_id": course.get("instructor_id"),
                "user_email": user_email,
            },
        )
    except Exception:
        logger.exception("Failed to publish enrollment.created for enrollment_id=%s", enrollment.id)

    return enrollment


async def cancel_enrollment(db: Session, enrollment_id: UUID, current_user: CurrentUser) -> Enrollment:
    enrollment = enrollment_repo.get_by_id(db, enrollment_id)
    if enrollment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Enrollment not found")
    if current_user.role == UserRole.student and enrollment.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")
    if enrollment.status in (EnrollmentStatus.dropped, EnrollmentStatus.refunded):
        return enrollment

    enrollment = enrollment_repo.set_dropped(db, enrollment)
    cache_delete(
        enrollment_key(str(enrollment_id)),
        enrollment_student_course_key(str(enrollment.user_id), str(enrollment.course_id)),
    )

    try:
        await publish_domain_event(
            event_type=ENROLLMENT_CANCELLED,
            source_service="enrollment-service",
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
        logger.exception("Failed to publish enrollment.cancelled for enrollment_id=%s", enrollment.id)

    return enrollment


def get_enrollment(db: Session, enrollment_id: UUID, current_user: CurrentUser) -> Enrollment:
    enrollment = enrollment_repo.get_by_id(db, enrollment_id)
    if enrollment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Enrollment not found")
    if current_user.role == UserRole.student and enrollment.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")
    return enrollment


def get_all(db: Session) -> list[Enrollment]:
    return enrollment_repo.get_all(db)


def get_for_student(db: Session, student_id: UUID, current_user: CurrentUser) -> list[Enrollment]:
    if current_user.id != student_id and current_user.role != UserRole.admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")
    return enrollment_repo.get_by_student(db, student_id)


def get_for_course(db: Session, course_id: UUID) -> list[Enrollment]:
    return enrollment_repo.get_by_course(db, course_id)


def get_internal(db: Session, enrollment_id: UUID) -> Enrollment:
    key = enrollment_key(str(enrollment_id))
    cached = cache_get(key)
    if cached is not None:
        return EnrollmentRead(**cached)
    enrollment = enrollment_repo.get_by_id(db, enrollment_id)
    if enrollment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Enrollment not found")
    cache_set(key, EnrollmentRead.model_validate(enrollment).model_dump(mode="json"))
    return enrollment
