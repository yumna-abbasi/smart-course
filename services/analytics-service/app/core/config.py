import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv(
        "DATABASE_URL", "postgresql://smartcourse:smartcourse@postgres-analytics:5432/analytics_db"
    )
    jwt_secret_key: str = os.getenv("JWT_SECRET_KEY", "change-me-in-env")
    kafka_bootstrap_servers: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
    kafka_analytics_group_id: str = os.getenv("KAFKA_ANALYTICS_GROUP_ID", "analytics-service")
    redis_url: str = os.getenv("REDIS_URL", "redis://redis:6379/3")


settings = Settings()
