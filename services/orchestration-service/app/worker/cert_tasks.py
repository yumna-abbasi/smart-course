import logging
import uuid as _uuid_mod

import boto3
import httpx
from botocore.exceptions import ClientError

from app.core.config import settings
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


def _save_certificate_record(enrollment_id: str, user_id: str, course_id: str, certificate_number: str, s3_key: str, s3_url: str | None = None) -> None:
    response = httpx.post(
        f"{settings.progress_service_url}/internal/certificates",
        json={
            "enrollment_id": enrollment_id,
            "user_id": user_id,
            "course_id": course_id,
            "certificate_number": certificate_number,
            "s3_key": s3_key,
            "s3_url": s3_url,
        },
        timeout=10.0,
    )
    response.raise_for_status()


@celery_app.task(name="generate_certificate", bind=True, max_retries=3, default_retry_delay=15)
def generate_certificate(self, enrollment_id: str, user_id: str, course_id: str) -> dict:
    """Generate a completion certificate stub, upload it to S3, and persist the record."""
    certificate_number = f"CERT-{str(_uuid_mod.uuid4()).replace('-', '').upper()[:12]}"
    cert_key = f"certificates/{enrollment_id}/{certificate_number}.txt"
    cert_body = (
        f"Certificate of Completion\n"
        f"Certificate Number: {certificate_number}\n"
        f"Enrollment ID: {enrollment_id}\n"
        f"User ID: {user_id}\n"
        f"Course ID: {course_id}\n"
    ).encode()
    try:
        s3 = _s3_client()
        try:
            s3.head_bucket(Bucket=settings.s3_lesson_bucket)
        except ClientError:
            s3.create_bucket(Bucket=settings.s3_lesson_bucket)
        s3.put_object(
            Bucket=settings.s3_lesson_bucket,
            Key=cert_key,
            Body=cert_body,
            ContentType="text/plain",
        )
        logger.info("Certificate uploaded to s3://%s/%s", settings.s3_lesson_bucket, cert_key)
        s3_url = s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.s3_lesson_bucket, "Key": cert_key},
            ExpiresIn=315360000,  # ~10 years
        )
        _save_certificate_record(enrollment_id, user_id, course_id, certificate_number, cert_key, s3_url)
        logger.info("Certificate record saved for enrollment_id=%s certificate_number=%s", enrollment_id, certificate_number)
        return {
            "certificate_id": certificate_number,
            "certificate_number": certificate_number,
            "s3_key": cert_key,
            "s3_url": s3_url,
        }
    except Exception as exc:
        raise self.retry(exc=exc)
