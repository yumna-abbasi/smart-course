from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Content, ContentProcessingStatus, Lesson


def get_by_id(db: Session, lesson_id: UUID) -> Lesson | None:
    return db.scalar(select(Lesson).where(Lesson.id == lesson_id))


def get_all(db: Session) -> list[Lesson]:
    return list(db.scalars(select(Lesson).order_by(Lesson.created_at.desc())).all())


def get_by_module_ordered(db: Session, module_id: UUID) -> list[Lesson]:
    return list(
        db.scalars(
            select(Lesson).where(Lesson.module_id == module_id).order_by(Lesson.order_index.asc())
        ).all()
    )


def create(db: Session, module_id: UUID, title: str, order_index: int) -> Lesson:
    lesson = Lesson(module_id=module_id, title=title, order_index=order_index)
    db.add(lesson)
    db.flush()  # populate lesson.id before adding Content rows
    return lesson


def update(db: Session, lesson: Lesson, changes: dict) -> Lesson:
    for field, value in changes.items():
        setattr(lesson, field, value)
    db.commit()
    db.refresh(lesson)
    return lesson


def delete(db: Session, lesson: Lesson) -> None:
    db.delete(lesson)
    db.commit()


def add_content(
    db: Session,
    lesson_id: UUID,
    s3_bucket: str,
    s3_key: str,
    mime_type: str | None,
    file_size_bytes: int,
) -> Content:
    content = Content(
        lesson_id=lesson_id,
        s3_bucket=s3_bucket,
        s3_key=s3_key,
        mime_type=mime_type,
        file_size_bytes=file_size_bytes,
        processing_status=ContentProcessingStatus.pending,
    )
    db.add(content)
    return content


def count_content(db: Session, lesson_id: UUID) -> int:
    return db.scalar(select(func.count(Content.id)).where(Content.lesson_id == lesson_id)) or 0


def get_content_ordered(db: Session, lesson_id: UUID) -> list[Content]:
    return list(
        db.scalars(
            select(Content).where(Content.lesson_id == lesson_id).order_by(Content.created_at.asc())
        ).all()
    )


def mark_content_ready(db: Session, content_id: UUID) -> None:
    row = db.get(Content, content_id)
    if row is not None:
        row.processing_status = ContentProcessingStatus.ready
