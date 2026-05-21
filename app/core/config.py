from dataclasses import dataclass
import os


@dataclass(frozen=True)
class Settings:
    # Application name used for logs and diagnostics.
    app_name: str = os.getenv("APP_NAME", "smartcourse")
    # Environment name such as development/staging/production.
    app_env: str = os.getenv("APP_ENV", "development")
    # MinIO/S3 endpoint URL used by boto3.
    s3_endpoint_url: str = os.getenv("S3_ENDPOINT_URL", "http://minio:9000")
    # Access key used to authenticate against MinIO/S3.
    s3_access_key_id: str = os.getenv("S3_ACCESS_KEY_ID", "minioadmin")
    # Secret key used to authenticate against MinIO/S3.
    s3_secret_access_key: str = os.getenv("S3_SECRET_ACCESS_KEY", "minioadmin")
    # AWS region value required by S3 SDKs; arbitrary for local MinIO.
    s3_region: str = os.getenv("S3_REGION", "us-east-1")
    # Default bucket used to store lesson content files.
    s3_lesson_bucket: str = os.getenv("S3_LESSON_BUCKET", "lesson-content")
    # Secret used to sign and verify JWT access tokens.
    jwt_secret_key: str = os.getenv("JWT_SECRET_KEY", "change-me-in-env")
    # Access token lifetime in minutes.
    jwt_access_token_expire_minutes: int = int(os.getenv("JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "120"))
    # Temporal frontend address used by workflow client/worker.
    temporal_server_url: str = os.getenv("TEMPORAL_SERVER_URL", "temporal:7233")  # Read Temporal endpoint from environment.
    # Temporal task queue name used by course-publishing workers.
    temporal_task_queue: str = os.getenv("TEMPORAL_TASK_QUEUE", "course-publishing")  # Read Temporal task queue from environment.
    # Kafka bootstrap servers list used by producer/consumers.
    kafka_bootstrap_servers: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
    # Kafka consumer group id for analytics service.
    kafka_analytics_group_id: str = os.getenv("KAFKA_ANALYTICS_GROUP_ID", "smartcourse-analytics")
    # Kafka consumer group id for notification service.
    kafka_notification_group_id: str = os.getenv("KAFKA_NOTIFICATION_GROUP_ID", "smartcourse-notifications")
    # RabbitMQ broker URL used by Celery producer and workers.
    celery_broker_url: str = os.getenv("CELERY_BROKER_URL", "amqp://guest:guest@rabbitmq:5672//")
    # Result backend used for waiting on Celery task completion.
    celery_result_backend: str = os.getenv("CELERY_RESULT_BACKEND", "rpc://")
    # Default timeout (seconds) for Celery task completion waits from Temporal activities.
    celery_task_timeout_seconds: int = int(os.getenv("CELERY_TASK_TIMEOUT_SECONDS", "300"))


settings = Settings()
