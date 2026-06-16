# CourseCompletionWorkflow has been removed.
# Certificate generation is a single Celery task; progress-service dispatches it
# directly to RabbitMQ without a Temporal workflow layer.
