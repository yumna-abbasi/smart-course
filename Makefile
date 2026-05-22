.PHONY: infra-up infra-down up down build logs shell

# Start infrastructure only (Postgres, Redis, MinIO, RabbitMQ, Kafka, Temporal)
infra-up:
	docker compose -f docker-compose.infra.yml up -d

# Stop infrastructure
infra-down:
	docker compose -f docker-compose.infra.yml down

# Start all services (requires infra to be running)
up:
	docker compose up -d

# Stop all services
down:
	docker compose down

# Rebuild all service images
build:
	docker compose build

# Stream logs for one service: make logs svc=user-service
logs:
	docker compose logs -f $(svc)

# Open a shell inside a running service: make shell svc=user-service
shell:
	docker compose exec $(svc) /bin/bash
