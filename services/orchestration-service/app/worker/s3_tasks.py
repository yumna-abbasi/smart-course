import json
import logging
from uuid import UUID

import boto3
from botocore.exceptions import ClientError

from app.core.config import settings
from app.db.session import SessionLocal
from app.models import CourseContentVersion
from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)


def _s3_client():
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url,
        aws_access_key_id=settings.s3_access_key_id,
        aws_secret_access_key=settings.s3_secret_access_key,
        region_name=settings.s3_region,
    )


@celery_app.task(name="upload_asset_to_s3", bind=True, max_retries=3, default_retry_delay=15)
def upload_asset_to_s3(self, course_id: str, content_version_id: str) -> dict:
    """Load the content snapshot from DB and upload it as JSON to S3/MinIO."""
    db = SessionLocal()
    try:
        version = db.get(CourseContentVersion, UUID(content_version_id))
        if version is None:
            logger.warning("ContentVersion %s not found; skipping S3 upload", content_version_id)
            return {"s3_bucket": None, "s3_key": None}
        payload = version.content_snapshot or {}
        payload["content_version_id"] = content_version_id
    finally:
        db.close()

    key = f"course-publishing/{course_id}/content-summary.json"
    body = json.dumps(payload).encode()
    try:
        s3 = _s3_client()
        try:
            s3.head_bucket(Bucket=settings.s3_lesson_bucket)
        except ClientError:
            s3.create_bucket(Bucket=settings.s3_lesson_bucket)
        s3.put_object(
            Bucket=settings.s3_lesson_bucket,
            Key=key,
            Body=body,
            ContentType="application/json",
        )
        logger.info("Uploaded content summary to s3://%s/%s", settings.s3_lesson_bucket, key)
        return {"s3_bucket": settings.s3_lesson_bucket, "s3_key": key}
    except Exception as exc:
        raise self.retry(exc=exc)
