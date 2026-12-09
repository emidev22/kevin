.PHONY: up down update logs test typecheck migrate migrate-clean migrate-run

MSG ?= schema_update

up:
	docker compose up -d

down:
	docker compose down

update:
	docker compose up -d --build bot

logs:
	docker compose logs -f

test:
	uv run pytest

typecheck:
	uv run basedpyright --warnings

migrate:
	uv run alembic revision --autogenerate -m "$(MSG)"

migrate-run:
	uv run alembic upgrade head

migrate-clean:
	@if [ "$(CONFIRM)" != "drop" ]; then \
		echo "This deletes Alembic revisions and all Docker Compose volumes."; \
		echo "Run with CONFIRM=drop to continue."; \
		exit 1; \
	fi
	docker compose down --volumes
	rm -rf alembic/versions
	mkdir -p alembic/versions
	docker compose up -d --wait db
	uv run alembic revision --autogenerate -m "$(MSG)"
	uv run alembic upgrade head
