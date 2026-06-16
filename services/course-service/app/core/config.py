import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv(
        "DATABASE_URL", "postgresql://smartcourse:smartcourse@postgres-courses:5432/courses_db"
    )
    jwt_secret_key: str = os.getenv("JWT_SECRET_KEY", "change-me-in-env")
    temporal_server_url: str = os.getenv("TEMPORAL_SERVER_URL", "temporal:7233")
    temporal_task_queue: str = os.getenv("TEMPORAL_TASK_QUEUE", "course-publishing")
    s3_endpoint_url: str = os.getenv("S3_ENDPOINT_URL", "http://minio:9000")
    s3_access_key_id: str = os.getenv("S3_ACCESS_KEY_ID", "minioadmin")
    s3_secret_access_key: str = os.getenv("S3_SECRET_ACCESS_KEY", "minioadmin")
    s3_region: str = os.getenv("S3_REGION", "us-east-1")
    s3_lesson_bucket: str = os.getenv("S3_LESSON_BUCKET", "lesson-content")
    redis_url: str = os.getenv("REDIS_URL", "redis://redis:6379/0")


settings = Settings()
