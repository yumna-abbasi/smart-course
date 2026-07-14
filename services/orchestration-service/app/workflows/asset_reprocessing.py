from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from app.activities.asset_reprocessing import (
        mark_asset_content_ready,
        publish_content_chunks_updated_event,
        trigger_reprocess_asset_task,
    )

_STD_RETRY = RetryPolicy(
    initial_interval=timedelta(seconds=2),
    backoff_coefficient=2.0,
    maximum_interval=timedelta(minutes=5),
    maximum_attempts=5,
)


@workflow.defn
class AssetReprocessingWorkflow:
    @workflow.run
    async def run(self, params: dict) -> dict:
        result = await workflow.execute_activity(
            trigger_reprocess_asset_task,
            args=[params],
            start_to_close_timeout=timedelta(minutes=15),
            heartbeat_timeout=timedelta(seconds=30),
            retry_policy=_STD_RETRY,
        )
        chunks_indexed = result.get("chunks_indexed", 0)

        await workflow.execute_activity(
            mark_asset_content_ready,
            args=[params["asset_id"]],
            start_to_close_timeout=timedelta(minutes=2),
            retry_policy=_STD_RETRY,
        )

        await workflow.execute_activity(
            publish_content_chunks_updated_event,
            args=[params, chunks_indexed],
            start_to_close_timeout=timedelta(minutes=2),
            retry_policy=_STD_RETRY,
        )

        return {"ok": True, "asset_id": params["asset_id"], "chunks_indexed": chunks_indexed}
