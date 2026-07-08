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


async def start_asset_reprocessing_workflow(
    *,
    course_id: UUID,
    lesson_id: UUID,
    module_id: UUID,
    asset_id: UUID,
    s3_bucket: str,
    s3_key: str,
    mime_type: str | None,
    workflow_id: str,
) -> None:
    client = await get_client()
    await client.start_workflow(
        "AssetReprocessingWorkflow",
        args=[{
            "course_id": str(course_id),
            "lesson_id": str(lesson_id),
            "module_id": str(module_id),
            "asset_id": str(asset_id),
            "s3_bucket": s3_bucket,
            "s3_key": s3_key,
            "mime_type": mime_type,
        }],
        id=workflow_id,
        task_queue=settings.temporal_task_queue,
    )


async def start_asset_removal_workflow(
    *,
    course_id: UUID,
    lesson_id: UUID,
    module_id: UUID,
    asset_ids: list[UUID],
    workflow_id: str,
) -> None:
    client = await get_client()
    await client.start_workflow(
        "AssetRemovalWorkflow",
        args=[{
            "course_id": str(course_id),
            "lesson_id": str(lesson_id),
            "module_id": str(module_id),
            "asset_ids": [str(a) for a in asset_ids],
        }],
        id=workflow_id,
        task_queue=settings.temporal_task_queue,
    )
