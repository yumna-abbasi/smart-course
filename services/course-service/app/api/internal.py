import logging
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import (
    Content,
    ContentProcessingStatus,
    Course,
    CourseContentVersion,
    CourseStatus,
    Lesson,
    Module,
    PublishingJob,
    PublishingJobStatus,
)

router = APIRouter(prefix="/internal", tags=["internal"])
logger = logging.getLogger(__name__)


class ValidateRequest(BaseModel):
    actor_user_id: str
    workflow_id: str


class FinalizeRequest(BaseModel):
    workflow_id: str
    ok: bool
    reason: str | None = None


@router.get("/courses/{course_id}", include_in_schema=False)
def get_course(course_id: UUID, db: Session = Depends(get_db)) -> dict:
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")
    return {
        "id": str(course.id),
        "instructor_id": str(course.instructor_id),
        "title": course.title,
        "description": course.description,
        "status": course.status.value,
        "published_at": course.published_at.isoformat() if course.published_at else None,
        "publish_failure_reason": course.publish_failure_reason,
    }


@router.post("/courses/{course_id}/validate-for-publishing", include_in_schema=False)
def validate_for_publishing(
    course_id: UUID,
    payload: ValidateRequest,
    db: Session = Depends(get_db),
) -> dict:
    parsed_actor_id = UUID(payload.actor_user_id)
    course = db.get(Course, course_id)
    job = db.scalar(
        select(PublishingJob).where(
            PublishingJob.course_id == course_id,
            PublishingJob.temporal_workflow_id == payload.workflow_id,
        )
    )
    if job is not None and job.status == PublishingJobStatus.queued:
        job.status = PublishingJobStatus.running
        job.started_at = datetime.now(UTC).replace(tzinfo=None)
        db.commit()
    if course is None:
        return {"ok": False, "reason": "Course not found"}
    if course.instructor_id != parsed_actor_id:
        return {"ok": False, "reason": "Instructor does not own this course"}
    if not course.title or not course.title.strip():
        return {"ok": False, "reason": "Course title is required"}
    if not course.description or not course.description.strip():
        return {"ok": False, "reason": "Course description is required"}
    modules = list(
        db.scalars(
            select(Module)
            .where(Module.course_id == course_id)
            .order_by(Module.order_index.asc())
        ).all()
    )
    if not modules:
        return {"ok": False, "reason": "Course must have at least one module"}
    for module in modules:
        lessons = list(
            db.scalars(
                select(Lesson)
                .where(Lesson.module_id == module.id)
                .order_by(Lesson.order_index.asc())
            ).all()
        )
        if not lessons:
            return {"ok": False, "reason": f"Module '{module.title}' has no lessons"}
        for lesson in lessons:
            content_count = db.scalar(
                select(func.count(Content.id)).where(Content.lesson_id == lesson.id)
            )
            if (content_count or 0) == 0:
                return {"ok": False, "reason": f"Lesson '{lesson.title}' has no content"}
    return {"ok": True, "reason": None}


@router.post(
    "/courses/{course_id}/content-snapshot",
    include_in_schema=False,
    status_code=status.HTTP_201_CREATED,
)
def create_content_snapshot(course_id: UUID, db: Session = Depends(get_db)) -> dict:
    modules = list(
        db.scalars(
            select(Module)
            .where(Module.course_id == course_id)
            .order_by(Module.order_index.asc())
        ).all()
    )
    snapshot_modules: list[dict] = []
    for module in modules:
        lessons = list(
            db.scalars(
                select(Lesson)
                .where(Lesson.module_id == module.id)
                .order_by(Lesson.order_index.asc())
            ).all()
        )
        snapshot_lessons: list[dict] = []
        for lesson in lessons:
            contents = list(
                db.scalars(
                    select(Content)
                    .where(Content.lesson_id == lesson.id)
                    .order_by(Content.created_at.asc())
                ).all()
            )
            snapshot_lessons.append({
                "id": str(lesson.id),
                "title": lesson.title,
                "order_index": lesson.order_index,
                "contents": [
                    {
                        "id": str(content.id),
                        "s3_bucket": content.s3_bucket,
                        "s3_key": content.s3_key,
                        "mime_type": content.mime_type,
                    }
                    for content in contents
                ],
            })
        snapshot_modules.append({
            "id": str(module.id),
            "title": module.title,
            "order_index": module.order_index,
            "lessons": snapshot_lessons,
        })
    last_version = db.scalar(
        select(func.max(CourseContentVersion.version_number)).where(
            CourseContentVersion.course_id == course_id
        )
    )
    next_version = (last_version or 0) + 1
    content_version = CourseContentVersion(
        course_id=course_id,
        version_number=next_version,
        content_snapshot={"modules": snapshot_modules},
    )
    db.add(content_version)
    db.commit()
    db.refresh(content_version)
    return {
        "content_version_id": str(content_version.id),
        "version_number": content_version.version_number,
    }


@router.patch("/courses/{course_id}/finalize-publication", include_in_schema=False)
def finalize_publication(
    course_id: UUID,
    payload: FinalizeRequest,
    db: Session = Depends(get_db),
) -> dict:
    course = db.get(Course, course_id)
    job = db.scalar(
        select(PublishingJob).where(
            PublishingJob.course_id == course_id,
            PublishingJob.temporal_workflow_id == payload.workflow_id,
        )
    )
    now_utc = datetime.now(UTC).replace(tzinfo=None)
    instructor_id = None
    published_at = None
    if course is not None:
        instructor_id = str(course.instructor_id)
        if payload.ok:
            course.status = CourseStatus.published
            course.published_at = now_utc
            course.publish_failure_reason = None
            published_at = now_utc.isoformat()
        else:
            course.status = CourseStatus.failed
            course.published_at = None
            course.publish_failure_reason = payload.reason or "Publishing validation failed"
    if job is not None:
        if payload.ok:
            job.status = PublishingJobStatus.succeeded
            job.error_details = None
        else:
            job.status = PublishingJobStatus.failed
            job.error_details = {"reason": payload.reason or "Publishing validation failed"}
        job.completed_at = now_utc
    db.commit()
    return {
        "course_id": str(course_id),
        "instructor_id": instructor_id,
        "status": course.status.value if course else None,
        "published_at": published_at,
        "ok": payload.ok,
    }


@router.get("/course-content-versions/{version_id}", include_in_schema=False)
def get_content_version(version_id: UUID, db: Session = Depends(get_db)) -> dict:
    version = db.get(CourseContentVersion, version_id)
    if version is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ContentVersion not found")
    return {
        "id": str(version.id),
        "course_id": str(version.course_id),
        "version_number": version.version_number,
        "content_snapshot": version.content_snapshot,
    }


@router.patch("/course-content-versions/{version_id}/mark-processed", include_in_schema=False)
def mark_content_processed(version_id: UUID, db: Session = Depends(get_db)) -> dict:
    version = db.get(CourseContentVersion, version_id)
    if version is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ContentVersion not found")
    snapshot = version.content_snapshot or {}
    for module in snapshot.get("modules", []):
        for lesson in module.get("lessons", []):
            for content_item in lesson.get("contents", []):
                row = db.get(Content, UUID(content_item["id"]))
                if row is not None:
                    row.processing_status = ContentProcessingStatus.ready
    db.commit()
    snapshot["content_version_id"] = str(version_id)
    return snapshot
