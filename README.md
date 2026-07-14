# SmartCourse Backend

SmartCourse is a microservices backend for an intelligent course delivery platform. This repository contains the full local development stack: HTTP services, async workers, infrastructure, integration tests, and observability tooling.

![SmartCourse System Diagram](docs/system-diagram.jpg)

This README is aligned to the current implementation in `services/` and `docker-compose.yml`. The docs under `docs/` are still useful for domain context, but some of them describe earlier architecture decisions and do not always match the current code exactly.

## What is in this repo

- FastAPI services for auth, user profiles, courses, enrollments, progress, analytics, and AI
- A dedicated API gateway on top of the service mesh
- A Temporal worker plus Celery workers for background workflows
- Kafka-based domain events
- Per-service PostgreSQL databases, plus MongoDB for notifications and pgvector for AI embeddings
- An AI layer built on LangGraph, LangChain, OpenAI models, and a Postgres + pgvector RAG pipeline
- Local observability with Jaeger, Prometheus, and Grafana
- End-to-end integration tests in `tests/integration`

## Architecture at a glance

### Public entrypoint

External clients should use the API gateway:

- `http://localhost:8000`

The gateway:

- verifies JWTs
- forwards requests to the correct backend service
- injects `X-User-Id` and `X-User-Role` headers for downstream services
- allows only these unauthenticated public routes:
  - `POST /auth/register/student`
  - `POST /auth/login`

### Services

| Service | Port | Responsibility | Persistence |
|---|---:|---|---|
| `api-gateway` | `8000` | public entrypoint, JWT verification, request proxying | none |
| `user-service` | `8001` | user profile reads/updates and internal user lookup | PostgreSQL `users_db` |
| `course-service` | `8002` | courses, modules, lessons, lesson file uploads, publish trigger | PostgreSQL `courses_db`, MinIO, Redis |
| `enrollment-service` | `8003` | enrollments and cancellation | PostgreSQL `enrollments_db`, Redis |
| `progress-service` | `8004` | learner progress and certificate record creation | PostgreSQL `progress_db`, Redis |
| `analytics-service` | `8005` | read APIs over analytics facts and failed event logs | PostgreSQL `analytics_db`, Redis |
| `auth-service` | `8006` | student registration, login, admin user management | PostgreSQL `auth_db` |
| `ai-service` | `8007` | LangGraph/LangChain-powered RAG Q&A, instructor content generation, vector indexing | PostgreSQL `ai_db` with `pgvector`, Redis |
| `orchestration-service` | `9093` metrics only | Temporal worker for course publishing and asset workflows | Temporal, Kafka, RabbitMQ |
| `notification-service` | `9091` metrics only | Kafka consumer for notifications and email dispatch | MongoDB |
| `fake-smtp` | `1025` | local SMTP sink for development | none |

### Background and event-driven components

- Temporal runs the main workflow worker for:
  - course publishing
  - asset reprocessing
  - asset removal
- Celery workers handle:
  - content processing
  - S3/MinIO upload jobs
  - certificate generation
- Kafka topics currently used in the shared contract:
  - `course.published`
  - `enrollment.created`
  - `enrollment.cancelled`
  - `course.completed`
  - `ai.interaction.logged`
  - `content.chunks.updated`
  - `content.chunks.removed`

### AI architecture

The AI work in this project is not just a thin wrapper around an LLM. It is a dedicated service with its own data model, indexing pipeline, retrieval layer, and API surface.

- `ai-service` is a standalone microservice in `services/ai-service`
- LangGraph orchestrates the learner Q&A flow as a small state machine
- LangChain / `langchain-openai` power the chat and embedding model integrations
- Postgres + `pgvector` act as the vector store for semantic retrieval
- Kafka events keep the vector index synchronized with course publishing and lesson-content changes
- AI interactions are persisted and also published as events for analytics

Current AI building blocks in code:

- Q&A graph: relevance classification → retrieval → answer generation
- Embedding pipeline: chunk course content and write vectors to `ai.chunk_embeddings`
- Instructor generation pipeline: stream summaries, quizzes, and objectives over SSE
- Analytics signal: emit `ai.interaction.logged` after learner Q&A

See `docs/ai-assistant/AIUbiquitousLanguage.md` for the shared AI vocabulary used across the project.

## Repository structure

```text
smartcourse/
├── services/
│   ├── api-gateway/
│   ├── auth-service/
│   ├── user-service/
│   ├── course-service/
│   ├── enrollment-service/
│   ├── progress-service/
│   ├── analytics-service/
│   ├── ai-service/
│   ├── orchestration-service/
│   └── notification-service/
├── shared/                  # shared event contracts and telemetry helpers
├── tests/integration/       # end-to-end tests
├── docs/                    # product and workflow documentation
├── ops/                     # Prometheus, Grafana, Temporal config
├── docker-compose.yml
└── Makefile
```

## Core business flows

- Auth and login: `docs/auth/AuthLoginFlow.md`
- Course publishing: `docs/course-publishing/CoursePublishingFlow.md`
- Course enrollment: `docs/course-enrollment/CourseEnrollmentFlow.md`
- Course completion: `docs/course-completion/CourseCompletionFlow.md`
- AI domain language: `docs/ai-assistant/AIUbiquitousLanguage.md`

Implementation notes that differ from older design docs:

- `auth-service` owns `/auth`; `user-service` owns `/users`
- the gateway is the intended public entrypoint
- `POST /courses/{id}/publish` returns the updated course record, typically in `publishing` state, not a workflow id payload
- lesson edits/deletes on already-published courses trigger asset reprocessing/removal workflows

## Local development

### Prerequisites

- Docker
- Docker Compose
- Python 3.11+ only if you want to run tests from the host
- `OPENAI_API_KEY` if you want `ai-service` to answer questions or generate content

### Environment

The compose stack reads `OPENAI_API_KEY` from `.env`.

Example:

```env
OPENAI_API_KEY=your_key_here
```

If you do not set an OpenAI key, the stack can still boot, but AI endpoints will not work correctly.

### Start the full stack

```bash
make up
```

Equivalent:

```bash
docker compose -f docker-compose.yml up --build -d
```

### Stop the stack

```bash
make down
```

### Useful day-to-day commands

```bash
make build
make logs svc=api-gateway
make logs svc=course-service
make shell svc=course-service
make test-fast
make test
```

## Public API and service docs

### Recommended entrypoint

Use the gateway for client-facing flows:

- Gateway docs: `http://localhost:8000/docs`
- Gateway health: `http://localhost:8000/health`

### Auth and user flows

Via the gateway:

- `POST /auth/register/student`
- `POST /auth/login`
- `POST /auth/admin/users` for admin-managed user creation
- `PUT /auth/admin/users/{user_id}`
- `DELETE /auth/admin/users/{user_id}`
- `GET /users/{user_id}`
- `GET /users/{user_id}/profile`
- `PUT /users/{user_id}/profile`

Important: downstream services do not read `Authorization` directly. They expect `X-User-Id` and `X-User-Role` headers injected by the gateway. Direct calls to protected service routes are mainly for internal debugging, not normal client usage.

### Service Swagger URLs

- `http://localhost:8001/docs` — `user-service`
- `http://localhost:8002/docs` — `course-service`
- `http://localhost:8003/docs` — `enrollment-service`
- `http://localhost:8004/docs` — `progress-service`
- `http://localhost:8005/docs` — `analytics-service`
- `http://localhost:8006/docs` — `auth-service`
- `http://localhost:8007/docs` — `ai-service`

### Main route groups

- `auth-service`
  - `/auth/register/student`
  - `/auth/login`
  - `/auth/admin/users`
- `user-service`
  - `/users/...`
  - `/internal/...`
- `course-service`
  - `/courses`
  - `/modules`
  - `/lessons`
  - `/internal/...`
- `enrollment-service`
  - `/enrollments`
  - `/users/{student_id}/enrollments`
  - `/courses/{course_id}/enrollments`
- `progress-service`
  - `/progress/{student_id}/{course_id}`
  - `/progress/{progress_id}`
  - `/internal/certificates`
- `analytics-service`
  - `/analytics/total-students`
  - `/analytics/total-instructors`
  - `/analytics/total-courses-published`
  - `/analytics/new-enrollments-over-time`
  - `/analytics/most-popular-courses`
  - `/analytics/course-completion-rate`
  - `/analytics/ai-usage`
  - `/analytics/failed-events`
- `ai-service`
  - `POST /ai/courses/{course_id}/ask`
  - `POST /ai/courses/{course_id}/generate/{generation_type}`
  - `POST /internal/ai/courses/{course_id}/index`

## Course and AI behavior

### Course content

- lessons currently accept file uploads only as `.pdf` or `.docx`
- lesson files are stored in MinIO bucket `lesson-content`
- course publishing validates that a course has:
  - a title
  - a description
  - at least one module
  - at least one lesson per module
  - at least one content file per lesson

### AI capabilities

`ai-service` supports:

- learner Q&A with retrieval-augmented generation
- instructor/admin streaming content generation
- semantic indexing of published course content
- ingestion of course content chunks into a vector store
- AI interaction logging for downstream analytics

### AI stack

The current implementation uses:

- `LangGraph` for the Q&A workflow graph
- `LangChain` and `langchain-openai` for model integration
- OpenAI embeddings for vectorization
- an OpenAI chat model for relevance classification, answer generation, and content generation
- PostgreSQL + `pgvector` as the vector store

Default compose configuration:

- embedding model: `text-embedding-3-small`
- LLM model: `gpt-4o-mini`
- retrieval top-k: `5`
- embedding dimensions: `1536`

### RAG pipeline

The learner Q&A path is a real RAG flow:

1. a learner calls `POST /ai/courses/{course_id}/ask`
2. LangGraph first runs a relevance-classification step
3. if relevant, the question is embedded
4. the vector store is searched for the most similar chunks within the target course
5. the LLM answers using the retrieved chunks as grounded context
6. the interaction is stored in `ai_db` and an `ai.interaction.logged` event is published

### Indexing pipeline

The vector index is maintained from course content, not from ad hoc prompts:

1. `course-service` exposes internal content chunks for a course
2. `ai-service` consumes `course.published`
3. `ai-service` fetches course chunks from `course-service`
4. chunk text is embedded in batches
5. embeddings are upserted into `ai.chunk_embeddings`

The same service also handles incremental AI sync when published content changes:

- `content.chunks.updated` reindexes a single asset
- `content.chunks.removed` deletes stale vectors for removed assets
- `POST /internal/ai/courses/{course_id}/index` supports manual reindexing

### Instructor generation pipeline

Instructor tooling is separate from the Q&A RAG path:

- `POST /ai/courses/{course_id}/generate/{generation_type}` streams tokens over Server-Sent Events
- the service builds prompt context directly from course chunks
- this path does not use vector retrieval
- access is restricted to instructor and admin roles

Supported generation types:

- `summary`
- `quiz`
- `objectives`

Indexing is triggered automatically when:

- a course is published
- published lesson content is updated
- published lesson content is removed

## Infrastructure and local ports

### Databases and storage

| Component | Port |
|---|---:|
| PostgreSQL `auth_db` | `5432` |
| PostgreSQL `users_db` | `5433` |
| PostgreSQL `courses_db` | `5434` |
| PostgreSQL `enrollments_db` | `5435` |
| PostgreSQL `progress_db` | `5436` |
| PostgreSQL `analytics_db` | `5437` |
| PostgreSQL `temporal` | `5438` |
| PostgreSQL `ai_db` | `5439` |
| Redis | `6379` |
| MongoDB | `27017` |
| MinIO API | `9000` |
| MinIO Console | `9001` |

### Messaging and workflow tooling

| Component | Port |
|---|---:|
| RabbitMQ AMQP | `5672` |
| RabbitMQ UI | `15672` |
| Zookeeper | `2181` |
| Kafka host listener | `9092` |
| Temporal | `7233` |
| Temporal UI | `8088` |
| Fake SMTP | `1025` |

Inside Docker, services use Kafka at `kafka:29092`.

## Observability

- Jaeger UI: `http://localhost:16686`
- Prometheus: `http://localhost:9090`
- Grafana: `http://localhost:3001`

Metrics exposure:

- FastAPI services expose `/metrics` on their own ports
- `notification-service` exposes metrics on `http://localhost:9091`
- `orchestration-service` exposes metrics on `http://localhost:9093`

The repo already includes:

- Prometheus config in `ops/prometheus/prometheus.yml`
- Grafana provisioning in `ops/grafana/provisioning`
- a dashboard in `ops/grafana/dashboards/smartcourse-overview.json`

## Testing

Run the integration suite after the stack is up:

```bash
make test
```

Fast subset:

```bash
make test-fast
```

Current note on tests:

- the integration tests in `tests/integration` still target service ports directly
- the current implementation is gateway-first for authenticated traffic
- if a test assumes direct Bearer-token auth against a downstream service, treat the service code and gateway contract as the source of truth

## Known implementation realities

- This is a monorepo of independently packaged services; there is no single root Python app
- `uv` is used inside service Dockerfiles for package installation, but Docker is the main local dev path
- `notification-service` and `orchestration-service` are worker processes, not public HTTP APIs
- `auth-service` and `user-service` are separate bounded contexts even though older docs may describe them more loosely

## Source of truth

When documentation conflicts, use this order:

1. `docker-compose.yml`
2. service code in `services/*`
3. shared contracts in `shared/smartcourse_shared/events.py`
4. domain docs in `docs/`
