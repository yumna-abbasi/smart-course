from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Content, ContentChunk, Lesson, Module
from app.schemas.course import ContentChunkCreate


def create_chunks(db: Session, chunks: list[ContentChunkCreate]) -> list[ContentChunk]:
    rows = [ContentChunk(**chunk.model_dump()) for chunk in chunks]
    db.add_all(rows)
    db.commit()
    for row in rows:
        db.refresh(row)
    return rows


def get_chunks_by_course(db: Session, course_id: UUID) -> list[ContentChunk]:
    return list(
        db.scalars(
            select(ContentChunk)
            .join(Content, ContentChunk.asset_id == Content.id)
            .join(Lesson, Content.lesson_id == Lesson.id)
            .join(Module, Lesson.module_id == Module.id)
            .where(Module.course_id == course_id)
            .order_by(ContentChunk.asset_id, ContentChunk.chunk_index)
        ).all()
    )


def delete_chunks_by_asset(db: Session, asset_id: UUID) -> None:
    db.execute(delete(ContentChunk).where(ContentChunk.asset_id == asset_id))
    db.commit()
