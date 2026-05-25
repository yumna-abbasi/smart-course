import json
from uuid import UUID

from temporalio import activity

from app.core.config import settings
from app.db.session import SessionLocal
from app.models import Course
from app.services.celery_dispatcher import dispatch_celery_task


@activity.defn(name="trigger_process_course_content_task")
async def trigger_process_course_content_task(
    course_id: str,
    content_version_id: str,
) -> dict:
    return await dispatch_celery_task(
        "process_course_content_task",
        kwargs={
            "course_id": course_id,
            "content_version_id": content_version_id,
        },
    )


@activity.defn(name="trigger_upload_asset_to_s3_task")
async def trigger_upload_asset_to_s3_task(
    course_id: str,
    payload: dict,
) -> dict:
    return await dispatch_celery_task(
        "upload_asset_to_s3_task",
        kwargs={
            "bucket": settings.s3_lesson_bucket,
            "key": f"course-publishing/{course_id}/content-summary.json",
            "body": json.dumps(payload),
            "content_type": "application/json",
        },
    )


@activity.defn(name="trigger_send_notification_task")
async def trigger_send_notification_task(
    recipient_user_id: str,
    trigger_event: str,
    context_data: dict | None = None,
    template_name: str | None = None,
) -> dict:
    return await dispatch_celery_task(
        "send_notification_task",
        kwargs={
            "recipient_user_id": recipient_user_id,
            "trigger_event": trigger_event,
            "context_data": context_data or {},
            "template_name": template_name,
        },
    )


@activity.defn(name="trigger_generate_certificate_task")
async def trigger_generate_certificate_task(
    enrollment_id: str,
    user_id: str,
    course_id: str,
) -> dict:
    return await dispatch_celery_task(
        "generate_certificate_task",
        kwargs={
            "enrollment_id": enrollment_id,
            "user_id": user_id,
            "course_id": course_id,
        },
    )


@activity.defn(name="get_course_instructor_id")
async def get_course_instructor_id(course_id: str) -> str:
    db = SessionLocal()
    try:
        course = db.get(Course, UUID(course_id))
        if course is None:
            raise ValueError("Course not found")
        return str(course.instructor_id)
    finally:
        db.close()
