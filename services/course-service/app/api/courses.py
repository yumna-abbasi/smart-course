import uuid
from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser, UserRole, require_instructor_or_admin
from app.core.database import get_db
from app.models import Course, CourseStatus, PublishingJob, PublishingJobStatus
from app.schemas import CourseCreate, CourseRead, CourseUpdate
from app.services.temporal import start_course_publishing_workflow

router = APIRouter(prefix="/courses", tags=["courses"])


def _get_course_or_404(db: Session, course_id: UUID) -> Course:
    course = db.scalar(select(Course).where(Course.id == course_id))
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")
    return course


def _ensure_can_write_course(current_user: CurrentUser, course: Course) -> None:
    if current_user.role == UserRole.admin:
        return
    if course.instructor_id == current_user.id:
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You can only modify your own courses",
    )


@router.get("", response_model=List[CourseRead])
def get_courses(db: Session = Depends(get_db)) -> List[Course]:
    return list(db.scalars(select(Course).order_by(Course.created_at.desc())).all())


@router.post("", response_model=CourseRead, status_code=status.HTTP_201_CREATED)
def create_course(
    payload: CourseCreate,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_instructor_or_admin),
) -> Course:
    # Instructors can only create courses for themselves; admins may set any instructor_id.
    if current_user.role == UserRole.instructor and payload.instructor_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Instructors can only create courses for themselves",
        )
    course = Course(**payload.model_dump())
    db.add(course)
    db.commit()
    db.refresh(course)
    return course


@router.get("/{course_id}", response_model=CourseRead)
def get_course_by_id(course_id: UUID, db: Session = Depends(get_db)) -> Course:
    return _get_course_or_404(db, course_id)


@router.put("/{course_id}", response_model=CourseRead)
def update_course(
    course_id: UUID,
    payload: CourseUpdate,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_instructor_or_admin),
) -> Course:
    course = _get_course_or_404(db, course_id)
    _ensure_can_write_course(current_user, course)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(course, field, value)
    db.commit()
    db.refresh(course)
    return course


@router.post("/{course_id}/publish", response_model=CourseRead)
async def publish_course(
    course_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_instructor_or_admin),
) -> Course:
    course = _get_course_or_404(db, course_id)
    _ensure_can_write_course(current_user, course)

    if course.status == CourseStatus.archived:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Archived courses cannot be published",
        )
    if course.status in (CourseStatus.publishing, CourseStatus.published):
        return course

    workflow_id = f"course-publishing-{course.id}-{uuid.uuid4()}"
    course.status = CourseStatus.publishing
    course.published_at = None
    course.publish_failure_reason = None
    publishing_job = PublishingJob(
        course_id=course.id,
        temporal_workflow_id=workflow_id,
        status=PublishingJobStatus.queued,
    )
    db.add(publishing_job)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A publish workflow is already in progress for this course",
        )
    try:
        await start_course_publishing_workflow(
            course_id=course.id,
            instructor_id=current_user.id,
            workflow_id=workflow_id,
        )
    except Exception as exc:
        course.status = CourseStatus.failed
        course.publish_failure_reason = f"Failed to start publish workflow: {exc}"
        publishing_job.status = PublishingJobStatus.failed
        publishing_job.error_details = {"reason": str(exc)}
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Failed to start publishing workflow",
        )
    db.refresh(course)
    return course


@router.delete("/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_course(
    course_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_instructor_or_admin),
) -> Response:
    course = _get_course_or_404(db, course_id)
    _ensure_can_write_course(current_user, course)
    db.delete(course)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
