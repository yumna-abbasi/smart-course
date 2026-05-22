from celery import Celery  # Import Celery application class for task queue configuration.

from app.core.config import settings  # Import settings for broker/backend URLs.


celery_app = Celery(  # Instantiate project Celery app.
    "smartcourse",  # Set logical app name.
    broker=settings.celery_broker_url,  # Configure RabbitMQ broker URL.
    backend=settings.celery_result_backend,  # Configure task result backend URL.
    include=["app.worker.tasks"],  # Auto-import task module so workers register tasks.
)  # End Celery app construction.
celery_app.conf.update(  # Apply additional Celery runtime settings.
    task_serializer="json",  # Serialize outbound task payloads as JSON.
    result_serializer="json",  # Serialize task results as JSON.
    accept_content=["json"],  # Restrict accepted content types to JSON.
    timezone="UTC",  # Normalize Celery scheduling timezone to UTC.
    enable_utc=True,  # Enable UTC-aware scheduling behavior.
    task_track_started=True,  # Emit task-started state transitions for observability.
)  # End Celery app config update.

# Alias expected by common Celery CLI defaults when using `-A module`.
celery = celery_app  # Expose conventional module-level Celery app alias.
