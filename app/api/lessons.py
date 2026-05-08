from pathlib import Path
from typing import List
import uuid
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth import require_instructor_or_admin
from app.core.config import settings
from app.core.database import get_db
from app.core.storage import ensure_bucket_exists, upload_lesson_file
from app.models import Content, ContentProcessingStatus, Course, Lesson, Module, User, UserRole
from app.schemas import LessonRead

router = APIRouter(prefix="/lessons", tags=["lessons"])


# Fetch lesson by id and raise a 404 when it does not exist.
def _get_lesson_or_404(db: Session, lesson_id: UUID) -> Lesson:
    # Query the lessons table for the requested row.
    lesson = db.scalar(select(Lesson).where(Lesson.id == lesson_id))
    # Fail fast when lesson id is invalid.
    if lesson is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson not found")
    # Return the matching lesson row.
    return lesson


# Validate that both course and module exist and belong together.
def _ensure_course_and_module_match(db: Session, course_id: UUID, module_id: UUID) -> None:
    # Validate that the provided course id exists.
    course = db.get(Course, course_id)
    # Reject unknown course ids.
    if course is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid course_id: course not found",
        )

    # Validate that the provided module id exists.
    module = db.get(Module, module_id)
    # Reject unknown module ids.
    if module is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid module_id: module not found",
        )

    # Ensure the module belongs to the given course.
    if module.course_id != course_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="module_id does not belong to the provided course_id",
        )


def _ensure_can_write_course(db: Session, current_user: User, course_id: UUID) -> None:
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


# Create a safe object key segment from an uploaded filename.
def _safe_filename(filename: str | None) -> str:
    # Use a fallback name when client does not provide a filename.
    if not filename:
        return "upload.bin"
    # Keep only the basename to avoid path traversal.
    return Path(filename).name


# Validate that an uploaded file is a supported lesson file type.
def _validate_lesson_file(upload: UploadFile) -> None:
    # Normalize filename and extension for consistent checks.
    filename = _safe_filename(upload.filename)
    # Extract lowercase suffix for extension validation.
    suffix = Path(filename).suffix.lower()
    # Define allowed extensions for lesson uploads.
    allowed_suffixes = {".pdf", ".docx"}
    # Reject unsupported file extensions.
    if suffix not in allowed_suffixes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .pdf and .docx files are allowed",
        )


# Persist uploaded lesson files to MinIO/S3 and to CONTENT table.
def _store_lesson_files(db: Session, lesson: Lesson, files: list[UploadFile]) -> None:
    # No-op when caller sends no files.
    if not files:
        return
    # Ensure the target bucket exists before uploads.
    ensure_bucket_exists(settings.s3_lesson_bucket)
    # Process each uploaded file one by one.
    for upload in files:
        # Validate upload file type before saving it.
        _validate_lesson_file(upload)
        # Build a deterministic object key under the lesson folder.
        object_key = f"lessons/{lesson.id}/{uuid.uuid4()}-{_safe_filename(upload.filename)}"
        # Seek to end to calculate file size in bytes.
        upload.file.seek(0, 2)
        # Capture file size for CONTENT metadata.
        file_size_bytes = upload.file.tell()
        # Rewind stream before uploading content.
        upload.file.seek(0)
        # Upload the file stream to MinIO/S3.
        upload_lesson_file(upload.file, object_key, upload.content_type)
        # Create matching CONTENT table row.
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
        # Close file handle for safety after upload.
        upload.file.close()


# Read all lessons ordered by newest first.
@router.get("", response_model=List[LessonRead])
def get_lessons(db: Session = Depends(get_db)) -> List[Lesson]:
    # Return lessons in descending creation order.
    return list(db.scalars(select(Lesson).order_by(Lesson.created_at.desc())).all())


# Create lesson metadata and optionally upload one or many lesson files.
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
    current_user: User = Depends(require_instructor_or_admin),
) -> Lesson:
    # Validate course/module relationship from request body.
    _ensure_course_and_module_match(db, course_id, module_id)
    _ensure_can_write_course(db, current_user, course_id)
    # Build lesson ORM object from form fields.
    lesson = Lesson(
        module_id=module_id,
        title=title,
        order_index=order_index,
    )
    # Add lesson to current SQLAlchemy session.
    db.add(lesson)
    # Flush so lesson.id is available for S3 object keys.
    db.flush()
    # Upload all provided files and create CONTENT records.
    _store_lesson_files(db, lesson, files)
    # Commit lesson + content inserts together.
    try:
        db.commit()
    # Handle duplicate order index collisions cleanly.
    except IntegrityError:
        # Roll back DB transaction on error.
        db.rollback()
        # Return conflict response to client.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A lesson with this order_index already exists for the module",
        )
    # Reload lesson after successful commit.
    db.refresh(lesson)
    # Return the created lesson payload.
    return lesson


# Fetch one lesson by primary key.
@router.get("/{lesson_id}", response_model=LessonRead)
def get_lesson_by_id(lesson_id: UUID, db: Session = Depends(get_db)) -> Lesson:
    # Return lesson or raise 404.
    return _get_lesson_or_404(db, lesson_id)


# Update lesson metadata and optionally upload one or many additional files.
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
    current_user: User = Depends(require_instructor_or_admin),
) -> Lesson:
    # Load current lesson row.
    lesson = _get_lesson_or_404(db, lesson_id)
    _ensure_can_write_course(db, current_user, _get_course_id_for_lesson(db, lesson))
    # Require both course/module when changing module assignment.
    if (course_id is None) ^ (module_id is None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="course_id and module_id must be provided together when changing module",
        )
    # Validate and apply module move when both ids are provided.
    if course_id is not None and module_id is not None:
        _ensure_course_and_module_match(db, course_id, module_id)
        _ensure_can_write_course(db, current_user, course_id)
        lesson.module_id = module_id

    # Apply title update when provided.
    if title is not None:
        lesson.title = title
    # Apply order update when provided.
    if order_index is not None:
        lesson.order_index = order_index
    # Upload new files (if any) and add CONTENT rows.
    _store_lesson_files(db, lesson, files)

    # Commit metadata/file record changes.
    try:
        db.commit()
    # Handle duplicate order index collisions cleanly.
    except IntegrityError:
        # Roll back DB transaction on error.
        db.rollback()
        # Return conflict response to client.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A lesson with this order_index already exists for the module",
        )
    # Reload lesson after successful commit.
    db.refresh(lesson)
    # Return updated lesson payload.
    return lesson


# Delete lesson row and return 204 when successful.
@router.delete("/{lesson_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lesson(
    lesson_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_instructor_or_admin),
) -> Response:
    # Load current lesson row.
    lesson = _get_lesson_or_404(db, lesson_id)
    _ensure_can_write_course(db, current_user, _get_course_id_for_lesson(db, lesson))
    # Mark lesson for deletion.
    db.delete(lesson)
    # Commit deletion.
    db.commit()
    # Return empty successful response.
    return Response(status_code=status.HTTP_204_NO_CONTENT)
