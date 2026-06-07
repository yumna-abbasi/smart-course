from app.worker.celery_app import celery_app


def dispatch_celery_task(task_name: str, *, kwargs: dict) -> str:
    """Publish a task to RabbitMQ and return the task ID immediately (fire-and-forget).

    send_task() is a thin non-blocking AMQP publish — it does not wait for the
    Celery worker to execute or finish. The caller gets back a task ID that can
    be used for status queries but is not required.
    """
    result = celery_app.send_task(task_name, kwargs=kwargs)
    return result.id
