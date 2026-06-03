from datetime import timedelta

from temporalio import workflow

with workflow.unsafe.imports_passed_through():
    from app.activities.background_jobs import trigger_generate_certificate_task


@workflow.defn
class CourseCompletionWorkflow:
    @workflow.run
    async def run(
        self,
        enrollment_id: str,
        user_id: str,
        course_id: str,
    ) -> dict:
        certificate_result = await workflow.execute_activity(
            trigger_generate_certificate_task,
            args=[enrollment_id, user_id, course_id],
            start_to_close_timeout=timedelta(minutes=5),
        )
        return {"ok": True, "certificate": certificate_result}
