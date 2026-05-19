from datetime import timedelta  # Import timedelta for activity timeout configuration.

from temporalio import workflow  # Import Temporal workflow decorator/runtime APIs.

with workflow.unsafe.imports_passed_through():  # Allow workflow module to reference non-deterministic imports through activities.
    from app.activities.course_publishing import (  # Import activity call targets used by this workflow.
        finalize_course_publication,  # Import finalizer activity to persist terminal state.
        prepare_course_content,  # Import content preparation activity.
        validate_course_for_publishing,  # Import validation activity.
    )  # End grouped activity imports.


@workflow.defn  # Register class as a Temporal workflow definition.
class CoursePublishingWorkflow:  # Define course publishing orchestration workflow.
    @workflow.run  # Mark method as Temporal workflow run entry point.
    async def run(  # Execute validation, preparation, and finalization steps.
        self,  # Receive workflow instance.
        course_id: str,  # Receive course id as serialized workflow argument.
        actor_user_id: str,  # Receive actor user id as serialized workflow argument.
        workflow_id: str,  # Receive workflow id for publishing job correlation.
    ) -> dict:  # Return final execution result metadata.
        validation_result = await workflow.execute_activity(  # Run validation activity with timeout.
            validate_course_for_publishing,  # Call validation activity.
            args=[course_id, actor_user_id, workflow_id],  # Pass validation activity arguments using SDK-compatible args list.
            start_to_close_timeout=timedelta(minutes=2),  # Set validation timeout.
        )  # End validation activity invocation.
        if not validation_result.get("ok", False):  # Branch to failure path when validation reports failure.
            reason = validation_result.get("reason") or "Publishing validation failed"  # Resolve failure reason text.
            await workflow.execute_activity(  # Persist failed terminal state through finalize activity.
                finalize_course_publication,  # Call finalizer activity.
                args=[course_id, workflow_id, False, reason],  # Pass finalizer failure arguments using SDK-compatible args list.
                start_to_close_timeout=timedelta(minutes=2),  # Set finalizer timeout.
            )  # End failure finalizer invocation.
            return {"ok": False, "reason": reason}  # Return failure result payload.
        try:  # Guard preparation/finalization so failures still transition course to failed status.
            preparation_result = await workflow.execute_activity(  # Run content preparation activity after successful validation.
                prepare_course_content,  # Call content preparation activity.
                args=[course_id],  # Pass preparation activity argument using SDK-compatible args list.
                start_to_close_timeout=timedelta(minutes=5),  # Set preparation timeout.
            )  # End preparation activity invocation.
        except Exception as exc:  # Catch preparation failures to finalize failed state.
            await workflow.execute_activity(  # Persist failed terminal state when preparation crashes.
                finalize_course_publication,  # Call finalizer activity.
                args=[course_id, workflow_id, False, f"prepare_course_content failed: {exc}"],  # Pass preparation-failure finalizer args using SDK-compatible args list.
                start_to_close_timeout=timedelta(minutes=2),  # Set finalizer timeout.
            )  # End failure finalizer invocation.
            return {"ok": False, "reason": f"prepare_course_content failed: {exc}"}  # Return preparation failure payload.
        await workflow.execute_activity(  # Persist success terminal state through finalize activity.
            finalize_course_publication,  # Call finalizer activity.
            args=[course_id, workflow_id, True, None],  # Pass finalizer success arguments using SDK-compatible args list.
            start_to_close_timeout=timedelta(minutes=2),  # Set finalizer timeout.
        )  # End success finalizer invocation.
        return {  # Return success result payload.
            "ok": True,  # Report successful workflow completion.
            "content_version_id": preparation_result.get("content_version_id"),  # Surface created content version id.
            "version_number": preparation_result.get("version_number"),  # Surface created content version number.
        }  # End success payload.
