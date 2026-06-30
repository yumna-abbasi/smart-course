import logging
import uuid

from langchain_openai import OpenAIEmbeddings
from qdrant_client.models import PointStruct

from app.clients.course_client import get_chunks_by_course
from app.core.config import settings
from app.core.vector_store import upsert_vectors

logger = logging.getLogger(__name__)

_BATCH_SIZE = 100


def _get_embeddings_model() -> OpenAIEmbeddings:
    return OpenAIEmbeddings(
        model=settings.embedding_model,
        openai_api_key=settings.openai_api_key,
    )


def index_course(course_id: str) -> int:
    chunks = get_chunks_by_course(course_id)
    if not chunks:
        logger.info("No chunks found for course_id=%s; skipping indexing", course_id)
        return 0

    embeddings_model = _get_embeddings_model()
    total_indexed = 0

    for batch_start in range(0, len(chunks), _BATCH_SIZE):
        batch = chunks[batch_start : batch_start + _BATCH_SIZE]
        texts = [c["chunk_text"] for c in batch]

        try:
            vectors = embeddings_model.embed_documents(texts)
        except Exception:
            logger.exception(
                "Embedding API failed for course_id=%s batch starting at %d",
                course_id,
                batch_start,
            )
            continue

        points = [
            PointStruct(
                id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{c['asset_id']}:{c['chunk_index']}")),
                vector=vector,
                payload={
                    "course_id": course_id,
                    "asset_id": c.get("asset_id"),
                    "lesson_id": c.get("chunk_metadata", {}).get("lesson_id") if c.get("chunk_metadata") else None,
                    "module_id": c.get("chunk_metadata", {}).get("module_id") if c.get("chunk_metadata") else None,
                    "chunk_index": c["chunk_index"],
                    "chunk_text": c["chunk_text"],
                },
            )
            for c, vector in zip(batch, vectors)
        ]
        upsert_vectors(points)
        total_indexed += len(points)
        logger.info(
            "Indexed batch of %d chunks for course_id=%s (total so far: %d)",
            len(points),
            course_id,
            total_indexed,
        )

    logger.info("Finished indexing course_id=%s: %d chunks indexed", course_id, total_indexed)
    return total_indexed
