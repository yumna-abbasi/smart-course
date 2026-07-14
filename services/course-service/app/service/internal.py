from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import CourseStatus
from app.repository import chunk as chunk_repo
from app.repository import content_version as content_version_repo
from app.repository import course as course_repo
from app.repository import lesson as lesson_repo
from app.repository import module as module_repo
from app.schemas.course import ContentChunkCreate, ContentChunkRead


def get_course(db: Session, course_id: UUID) -> dict:
    course = course_repo.get_by_id(db, course_id)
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


def validate_for_publishing(db: Session, course_id: UUID, actor_user_id: str) -> dict:
    parsed_actor_id = UUID(actor_user_id)
    course = course_repo.get_by_id(db, course_id)
    if course is None:
        return {"ok": False, "reason": "Course not found"}
    if course.instructor_id != parsed_actor_id:
        return {"ok": False, "reason": "Instructor does not own this course"}
    if not course.title or not course.title.strip():
        return {"ok": False, "reason": "Course title is required"}
    if not course.description or not course.description.strip():
        return {"ok": False, "reason": "Course description is required"}
    modules = module_repo.get_by_course_ordered(db, course_id)
    if not modules:
        return {"ok": False, "reason": "Course must have at least one module"}
    for module in modules:
        lessons = lesson_repo.get_by_module_ordered(db, module.id)
        if not lessons:
            return {"ok": False, "reason": f"Module '{module.title}' has no lessons"}
        for lesson in lessons:
            if lesson_repo.count_content(db, lesson.id) == 0:
                return {"ok": False, "reason": f"Lesson '{lesson.title}' has no content"}
    return {"ok": True, "reason": None}


def create_content_snapshot(db: Session, course_id: UUID) -> dict:
    modules = module_repo.get_by_course_ordered(db, course_id)
    snapshot_modules: list[dict] = []
    for module in modules:
        lessons = lesson_repo.get_by_module_ordered(db, module.id)
        snapshot_lessons = [
            {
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
                    for content in lesson_repo.get_content_ordered(db, lesson.id)
                ],
            }
            for lesson in lessons
        ]
        snapshot_modules.append({
            "id": str(module.id),
            "title": module.title,
            "order_index": module.order_index,
            "lessons": snapshot_lessons,
        })

    next_version = content_version_repo.get_max_version_number(db, course_id) + 1
    version = content_version_repo.create(
        db,
        course_id=course_id,
        version_number=next_version,
        content_snapshot={"modules": snapshot_modules},
    )
    return {
        "content_version_id": str(version.id),
        "version_number": version.version_number,
    }


def finalize_publication(db: Session, course_id: UUID, ok: bool, reason: str | None) -> dict:
    course = course_repo.get_by_id(db, course_id)
    now_utc = datetime.now(UTC).replace(tzinfo=None)
    instructor_id = None
    published_at = None
    if course is not None:
        instructor_id = str(course.instructor_id)
        if ok:
            course_repo.update(db, course, {
                "status": CourseStatus.published,
                "published_at": now_utc,
                "publish_failure_reason": None,
            })
            published_at = now_utc.isoformat()
        else:
            course_repo.update(db, course, {
                "status": CourseStatus.failed,
                "published_at": None,
                "publish_failure_reason": reason or "Publishing validation failed",
            })
    return {
        "course_id": str(course_id),
        "instructor_id": instructor_id,
        "status": course.status.value if course else None,
        "published_at": published_at,
        "ok": ok,
    }


def get_content_version(db: Session, version_id: UUID) -> dict:
    version = content_version_repo.get_by_id(db, version_id)
    if version is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ContentVersion not found")
    return {
        "id": str(version.id),
        "course_id": str(version.course_id),
        "version_number": version.version_number,
        "content_snapshot": version.content_snapshot,
    }


def create_chunks(db: Session, course_id: UUID, chunks: list[ContentChunkCreate]) -> list[ContentChunkRead]:
    # Reprocessing an asset (edit, retry) must not hit the (asset_id, chunk_index) unique constraint.
    asset_ids = {chunk.asset_id for chunk in chunks}
    for asset_id in asset_ids:
        chunk_repo.delete_chunks_by_asset(db, asset_id)
    rows = chunk_repo.create_chunks(db, chunks)
    return [ContentChunkRead.model_validate(row) for row in rows]


def get_chunks_by_course(db: Session, course_id: UUID) -> list[ContentChunkRead]:
    rows = chunk_repo.get_chunks_by_course(db, course_id)
    return [ContentChunkRead.model_validate(row) for row in rows]


def mark_content_ready(db: Session, content_id: UUID) -> dict:
    lesson_repo.mark_content_ready(db, content_id)
    db.commit()
    return {"content_id": str(content_id), "status": "ready"}


def mark_content_processed(db: Session, version_id: UUID) -> dict:
    version = content_version_repo.get_by_id(db, version_id)
    if version is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="ContentVersion not found")
    snapshot = version.content_snapshot or {}
    for module in snapshot.get("modules", []):
        for lesson in module.get("lessons", []):
            for content_item in lesson.get("contents", []):
                lesson_repo.mark_content_ready(db, UUID(content_item["id"]))
    db.commit()
    snapshot["content_version_id"] = str(version_id)
    return snapshot
