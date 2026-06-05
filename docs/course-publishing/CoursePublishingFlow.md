# Course Publishing Workflow

## Pre-publish (draft state)

- Instructor authenticates and receives a JWT
- Instructor creates a course, adds modules, and adds lessons with content files
- Course Service persists each of these to `courses_db` at the time of each API call
- Lesson content files are uploaded to S3 at the time of the lesson API call
- Course remains in `draft` status throughout

## Publish triggered

- Instructor calls `POST /courses/{id}/publish`
- Course Service sets `status = 'publishing'` in `courses_db`
- Course Service calls Orchestration Service to start `CoursePublishingWorkflow` in Temporal
- Course Service immediately returns `202 Accepted` + `workflow_id` to the instructor

## Temporal worker activities

- Adds a `publishing_job` in `courses_db`
- Validates course has modules, lessons, and content files
- Validates the instructor ID exists and is valid
- Reads `courses_db` directly (no HTTP) to build a full course snapshot — course, modules, lessons, and file keys
- Celery tasks:
  - Dispatches a Celery task via RabbitMQ to the Content Processing Worker — chunks content, generates embeddings, writes to Vector Store, uploads content summary to S3
  - Dispatches a Celery task via RabbitMQ to the S3 Upload Worker — uploads processed assets to S3 and updates file references in `courses_db`
- Sets `status = 'published'` and `published_at = now()` in `courses_db`
- Emits `course.published` event to Kafka

## Notification

- Notification Service consumes `course.published` from Kafka
- Fetches instructor email from User Service via HTTP
- Sends confirmation email to the instructor