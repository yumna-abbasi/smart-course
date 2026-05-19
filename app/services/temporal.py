from uuid import UUID  # Import UUID typing for workflow starter arguments.

from app.core.config import settings  # Import settings for Temporal connection values.


async def start_course_publishing_workflow(  # Define helper to start the course publishing workflow.
    course_id: UUID,  # Accept target course id.
    instructor_id: UUID,  # Accept actor instructor/admin id for ownership validation.
    workflow_id: str,  # Accept caller-generated workflow id.
) -> None:  # Return nothing after Temporal accepts the start request.
    from temporalio.client import Client  # Import Temporal client lazily to avoid import-time hard dependency.

    from app.workflows.course_publishing import CoursePublishingWorkflow  # Import workflow class lazily.

    client = await Client.connect(settings.temporal_server_url)  # Connect to Temporal frontend endpoint.
    await client.start_workflow(  # Start asynchronous course publishing workflow execution.
        CoursePublishingWorkflow.run,  # Use workflow run method as Temporal entry point.
        args=[str(course_id), str(instructor_id), workflow_id],  # Pass workflow arguments using SDK-compatible args list form.
        id=workflow_id,  # Reuse workflow id as Temporal execution id.
        task_queue=settings.temporal_task_queue,  # Route workflow task to configured task queue.
    )  # Finish workflow start call.
