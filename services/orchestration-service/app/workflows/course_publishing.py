from datetime import timedelta

from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from app.activities.background_jobs import (
        trigger_process_course_content_task,
        trigger_upload_asset_to_s3_task,
    )
    from app.activities.course_publishing import (
        finalize_course_publication,
        prepare_course_content,
        validate_course_for_publishing,
    )


@workflow.defn
class CoursePublishingWorkflow:
    @workflow.run
    async def run(
        self,
        course_id: str,
        actor_user_id: str,
        workflow_id: str,
    ) -> dict:
        validation_result = await workflow.execute_activity(
            validate_course_for_publishing,
            args=[course_id, actor_user_id, workflow_id],
            start_to_close_timeout=timedelta(minutes=2),
        )
        if not validation_result.get("ok", False):
            reason = validation_result.get("reason") or "Publishing validation failed"
            await workflow.execute_activity(
                finalize_course_publication,
                args=[course_id, workflow_id, False, reason],
                start_to_close_timeout=timedelta(minutes=2),
            )
            return {"ok": False, "reason": reason}

        try:
            preparation_result = await workflow.execute_activity(
                prepare_course_content,
                args=[course_id],
                start_to_close_timeout=timedelta(minutes=5),
            )
            content_version_id = preparation_result.get("content_version_id")

            # Both tasks receive content_version_id directly — they load their own
            # data from the DB. Neither blocks waiting for the other's result.
            await workflow.execute_activity(
                trigger_process_course_content_task,
                args=[course_id, content_version_id],
                start_to_close_timeout=timedelta(seconds=30),
            )
            await workflow.execute_activity(
                trigger_upload_asset_to_s3_task,
                args=[course_id, content_version_id],
                start_to_close_timeout=timedelta(seconds=30),
            )
        except Exception as exc:
            await workflow.execute_activity(
                finalize_course_publication,
                args=[course_id, workflow_id, False, f"prepare_course_content failed: {exc}"],
                start_to_close_timeout=timedelta(minutes=2),
            )
            return {"ok": False, "reason": f"prepare_course_content failed: {exc}"}

        await workflow.execute_activity(
            finalize_course_publication,
            args=[course_id, workflow_id, True, None],
            start_to_close_timeout=timedelta(minutes=2),
        )
        return {
            "ok": True,
            "content_version_id": preparation_result.get("content_version_id"),
            "version_number": preparation_result.get("version_number"),
        }
