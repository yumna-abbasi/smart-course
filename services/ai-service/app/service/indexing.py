import logging
import uuid

from langchain_openai import OpenAIEmbeddings

from app.clients.course_client import get_chunks_by_course
from app.core.config import settings
from app.core.vector_store import delete_by_asset, upsert_vectors

logger = logging.getLogger(__name__)

_BATCH_SIZE = 100

_embeddings_model = OpenAIEmbeddings(
    model=settings.embedding_model,
    openai_api_key=settings.openai_api_key,
)


def index_course(course_id: str) -> int:
    chunks = get_chunks_by_course(course_id)
    if not chunks:
        logger.info("No chunks found for course_id=%s; skipping indexing", course_id)
        return 0
    total_indexed = 0

    for batch_start in range(0, len(chunks), _BATCH_SIZE):
        batch = chunks[batch_start : batch_start + _BATCH_SIZE]
        texts = [c["chunk_text"] for c in batch]

        try:
            vectors = _embeddings_model.embed_documents(texts)
        except Exception:
            logger.exception(
                "Embedding API failed for course_id=%s batch starting at %d",
                course_id,
                batch_start,
            )
            continue

        records = [
            {
                "id": uuid.uuid5(uuid.NAMESPACE_URL, f"{c['asset_id']}:{c['chunk_index']}"),
                "course_id": course_id,
                "asset_id": c.get("asset_id"),
                "lesson_id": c.get("chunk_metadata", {}).get("lesson_id") if c.get("chunk_metadata") else None,
                "module_id": c.get("chunk_metadata", {}).get("module_id") if c.get("chunk_metadata") else None,
                "chunk_index": c["chunk_index"],
                "chunk_text": c["chunk_text"],
                "embedding": vector,
            }
            for c, vector in zip(batch, vectors)
        ]
        upsert_vectors(records)
        total_indexed += len(records)
        logger.info(
            "Indexed batch of %d chunks for course_id=%s (total so far: %d)",
            len(records),
            course_id,
            total_indexed,
        )

    logger.info("Finished indexing course_id=%s: %d chunks indexed", course_id, total_indexed)
    return total_indexed


def reindex_asset(course_id: str, asset_id: str) -> int:
    """Re-embed one asset's current chunks, replacing any prior embeddings for it.

    Unlike index_course(), this deletes first: if the asset now has fewer chunks
    than before (e.g. it was edited and re-chunked), stale embeddings for the
    removed chunk_index values would otherwise never get cleaned up.
    """
    chunks = [c for c in get_chunks_by_course(course_id) if c.get("asset_id") == asset_id]
    delete_by_asset(asset_id)

    if not chunks:
        logger.info("No chunks found for asset_id=%s; cleared stale embeddings only", asset_id)
        return 0

    texts = [c["chunk_text"] for c in chunks]
    try:
        vectors = _embeddings_model.embed_documents(texts)
    except Exception:
        logger.exception("Embedding API failed for asset_id=%s", asset_id)
        return 0

    records = [
        {
            "id": uuid.uuid5(uuid.NAMESPACE_URL, f"{c['asset_id']}:{c['chunk_index']}"),
            "course_id": course_id,
            "asset_id": c.get("asset_id"),
            "lesson_id": c.get("chunk_metadata", {}).get("lesson_id") if c.get("chunk_metadata") else None,
            "module_id": c.get("chunk_metadata", {}).get("module_id") if c.get("chunk_metadata") else None,
            "chunk_index": c["chunk_index"],
            "chunk_text": c["chunk_text"],
            "embedding": vector,
        }
        for c, vector in zip(chunks, vectors)
    ]
    upsert_vectors(records)
    logger.info("Reindexed asset_id=%s: %d chunks", asset_id, len(records))
    return len(records)


def remove_assets(course_id: str, lesson_id: str, asset_ids: list[str]) -> int:
    """Purge all embeddings for a deleted lesson's Content rows.

    Chunks no longer exist in course-service (cascade-deleted on lesson delete),
    so nothing is re-embedded here — this only clears stale vectors. Safe for
    asset_ids that were never indexed (e.g. deleted while the course was still
    draft) since delete_by_asset is a DELETE WHERE that matches zero rows.
    """
    removed = sum(delete_by_asset(asset_id) for asset_id in asset_ids)
    logger.info(
        "Removed embeddings for lesson_id=%s course_id=%s: %d rows across %d asset(s)",
        lesson_id,
        course_id,
        removed,
        len(asset_ids),
    )
    return removed
