import logging
import uuid
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.clients.enrollment_client import get_enrollment
from app.clients.kafka_producer import publish_domain_event
from app.clients.user_client import get_user_email
from app.core.auth import CurrentUser, UserRole, get_current_user
from app.core.cache import cache_delete, cache_get, cache_set, progress_key
from app.core.database import get_db
from app.models import EnrollmentStatus, LearnerProgress
from app.schemas import ProgressRead, ProgressUpdate
from app.services.temporal import start_course_completion_workflow
from smartcourse_shared.events import COURSE_COMPLETED, PROGRESS_UPDATED

router = APIRouter(tags=["progress"])
logger = logging.getLogger(__name__)


def _ensure_can_read(current_user: CurrentUser, student_id: UUID) -> None:
    if current_user.id == student_id:
        return
    if current_user.role in (UserRole.instructor, UserRole.admin):
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")


def _ensure_can_write(current_user: CurrentUser, progress: LearnerProgress) -> None:
    if current_user.id == progress.user_id:
        return
    if current_user.role in (UserRole.instructor, UserRole.admin):
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")


def _to_progress_read(progress: LearnerProgress) -> ProgressRead:
    return ProgressRead(
        id=progress.enrollment_id,
        enrollment_id=progress.enrollment_id,
        student_id=progress.user_id,
        course_id=progress.course_id,
        status=progress.enrollment_status,
        completion_percentage=progress.completion_percentage,
        started_at=progress.started_at,
        completed_at=progress.completed_at,
    )


@router.get("/progress/{student_id}/{course_id}", response_model=ProgressRead)
def get_progress_by_student_course(
    student_id: UUID,
    course_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> ProgressRead:
    _ensure_can_read(current_user, student_id)

    key = progress_key(str(student_id), str(course_id))
    cached = cache_get(key)
    if cached is not None:
        return ProgressRead(**cached)

    progress = db.scalar(
        select(LearnerProgress).where(
            LearnerProgress.user_id == student_id,
            LearnerProgress.course_id == course_id,
        )
    )
    if progress is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Progress not found")

    result = _to_progress_read(progress)
    cache_set(key, result.model_dump(mode="json"))
    return result


@router.put("/progress/{progress_id}", response_model=ProgressRead)
async def update_progress(
    progress_id: UUID,
    payload: ProgressUpdate,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> ProgressRead:
    progress = db.get(LearnerProgress, progress_id)

    if progress is None:
        # First update: validate enrollment exists in enrollment-service, then seed the row.
        enrollment = await get_enrollment(progress_id)
        progress = LearnerProgress(
            enrollment_id=UUID(enrollment["id"]),
            user_id=UUID(enrollment["user_id"]),
            course_id=UUID(enrollment["course_id"]),
            enrollment_status=EnrollmentStatus(enrollment["status"]),
            started_at=datetime.fromisoformat(enrollment["enrolled_at"]) if enrollment.get("enrolled_at") else None,
            completed_at=datetime.fromisoformat(enrollment["completed_at"]) if enrollment.get("completed_at") else None,
            completion_percentage=0.0,
            total_lessons=0,
            completed_lessons=0,
        )
        db.add(progress)

    _ensure_can_write(current_user, progress)
    previous_status = progress.enrollment_status

    if payload.completion_percentage is not None:
        progress.completion_percentage = payload.completion_percentage

    if payload.status is not None:
        progress.enrollment_status = payload.status

    if payload.started_at is not None:
        progress.started_at = payload.started_at

    if payload.completed_at is not None:
        progress.completed_at = payload.completed_at

    # Auto-stamp completion time on first transition to completed.
    if payload.status == EnrollmentStatus.completed and progress.completed_at is None:
        progress.completed_at = datetime.now(UTC).replace(tzinfo=None)

    db.commit()
    db.refresh(progress)

    # Invalidate the cached progress summary so readers get fresh data.
    cache_delete(progress_key(str(progress.user_id), str(progress.course_id)))

    try:
        event_payload = {
            "progress_id": str(progress.enrollment_id),
            "enrollment_id": str(progress.enrollment_id),
            "user_id": str(progress.user_id),
            "course_id": str(progress.course_id),
            "status": progress.enrollment_status.value,
            "completion_percentage": progress.completion_percentage,
            "completed_at": progress.completed_at.isoformat() if progress.completed_at else None,
        }
        await publish_domain_event(
            event_type=PROGRESS_UPDATED,
            source_service="progress-service",
            key=str(progress.enrollment_id),
            payload=event_payload,
        )
        if (
            progress.enrollment_status == EnrollmentStatus.completed
            and previous_status != EnrollmentStatus.completed
        ):
            user_email = await get_user_email(progress.user_id)
            completion_payload = {**event_payload, "user_email": user_email}
            await publish_domain_event(
                event_type=COURSE_COMPLETED,
                source_service="progress-service",
                key=str(progress.enrollment_id),
                payload=completion_payload,
            )
            completion_workflow_id = f"course-completion-{progress.enrollment_id}-{uuid.uuid4()}"
            await start_course_completion_workflow(
                enrollment_id=progress.enrollment_id,
                user_id=progress.user_id,
                course_id=progress.course_id,
                workflow_id=completion_workflow_id,
            )

    except Exception:
        logger.exception("Failed to publish progress events for progress_id=%s", progress.enrollment_id)

    return _to_progress_read(progress)
