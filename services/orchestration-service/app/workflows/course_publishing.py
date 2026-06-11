from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError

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

# Standard retry policy for all activities: exponential backoff, up to 5 attempts.
_STD_RETRY = RetryPolicy(
    initial_interval=timedelta(seconds=2),
    backoff_coefficient=2.0,
    maximum_interval=timedelta(minutes=5),
    maximum_attempts=5,
)

# Validation retry policy: retries transient HTTP failures but not business-rule
# failures raised by the activity as ApplicationError(type="CourseValidationError").
_VALIDATION_RETRY = RetryPolicy(
    initial_interval=timedelta(seconds=1),
    backoff_coefficient=2.0,
    maximum_interval=timedelta(minutes=1),
    maximum_attempts=5,
    non_retryable_error_types=["CourseValidationError"],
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
        # ── Step 1: Validate ──────────────────────────────────────────────────
        # ApplicationError(type="CourseValidationError") from the activity is
        # non-retryable and surfaces here as ActivityError.cause.
        try:
            await workflow.execute_activity(
                validate_course_for_publishing,
                args=[course_id, actor_user_id],
                start_to_close_timeout=timedelta(minutes=2),
                retry_policy=_VALIDATION_RETRY,
            )
        except ActivityError as exc:
            reason = str(exc.cause) if exc.cause else "Validation failed"
            await workflow.execute_activity(
                finalize_course_publication,
                args=[course_id, False, reason],
                start_to_close_timeout=timedelta(minutes=2),
                retry_policy=_STD_RETRY,
            )
            return {"ok": False, "reason": reason}

        # ── Steps 2–5: Prepare → Process → Upload → Finalize ─────────────────
        # Any failure triggers compensation: finalize_course_publication(ok=False)
        # undoes the partial publication state in the course-service.
        try:
            preparation_result = await workflow.execute_activity(
                prepare_course_content,
                args=[course_id],
                start_to_close_timeout=timedelta(minutes=5),
                retry_policy=_STD_RETRY,
            )
            content_version_id = preparation_result.get("content_version_id")

            # Long activities: heartbeat_timeout ensures Temporal detects a stalled
            # worker within 30 s. The activities poll Celery and heartbeat the task_id
            # so retries can resume monitoring the already-dispatched task.
            await workflow.execute_activity(
                trigger_process_course_content_task,
                args=[course_id, content_version_id],
                start_to_close_timeout=timedelta(minutes=30),
                heartbeat_timeout=timedelta(seconds=30),
                retry_policy=_STD_RETRY,
            )
            await workflow.execute_activity(
                trigger_upload_asset_to_s3_task,
                args=[course_id, content_version_id],
                start_to_close_timeout=timedelta(minutes=30),
                heartbeat_timeout=timedelta(seconds=30),
                retry_policy=_STD_RETRY,
            )

            await workflow.execute_activity(
                finalize_course_publication,
                args=[course_id, True, None],
                start_to_close_timeout=timedelta(minutes=2),
                retry_policy=_STD_RETRY,
            )
            return {
                "ok": True,
                "content_version_id": preparation_result.get("content_version_id"),
                "version_number": preparation_result.get("version_number"),
            }

        except Exception as exc:
            reason = f"Publishing pipeline failed: {exc}"
            # Compensation: mark the publication as failed so the course-service
            # rolls back any partial state (snapshot, status transitions).
            await workflow.execute_activity(
                finalize_course_publication,
                args=[course_id, False, reason],
                start_to_close_timeout=timedelta(minutes=2),
                retry_policy=_STD_RETRY,
            )
            return {"ok": False, "reason": reason}
