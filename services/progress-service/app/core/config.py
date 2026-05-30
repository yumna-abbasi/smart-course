import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv(
        "DATABASE_URL", "postgresql://smartcourse:smartcourse@postgres-progress:5432/progress_db"
    )
    jwt_secret_key: str = os.getenv("JWT_SECRET_KEY", "change-me-in-env")
    enrollment_service_url: str = os.getenv("ENROLLMENT_SERVICE_URL", "http://enrollment-service:8003")
    temporal_server_url: str = os.getenv("TEMPORAL_SERVER_URL", "temporal:7233")
    temporal_task_queue: str = os.getenv("TEMPORAL_TASK_QUEUE", "course-publishing")
    kafka_bootstrap_servers: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")


settings = Settings()
