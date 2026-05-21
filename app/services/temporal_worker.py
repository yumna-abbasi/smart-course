import asyncio  # Import asyncio for retry backoff and cancellation handling.
import logging  # Import logging for worker lifecycle diagnostics.

from app.core.config import settings  # Import app settings for Temporal endpoint and task queue.

logger = logging.getLogger(__name__)  # Create module logger for startup and runtime logs.


async def run_course_publishing_worker() -> None:  # Define long-running coroutine that hosts Temporal worker execution.
    try:  # Guard import failures so API can still start if Temporal SDK is unavailable.
        from temporalio.client import Client  # Import Temporal client lazily.
        from temporalio.worker import Worker  # Import Temporal worker lazily.

        from app.activities.background_jobs import (  # Import Celery-dispatch activities registered on this worker.
            get_course_instructor_id,  # Import activity that resolves instructor id from course.
            trigger_generate_certificate_task,  # Import activity that dispatches certificate generation task.
            trigger_process_course_content_task,  # Import activity that dispatches content processing task.
            trigger_send_notification_task,  # Import activity that dispatches notification task.
            trigger_upload_asset_to_s3_task,  # Import activity that dispatches S3 upload task.
        )  # End background job activity imports.
        from app.activities.course_publishing import (  # Import core publishing activities registered on this worker.
            finalize_course_publication,  # Import activity that finalizes course publish status.
            prepare_course_content,  # Import activity that prepares publishable course content snapshot.
            validate_course_for_publishing,  # Import activity that validates publish preconditions.
        )  # End publishing activity imports.
        from app.workflows.course_completion import CourseCompletionWorkflow  # Import completion workflow definition.
        from app.workflows.course_publishing import CoursePublishingWorkflow  # Import publishing workflow definition.
    except Exception:  # Catch missing SDK or broken import errors.
        logger.exception("Temporal SDK unavailable; course publishing worker not started")  # Log startup failure details.
        while True:  # Keep coroutine alive to prevent tight crash loops in startup task.
            await asyncio.sleep(300)  # Sleep while waiting for next process restart/deploy.

    while True:  # Retry worker connection/run loop for transient outages.
        try:  # Catch connection/runtime failures and retry with backoff.
            client = await Client.connect(settings.temporal_server_url)  # Connect Temporal client to configured frontend.
            worker = Worker(  # Build Temporal worker instance bound to configured queue.
                client,  # Pass connected Temporal client instance.
                task_queue=settings.temporal_task_queue,  # Bind worker to configured task queue name.
                workflows=[CoursePublishingWorkflow, CourseCompletionWorkflow],  # Register workflow definitions handled by this worker.
                activities=[  # Register activity callables handled by this worker.
                    validate_course_for_publishing,  # Register publishing validation activity.
                    prepare_course_content,  # Register content preparation activity.
                    finalize_course_publication,  # Register publish finalization activity.
                    trigger_process_course_content_task,  # Register Celery content-processing dispatch activity.
                    trigger_upload_asset_to_s3_task,  # Register Celery S3 upload dispatch activity.
                    trigger_send_notification_task,  # Register Celery notification dispatch activity.
                    trigger_generate_certificate_task,  # Register Celery certificate dispatch activity.
                    get_course_instructor_id,  # Register instructor lookup activity.
                ],  # End activity registration list.
            )  # Finish worker construction.
            logger.info("Starting Temporal worker for task queue '%s'", settings.temporal_task_queue)  # Log successful worker startup.
            await worker.run()  # Start worker polling loop until cancellation/shutdown.
            return  # Exit retry loop if worker exits cleanly.
        except asyncio.CancelledError:  # Preserve cancellation semantics during shutdown.
            raise  # Re-raise cancellation so app shutdown can proceed promptly.
        except Exception:  # Handle all other worker runtime failures.
            logger.exception("Temporal worker crashed; retrying in 5 seconds")  # Log crash details for observability.
            await asyncio.sleep(5)  # Back off briefly before reconnecting/restarting worker.
