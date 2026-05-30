.PHONY: up down build logs shell test

COMPOSE := docker-compose.yml

# Build and start all services + infra
up:
	docker compose -f $(COMPOSE) up --build -d

# Stop everything
down:
	docker compose -f $(COMPOSE) down

# Rebuild all service images (no start)
build:
	docker compose -f $(COMPOSE) build

# Stream logs: make logs svc=user-service
logs:
	docker compose -f $(COMPOSE) logs -f $(svc)

# Shell into a service: make shell svc=user-service
shell:
	docker compose -f $(COMPOSE) exec $(svc) /bin/bash

# Run integration tests (requires all services to be up: make up first)
test:
	python3 -m venv .venv 2>/dev/null || true
	.venv/bin/pip install -q pytest httpx
	.venv/bin/pytest tests/integration/ -v

# Run only fast tests (skip Temporal/Kafka slow tests)
test-fast:
	python3 -m venv .venv 2>/dev/null || true
	.venv/bin/pip install -q pytest httpx
	.venv/bin/pytest tests/integration/ -v -m "not slow"
