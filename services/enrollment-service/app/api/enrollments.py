import logging
import uuid
from datetime import UTC, datetime
from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.clients.course_client import get_course
from app.clients.kafka_producer import publish_domain_event
from app.clients.user_client import get_user_email
from app.core.auth import CurrentUser, UserRole, get_current_user, require_instructor_or_admin
from app.core.cache import (
    cache_delete,
    cache_get,
    cache_set,
    enrollment_key,
    enrollment_student_course_key,
)
from app.core.database import get_db
from app.models import Enrollment, EnrollmentStatus
from app.schemas import EnrollmentCreate, EnrollmentRead
from smartcourse_shared.events import ENROLLMENT_CANCELLED, ENROLLMENT_CREATED

router = APIRouter(tags=["enrollments"])
logger = logging.getLogger(__name__)


def _get_enrollment_or_404(db: Session, enrollment_id: UUID) -> Enrollment:
    enrollment = db.scalar(select(Enrollment).where(Enrollment.id == enrollment_id))
    if enrollment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Enrollment not found")
    return enrollment


def _ensure_student(current_user: CurrentUser) -> None:
    if current_user.role == UserRole.student:
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only students can enroll")


def _ensure_self_or_admin(actor: CurrentUser, student_id: UUID) -> None:
    if actor.id == student_id or actor.role == UserRole.admin:
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")


async def _validate_enrollment_creation(db: Session, student_id: UUID, course_id: UUID) -> dict:
    """Validate and return the course dict. Raises HTTPException on any failure."""
    course = await get_course(course_id)

    if course.get("status") != "published":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Course must be published before enrollment",
        )

    # Check for existing active enrollment — try cache first.
    sc_key = enrollment_student_course_key(str(student_id), str(course_id))
    cached_status = cache_get(sc_key)
    if cached_status is not None and cached_status.get("active"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Student is already enrolled in this course",
        )

    existing = db.scalar(
        select(Enrollment.id).where(
            Enrollment.user_id == student_id,
            Enrollment.course_id == course_id,
        )
    )
    if existing is not None:
        cache_set(sc_key, {"active": True})
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Student is already enrolled in this course",
        )

    max_enrollments = course.get("max_enrollments")
    if max_enrollments is not None:
        active_count = db.scalar(
            select(func.count(Enrollment.id)).where(
                Enrollment.course_id == course_id,
                Enrollment.status.in_([EnrollmentStatus.active, EnrollmentStatus.completed]),
            )
        )
        if (active_count or 0) >= max_enrollments:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Enrollment limit reached for this course",
            )

    return course


@router.post("/enrollments", response_model=EnrollmentRead, status_code=status.HTTP_201_CREATED)
async def create_enrollment(
    payload: EnrollmentCreate,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> Enrollment:
    _ensure_student(current_user)
    course = await _validate_enrollment_creation(db, current_user.id, payload.course_id)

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

    # Cache the new enrollment by ID and mark student+course as active.
    sc_key = enrollment_student_course_key(str(enrollment.user_id), str(enrollment.course_id))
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


@router.put("/enrollments/{enrollment_id}/cancel", response_model=EnrollmentRead)
async def cancel_enrollment(
    enrollment_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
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

    # Invalidate both the enrollment detail cache and the student+course active status.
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


@router.get("/enrollments", response_model=List[EnrollmentRead])
def get_enrollments(
    db: Session = Depends(get_db),
    _: CurrentUser = Depends(require_instructor_or_admin),
) -> List[Enrollment]:
    return list(db.scalars(select(Enrollment).order_by(Enrollment.enrolled_at.desc())).all())


@router.get("/enrollments/{enrollment_id}", response_model=EnrollmentRead)
def get_enrollment_by_id(
    enrollment_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> Enrollment:
    enrollment = _get_enrollment_or_404(db, enrollment_id)
    if current_user.role == UserRole.student and enrollment.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")
    return enrollment


@router.get("/users/{student_id}/enrollments", response_model=List[EnrollmentRead])
def get_enrollments_for_student(
    student_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> List[Enrollment]:
    _ensure_self_or_admin(current_user, student_id)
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
    _: CurrentUser = Depends(require_instructor_or_admin),
) -> List[Enrollment]:
    return list(
        db.scalars(
            select(Enrollment)
            .where(Enrollment.course_id == course_id)
            .order_by(Enrollment.enrolled_at.desc())
        ).all()
    )


@router.get("/internal/enrollments/{enrollment_id}", response_model=EnrollmentRead, include_in_schema=False)
def get_enrollment_internal(enrollment_id: UUID, db: Session = Depends(get_db)) -> Enrollment:
    """Unauthenticated internal endpoint for service-to-service calls within the cluster."""
    key = enrollment_key(str(enrollment_id))
    cached = cache_get(key)
    if cached is not None:
        return EnrollmentRead(**cached)
    enrollment = _get_enrollment_or_404(db, enrollment_id)
    cache_set(key, EnrollmentRead.model_validate(enrollment).model_dump(mode="json"))
    return enrollment
