import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    mongodb_url: str = os.getenv("MONGODB_URL", "mongodb://mongo:27017")
    mongodb_database: str = os.getenv("MONGODB_DATABASE", "smartcourse_notifications")
    kafka_bootstrap_servers: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:29092")
    kafka_notification_group_id: str = os.getenv(
        "KAFKA_NOTIFICATION_GROUP_ID", "notification-service"
    )
    # Celery / RabbitMQ
    celery_broker_url: str = os.getenv(
        "CELERY_BROKER_URL", "amqp://guest:guest@rabbitmq:5672//"
    )
    # SMTP (fake-smtp in dev, real provider in prod)
    smtp_host: str = os.getenv("SMTP_HOST", "fake-smtp")
    smtp_port: int = int(os.getenv("SMTP_PORT", "1025"))
    smtp_from: str = os.getenv("SMTP_FROM", "noreply@smartcourse.local")


settings = Settings()
