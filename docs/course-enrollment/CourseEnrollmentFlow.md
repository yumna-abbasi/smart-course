# Course Enrollment Workflow

## Student enrollment

- Student calls the enrollment API — `POST /enrollments`
- Enrollment Service validates the request:
  - Course has not hit its enrollment limit
  - Student is not already enrolled in this course
- Enrollment record is persisted to `enrollments_db`
- Enrollment record is also written to Redis cache for fast future lookups
- `201 Created` is returned to the student

## Event fan-out

- Enrollment Service publishes `EnrollmentCreated` event to Kafka
- Three services consume this event independently and in parallel:

### Notification Service

- Consumes `EnrollmentCreated` from Kafka
- Makes an internal HTTP call to User Service to fetch the student's email address
- Dispatches a Celery task via RabbitMQ to send the enrollment confirmation email to the student
- Celery Notification Worker executes the task and sends the email

### Progress Service

- Consumes `EnrollmentCreated` from Kafka
- Creates a fresh progress record for the student in `progress_db` — 0% completion, no lessons visited

### Analytics Service

- Consumes `EnrollmentCreated` from Kafka
- Updates analytics metrics in `analytics_db` — increments enrollment count, updates course popularity, records enrollment timestamp