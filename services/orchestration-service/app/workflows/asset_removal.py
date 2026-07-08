from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from app.activities.asset_removal import publish_content_chunks_removed_event

_STD_RETRY = RetryPolicy(
    initial_interval=timedelta(seconds=2),
    backoff_coefficient=2.0,
    maximum_interval=timedelta(minutes=5),
    maximum_attempts=5,
)


@workflow.defn
class AssetRemovalWorkflow:
    @workflow.run
    async def run(self, params: dict) -> dict:
        await workflow.execute_activity(
            publish_content_chunks_removed_event,
            args=[params],
            start_to_close_timeout=timedelta(minutes=2),
            retry_policy=_STD_RETRY,
        )
        return {"ok": True, "lesson_id": params["lesson_id"], "asset_ids": params["asset_ids"]}
