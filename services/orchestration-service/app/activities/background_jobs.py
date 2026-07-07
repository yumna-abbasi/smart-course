import logging

from temporalio import activity

from app.clients.celery_dispatcher import dispatch_celery_task, poll_celery_task
from app.clients.course_client import get_course

logger = logging.getLogger(__name__)


@activity.defn(name="trigger_process_course_content_task")
async def trigger_process_course_content_task(
    course_id: str,
    content_version_id: str,
) -> dict:
    # Recover task_id from heartbeat on retry to avoid re-dispatching
    heartbeat_details = activity.info().heartbeat_details
    task_id: str | None = heartbeat_details[0] if heartbeat_details else None

    if task_id is None:
        task_id = dispatch_celery_task(
            "process_course_content",
            kwargs={"course_id": course_id, "content_version_id": content_version_id},
        )
        logger.info("Dispatched process_course_content task_id=%s", task_id)
    else:
        logger.info("Resuming process_course_content monitoring task_id=%s (heartbeat recovery)", task_id)

    return await poll_celery_task(task_id)


@activity.defn(name="trigger_upload_asset_to_s3_task")
async def trigger_upload_asset_to_s3_task(
    course_id: str,
    content_version_id: str,
) -> dict:
    # Recover task_id from heartbeat on retry to avoid re-dispatching
    heartbeat_details = activity.info().heartbeat_details
    task_id: str | None = heartbeat_details[0] if heartbeat_details else None

    if task_id is None:
        task_id = dispatch_celery_task(
            "upload_asset_to_s3",
            kwargs={"course_id": course_id, "content_version_id": content_version_id},
        )
        logger.info("Dispatched upload_asset_to_s3 task_id=%s", task_id)
    else:
        logger.info("Resuming upload_asset_to_s3 monitoring task_id=%s (heartbeat recovery)", task_id)

    return await poll_celery_task(task_id)


@activity.defn(name="get_course_instructor_id")
async def get_course_instructor_id(course_id: str) -> str:
    course = await get_course(course_id)
    return course["instructor_id"]
