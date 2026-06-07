import logging

from app.clients.course_client import mark_content_processed
from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="process_course_content", bind=True, max_retries=3, default_retry_delay=30)
def process_course_content(self, course_id: str, content_version_id: str) -> dict:
    try:
        snapshot = mark_content_processed(content_version_id)
        logger.info(
            "Content processing complete: course_id=%s version=%s",
            course_id,
            content_version_id,
        )
        return snapshot
    except Exception as exc:
        logger.exception("Content processing failed for course_id=%s", course_id)
        raise self.retry(exc=exc)
