from datetime import datetime
import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.database import get_db
from app.models import Enrollment, EnrollmentStatus, LearnerProgress, User, UserRole
from app.services.kafka_bus import EVENT_COURSE_COMPLETED, EVENT_PROGRESS_UPDATED, publish_domain_event
from app.schemas import ProgressRead, ProgressUpdate

router = APIRouter(tags=["progress"])
logger = logging.getLogger(__name__)


# Ensure target student progress is readable by self, instructor, or admin.
def _ensure_can_read_student_progress(current_user: User, student_id: UUID) -> None:
    if current_user.id == student_id:
        return
    if current_user.role in (UserRole.instructor, UserRole.admin):
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")


# Ensure target enrollment progress is writable by self, instructor, or admin.
def _ensure_can_write_progress(current_user: User, enrollment: Enrollment) -> None:
    if current_user.id == enrollment.user_id:
        return
    if current_user.role in (UserRole.instructor, UserRole.admin):
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")


# Materialize a response DTO from enrollment and learner progress state.
def _to_progress_read(enrollment: Enrollment, progress: LearnerProgress) -> ProgressRead:
    return ProgressRead(
        id=progress.enrollment_id,
        enrollment_id=progress.enrollment_id,
        student_id=enrollment.user_id,
        course_id=enrollment.course_id,
        status=enrollment.status,
        completion_percentage=progress.completion_percentage,
        started_at=enrollment.enrolled_at,
        completed_at=enrollment.completed_at,
    )


# Get enrollment progress by student and course identifiers.
@router.get("/progress/{student_id}/{course_id}", response_model=ProgressRead)
def get_progress_by_student_course(
    student_id: UUID,
    course_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProgressRead:
    _ensure_can_read_student_progress(current_user, student_id)

    enrollment = db.scalar(
        select(Enrollment).where(
            Enrollment.user_id == student_id,
            Enrollment.course_id == course_id,
        )
    )
    if enrollment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Enrollment not found")

    progress = db.get(LearnerProgress, enrollment.id)
    if progress is None:
        progress = LearnerProgress(
            enrollment_id=enrollment.id,
            user_id=enrollment.user_id,
            course_id=enrollment.course_id,
            completion_percentage=0.0,
            total_lessons=0,
            completed_lessons=0,
        )
        db.add(progress)
        db.commit()
        db.refresh(progress)

    return _to_progress_read(enrollment, progress)


# Update a learner progress record by progress id (enrollment id).
@router.put("/progress/{progress_id}", response_model=ProgressRead)
async def update_progress(
    progress_id: UUID,
    payload: ProgressUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProgressRead:
    enrollment = db.get(Enrollment, progress_id)
    if enrollment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Progress not found")

    _ensure_can_write_progress(current_user, enrollment)

    progress = db.get(LearnerProgress, progress_id)
    if progress is None:
        progress = LearnerProgress(
            enrollment_id=enrollment.id,
            user_id=enrollment.user_id,
            course_id=enrollment.course_id,
            completion_percentage=0.0,
            total_lessons=0,
            completed_lessons=0,
        )
        db.add(progress)

    if payload.completion_percentage is not None:
        progress.completion_percentage = payload.completion_percentage

    if payload.status is not None:
        enrollment.status = payload.status

    if payload.started_at is not None:
        enrollment.enrolled_at = payload.started_at

    if payload.completed_at is not None:
        enrollment.completed_at = payload.completed_at

    if payload.status == EnrollmentStatus.completed and enrollment.completed_at is None:
        enrollment.completed_at = datetime.utcnow()

    db.commit()
    db.refresh(progress)
    db.refresh(enrollment)
    try:
        event_payload = {
            "progress_id": str(progress.enrollment_id),
            "enrollment_id": str(enrollment.id),
            "user_id": str(enrollment.user_id),
            "course_id": str(enrollment.course_id),
            "status": enrollment.status.value,
            "completion_percentage": progress.completion_percentage,
            "completed_at": enrollment.completed_at.isoformat() if enrollment.completed_at else None,
        }
        await publish_domain_event(
            event_type=EVENT_PROGRESS_UPDATED,
            source_service="Progress Service",
            key=str(progress.enrollment_id),
            payload=event_payload,
        )
        if enrollment.status == EnrollmentStatus.completed:
            await publish_domain_event(
                event_type=EVENT_COURSE_COMPLETED,
                source_service="Progress Service",
                key=str(progress.enrollment_id),
                payload=event_payload,
            )
    except Exception:
        logger.exception("Failed to publish progress events for progress_id=%s", progress.enrollment_id)

    return _to_progress_read(enrollment, progress)
