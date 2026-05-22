from datetime import timedelta  # Import timedelta for Temporal activity timeout configuration.

from temporalio import workflow  # Import Temporal workflow decorator/runtime APIs.

with workflow.unsafe.imports_passed_through():  # Allow workflow module to reference activity imports via passthrough.
    from app.activities.background_jobs import (  # Import activity wrappers used by completion workflow.
        trigger_generate_certificate_task,  # Import activity that dispatches certificate generation task.
        trigger_send_notification_task,  # Import activity that dispatches completion notification task.
    )  # End grouped activity imports.


@workflow.defn  # Register class as Temporal workflow definition.
class CourseCompletionWorkflow:  # Define workflow that handles post-course-completion side effects.
    @workflow.run  # Mark method as workflow execution entry point.
    async def run(  # Execute completion side effects for a finished enrollment.
        self,  # Receive workflow instance.
        enrollment_id: str,  # Receive enrollment id argument.
        user_id: str,  # Receive learner user id argument.
        course_id: str,  # Receive course id argument.
    ) -> dict:  # Return result payload describing completion side-effect outputs.
        certificate_result = await workflow.execute_activity(  # Dispatch certificate generation via activity.
            trigger_generate_certificate_task,  # Call activity that enqueues certificate Celery task.
            args=[enrollment_id, user_id, course_id],  # Pass certificate task arguments in SDK-compatible args list.
            start_to_close_timeout=timedelta(minutes=5),  # Set certificate activity timeout window.
        )  # End certificate activity execution.
        await workflow.execute_activity(  # Dispatch learner completion notification via activity.
            trigger_send_notification_task,  # Call activity that enqueues notification Celery task.
            args=[  # Build notification activity argument list.
                user_id,  # Pass recipient user id.
                "course.completed",  # Pass completion event name.
                {  # Build notification context payload.
                    "enrollment_id": enrollment_id,  # Include enrollment id context.
                    "course_id": course_id,  # Include course id context.
                    "certificate_id": certificate_result.get("certificate_id"),  # Include generated certificate id when available.
                    "certificate_number": certificate_result.get("certificate_number"),  # Include generated certificate number when available.
                },  # End notification context payload.
                "course.completed",  # Pass template name override.
            ],  # End notification args list.
            start_to_close_timeout=timedelta(minutes=5),  # Set notification activity timeout window.
        )  # End notification activity execution.
        return {"ok": True, "certificate": certificate_result}  # Return success payload with certificate metadata.
