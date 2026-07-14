import uuid
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.clients.temporal import start_asset_removal_workflow, start_asset_reprocessing_workflow
from app.core.auth import CurrentUser, UserRole
from app.core.config import settings
from app.core.storage import ensure_bucket_exists, upload_lesson_file
from app.models import Content, CourseStatus, Lesson
from app.repository import course as course_repo
from app.repository import lesson as lesson_repo
from app.repository import module as module_repo
from app.schemas import LessonRead
from app.service.internal import create_content_snapshot


def _ensure_can_write_course(db: Session, current_user: CurrentUser, course_id: UUID) -> None:
    if current_user.role == UserRole.admin:
        return
    course = course_repo.get_by_id(db, course_id)
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")
    if course.instructor_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only modify lessons for your own courses",
        )


def _get_course_id_for_lesson(db: Session, lesson: Lesson) -> UUID:
    module = module_repo.get_by_id(db, lesson.module_id)
    if module is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Lesson module not found")
    return module.course_id


def _safe_filename(filename: str | None) -> str:
    if not filename:
        return "upload.bin"
    return Path(filename).name


def _validate_lesson_file(upload: UploadFile) -> None:
    suffix = Path(_safe_filename(upload.filename)).suffix.lower()
    if suffix not in {".pdf", ".docx"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .pdf or .docx file is allowed",
        )


def _store_lesson_file(db: Session, lesson: Lesson, file: UploadFile) -> Content | None:
    if not file:
        return None
    ensure_bucket_exists(settings.s3_lesson_bucket)
    _validate_lesson_file(file)
    object_key = f"lessons/{lesson.id}/{uuid.uuid4()}-{_safe_filename(file.filename)}"
    file.file.seek(0, 2)
    file_size_bytes = file.file.tell()
    file.file.seek(0)
    upload_lesson_file(file.file, object_key, file.content_type)
    content = lesson_repo.add_content(
        db,
        lesson_id=lesson.id,
        s3_bucket=settings.s3_lesson_bucket,
        s3_key=object_key,
        mime_type=file.content_type,
        file_size_bytes=file_size_bytes,
    )
    file.file.close()
    return content


async def _reprocess_if_course_published(
    db: Session, course_id: UUID, module_id: UUID, lesson_id: UUID, content: Content | None
) -> None:
    if content is None:
        return
    course = course_repo.get_by_id(db, course_id)
    if course is None or course.status != CourseStatus.published:
        return
    create_content_snapshot(db, course_id)
    workflow_id = f"asset-reprocessing-{content.id}-{uuid.uuid4()}"
    await start_asset_reprocessing_workflow(
        course_id=course_id,
        lesson_id=lesson_id,
        module_id=module_id,
        asset_id=content.id,
        s3_bucket=content.s3_bucket,
        s3_key=content.s3_key,
        mime_type=content.mime_type,
        workflow_id=workflow_id,
    )


async def _purge_embeddings_if_course_published(
    db: Session, course_id: UUID, module_id: UUID, lesson_id: UUID, asset_ids: list[UUID]
) -> None:
    if not asset_ids:
        return
    course = course_repo.get_by_id(db, course_id)
    if course is None or course.status != CourseStatus.published:
        return
    create_content_snapshot(db, course_id)
    workflow_id = f"asset-removal-{lesson_id}-{uuid.uuid4()}"
    await start_asset_removal_workflow(
        course_id=course_id,
        lesson_id=lesson_id,
        module_id=module_id,
        asset_ids=asset_ids,
        workflow_id=workflow_id,
    )


def get_all(db: Session) -> list[Lesson]:
    return lesson_repo.get_all(db)


def get_by_id(db: Session, lesson_id: UUID) -> Lesson:
    lesson = lesson_repo.get_by_id(db, lesson_id)
    if lesson is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson not found")
    return lesson


async def create(
    db: Session,
    course_id: UUID,
    module_id: UUID,
    title: str,
    order_index: int,
    file: UploadFile,
    current_user: CurrentUser,
) -> Lesson:
    if course_repo.get_by_id(db, course_id) is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid course_id: course not found")
    mod = module_repo.get_by_id(db, module_id)
    if mod is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid module_id: module not found")
    if mod.course_id != course_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="module_id does not belong to the provided course_id",
        )
    _ensure_can_write_course(db, current_user, course_id)
    lesson = lesson_repo.create(db, module_id=module_id, title=title, order_index=order_index)
    content = _store_lesson_file(db, lesson, file)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A lesson with this order_index already exists for the module",
        )
    db.refresh(lesson)
    await _reprocess_if_course_published(db, course_id, module_id, lesson.id, content)
    return lesson


async def update(
    db: Session,
    lesson_id: UUID,
    course_id: UUID | None,
    module_id: UUID | None,
    title: str | None,
    order_index: int | None,
    file: UploadFile,
    current_user: CurrentUser,
) -> Lesson:
    lesson = lesson_repo.get_by_id(db, lesson_id)
    if lesson is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson not found")
    current_course_id = _get_course_id_for_lesson(db, lesson)
    _ensure_can_write_course(db, current_user, current_course_id)

    if (course_id is None) ^ (module_id is None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="course_id and module_id must be provided together when changing module",
        )
    if course_id is not None and module_id is not None:
        if course_repo.get_by_id(db, course_id) is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid course_id: course not found")
        mod = module_repo.get_by_id(db, module_id)
        if mod is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid module_id: module not found")
        if mod.course_id != course_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="module_id does not belong to the provided course_id",
            )
        _ensure_can_write_course(db, current_user, course_id)
        lesson.module_id = module_id

    changes: dict = {}
    if title is not None:
        changes["title"] = title
    if order_index is not None:
        changes["order_index"] = order_index
    for field, value in changes.items():
        setattr(lesson, field, value)

    content = _store_lesson_file(db, lesson, file)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A lesson with this order_index already exists for the module",
        )
    db.refresh(lesson)
    await _reprocess_if_course_published(
        db, course_id or current_course_id, lesson.module_id, lesson.id, content
    )
    return lesson


async def delete(db: Session, lesson_id: UUID, current_user: CurrentUser) -> None:
    lesson = lesson_repo.get_by_id(db, lesson_id)
    if lesson is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson not found")
    course_id = _get_course_id_for_lesson(db, lesson)
    _ensure_can_write_course(db, current_user, course_id)
    module_id = lesson.module_id
    asset_ids = [c.id for c in lesson_repo.get_content_ordered(db, lesson_id)]
    lesson_repo.delete(db, lesson)
    await _purge_embeddings_if_course_published(db, course_id, module_id, lesson_id, asset_ids)
