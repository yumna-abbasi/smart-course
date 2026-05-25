import asyncio

from app.core.config import settings
from app.worker.celery_app import celery_app


async def dispatch_celery_task(
    task_name: str,
    *,
    kwargs: dict,
    timeout: int | None = None,
):
    result = celery_app.send_task(task_name, kwargs=kwargs)
    wait_timeout = timeout if timeout is not None else settings.celery_task_timeout_seconds
    return await asyncio.to_thread(result.get, timeout=wait_timeout)
