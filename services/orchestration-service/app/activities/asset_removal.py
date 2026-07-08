import logging

from temporalio import activity

from app.clients.kafka_producer import publish_domain_event
from smartcourse_shared.events import CONTENT_CHUNKS_REMOVED

logger = logging.getLogger(__name__)


@activity.defn(name="publish_content_chunks_removed_event")
async def publish_content_chunks_removed_event(params: dict) -> None:
    await publish_domain_event(
        event_type=CONTENT_CHUNKS_REMOVED,
        source_service="orchestration-service",
        key=params["course_id"],
        payload={
            "course_id": params["course_id"],
            "lesson_id": params["lesson_id"],
            "module_id": params["module_id"],
            "asset_ids": params["asset_ids"],
        },
    )
