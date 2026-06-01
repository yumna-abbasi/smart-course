from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "notification-service",
    broker=settings.celery_broker_url,
    include=["app.tasks.email_tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    task_default_queue="notifications.email",
    # No result backend needed — fire-and-forget emails.
    task_ignore_result=True,
    worker_prefetch_multiplier=1,
)
