# SmartCourse — Monolith to Microservices Migration Plan

## Background

The SmartCourse backend was built as a modular monolith: a single FastAPI process with all
domains sharing one SQLAlchemy `Base`, one PostgreSQL database, one `pyproject.toml`, and one
`Dockerfile`. The Temporal workflow worker and Kafka producer are embedded in the same API
startup lifecycle. Analytics and notification run as standalone Kafka consumer scripts but still
live inside the same package.

The goal is to refactor this into a **monorepo of independent microservices**, where each service
has its own directory, `Dockerfile`, and dependency manifest, and can be deployed and scaled
independently.

---

## Target Architecture

```
smartcourse/                          ← monorepo root
├── services/
│   ├── user-service/                 ← /auth, /users, JWT issuance
│   ├── course-service/               ← /courses, /modules, /lessons + Temporal publishing worker
│   ├── enrollment-service/           ← /enrollments
│   ├── progress-service/             ← /progress + Temporal completion worker
│   ├── analytics-service/            ← /analytics + Kafka consumer
│   └── notification-service/         ← Kafka consumer only, no HTTP API
├── shared/                           ← internal pip-installable library
│   ├── smartcourse_shared/
│   │   ├── auth.py                   ← JWT verification shared by all services
│   │   └── events.py                 ← Kafka topic constants + event dataclasses
│   └── pyproject.toml
├── docker-compose.yml                ← orchestrates all services
├── docker-compose.infra.yml          ← infrastructure only (Postgres, Kafka, Redis, etc.)
└── Makefile                          ← convenience targets: up, down, build, logs, shell
```

Each service follows a consistent internal layout:

```
<service-name>/
├── app/
│   ├── main.py
│   ├── api/
│   ├── models/
│   ├── schemas/
│   ├── clients/       ← HTTP wrappers for calling other services
│   └── core/          ← config.py, database.py, auth.py
├── Dockerfile
├── pyproject.toml
└── .env.example
```

---

## Key Architectural Decisions

### 1. Authentication
Each service verifies JWTs independently using the shared secret. The `shared/` library exposes
a single `verify_token()` function. No API gateway is required at this stage.

### 2. Database Isolation
A single Postgres instance is used, but each service is assigned its own **PostgreSQL schema**
(`users`, `courses`, `enrollments`, `progress`, `analytics`, `notifications`). SQLAlchemy
supports this via `__table_args__ = {"schema": "<name>"}`. This provides data ownership
boundaries without the operational overhead of separate database instances. Splitting into
separate instances later requires only a connection-string change.

### 3. Cross-Service Foreign Key Removal
All SQLAlchemy foreign keys that cross service boundaries (e.g. `enrollment.course_id → Course.id`)
are converted to plain UUID columns with no FK constraint. Referential integrity is enforced at
the application layer via HTTP validation or accepted as eventual consistency through events.

### 4. Cross-Service Synchronous Communication
Three cases require HTTP calls between services:

| Caller | Target | Purpose |
|--------|--------|---------|
| enrollment-service | course-service | Verify course exists and is published |
| progress-service | enrollment-service | Verify student is enrolled |
| course-service | — | Trusts JWT `sub` claim for instructor ID — no call needed |

`httpx.AsyncClient` is used for all inter-service HTTP calls. Each service has a `clients/`
directory with typed wrappers.

### 5. Temporal Worker Placement
The `CoursePublishingWorkflow` worker lives inside **course-service**.  
The `CourseCompletionWorkflow` worker lives inside **progress-service**.  
Each service runs its own embedded Temporal worker on its own task queue. This is preferable to
a single shared `temporal-worker` container because the workflows are tightly coupled to their
domain's models and database.

### 6. Celery Workers
Celery tasks for content processing and S3 upload belong to **course-service**.  
Celery tasks for certificate generation belong to **progress-service**.  
Celery tasks for notification persistence belong to **notification-service**.  
Each is run as a separate container using the same service image with a different `CMD` argument.

---

## Service Port Map

| Service | Port |
|---------|------|
| user-service | 8001 |
| course-service | 8002 |
| enrollment-service | 8003 |
| progress-service | 8004 |
| analytics-service | 8005 |
| notification-service | — (no HTTP API) |

---

## Phase-by-Phase Execution

---

### Phase 0 — Monorepo Scaffolding (~1 hour)

1. Create top-level `services/` and `shared/` directories.
2. Build the `shared/` package:
   - Extract JWT verification from `app/core/auth.py` → `shared/smartcourse_shared/auth.py`
   - Define Kafka topic constants and event dataclasses → `shared/smartcourse_shared/events.py`
   - Write `shared/pyproject.toml` as an installable package (`name = "smartcourse-shared"`)
3. Write the root `Makefile` with targets: `up`, `down`, `build`, `logs <svc>`, `shell <svc>`.
4. Write `docker-compose.infra.yml` for shared infrastructure: Postgres, Redis, MinIO, RabbitMQ,
   Kafka + Zookeeper + Schema Registry, Temporal server + UI. Extracted from the existing
   `docker-compose.yml`.

**Depends on:** nothing  
**Output:** monorepo skeleton, shared library, infra compose file

---

### Phase 1 — User Service (~2 hours)

**Owns:** `/auth`, `/users` endpoints, user identity, JWT issuance

**Source files to move:**
- `app/api/auth.py` → `user-service/app/api/auth.py`
- `app/api/users.py` → `user-service/app/api/users.py`
- `app/models/user.py` → `user-service/app/models/user.py` (add `schema="users"` to all tables)
- `app/schemas/user.py`, `app/schemas/auth.py` → `user-service/app/schemas/`
- `app/core/security.py` → `user-service/app/core/security.py` (password hashing stays here)

**New files to create:**
- `user-service/app/core/config.py` — DB URL, JWT secret, port
- `user-service/app/core/database.py` — `SessionLocal` + `init_db()` scoped to `users` schema
- `user-service/app/main.py` — FastAPI app with only auth + users routers
- `user-service/pyproject.toml` — deps: `fastapi`, `uvicorn`, `sqlalchemy`, `psycopg2-binary`,
  `python-jose`, `bcrypt`, `smartcourse-shared` (local path dependency)
- `user-service/Dockerfile` — exposes port 8001
- `user-service/.env.example`

**Cross-service calls:** none

**Depends on:** Phase 0

---

### Phase 2 — Course Service (~3 hours)

**Owns:** `/courses`, `/modules`, `/lessons` endpoints, S3 content uploads, course publishing
workflow

**Source files to move:**
- `app/api/courses.py`, `app/api/modules.py`, `app/api/lessons.py`
- `app/models/course.py` — add `schema="courses"` to all tables; includes `Course`, `Module`,
  `Lesson`, `Content`, `ContentChunk`, `PublishingJob`, `CourseContentVersion`,
  `CoursePrerequisite`
- `app/schemas/course.py`
- `app/workflows/course_publishing.py`, `app/activities/course_publishing.py`
- `app/activities/background_jobs.py` — the Temporal → Celery bridge
- `app/worker/celery_app.py` — Celery instance configuration
- `app/worker/tasks.py` — only `process_course_content_task` and `upload_asset_to_s3_task`
- `app/services/temporal_worker.py` → `course-service/app/services/temporal_worker.py`
- `app/core/storage.py` → `course-service/app/core/storage.py`

**New files to create:**
- `course-service/app/clients/kafka_producer.py` — publishes `course.published` event
- `course-service/app/core/auth.py` — thin wrapper calling `smartcourse_shared.verify_token()`
- `course-service/pyproject.toml` — adds `temporalio`, `celery`, `aiokafka`, `boto3`,
  `smartcourse-shared`
- `course-service/Dockerfile` — exposes port 8002; `CMD` arg selects `api` or `celery-worker`

**Key change:** The `instructor_id` column on `Course` is a plain UUID — no FK to the users
table. The creation endpoint trusts the JWT `sub` claim for the instructor ID.

**Depends on:** Phase 0

---

### Phase 3 — Enrollment Service (~2 hours)

**Owns:** `/enrollments` endpoint, enrollment lifecycle, eligibility checking

**Source files to move:**
- `app/api/enrollments.py`
- `app/models/enrollment.py` — add `schema="enrollments"`; `course_id` and `student_id` become
  plain UUIDs, FK constraints removed
- `app/schemas/enrollment.py`

**New files to create:**
- `enrollment-service/app/clients/course_client.py` — `httpx.AsyncClient` wrapper with
  `get_course(course_id)` calling course-service; returns 503 if course-service is unreachable
- `enrollment-service/app/clients/kafka_producer.py` — publishes `enrollment.created`,
  `enrollment.cancelled`
- `enrollment-service/pyproject.toml` — deps: `fastapi`, `uvicorn`, `sqlalchemy`,
  `psycopg2-binary`, `aiokafka`, `httpx`, `smartcourse-shared`
- `enrollment-service/Dockerfile` — exposes port 8003

**Cross-service calls:** Calls course-service to confirm the course is published and has
available capacity before creating an enrollment.

**Depends on:** Phase 0, Phase 1, Phase 2

---

### Phase 4 — Progress Service (~2 hours)

**Owns:** `/progress` endpoint, lesson completion, certificate generation, course completion
workflow

**Source files to move:**
- `app/api/progress.py`
- `app/models/progress.py` — add `schema="progress"`; `enrollment_id`, `course_id`,
  `student_id` become plain UUIDs
- `app/schemas/progress.py`
- `app/workflows/course_completion.py`
- `app/worker/tasks.py` — only `generate_certificate_task`

**New files to create:**
- `progress-service/app/clients/enrollment_client.py` — `get_enrollment(enrollment_id)` for
  validation before accepting progress updates
- `progress-service/app/clients/kafka_producer.py` — publishes `progress.updated`,
  `course.completed`
- `progress-service/app/services/temporal_worker.py` — runs `CourseCompletionWorkflow` worker
  on task queue `course-completion`
- `progress-service/pyproject.toml` — adds `temporalio`, `celery`, `aiokafka`, `httpx`,
  `boto3`, `smartcourse-shared`
- `progress-service/Dockerfile` — exposes port 8004; `CMD` selects `api`, `celery-worker`, or
  `temporal-worker`

**Depends on:** Phase 0, Phase 3

---

### Phase 5 — Analytics Service (~1.5 hours)

**Owns:** `/analytics` HTTP endpoints, Kafka consumer for fact ingestion

**Source files to move:**
- `app/api/analytics.py`
- `app/models/analytics.py` — add `schema="analytics"`; includes `EnrollmentFact`,
  `CompletionFact`, `LessonActivityFact`, `AnalyticsFailedEventLog`, `PlatformMetricSnapshot`
- `app/schemas/analytics.py`
- `app/services/analytics_service.py` — already nearly independent; becomes `consumer.py`

**New files to create:**
- `analytics-service/app/main.py` — FastAPI app with analytics router
- `analytics-service/app/consumer.py` — Kafka consumer loop (run as separate process)
- `analytics-service/pyproject.toml` — deps: `fastapi`, `uvicorn`, `sqlalchemy`, `aiokafka`,
  `smartcourse-shared`
- `analytics-service/Dockerfile` — exposes port 8005; `CMD` selects `api` or `consumer`

**Cross-service calls:** none — fully event-driven; reads only from its own analytics schema

**Depends on:** Phase 0 (can be done in parallel with Phases 3 and 4)

---

### Phase 6 — Notification Service (~1 hour)

**Owns:** Kafka consumer for notification events, notification persistence, delivery

**Source files to move:**
- `app/models/notification.py` — add `schema="notifications"`; includes `NotificationTemplate`,
  `Notification`, `DeadLetterMessage`, `WorkflowExecution`
- `app/services/notification_service.py` — already standalone; becomes `consumer.py`
- `app/worker/tasks.py` — only `send_notification_task`

**New files to create:**
- `notification-service/app/consumer.py` — Kafka consumer loop
- `notification-service/pyproject.toml` — deps: `sqlalchemy`, `aiokafka`, `celery`,
  `smartcourse-shared`
- `notification-service/Dockerfile` — no HTTP port; runs as a consumer daemon

**Note:** This service has no HTTP API. It only consumes events and persists notification
records. This is intentional.

**Depends on:** Phase 0 (can be done in parallel with Phases 3 and 4)

---

### Phase 7 — Root Docker Compose (~1.5 hours)

Write the root `docker-compose.yml` that:

1. Imports `docker-compose.infra.yml` for all infrastructure services
2. Adds one service block per microservice with correct image, port, and environment
3. Maps `DATABASE_URL` per service with the appropriate `search_path` or schema prefix
4. Sets `depends_on` correctly:
   - All services wait on `postgres` and `kafka`
   - `enrollment-service` waits on `course-service`
   - `progress-service` waits on `enrollment-service`
5. Adds a `celery-worker` container for course-service and progress-service using the same image
   with a different `CMD`

**Depends on:** Phases 1–6

---

### Phase 8 — Database Schema Initialization (~30 minutes)

Each service's `init_db()` startup function must:

1. Execute `CREATE SCHEMA IF NOT EXISTS <service_schema>;`
2. Then run `Base.metadata.create_all()`, which creates tables within that schema

Add a SQL initialization script at the `docker-compose.infra.yml` level to pre-create all
schemas on first boot, so services don't race on startup.

**Depends on:** Phase 7

---

### Phase 9 — Integration Testing (~2–3 hours)

1. `docker compose up` — start infrastructure, then all services
2. Test the auth flow end-to-end: register → login → receive JWT
3. Test course creation → publish → Temporal workflow fires → `course.published` event →
   analytics and notification services consume it
4. Test enrollment → progress update → course completion → certificate generation
5. Verify all Kafka events are produced and consumed correctly
6. Fix any broken service URLs in environment variables or HTTP client wrappers

**Depends on:** Phase 8

---

## Execution Order & Time Estimate

| Phase | Work Item | Est. Time | Depends On |
|-------|-----------|-----------|------------|
| 0 | Monorepo scaffolding + shared library | 1h | — |
| 1 | user-service | 2h | Phase 0 |
| 2 | course-service | 3h | Phase 0 |
| 3 | enrollment-service | 2h | Phases 1, 2 |
| 4 | progress-service | 2h | Phase 3 |
| 5 | analytics-service | 1.5h | Phase 0 *(parallel with 3, 4)* |
| 6 | notification-service | 1h | Phase 0 *(parallel with 3, 4)* |
| 7 | Root docker-compose | 1.5h | Phases 1–6 |
| 8 | DB schema initialization | 0.5h | Phase 7 |
| 9 | Integration testing & fixes | 2–3h | Phase 8 |

**Total: ~16–17 hours of focused work** (~2 working days)

Phases 5 and 6 can be worked in parallel with Phases 3 and 4 since they have no HTTP
dependencies on other services.

---

## What Stays the Same

- All business logic inside the router handlers — no rewrites, only moves
- Kafka event topic names and payload structures — defined once in `shared/events.py`
- Temporal workflow and activity code — moves wholesale into the owning service
- Celery task logic — moves into the owning service
- All infrastructure: Postgres, Kafka, Redis, MinIO, RabbitMQ, Temporal server

## What Changes

| Before | After |
|--------|-------|
| One `Dockerfile` | Six service-specific Dockerfiles |
| One `pyproject.toml` | Six service manifests + one shared library |
| One FastAPI app with 8 routers | Six independent FastAPI apps (or consumer daemons) |
| One shared SQLAlchemy `Base` | Six separate `Base` instances, one per service schema |
| Cross-service SQLAlchemy FK joins | HTTP calls via `httpx` + plain UUID references |
| Temporal worker embedded in API startup | Embedded in owning service (course, progress) |
| Kafka producer embedded in API startup | Embedded in each service that produces events |
| Single shared `app/core/` | Duplicated per service; common parts extracted to `shared/` |
