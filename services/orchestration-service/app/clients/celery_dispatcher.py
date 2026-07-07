import asyncio

from celery.result import AsyncResult
from temporalio import activity

from app.worker.celery_app import celery_app

_POLL_INTERVAL_SECONDS = 5


def dispatch_celery_task(task_name: str, *, kwargs: dict) -> str:
    """Publish a task to RabbitMQ and return the task ID immediately (fire-and-forget).

    send_task() is a thin non-blocking AMQP publish — it does not wait for the
    Celery worker to execute or finish. The caller gets back a task ID that can
    be used for status queries but is not required.
    """
    result = celery_app.send_task(task_name, kwargs=kwargs)
    return result.id


async def poll_celery_task(task_id: str) -> dict:
    """Poll a Celery AsyncResult, heartbeating every poll interval until the task finishes.

    Heartbeat payload is the task_id so that, if Temporal retries the activity,
    the new attempt recovers the already-dispatched task instead of re-dispatching.
    """
    result_obj = AsyncResult(task_id, app=celery_app)
    loop = asyncio.get_running_loop()

    while True:
        is_ready: bool = await loop.run_in_executor(None, result_obj.ready)
        if is_ready:
            break
        activity.heartbeat(task_id)
        await asyncio.sleep(_POLL_INTERVAL_SECONDS)

    activity.heartbeat(task_id)  # final heartbeat before returning

    if result_obj.failed():
        raise RuntimeError(f"Celery task {task_id} failed: {result_obj.result}")

    raw = result_obj.result
    return raw if isinstance(raw, dict) else {"task_id": task_id}
