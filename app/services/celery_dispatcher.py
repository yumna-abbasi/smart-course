import asyncio  # Import asyncio to offload blocking result waits to a worker thread.

from app.core.config import settings  # Import app settings for Celery timeout configuration.
from app.worker.celery_app import celery_app  # Import configured Celery app instance used to dispatch tasks.


async def dispatch_celery_task(  # Define shared helper that dispatches a Celery task and waits for completion.
    task_name: str,  # Receive Celery task name to execute.
    *,  # Enforce keyword-only args for optional dispatch parameters.
    kwargs: dict,  # Receive keyword arguments passed to the Celery task.
    timeout: int | None = None,  # Allow caller to override task wait timeout in seconds.
):  # Return task result payload from Celery backend.
    result = celery_app.send_task(task_name, kwargs=kwargs)  # Publish task message to broker and capture async result handle.
    wait_timeout = timeout if timeout is not None else settings.celery_task_timeout_seconds  # Resolve effective wait timeout.
    return await asyncio.to_thread(result.get, timeout=wait_timeout)  # Wait for result in background thread to avoid blocking event loop.
