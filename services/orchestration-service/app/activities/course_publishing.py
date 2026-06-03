import logging
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from temporalio import activity

from app.db.session import SessionLocal
from app.models import (
    Content,
    Course,
    CourseContentVersion,
    CourseStatus,
    Lesson,
    Module,
    PublishingJob,
    PublishingJobStatus,
)
from app.services.kafka_producer import publish_domain_event
from app.services.user_client import get_user_email
from smartcourse_shared.events import COURSE_PUBLISHED

logger = logging.getLogger(__name__)


def _get_publishing_job(db, course_id: UUID, workflow_id: str) -> PublishingJob | None:
    return db.scalar(
        select(PublishingJob).where(
            PublishingJob.course_id == course_id,
            PublishingJob.temporal_workflow_id == workflow_id,
        )
    )


@activity.defn(name="validate_course_for_publishing")
async def validate_course_for_publishing(
    course_id: str,
    actor_user_id: str,
    workflow_id: str,
) -> dict:
    db = SessionLocal()
    try:
        parsed_course_id = UUID(course_id)
        parsed_actor_id = UUID(actor_user_id)
        course = db.get(Course, parsed_course_id)
        job = _get_publishing_job(db, parsed_course_id, workflow_id)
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
                .where(Module.course_id == parsed_course_id)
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
    finally:
        db.close()


@activity.defn(name="prepare_course_content")
async def prepare_course_content(course_id: str) -> dict:
    db = SessionLocal()
    try:
        parsed_course_id = UUID(course_id)
        modules = list(
            db.scalars(
                select(Module)
                .where(Module.course_id == parsed_course_id)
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
                CourseContentVersion.course_id == parsed_course_id
            )
        )
        next_version = (last_version or 0) + 1
        content_version = CourseContentVersion(
            course_id=parsed_course_id,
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
    finally:
        db.close()


@activity.defn(name="finalize_course_publication")
async def finalize_course_publication(
    course_id: str,
    workflow_id: str,
    ok: bool,
    reason: str | None = None,
) -> None:
    db = SessionLocal()
    published_event_payload: dict | None = None
    try:
        parsed_course_id = UUID(course_id)
        course = db.get(Course, parsed_course_id)
        job = _get_publishing_job(db, parsed_course_id, workflow_id)
        now_utc = datetime.now(UTC).replace(tzinfo=None)
        if course is not None:
            if ok:
                course.status = CourseStatus.published
                course.published_at = now_utc
                course.publish_failure_reason = None
                published_event_payload = {
                    "course_id": str(course.id),
                    "instructor_id": str(course.instructor_id),
                    "status": course.status.value,
                    "published_at": now_utc.isoformat(),
                    "instructor_email": await get_user_email(str(course.instructor_id)),
                }
            else:
                course.status = CourseStatus.failed
                course.published_at = None
                course.publish_failure_reason = reason or "Publishing validation failed"
        if job is not None:
            if ok:
                job.status = PublishingJobStatus.succeeded
                job.error_details = None
            else:
                job.status = PublishingJobStatus.failed
                job.error_details = {"reason": reason or "Publishing validation failed"}
            job.completed_at = now_utc
        db.commit()
    finally:
        db.close()
    if ok and published_event_payload is not None:
        try:
            await publish_domain_event(
                event_type=COURSE_PUBLISHED,
                source_service="orchestration-service",
                key=published_event_payload["course_id"],
                payload=published_event_payload,
            )
        except Exception:
            logger.exception(
                "Failed to publish course.published event for course_id=%s",
                published_event_payload["course_id"],
            )
