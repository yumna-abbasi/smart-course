import uuid
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.clients.temporal import start_course_publishing_workflow
from app.core.auth import CurrentUser, UserRole
from app.core.cache import (
    COURSE_LIST_KEY,
    cache_delete,
    cache_get,
    cache_set,
    course_detail_key,
)
from app.models import Course, CourseStatus
from app.repository import course as course_repo
from app.schemas import CourseCreate, CourseRead, CourseUpdate


def _ensure_can_write(current_user: CurrentUser, course: Course) -> None:
    if current_user.role == UserRole.admin:
        return
    if course.instructor_id == current_user.id:
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You can only modify your own courses",
    )


def _invalidate(course_id: str) -> None:
    cache_delete(COURSE_LIST_KEY, course_detail_key(course_id))


def get_all(db: Session) -> list[Course]:
    cached = cache_get(COURSE_LIST_KEY)
    if cached is not None:
        return [CourseRead(**item) for item in cached]
    courses = course_repo.get_all(db)
    cache_set(COURSE_LIST_KEY, [CourseRead.model_validate(c).model_dump(mode="json") for c in courses])
    return courses


def get_by_id(db: Session, course_id: UUID) -> Course:
    key = course_detail_key(str(course_id))
    cached = cache_get(key)
    if cached is not None:
        return CourseRead(**cached)
    course = course_repo.get_by_id(db, course_id)
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")
    cache_set(key, CourseRead.model_validate(course).model_dump(mode="json"))
    return course


def create(db: Session, payload: CourseCreate, current_user: CurrentUser) -> Course:
    if current_user.role == UserRole.instructor and payload.instructor_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Instructors can only create courses for themselves",
        )
    course = course_repo.create(db, **payload.model_dump())
    cache_delete(COURSE_LIST_KEY)
    return course


def update(db: Session, course_id: UUID, payload: CourseUpdate, current_user: CurrentUser) -> Course:
    course = course_repo.get_by_id(db, course_id)
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")
    _ensure_can_write(current_user, course)
    course = course_repo.update(db, course, payload.model_dump(exclude_unset=True))
    _invalidate(str(course_id))
    return course


def delete(db: Session, course_id: UUID, current_user: CurrentUser) -> None:
    course = course_repo.get_by_id(db, course_id)
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")
    _ensure_can_write(current_user, course)
    course_repo.delete(db, course)
    _invalidate(str(course_id))


async def publish(db: Session, course_id: UUID, current_user: CurrentUser) -> Course:
    course = course_repo.get_by_id(db, course_id)
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")
    _ensure_can_write(current_user, course)

    if course.status == CourseStatus.archived:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Archived courses cannot be published",
        )
    if course.status == CourseStatus.publishing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Course is already being published. Wait for the current publish to complete or fail before retrying.",
        )
    if course.status == CourseStatus.published:
        return course

    workflow_id = f"course-publishing-{course.id}-{uuid.uuid4()}"
    course_repo.update(db, course, {"status": CourseStatus.publishing, "published_at": None, "publish_failure_reason": None})
    _invalidate(str(course_id))

    try:
        await start_course_publishing_workflow(
            course_id=course.id,
            instructor_id=current_user.id,
            workflow_id=workflow_id,
        )
    except Exception as exc:
        course_repo.update(db, course, {
            "status": CourseStatus.failed,
            "publish_failure_reason": f"Failed to start publish workflow: {exc}",
        })
        _invalidate(str(course_id))
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Failed to start publishing workflow",
        )

    db.refresh(course)
    return course
