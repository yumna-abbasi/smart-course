from pathlib import Path
from typing import List
import uuid
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser, UserRole, require_instructor_or_admin
from app.core.config import settings
from app.core.database import get_db
from app.core.storage import ensure_bucket_exists, upload_lesson_file
from app.models import Content, ContentProcessingStatus, Course, Lesson, Module
from app.schemas import LessonRead

router = APIRouter(prefix="/lessons", tags=["lessons"])


def _get_lesson_or_404(db: Session, lesson_id: UUID) -> Lesson:
    lesson = db.scalar(select(Lesson).where(Lesson.id == lesson_id))
    if lesson is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson not found")
    return lesson


def _ensure_course_and_module_match(db: Session, course_id: UUID, module_id: UUID) -> None:
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid course_id: course not found",
        )
    module = db.get(Module, module_id)
    if module is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid module_id: module not found",
        )
    if module.course_id != course_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="module_id does not belong to the provided course_id",
        )


def _ensure_can_write_course(db: Session, current_user: CurrentUser, course_id: UUID) -> None:
    if current_user.role == UserRole.admin:
        return
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")
    if course.instructor_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only modify lessons for your own courses",
        )


def _get_course_id_for_lesson(db: Session, lesson: Lesson) -> UUID:
    module = db.get(Module, lesson.module_id)
    if module is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Lesson module not found")
    return module.course_id


def _safe_filename(filename: str | None) -> str:
    if not filename:
        return "upload.bin"
    return Path(filename).name


def _validate_lesson_file(upload: UploadFile) -> None:
    filename = _safe_filename(upload.filename)
    suffix = Path(filename).suffix.lower()
    allowed_suffixes = {".pdf", ".docx"}
    if suffix not in allowed_suffixes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .pdf and .docx files are allowed",
        )


def _store_lesson_files(db: Session, lesson: Lesson, files: list[UploadFile]) -> None:
    if not files:
        return
    ensure_bucket_exists(settings.s3_lesson_bucket)
    for upload in files:
        _validate_lesson_file(upload)
        object_key = f"lessons/{lesson.id}/{uuid.uuid4()}-{_safe_filename(upload.filename)}"
        upload.file.seek(0, 2)
        file_size_bytes = upload.file.tell()
        upload.file.seek(0)
        upload_lesson_file(upload.file, object_key, upload.content_type)
        db.add(
            Content(
                lesson_id=lesson.id,
                s3_bucket=settings.s3_lesson_bucket,
                s3_key=object_key,
                mime_type=upload.content_type,
                file_size_bytes=file_size_bytes,
                processing_status=ContentProcessingStatus.pending,
            )
        )
        upload.file.close()


@router.get("", response_model=List[LessonRead])
def get_lessons(db: Session = Depends(get_db)) -> List[Lesson]:
    return list(db.scalars(select(Lesson).order_by(Lesson.created_at.desc())).all())


@router.post("", response_model=LessonRead, status_code=status.HTTP_201_CREATED)
def create_lesson(
    course_id: UUID = Form(..., examples=[""]),
    module_id: UUID = Form(..., examples=[""]),
    title: str = Form(..., examples=[""]),
    order_index: int = Form(...),
    files: list[UploadFile] = File(
        default_factory=list,
        description="Upload one or multiple files (.pdf, .docx)",
    ),
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_instructor_or_admin),
) -> Lesson:
    _ensure_course_and_module_match(db, course_id, module_id)
    _ensure_can_write_course(db, current_user, course_id)
    lesson = Lesson(module_id=module_id, title=title, order_index=order_index)
    db.add(lesson)
    db.flush()
    _store_lesson_files(db, lesson, files)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A lesson with this order_index already exists for the module",
        )
    db.refresh(lesson)
    return lesson


@router.get("/{lesson_id}", response_model=LessonRead)
def get_lesson_by_id(lesson_id: UUID, db: Session = Depends(get_db)) -> Lesson:
    return _get_lesson_or_404(db, lesson_id)


@router.put("/{lesson_id}", response_model=LessonRead)
def update_lesson(
    lesson_id: UUID,
    course_id: UUID | None = Form(default=None, examples=[""]),
    module_id: UUID | None = Form(default=None, examples=[""]),
    title: str | None = Form(default=None, examples=[""]),
    order_index: int | None = Form(default=None),
    files: list[UploadFile] = File(
        default_factory=list,
        description="Upload one or multiple files (.pdf, .docx)",
    ),
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_instructor_or_admin),
) -> Lesson:
    lesson = _get_lesson_or_404(db, lesson_id)
    _ensure_can_write_course(db, current_user, _get_course_id_for_lesson(db, lesson))
    if (course_id is None) ^ (module_id is None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="course_id and module_id must be provided together when changing module",
        )
    if course_id is not None and module_id is not None:
        _ensure_course_and_module_match(db, course_id, module_id)
        _ensure_can_write_course(db, current_user, course_id)
        lesson.module_id = module_id
    if title is not None:
        lesson.title = title
    if order_index is not None:
        lesson.order_index = order_index
    _store_lesson_files(db, lesson, files)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A lesson with this order_index already exists for the module",
        )
    db.refresh(lesson)
    return lesson


@router.delete("/{lesson_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lesson(
    lesson_id: UUID,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_instructor_or_admin),
) -> Response:
    lesson = _get_lesson_or_404(db, lesson_id)
    _ensure_can_write_course(db, current_user, _get_course_id_for_lesson(db, lesson))
    db.delete(lesson)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
