import asyncio  # Import asyncio for cooperative sleep and cancellation handling.
import logging  # Import logging for worker lifecycle diagnostics.

from app.core.config import settings  # Import settings for Temporal endpoint/task queue.

logger = logging.getLogger(__name__)  # Create module logger for worker startup/runtime events.


async def run_course_publishing_worker() -> None:  # Run Temporal worker loop for course publishing workflow.
    try:  # Guard import failures so API process can continue.
        from temporalio.client import Client  # Import Temporal client lazily.
        from temporalio.worker import Worker  # Import Temporal worker lazily.
        from app.activities.course_publishing import (  # Import registered activity callables.
            finalize_course_publication,  # Import finalizer activity.
            prepare_course_content,  # Import content preparation activity.
            validate_course_for_publishing,  # Import validation activity.
        )  # End grouped activity imports.
        from app.workflows.course_publishing import CoursePublishingWorkflow  # Import workflow definition class.
    except Exception:  # Catch missing SDK or broken imports.
        logger.exception("Temporal SDK unavailable; course publishing worker not started")  # Log worker start failure reason.
        while True:  # Keep coroutine alive to avoid crash loops in startup task.
            await asyncio.sleep(300)  # Sleep periodically while worker is unavailable.
    while True:  # Retry worker connect/run loop for transient Temporal outages.
        try:  # Guard connection/runtime failures with retry backoff.
            client = await Client.connect(settings.temporal_server_url)  # Connect worker client to Temporal frontend.
            worker = Worker(  # Construct Temporal worker bound to the course-publishing queue.
                client,  # Pass connected Temporal client.
                task_queue=settings.temporal_task_queue,  # Bind worker to configured task queue.
                workflows=[CoursePublishingWorkflow],  # Register course publishing workflow definition.
                activities=[  # Register course publishing activities.
                    validate_course_for_publishing,  # Register validation activity.
                    prepare_course_content,  # Register content preparation activity.
                    finalize_course_publication,  # Register finalizer activity.
                ],  # End activity registration list.
            )  # End worker construction.
            logger.info("Starting Temporal worker for task queue '%s'", settings.temporal_task_queue)  # Log worker start event.
            await worker.run()  # Run worker event loop until cancellation/shutdown.
            return  # Exit retry loop when worker.run returns normally.
        except asyncio.CancelledError:  # Re-raise cancellation so shutdown can stop worker quickly.
            raise  # Bubble cancellation up to caller.
        except Exception:  # Catch temporal-connect/runtime failures for retry.
            logger.exception("Temporal worker crashed; retrying in 5 seconds")  # Log crash and planned retry.
            await asyncio.sleep(5)  # Back off briefly before retrying worker start.
