# smartcourse backend (initial)

This repository includes a minimal FastAPI application and a Dockerfile that uses `uv` as the Python package manager.

Build and run (local Docker):

```bash
# build image
docker build -t smartcourse:dev .

# run container (exposes port 8000)
docker run --rm -p 8000:8000 smartcourse:dev
```

Endpoints:

- GET /health — health check
- POST /items — create item (JSON body: id, name, description?)
- GET /items — list items
- GET /items/{id} — get single item

Notes about `uv` usage:

- The Dockerfile installs `uv` via `pip install uv` and runs `uv sync` to install dependencies declared in `pyproject.toml` (it will create a `.venv` in the project and install packages there).
- If you want to use `uv` locally, install it with `pip install uv` or using the installer documented at https://astral.sh/uv/install.

Docker Compose stack:

- A starter `docker-compose.yml` is included for the planned platform stack:
  - FastAPI app
  - PostgreSQL
  - MongoDB (NoSQL)
  - Redis
  - RabbitMQ + Celery worker
  - Kafka + Schema Registry
  - Temporal + Temporal UI
- Start core services:

```bash
docker compose up -d api postgres redis
```

- Fast API development loop (no rebuild needed for endpoint/code edits under `app/`):

```bash
# first time or after dependency/Dockerfile changes
docker-compose up -d --build api postgres redis

# normal code changes
docker-compose restart api
```

- Start optional profile groups as needed:

```bash
docker compose --profile nosql up -d
docker compose --profile workers up -d
docker compose --profile messaging up -d
docker compose --profile workflows up -d
```

- Start everything:

```bash
docker compose \
  --profile nosql \
  --profile workers \
  --profile messaging \
  --profile workflows \
  up -d
```
# smartcourse
SmartCourse — Intelligent Course Delivery Platform
