from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "smartcourse",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "app.worker.content_tasks",
        "app.worker.s3_tasks",
        "app.worker.cert_tasks",
    ],
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_routes={
        "process_course_content": {"queue": "orchestration.content"},
        "reprocess_asset": {"queue": "orchestration.content"},
        "upload_asset_to_s3": {"queue": "orchestration.s3"},
        "generate_certificate": {"queue": "orchestration.certificates"},
    },
)

celery = celery_app
