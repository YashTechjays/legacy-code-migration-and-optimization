COMPOSE = docker compose -f infra/docker-compose.yml --env-file .env

.PHONY: install up down logs lint fmt typecheck test test-int verify demo

install:   ## Create .venv and install all deps
	uv sync

up:        ## Start Neo4j + Postgres
	$(COMPOSE) up -d --wait

down:
	$(COMPOSE) down

logs:
	$(COMPOSE) logs -f

lint:
	uv run ruff check .
	uv run ruff format --check .

fmt:
	uv run ruff check --fix .
	uv run ruff format .

typecheck:
	uv run mypy

test:      ## Unit tests (no services needed)
	uv run pytest

test-int:  ## Integration tests (needs `make up`)
	uv run pytest -m integration

verify: lint typecheck test

demo:      ## Synthetic 3-repo demo (needs `make up`; add --no-llm via ARGS if no API key)
	uv run lma demo $(ARGS)
