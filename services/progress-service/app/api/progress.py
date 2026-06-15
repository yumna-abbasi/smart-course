from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, status
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser, get_current_user
from app.core.database import get_db
from app.schemas import CertificateCreate, ProgressRead, ProgressUpdate
from app.service import progress as progress_service

router = APIRouter(tags=["progress"])


@router.get("/progress/{student_id}/{course_id}", response_model=ProgressRead)
def get_progress_by_student_course(
    student_id: UUID,
    course_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> ProgressRead:
    return progress_service.get_progress(db, student_id, course_id, current_user)


@router.put("/progress/{progress_id}", response_model=ProgressRead)
async def update_progress(
    progress_id: UUID,
    payload: ProgressUpdate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
) -> ProgressRead:
    return await progress_service.update_progress(db, progress_id, payload, background_tasks, current_user)


@router.post("/internal/certificates", status_code=status.HTTP_201_CREATED, include_in_schema=False)
def create_certificate(payload: CertificateCreate, db: Session = Depends(get_db)) -> dict:
    """Unauthenticated internal endpoint called by the certificate Celery worker after S3 upload."""
    return progress_service.create_certificate(db, payload)
