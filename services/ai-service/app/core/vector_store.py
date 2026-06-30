import logging

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams, Filter, FieldCondition, MatchValue

from app.core.config import settings

logger = logging.getLogger(__name__)

_client: QdrantClient | None = None


def get_qdrant() -> QdrantClient:
    global _client
    if _client is None:
        _client = QdrantClient(url=settings.qdrant_url)
    return _client


def init_collection() -> None:
    client = get_qdrant()
    existing = {c.name for c in client.get_collections().collections}
    if settings.qdrant_collection not in existing:
        client.create_collection(
            collection_name=settings.qdrant_collection,
            vectors_config=VectorParams(
                size=settings.qdrant_vector_size,
                distance=Distance.COSINE,
            ),
        )
        logger.info("Created Qdrant collection '%s'", settings.qdrant_collection)
    else:
        logger.info("Qdrant collection '%s' already exists", settings.qdrant_collection)


def upsert_vectors(points: list[PointStruct]) -> None:
    get_qdrant().upsert(collection_name=settings.qdrant_collection, points=points)


def search_similar(
    query_vector: list[float],
    course_id: str,
    top_k: int | None = None,
) -> list[dict]:
    k = top_k or settings.retrieval_top_k
    results = get_qdrant().search(
        collection_name=settings.qdrant_collection,
        query_vector=query_vector,
        query_filter=Filter(
            must=[FieldCondition(key="course_id", match=MatchValue(value=course_id))]
        ),
        limit=k,
        with_payload=True,
    )
    return [
        {
            "score": hit.score,
            "chunk_text": hit.payload.get("chunk_text", ""),
            "lesson_id": hit.payload.get("lesson_id"),
            "module_id": hit.payload.get("module_id"),
            "chunk_index": hit.payload.get("chunk_index"),
        }
        for hit in results
    ]
