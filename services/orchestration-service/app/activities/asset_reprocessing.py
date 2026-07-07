import logging

from temporalio import activity

from app.clients.celery_dispatcher import dispatch_celery_task, poll_celery_task
from app.clients.course_client import mark_content_ready
from app.clients.kafka_producer import publish_domain_event
from smartcourse_shared.events import CONTENT_CHUNKS_UPDATED

logger = logging.getLogger(__name__)


@activity.defn(name="trigger_reprocess_asset_task")
async def trigger_reprocess_asset_task(params: dict) -> dict:
    # Recover task_id from heartbeat on retry to avoid re-dispatching
    heartbeat_details = activity.info().heartbeat_details
    task_id: str | None = heartbeat_details[0] if heartbeat_details else None

    if task_id is None:
        task_id = dispatch_celery_task("reprocess_asset", kwargs=params)
        logger.info("Dispatched reprocess_asset task_id=%s", task_id)
    else:
        logger.info("Resuming reprocess_asset monitoring task_id=%s (heartbeat recovery)", task_id)

    return await poll_celery_task(task_id)


@activity.defn(name="mark_asset_content_ready")
async def mark_asset_content_ready(asset_id: str) -> None:
    await mark_content_ready(asset_id)


@activity.defn(name="publish_content_chunks_updated_event")
async def publish_content_chunks_updated_event(params: dict, chunks_indexed: int) -> None:
    await publish_domain_event(
        event_type=CONTENT_CHUNKS_UPDATED,
        source_service="orchestration-service",
        key=params["course_id"],
        payload={
            "course_id": params["course_id"],
            "asset_id": params["asset_id"],
            "lesson_id": params["lesson_id"],
            "module_id": params["module_id"],
            "chunks_indexed": chunks_indexed,
        },
    )
