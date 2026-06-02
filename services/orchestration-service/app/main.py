from smartcourse_shared.telemetry import setup_logging, setup_tracing, start_metrics_server

setup_logging("orchestration-service")
setup_tracing("orchestration-service")

import asyncio  # noqa: E402
import logging  # noqa: E402
import os  # noqa: E402

from app.core.config import settings  # noqa: E402

logger = logging.getLogger(__name__)

_METRICS_PORT = int(os.getenv("METRICS_PORT", "9093"))
start_metrics_server(_METRICS_PORT)


async def run_worker() -> None:
    try:
        from temporalio.client import Client
        from temporalio.contrib.opentelemetry import TracingInterceptor
        from temporalio.worker import Worker

        from app.activities.background_jobs import (
            get_course_instructor_id,
            trigger_generate_certificate_task,
            trigger_process_course_content_task,
            trigger_send_notification_task,
            trigger_upload_asset_to_s3_task,
        )
        from app.activities.course_publishing import (
            finalize_course_publication,
            prepare_course_content,
            validate_course_for_publishing,
        )
        from app.workflows.course_completion import CourseCompletionWorkflow
        from app.workflows.course_publishing import CoursePublishingWorkflow
    except Exception:
        logger.exception("Failed to import Temporal SDK or workflow/activity modules")
        while True:
            await asyncio.sleep(300)

    while True:
        try:
            client = await Client.connect(
                settings.temporal_server_url,
                interceptors=[TracingInterceptor()],
            )
            worker = Worker(
                client,
                task_queue=settings.temporal_task_queue,
                workflows=[CoursePublishingWorkflow, CourseCompletionWorkflow],
                activities=[
                    validate_course_for_publishing,
                    prepare_course_content,
                    finalize_course_publication,
                    trigger_process_course_content_task,
                    trigger_upload_asset_to_s3_task,
                    trigger_send_notification_task,
                    trigger_generate_certificate_task,
                    get_course_instructor_id,
                ],
            )
            logger.info("Temporal worker started on task queue '%s'", settings.temporal_task_queue)
            await worker.run()
            return
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Temporal worker crashed; retrying in 5 seconds")
            await asyncio.sleep(5)


if __name__ == "__main__":
    asyncio.run(run_worker())
