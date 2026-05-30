.PHONY: up down build logs shell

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
