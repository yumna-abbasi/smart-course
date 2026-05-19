from typing import List
import uuid  # Import uuid utilities for workflow-id generation.
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import IntegrityError  # Import DB integrity exception for conflict handling.
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import require_instructor_or_admin
from app.core.database import get_db
from app.models import Course, CourseStatus, PublishingJob, PublishingJobStatus, User, UserRole  # Import course/publishing models and roles.
from app.services.temporal import start_course_publishing_workflow  # Import Temporal workflow starter helper.
from app.schemas import CourseCreate, CourseRead, CourseUpdate

router = APIRouter(prefix="/courses", tags=["courses"])


# Fetch a course by id and raise 404 when not found.
def _get_course_or_404(db: Session, course_id: UUID) -> Course:
    course = db.scalar(select(Course).where(Course.id == course_id))
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")
    return course


# Validate that instructor_id belongs to an instructor/admin user.
def _ensure_instructor_exists(db: Session, instructor_id: UUID) -> None:
    user = db.get(User, instructor_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid instructor_id: user not found",
        )
    if user.role not in (UserRole.instructor, UserRole.admin):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="instructor_id must reference an instructor or admin user",
        )


# Enforce ownership so instructors can only edit their own courses.
def _ensure_can_write_course(current_user: User, course: Course) -> None:
    if current_user.role == UserRole.admin:
        return
    if course.instructor_id == current_user.id:
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You can only modify your own courses",
    )


# Return all courses ordered by creation time descending.
@router.get("", response_model=List[CourseRead])
def get_courses(db: Session = Depends(get_db)) -> List[Course]:
    return list(db.scalars(select(Course).order_by(Course.created_at.desc())).all())


# Create a new course record after RBAC and instructor checks.
@router.post("", response_model=CourseRead, status_code=status.HTTP_201_CREATED)
def create_course(
    payload: CourseCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_instructor_or_admin),
) -> Course:
    if current_user.role == UserRole.instructor and payload.instructor_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Instructors can only create courses for themselves",
        )
    _ensure_instructor_exists(db, payload.instructor_id)
    course = Course(**payload.model_dump())
    db.add(course)
    db.commit()
    db.refresh(course)
    return course


# Return one course by its UUID.
@router.get("/{course_id}", response_model=CourseRead)
def get_course_by_id(course_id: UUID, db: Session = Depends(get_db)) -> Course:
    return _get_course_or_404(db, course_id)


# Update mutable fields of an existing course.
@router.put("/{course_id}", response_model=CourseRead)
def update_course(
    course_id: UUID,
    payload: CourseUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_instructor_or_admin),
) -> Course:
    course = _get_course_or_404(db, course_id)
    _ensure_can_write_course(current_user, course)
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(course, field, value)

    db.commit()
    db.refresh(course)
    return course


# Trigger publishing flow for a course.
@router.post("/{course_id}/publish", response_model=CourseRead)
async def publish_course(  # Make publish endpoint async so workflow startup can be awaited.
    course_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_instructor_or_admin),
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

    workflow_id = f"course-publishing-{course.id}-{uuid.uuid4()}"  # Create unique Temporal workflow id per publish request.
    course.status = CourseStatus.publishing  # Move course into publishing state before workflow starts.
    course.published_at = None  # Clear any previous published timestamp before re-publishing.
    course.publish_failure_reason = None  # Clear stale publish failure reason before new attempt.
    publishing_job = PublishingJob(  # Create a publishing-job tracker row for this workflow run.
        course_id=course.id,  # Associate tracker row with current course.
        temporal_workflow_id=workflow_id,  # Persist Temporal workflow id for correlation.
        status=PublishingJobStatus.queued,  # Mark job as queued until worker picks it up.
    )  # End publishing-job construction.
    db.add(publishing_job)  # Stage publishing-job row insert.
    try:  # Try to persist course + publishing job state atomically.
        db.commit()  # Commit pre-workflow publish state.
    except IntegrityError:  # Catch duplicate/conflicting publish-job creation errors.
        db.rollback()  # Roll back failed transaction.
        raise HTTPException(  # Return API conflict response.
            status_code=status.HTTP_409_CONFLICT,  # Use conflict status code for duplicate publish attempts.
            detail="A publish workflow is already in progress for this course",  # Explain conflict reason.
        )  # End conflict exception.
    try:  # Try to start Temporal workflow execution.
        await start_course_publishing_workflow(  # Start workflow asynchronously.
            course_id=course.id,  # Pass target course id to workflow.
            instructor_id=current_user.id,  # Pass actor id for ownership validation activity.
            workflow_id=workflow_id,  # Pass workflow id for job correlation.
        )  # End workflow start invocation.
    except Exception as exc:  # Catch workflow startup failures.
        course.status = CourseStatus.failed  # Mark course as failed when workflow could not be started.
        course.publish_failure_reason = f"Failed to start publish workflow: {exc}"  # Persist startup failure reason.
        publishing_job.status = PublishingJobStatus.failed  # Mark publishing-job tracker as failed.
        publishing_job.error_details = {"reason": str(exc)}  # Store startup error details on publishing job.
        db.commit()  # Persist failure transition state.
        raise HTTPException(  # Return API service-unavailable response.
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,  # Use 503 when orchestration backend is unavailable.
            detail="Failed to start publishing workflow",  # Explain failure reason to client.
        )  # End service-unavailable exception.
    db.refresh(course)  # Refresh course row before returning response.
    return course  # Return updated course representation.


# Delete a course by UUID when the actor is authorized.
@router.delete("/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_course(
    course_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_instructor_or_admin),
) -> Response:
    course = _get_course_or_404(db, course_id)
    _ensure_can_write_course(current_user, course)
    db.delete(course)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
