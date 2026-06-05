# Course Completion Workflow

## Student marks course complete

- Student calls `PUT /progress` via Swagger with `completion_percentage = 100` and `status = completed`
- Progress Service updates the progress record in `progress_db` with completion percentage and `completed_at = now()`
- Progress Service publishes `CourseCompleted` event to Kafka
- Success response returned to the student

## Event fan-out

- Two services consume `CourseCompleted` from Kafka independently and in parallel:

### Notification Service

- Consumes `CourseCompleted` from Kafka
- Makes an internal HTTP call to User Service to fetch the student's email address
- Dispatches a Celery task via RabbitMQ to the Notification Worker
- Celery Notification Worker sends course completion email to the student

### Analytics Service

- Consumes `CourseCompleted` from Kafka
- Updates `analytics_db` — increments completion count, updates completion rate, records time taken

## Certificate Generation

- Progress Service connects to Temporal and starts `CertificateGenWorkflow`
- Temporal Worker queues a certificate generation task in RabbitMQ
- Celery Cert Gen Worker picks up the task and generates the certificate PDF
- Cert Gen Worker uploads the certificate PDF to S3
- Certificate S3 URL is stored back in `progress_db`