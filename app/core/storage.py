from typing import BinaryIO

import boto3
from botocore.client import BaseClient
from botocore.exceptions import ClientError

from app.core.config import settings


# Build a boto3 S3 client configured for MinIO/S3-compatible storage.
def get_s3_client() -> BaseClient:
    # Create a client with explicit endpoint/credentials for local MinIO.
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url,
        aws_access_key_id=settings.s3_access_key_id,
        aws_secret_access_key=settings.s3_secret_access_key,
        region_name=settings.s3_region,
    )


# Ensure the target bucket exists; create it when missing.
def ensure_bucket_exists(bucket_name: str) -> None:
    # Build client each call so startup retries can recreate broken clients.
    s3 = get_s3_client()
    # Attempt a lightweight HEAD request to check bucket existence.
    try:
        s3.head_bucket(Bucket=bucket_name)
        # Return early when the bucket already exists.
        return
    # Handle S3-compatible API errors from MinIO or AWS.
    except ClientError as exc:
        # Extract numeric status code when available.
        status_code = int(exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 0))
        # Re-raise unknown errors that are not "missing bucket".
        if status_code not in (404, 400):
            raise
    # Create the bucket when it does not already exist.
    s3.create_bucket(Bucket=bucket_name)


# Upload one file object to the configured lesson bucket with an object key.
def upload_lesson_file(file_obj: BinaryIO, object_key: str, content_type: str | None = None) -> None:
    # Build a fresh S3 client configured for MinIO compatibility.
    s3 = get_s3_client()
    # Prepare optional upload arguments.
    extra_args: dict[str, str] | None = None
    # Attach content type when available so file metadata is preserved.
    if content_type:
        extra_args = {"ContentType": content_type}
    # Upload file stream into the lesson bucket.
    if extra_args:
        s3.upload_fileobj(file_obj, settings.s3_lesson_bucket, object_key, ExtraArgs=extra_args)
    else:
        s3.upload_fileobj(file_obj, settings.s3_lesson_bucket, object_key)
