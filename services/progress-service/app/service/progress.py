import logging
from datetime import UTC, datetime
from uuid import UUID

from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy.orm import Session

from app.clients.kafka_producer import publish_domain_event
from app.clients.temporal import monitor_and_retry_certificate
from app.clients.user_client import get_user_email
from app.core.auth import CurrentUser, UserRole
from app.core.cache import cache_delete, cache_get, cache_set, progress_key
from app.models import EnrollmentStatus, LearnerProgress
from app.repository import certificate as certificate_repo
from app.repository import progress as progress_repo
from app.schemas import CertificateCreate, ProgressRead, ProgressUpdate
from smartcourse_shared.events import COURSE_COMPLETED, PROGRESS_UPDATED

logger = logging.getLogger(__name__)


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


def get_progress(db: Session, student_id: UUID, course_id: UUID, current_user: CurrentUser) -> ProgressRead:
    if current_user.id != student_id and current_user.role not in (UserRole.instructor, UserRole.admin):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")

    key = progress_key(str(student_id), str(course_id))
    cached = cache_get(key)
    if cached is not None:
        return ProgressRead(**cached)

    progress = progress_repo.get_by_student_course(db, student_id, course_id)
    if progress is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Progress not found")

    result = _to_progress_read(progress)
    cache_set(key, result.model_dump(mode="json"))
    return result


async def update_progress(
    db: Session,
    progress_id: UUID,
    payload: ProgressUpdate,
    background_tasks: BackgroundTasks,
    current_user: CurrentUser,
) -> ProgressRead:
    progress = progress_repo.get_by_id(db, progress_id)
    if progress is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Progress not found")
    if current_user.id != progress.user_id and current_user.role not in (UserRole.instructor, UserRole.admin):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enough permissions")

    previous_status = progress.enrollment_status
    changes: dict = {}

    if payload.completion_percentage is not None:
        changes["completion_percentage"] = payload.completion_percentage
    if payload.status is not None:
        changes["enrollment_status"] = payload.status
    if payload.started_at is not None:
        changes["started_at"] = payload.started_at
    if payload.completed_at is not None:
        changes["completed_at"] = payload.completed_at

    # Apply changes early so the auto-complete logic sees updated values.
    for field, value in changes.items():
        setattr(progress, field, value)

    if progress.completion_percentage >= 100.0 and progress.enrollment_status != EnrollmentStatus.completed:
        progress.enrollment_status = EnrollmentStatus.completed
    if progress.enrollment_status == EnrollmentStatus.completed and progress.completed_at is None:
        progress.completed_at = datetime.now(UTC).replace(tzinfo=None)

    progress = progress_repo.update(db, progress, {})  # fields already set on ORM object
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
            await publish_domain_event(
                event_type=COURSE_COMPLETED,
                source_service="progress-service",
                key=str(progress.enrollment_id),
                payload={**event_payload, "user_email": user_email},
            )
            background_tasks.add_task(
                monitor_and_retry_certificate,
                enrollment_id=str(progress.enrollment_id),
                user_id=str(progress.user_id),
                course_id=str(progress.course_id),
            )
    except Exception:
        logger.exception("Failed to publish progress events for progress_id=%s", progress.enrollment_id)

    return _to_progress_read(progress)


def create_certificate(db: Session, payload: CertificateCreate) -> dict:
    existing = certificate_repo.get_by_number(db, payload.certificate_number)
    if existing is not None:
        return {"certificate_number": existing.certificate_number, "s3_key": existing.s3_key, "s3_url": existing.s3_url}
    cert = certificate_repo.create(
        db,
        enrollment_id=payload.enrollment_id,
        user_id=payload.user_id,
        course_id=payload.course_id,
        certificate_number=payload.certificate_number,
        s3_key=payload.s3_key,
        s3_url=payload.s3_url,
    )
    return {"certificate_number": cert.certificate_number, "s3_key": cert.s3_key, "s3_url": cert.s3_url}
