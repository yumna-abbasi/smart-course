import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv(
        "DATABASE_URL", "postgresql://smartcourse:smartcourse@postgres-enrollments:5432/enrollments_db"
    )
    jwt_secret_key: str = os.getenv("JWT_SECRET_KEY", "change-me-in-env")
    course_service_url: str = os.getenv("COURSE_SERVICE_URL", "http://course-service:8002")
    user_service_url: str = os.getenv("USER_SERVICE_URL", "http://user-service:8001")
    kafka_bootstrap_servers: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
    redis_url: str = os.getenv("REDIS_URL", "redis://redis:6379/1")


settings = Settings()
