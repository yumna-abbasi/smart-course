from typing import BinaryIO

import boto3
from botocore.client import BaseClient
from botocore.exceptions import ClientError

from app.core.config import settings


def get_s3_client() -> BaseClient:
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url,
        aws_access_key_id=settings.s3_access_key_id,
        aws_secret_access_key=settings.s3_secret_access_key,
        region_name=settings.s3_region,
    )


def ensure_bucket_exists(bucket_name: str) -> None:
    s3 = get_s3_client()
    try:
        s3.head_bucket(Bucket=bucket_name)
        return
    except ClientError as exc:
        status_code = int(exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 0))
        if status_code not in (404, 400):
            raise
    s3.create_bucket(Bucket=bucket_name)


def upload_lesson_file(file_obj: BinaryIO, object_key: str, content_type: str | None = None) -> None:
    s3 = get_s3_client()
    extra_args: dict[str, str] | None = None
    if content_type:
        extra_args = {"ContentType": content_type}
    if extra_args:
        s3.upload_fileobj(file_obj, settings.s3_lesson_bucket, object_key, ExtraArgs=extra_args)
    else:
        s3.upload_fileobj(file_obj, settings.s3_lesson_bucket, object_key)
