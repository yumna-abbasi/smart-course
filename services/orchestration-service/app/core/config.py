import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv(
        "DATABASE_URL", "postgresql://smartcourse:smartcourse@postgres-courses:5432/courses_db"
    )
    temporal_server_url: str = os.getenv("TEMPORAL_SERVER_URL", "temporal:7233")
    temporal_task_queue: str = os.getenv("TEMPORAL_TASK_QUEUE", "course-publishing")
    kafka_bootstrap_servers: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
    celery_broker_url: str = os.getenv("CELERY_BROKER_URL", "amqp://guest:guest@rabbitmq:5672//")
    celery_result_backend: str = os.getenv("CELERY_RESULT_BACKEND", "rpc://")
    celery_task_timeout_seconds: int = int(os.getenv("CELERY_TASK_TIMEOUT_SECONDS", "300"))
    s3_lesson_bucket: str = os.getenv("S3_LESSON_BUCKET", "lesson-content")
    s3_endpoint_url: str = os.getenv("S3_ENDPOINT_URL", "http://minio:9000")
    s3_access_key_id: str = os.getenv("S3_ACCESS_KEY_ID", "minioadmin")
    s3_secret_access_key: str = os.getenv("S3_SECRET_ACCESS_KEY", "minioadmin")
    s3_region: str = os.getenv("S3_REGION", "us-east-1")
    user_service_url: str = os.getenv("USER_SERVICE_URL", "http://user-service:8001")
    progress_service_url: str = os.getenv("PROGRESS_SERVICE_URL", "http://progress-service:8004")


settings = Settings()
