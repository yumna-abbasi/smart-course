from uuid import UUID

from temporalio.client import Client

from app.core.config import settings

_client: Client | None = None


async def get_client() -> Client:
    global _client
    if _client is None:
        _client = await Client.connect(settings.temporal_server_url)
    return _client


async def start_course_publishing_workflow(
    course_id: UUID,
    instructor_id: UUID,
    workflow_id: str,
) -> None:
    client = await get_client()
    await client.start_workflow(
        "CoursePublishingWorkflow",
        args=[str(course_id), str(instructor_id), workflow_id],
        id=workflow_id,
        task_queue=settings.temporal_task_queue,
    )


async def start_course_completion_workflow(
    *,
    enrollment_id: UUID,
    user_id: UUID,
    course_id: UUID,
    workflow_id: str,
) -> None:
    client = await get_client()
    await client.start_workflow(
        "CourseCompletionWorkflow",
        args=[str(enrollment_id), str(user_id), str(course_id)],
        id=workflow_id,
        task_queue=settings.temporal_task_queue,
    )
