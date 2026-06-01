.PHONY: install install-dev dev build-web dev-web run worker \
        up down logs \
        test test-fast lint fmt typecheck \
        migrate migration rollback db-reset clean

install:
	pip install -e .

install-dev:
	pip install -e ".[dev]"

build-web:
	cd web && npm run build

dev-web:
	cd web && npm run dev

dev:
	npx concurrently --kill-others \
		"uvicorn app.main:app --reload" \
		"cd web && npm run dev"

run:
	uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

worker:
	celery -A app.workers.celery_app worker --loglevel=info --concurrency=2

# ── Docker Compose ────────────────────────────────────────────────────────────

up:
	docker compose up -d

down:
	docker compose down

logs:
	docker compose logs -f api

# ── Quality ───────────────────────────────────────────────────────────────────

test:
	docker compose run --rm api pytest --cov=app

test-fast:
	pytest -x --no-cov -q

lint:
	ruff check . && mypy app/

fmt:
	ruff format app tests
	ruff check --fix app tests

typecheck:
	mypy app

# ---------------------------------------------------------------------------
# Database migrations (Alembic)
# ---------------------------------------------------------------------------

migrate:
	alembic upgrade head

# Usage: make migration m="add index to tracks"
migration:
	alembic revision --autogenerate -m "$(m)"

rollback:
	alembic downgrade -1

db-reset:
	alembic downgrade base
	alembic upgrade head

# ---------------------------------------------------------------------------

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .mypy_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name htmlcov -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	rm -f .coverage
