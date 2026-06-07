import logging

from temporalio import activity

from app.clients.celery_dispatcher import dispatch_celery_task
from app.clients.course_client import get_course

logger = logging.getLogger(__name__)


@activity.defn(name="trigger_process_course_content_task")
async def trigger_process_course_content_task(
    course_id: str,
    content_version_id: str,
) -> dict:
    task_id = dispatch_celery_task(
        "process_course_content",
        kwargs={"course_id": course_id, "content_version_id": content_version_id},
    )
    logger.info("Dispatched process_course_content task_id=%s", task_id)
    return {"task_id": task_id, "content_version_id": content_version_id}


@activity.defn(name="trigger_upload_asset_to_s3_task")
async def trigger_upload_asset_to_s3_task(
    course_id: str,
    content_version_id: str,
) -> dict:
    task_id = dispatch_celery_task(
        "upload_asset_to_s3",
        kwargs={"course_id": course_id, "content_version_id": content_version_id},
    )
    logger.info("Dispatched upload_asset_to_s3 task_id=%s", task_id)
    return {"task_id": task_id}


@activity.defn(name="trigger_generate_certificate_task")
async def trigger_generate_certificate_task(
    enrollment_id: str,
    user_id: str,
    course_id: str,
) -> dict:
    task_id = dispatch_celery_task(
        "generate_certificate",
        kwargs={"enrollment_id": enrollment_id, "user_id": user_id, "course_id": course_id},
    )
    logger.info("Dispatched generate_certificate task_id=%s", task_id)
    return {"task_id": task_id}


@activity.defn(name="get_course_instructor_id")
async def get_course_instructor_id(course_id: str) -> str:
    course = await get_course(course_id)
    return course["instructor_id"]
