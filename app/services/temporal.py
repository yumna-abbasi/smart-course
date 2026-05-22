from uuid import UUID  # Import UUID typing for workflow starter function signatures.

from app.core.config import settings  # Import app settings for Temporal endpoint and task queue configuration.


async def start_course_publishing_workflow(  # Define helper to start course publishing workflow execution.
    course_id: UUID,  # Receive course id to publish.
    instructor_id: UUID,  # Receive actor user id initiating publish flow.
    workflow_id: str,  # Receive caller-provided workflow id for idempotent execution tracking.
) -> None:  # Return nothing once workflow start request is accepted.
    from temporalio.client import Client  # Import Temporal client lazily to avoid import-time hard dependency.

    from app.workflows.course_publishing import CoursePublishingWorkflow  # Import workflow definition lazily for startup.

    client = await Client.connect(settings.temporal_server_url)  # Connect Temporal client to configured server address.
    await client.start_workflow(  # Start asynchronous workflow execution in Temporal.
        CoursePublishingWorkflow.run,  # Use workflow run method as execution entry point.
        args=[str(course_id), str(instructor_id), workflow_id],  # Serialize workflow arguments in SDK-compatible args list.
        id=workflow_id,  # Use provided workflow id as Temporal workflow execution id.
        task_queue=settings.temporal_task_queue,  # Route execution to configured task queue.
    )  # End workflow start call.


async def start_course_completion_workflow(  # Define helper to start post-completion workflow execution.
    *,  # Require keyword-only arguments for clarity at call sites.
    enrollment_id: UUID,  # Receive enrollment id linked to completion event.
    user_id: UUID,  # Receive learner user id.
    course_id: UUID,  # Receive completed course id.
    workflow_id: str,  # Receive caller-generated unique workflow id.
) -> None:  # Return nothing once workflow start request is accepted.
    from temporalio.client import Client  # Import Temporal client lazily to avoid import-time hard dependency.

    from app.workflows.course_completion import CourseCompletionWorkflow  # Import completion workflow definition lazily.

    client = await Client.connect(settings.temporal_server_url)  # Connect Temporal client to configured server address.
    await client.start_workflow(  # Start asynchronous completion workflow execution.
        CourseCompletionWorkflow.run,  # Use completion workflow run method as entry point.
        args=[str(enrollment_id), str(user_id), str(course_id)],  # Serialize completion workflow arguments for transport.
        id=workflow_id,  # Use provided workflow id as Temporal workflow execution id.
        task_queue=settings.temporal_task_queue,  # Route execution to configured task queue.
    )  # End workflow start call.
