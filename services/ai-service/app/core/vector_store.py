import logging

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.config import settings
from app.core.database import SessionLocal
from app.models.chunk_embedding import ChunkEmbedding

logger = logging.getLogger(__name__)


def upsert_vectors(records: list[dict]) -> None:
    if not records:
        return
    with SessionLocal() as session:
        stmt = pg_insert(ChunkEmbedding).values(records)
        stmt = stmt.on_conflict_do_update(
            index_elements=[ChunkEmbedding.id],
            set_={
                "chunk_text": stmt.excluded.chunk_text,
                "lesson_id": stmt.excluded.lesson_id,
                "module_id": stmt.excluded.module_id,
                "embedding": stmt.excluded.embedding,
            },
        )
        session.execute(stmt)
        session.commit()
    logger.info("Upserted %d chunk embeddings", len(records))


def delete_by_asset(asset_id: str) -> int:
    with SessionLocal() as session:
        result = session.execute(delete(ChunkEmbedding).where(ChunkEmbedding.asset_id == asset_id))
        session.commit()
        return result.rowcount


def search_similar(
    query_vector: list[float],
    course_id: str,
    top_k: int | None = None,
) -> list[dict]:
    k = top_k or settings.retrieval_top_k
    distance = ChunkEmbedding.embedding.cosine_distance(query_vector)
    with SessionLocal() as session:
        rows = session.execute(
            select(
                ChunkEmbedding.chunk_text,
                ChunkEmbedding.lesson_id,
                ChunkEmbedding.module_id,
                ChunkEmbedding.chunk_index,
                distance.label("distance"),
            )
            .where(ChunkEmbedding.course_id == course_id)
            .order_by(distance)
            .limit(k)
        ).all()
    return [
        {
            "score": 1 - row.distance,
            "chunk_text": row.chunk_text,
            "lesson_id": row.lesson_id,
            "module_id": row.module_id,
            "chunk_index": row.chunk_index,
        }
        for row in rows
    ]
