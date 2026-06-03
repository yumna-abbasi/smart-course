import logging
from uuid import UUID

from app.db.session import SessionLocal
from app.models import Content, ContentProcessingStatus, CourseContentVersion
from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="process_course_content", bind=True, max_retries=3, default_retry_delay=30)
def process_course_content(self, course_id: str, content_version_id: str) -> dict:
    """
    Mark all Content rows for the course version as ready.
    Future: generate embeddings and push to a vector store.
    """
    db = SessionLocal()
    try:
        version = db.get(CourseContentVersion, UUID(content_version_id))
        if version is None:
            logger.warning("ContentVersion %s not found", content_version_id)
            return {"modules": [], "content_version_id": content_version_id}

        snapshot = version.content_snapshot or {}
        for module in snapshot.get("modules", []):
            for lesson in module.get("lessons", []):
                for content_item in lesson.get("contents", []):
                    row = db.get(Content, UUID(content_item["id"]))
                    if row is not None:
                        row.processing_status = ContentProcessingStatus.ready
        db.commit()

        snapshot["content_version_id"] = content_version_id
        logger.info(
            "Content processing complete: course_id=%s version=%s",
            course_id,
            content_version_id,
        )
        return snapshot
    except Exception as exc:
        db.rollback()
        logger.exception("Content processing failed for course_id=%s", course_id)
        raise self.retry(exc=exc)
    finally:
        db.close()
