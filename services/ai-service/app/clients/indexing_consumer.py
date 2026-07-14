import asyncio
import logging

from app.core.config import settings
from app.clients.kafka_consumer import KafkaEventMetadata, consume_events_forever
from app.service import indexing as indexing_service
from smartcourse_shared.events import CONTENT_CHUNKS_REMOVED, CONTENT_CHUNKS_UPDATED, COURSE_PUBLISHED

logger = logging.getLogger(__name__)


async def _handle_event(event: dict, metadata: KafkaEventMetadata) -> None:
    event_type = event.get("event_type")
    payload = event.get("payload", {})
    loop = asyncio.get_event_loop()

    if event_type == COURSE_PUBLISHED:
        course_id = payload.get("course_id")
        if not course_id:
            logger.warning("course.published event missing course_id, skipping")
            return
        logger.info("Indexing course content for course_id=%s", course_id)
        await loop.run_in_executor(None, indexing_service.index_course, course_id)

    elif event_type == CONTENT_CHUNKS_UPDATED:
        course_id = payload.get("course_id")
        asset_id = payload.get("asset_id")
        if not course_id or not asset_id:
            logger.warning("content.chunks.updated event missing course_id/asset_id, skipping")
            return
        logger.info("Reindexing asset_id=%s for course_id=%s", asset_id, course_id)
        await loop.run_in_executor(None, indexing_service.reindex_asset, course_id, asset_id)

    elif event_type == CONTENT_CHUNKS_REMOVED:
        course_id = payload.get("course_id")
        lesson_id = payload.get("lesson_id")
        asset_ids = payload.get("asset_ids") or []
        if not course_id or not asset_ids:
            logger.warning("content.chunks.removed event missing course_id/asset_ids, skipping")
            return
        logger.info(
            "Purging embeddings for lesson_id=%s (%d asset(s)) course_id=%s",
            lesson_id,
            len(asset_ids),
            course_id,
        )
        await loop.run_in_executor(None, indexing_service.remove_assets, course_id, lesson_id, asset_ids)


async def run_indexing_consumer() -> None:
    logger.info("Starting AI indexing Kafka consumer")
    await consume_events_forever(
        topics=(COURSE_PUBLISHED, CONTENT_CHUNKS_UPDATED, CONTENT_CHUNKS_REMOVED),
        group_id=settings.kafka_ai_group_id,
        handler=_handle_event,
    )
