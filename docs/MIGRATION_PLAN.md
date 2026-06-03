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
│   ├── course-service/               ← /courses, /modules, /lessons (Temporal client only)
│   ├── orchestration-service/        ← Temporal worker: CoursePublishing + CourseCompletion workflows
│   ├── enrollment-service/           ← /enrollments
│   ├── progress-service/             ← /progress (Temporal client only)
│   ├── analytics-service/            ← /analytics + Kafka consumer
│   └── notification-service/         ← Kafka consumer only, no HTTP API (MongoDB)
├── shared/                           ← internal pip-installable library
│   ├── smartcourse_shared/
│   │   ├── auth.py                   ← JWT verification shared by all services
│   │   └── events.py                 ← Kafka topic constants + event dataclasses
│   └── pyproject.toml
├── tests/
│   └── integration/                  ← end-to-end integration tests (pytest + httpx)
├── docker-compose.yml                ← orchestrates all services + all infra
└── Makefile                          ← convenience targets: up, down, build, logs, shell, test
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
Each service owns a **dedicated PostgreSQL instance** with its own database. Services cannot
query each other's data directly via SQL — all cross-service reads go through HTTP.

| Service | Database instance | Database name |
|---|---|---|
| user-service | postgres-users:5432 | users_db |
| course-service + orchestration-service | postgres-courses:5432 | courses_db |
| enrollment-service | postgres-enrollments:5432 | enrollments_db |
| progress-service | postgres-progress:5432 | progress_db |
| analytics-service | postgres-analytics:5432 | analytics_db |
| notification-service | MongoDB (mongodb:27017) | smartcourse_notifications |
| Temporal (internal) | postgres-temporal:5432 | temporal |

Each PostgreSQL service additionally scopes its tables into a named schema
(`users`, `courses`, etc.) via `__table_args__ = {"schema": "<name>"}`. Schema creation
happens at startup via `init_db()` — no manual SQL initialisation is required.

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
All Temporal workflow and activity code lives in the dedicated **orchestration-service**. This
service has no HTTP API — it runs only the Temporal worker event loop. It hosts:

- `CoursePublishingWorkflow` — validates, prepares, and publishes courses
- `CourseCompletionWorkflow` — generates certificates and sends completion notifications

**course-service** and **progress-service** each contain only a lightweight Temporal *client*
(`services/temporal.py`) that starts workflow executions. They never register or run a worker.
This separation means workflow logic can be scaled, deployed, and reasoned about independently
from the HTTP API services that trigger it.

The orchestration-service has direct database access to the `courses` PostgreSQL schema for
activity DB reads/writes. This is pragmatic — it avoids round-trip HTTP calls inside Temporal
activities, which would introduce retry complexity and tight service coupling.

### 6. Celery Workers
Celery tasks for content processing and S3 upload are *dispatched* from orchestration-service
activities and *registered* in course-service (run as a separate celery-worker container).  
Celery tasks for certificate generation are dispatched from orchestration-service and registered
in progress-service.  
Celery tasks for notification persistence belong to **notification-service**.  
Each is run as a separate container using the same service image with a different `CMD` argument.

---

## Service Port Map

| Service | Port |
|---------|------|
| user-service | 8001 |
| course-service | 8002 |
| orchestration-service | — (Temporal worker, no HTTP API) |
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

### Phase 2 — Course Service (~2 hours)

**Owns:** `/courses`, `/modules`, `/lessons` endpoints, S3 content uploads

**Does NOT include:** Temporal worker, workflow definitions, or activity implementations.
Course-service contains only the Temporal *client* to start workflow executions.

**Source files to move:**
- `app/api/courses.py`, `app/api/modules.py`, `app/api/lessons.py`
- `app/models/course.py` — add `schema="courses"` to all tables; remove cross-service
  relationships (enrollments, learner_progresses, certificates, eligibility_checks)
- `app/schemas/course.py`
- `app/core/storage.py` → `course-service/app/core/storage.py`

**New files to create:**
- `course-service/app/core/auth.py` — lightweight JWT-only auth returning `CurrentUser`
  dataclass; no DB lookup (only user-service queries the users table)
- `course-service/app/services/temporal.py` — Temporal *client* only: `start_course_publishing_workflow()`
  and `start_course_completion_workflow()` using string-based workflow type names so no
  import of workflow definitions is needed
- `course-service/pyproject.toml` — deps: `fastapi`, `uvicorn`, `sqlalchemy`, `psycopg2-binary`,
  `temporalio`, `boto3`, `smartcourse-shared`
- `course-service/Dockerfile` — exposes port 8002

**Key changes:**
- `instructor_id` on `Course` is a plain UUID — no FK to the users table
- `_ensure_instructor_exists()` removed — course-service trusts JWT `sub` claim for instructor validation
- `get_current_user()` returns a lightweight `CurrentUser(id, role)` dataclass instead of a full ORM object

**Depends on:** Phase 0

---

### Phase 3 — Orchestration Service (~2 hours)

**Owns:** All Temporal workflow and activity execution — no HTTP API

**Source files to move:**
- `app/workflows/course_publishing.py` → `orchestration-service/app/workflows/`
- `app/workflows/course_completion.py` → `orchestration-service/app/workflows/`
- `app/activities/course_publishing.py` → `orchestration-service/app/activities/`
- `app/activities/background_jobs.py` → `orchestration-service/app/activities/`
- `app/services/temporal_worker.py` → `orchestration-service/app/services/` (adapted)

**New files to create:**
- `orchestration-service/app/core/config.py` — DB URL, Temporal URL, Kafka bootstrap, RabbitMQ URL, S3 config
- `orchestration-service/app/db/session.py` — SQLAlchemy engine + `SessionLocal` for direct courses schema access
- `orchestration-service/app/models/course.py` — same schema="courses" models as course-service
- `orchestration-service/app/services/kafka_producer.py` — `publish_domain_event()` for activities
- `orchestration-service/app/services/celery_dispatcher.py` — dispatch Celery tasks from activities
- `orchestration-service/app/worker/celery_app.py` — Celery app config (sends tasks; no tasks registered here)
- `orchestration-service/app/main.py` — `asyncio.run(run_worker())` only; no FastAPI
- `orchestration-service/pyproject.toml` — deps: `temporalio`, `sqlalchemy`, `psycopg2-binary`, `aiokafka`, `celery`, `smartcourse-shared`
- `orchestration-service/Dockerfile` — no HTTP port; `CMD ["python", "-m", "app.main"]`

**Key design decisions:**
- Temporal task queue name `"course-publishing"` is unchanged — course-service client uses the same name
- Activities access the `courses` PostgreSQL schema directly (same DB, separate connection)
- No `init_db()` in orchestration-service — course-service creates the schema on startup

**Depends on:** Phase 0, Phase 2

---

### Phase 4 — Enrollment Service (~2 hours)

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

### Phase 5 — Progress Service (~2 hours)

**Owns:** `/progress` endpoint, lesson completion, certificate generation

**Does NOT include:** Temporal worker — progress-service contains only a lightweight Temporal
*client* to start `CourseCompletionWorkflow` executions.

**Source files to move:**
- `app/api/progress.py`
- `app/models/progress.py` — add `schema="progress"`; `enrollment_id`, `course_id`,
  `student_id` become plain UUIDs
- `app/schemas/progress.py`
- `app/worker/tasks.py` — only `generate_certificate_task`

**New files to create:**
- `progress-service/app/clients/enrollment_client.py` — `get_enrollment(enrollment_id)` for
  validation before accepting progress updates
- `progress-service/app/clients/kafka_producer.py` — publishes `progress.updated`,
  `course.completed`
- `progress-service/app/services/temporal.py` — Temporal *client* only: `start_course_completion_workflow()`
- `progress-service/pyproject.toml` — adds `temporalio`, `celery`, `aiokafka`, `httpx`,
  `boto3`, `smartcourse-shared`
- `progress-service/Dockerfile` — exposes port 8004; `CMD` selects `api` or `celery-worker`

**Depends on:** Phase 0, Phase 4

---

### Phase 6 — Analytics Service (~1.5 hours)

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

### Phase 7 — Notification Service (~1 hour)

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

**Depends on:** Phase 0 (can be done in parallel with Phases 4 and 5)

---

### Phase 8 — Root Docker Compose (~1.5 hours)

Write the root `docker-compose.yml` that:

1. Imports `docker-compose.infra.yml` for all infrastructure services
2. Adds one service block per microservice with correct image, port, and environment
3. Maps `DATABASE_URL` per service with the appropriate `search_path` or schema prefix
4. Sets `depends_on` correctly:
   - All services wait on `postgres` and `kafka`
   - `enrollment-service` waits on `course-service`
   - `progress-service` waits on `enrollment-service`
   - `orchestration-service` waits on `course-service` (shares courses schema)
5. Adds a `celery-worker` container for course-service and progress-service using the same image
   with a different `CMD`

**Depends on:** Phases 1–7

---

### Phase 9 — Database Schema Initialization (~30 minutes)

Each service's `init_db()` startup function must:

1. Execute `CREATE SCHEMA IF NOT EXISTS <service_schema>;`
2. Then run `Base.metadata.create_all()`, which creates tables within that schema

Add a SQL initialization script at the `docker-compose.infra.yml` level to pre-create all
schemas on first boot, so services don't race on startup.

Note: `orchestration-service` does **not** run `init_db()` — it accesses the `courses` schema
that is created and owned by `course-service`.

**Depends on:** Phase 8

---

### Phase 10 — Integration Testing (~2–3 hours)

1. `docker compose up` — start infrastructure, then all services
2. Test the auth flow end-to-end: register → login → receive JWT
3. Test course creation → publish → Temporal workflow fires (picked up by orchestration-service
   worker) → `course.published` event → analytics and notification services consume it
4. Test enrollment → progress update → course completion → certificate generation
5. Verify all Kafka events are produced and consumed correctly
6. Fix any broken service URLs in environment variables or HTTP client wrappers

**Depends on:** Phase 9

---

## Execution Order & Time Estimate

| Phase | Work Item | Est. Time | Depends On |
|-------|-----------|-----------|------------|
| 0 | Monorepo scaffolding + shared library | 1h | — |
| 1 | user-service | 2h | Phase 0 |
| 2 | course-service | 2h | Phase 0 |
| 3 | orchestration-service | 2h | Phases 0, 2 |
| 4 | enrollment-service | 2h | Phases 1, 2 |
| 5 | progress-service | 2h | Phase 4 |
| 6 | analytics-service | 1.5h | Phase 0 *(parallel with 4, 5)* |
| 7 | notification-service | 1h | Phase 0 *(parallel with 4, 5)* |
| 8 | Root docker-compose | 1.5h | Phases 1–7 |
| 9 | DB schema initialization | 0.5h | Phase 8 |
| 10 | Integration testing & fixes | 2–3h | Phase 9 |

**Total: ~17–18 hours of focused work** (~2 working days)

Phases 6 and 7 can be worked in parallel with Phases 4 and 5 since they have no HTTP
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
| Temporal worker embedded in API startup | Isolated in `orchestration-service` (no HTTP API) |
| Kafka producer embedded in API startup | Embedded in each service that produces events |
| Single shared `app/core/` | Duplicated per service; common parts extracted to `shared/` |
