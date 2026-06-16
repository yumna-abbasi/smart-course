import logging

from temporalio import activity
from temporalio.exceptions import ApplicationError

from app.clients.course_client import (
    create_content_snapshot,
    finalize_publication,
    validate_for_publishing,
)
from app.clients.kafka_producer import publish_domain_event
from app.clients.user_client import get_user_email
from smartcourse_shared.events import COURSE_PUBLISHED

logger = logging.getLogger(__name__)


@activity.defn(name="validate_course_for_publishing")
async def validate_course_for_publishing(
    course_id: str,
    actor_user_id: str,
) -> dict:
    result = await validate_for_publishing(course_id, actor_user_id)
    if not result.get("ok", False):
        # Business-rule validation failure — retrying will not change the outcome.
        reason = result.get("reason") or "Publishing validation failed"
        raise ApplicationError(reason, type="CourseValidationError", non_retryable=True)
    return result


@activity.defn(name="prepare_course_content")
async def prepare_course_content(course_id: str) -> dict:
    return await create_content_snapshot(course_id)


@activity.defn(name="finalize_course_publication")
async def finalize_course_publication(
    course_id: str,
    ok: bool,
    reason: str | None = None,
) -> None:
    result = await finalize_publication(course_id, ok, reason)
    if not ok or not result.get("instructor_id"):
        return
    instructor_email = await get_user_email(result["instructor_id"])
    published_event_payload = {
        "course_id": result["course_id"],
        "instructor_id": result["instructor_id"],
        "status": result["status"],
        "published_at": result["published_at"],
        "instructor_email": instructor_email,
    }
    try:
        await publish_domain_event(
            event_type=COURSE_PUBLISHED,
            source_service="orchestration-service",
            key=result["course_id"],
            payload=published_event_payload,
        )
    except Exception:
        logger.exception(
            "Failed to publish course.published event for course_id=%s",
            result["course_id"],
        )
