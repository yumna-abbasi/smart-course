import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv(
        "DATABASE_URL", "postgresql://smartcourse:smartcourse@postgres-progress:5432/progress_db"
    )
    jwt_secret_key: str = os.getenv("JWT_SECRET_KEY", "change-me-in-env")
    enrollment_service_url: str = os.getenv("ENROLLMENT_SERVICE_URL", "http://enrollment-service:8003")
    user_service_url: str = os.getenv("USER_SERVICE_URL", "http://user-service:8001")
    celery_broker_url: str = os.getenv("CELERY_BROKER_URL", "amqp://smartcourse:smartcourse@rabbitmq:5672//")
    kafka_bootstrap_servers: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
    kafka_progress_group_id: str = os.getenv("KAFKA_PROGRESS_GROUP_ID", "progress-service")
    redis_url: str = os.getenv("REDIS_URL", "redis://redis:6379/2")


settings = Settings()
