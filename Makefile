COMPOSE := docker compose -f infra/docker-compose.dev.yml --env-file .env
PRE_COMMIT_VERSION := 4.7.0
BACKEND_IMAGE := delivery-backend:dev # image name in infra/docker-compose.dev.yml

# Build the dev image with the host user's IDs so files written into the
# mounted source tree (e.g. new migrations) stay owned by you.
export APP_UID := $(shell id -u)
export APP_GID := $(shell id -g)

.DEFAULT_GOAL := help
.PHONY: help up down logs migrate makemigration test lint shell lock sync ci hooks tokens

help: ## List targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  %-15s %s\n", $$1, $$2}'
	@echo
	@echo "After changing dependencies run: make lock && make sync"
	@echo "Rebuild the image only when backend/Dockerfile changes."

.env:
	cp .env.example .env
	@echo "Created .env from .env.example"

up: .env ## Build and start the dev stack in the background
	$(COMPOSE) up -d --build

down: ## Stop the dev stack (data volumes are kept)
	$(COMPOSE) down

logs: ## Follow logs; one service with s=<service>, e.g. make logs s=api
	$(COMPOSE) logs -f $(s)

migrate: .env ## Apply all migrations
	$(COMPOSE) run --rm api alembic upgrade head

makemigration: .env ## Autogenerate a migration: make makemigration name="add orders table"
	@test -n "$(name)" || { echo 'usage: make makemigration name="short description"'; exit 1; }
	$(COMPOSE) run --rm api alembic revision --autogenerate -m "$(name)"

test: .env ## Run the backend tests (starts db and redis if needed; never builds)
	@docker image inspect $(BACKEND_IMAGE) >/dev/null 2>&1 || { echo "Image $(BACKEND_IMAGE) not found. Run 'make up' (or 'make rebuild') first."; exit 1; }
	$(COMPOSE) up -d --wait --no-build db redis
	$(COMPOSE) run --rm --no-deps api pytest

lint: .env ## Run ruff (lint + format check) and mypy
	$(COMPOSE) run --rm --no-deps api sh -c "ruff check . && ruff format --check . && mypy"

shell: .env ## Open a shell in the running api container
	$(COMPOSE) exec api bash

lock: .env ## Update backend/uv.lock after editing pyproject.toml (in the running api container)
	$(COMPOSE) exec api uv lock

sync: .env ## Install uv.lock into the dev venv volume, then restart api, worker and beat
	$(COMPOSE) exec api uv sync --frozen
	$(COMPOSE) restart api worker beat

ci: ## Run the backend CI checks in the running dev api container (never builds)
	@$(COMPOSE) ps --status running --services 2>/dev/null | grep -qx api || { echo "run make up first"; exit 1; }
	$(COMPOSE) exec -T -e CI_USE_TEST_DATABASE=1 api sh scripts/ci.sh

hooks: ## Install the git pre-commit hooks (needs uv: https://docs.astral.sh/uv/)
	@command -v uv >/dev/null || { echo 'uv is required: curl -LsSf https://astral.sh/uv/install.sh | sh'; exit 1; }
	uv tool install --quiet "pre-commit==$(PRE_COMMIT_VERSION)"
	pre-commit install --install-hooks

tokens: ## Regenerate design tokens (design/tokens/build) and run the contrast check
	python3 design/tokens/scripts/build_tokens.py
	python3 design/tokens/scripts/check_contrast.py
