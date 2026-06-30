import asyncio
import logging

from app.core.config import settings
from app.clients.kafka_consumer import KafkaEventMetadata, consume_events_forever
from app.service import indexing as indexing_service
from smartcourse_shared.events import COURSE_PUBLISHED

logger = logging.getLogger(__name__)


async def _handle_event(event: dict, metadata: KafkaEventMetadata) -> None:
    if event.get("event_type") != COURSE_PUBLISHED:
        return

    payload = event.get("payload", {})
    course_id = payload.get("course_id")
    if not course_id:
        logger.warning("course.published event missing course_id, skipping")
        return

    logger.info("Indexing course content for course_id=%s", course_id)
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, indexing_service.index_course, course_id)


async def run_indexing_consumer() -> None:
    logger.info("Starting AI indexing Kafka consumer")
    await consume_events_forever(
        topics=(COURSE_PUBLISHED,),
        group_id=settings.kafka_ai_group_id,
        handler=_handle_event,
    )
