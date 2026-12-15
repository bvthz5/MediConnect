.PHONY: help backend-install backend-run backend-lint backend-typecheck backend-test \
        frontend-install frontend-build frontend-lint frontend-typecheck frontend-test \
        functions-test db-current db-upgrade docker-up docker-down docker-validate bicep-validate check

help:
	@echo "MediConnect Development Commands"
	@echo "  make backend-install    Install backend Python dependencies via uv"
	@echo "  make backend-run        Start FastAPI development server on :8000"
	@echo "  make backend-lint       Run Ruff lint & format checks"
	@echo "  make backend-typecheck  Run mypy type checks"
	@echo "  make backend-test       Run pytest suite"
	@echo "  make frontend-install   Install frontend pnpm workspace dependencies"
	@echo "  make frontend-typecheck Run strict TypeScript checks across all packages/apps"
	@echo "  make frontend-lint      Run ESLint across all packages/apps"
	@echo "  make frontend-test      Run Vitest + React Testing Library tests"
	@echo "  make frontend-build     Build all three portal apps"
	@echo "  make functions-test     Run Azure Functions worker unit tests"
	@echo "  make db-current         Show current Alembic migration revision"
	@echo "  make db-upgrade         Apply Alembic migrations to head"
	@echo "  make docker-validate    Validate docker-compose.yml"
	@echo "  make docker-up          Start local SQL Server 2022 + Azurite containers"
	@echo "  make docker-down        Stop local containers"
	@echo "  make bicep-validate     Build & lint Azure Bicep templates"
	@echo "  make check              Run all local validation checks"

backend-install:
	cd backend && uv sync --all-extras

backend-run:
	cd backend && uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

backend-lint:
	cd backend && uv run ruff check app tests migrations && uv run ruff format --check app tests migrations

backend-typecheck:
	cd backend && uv run mypy app

backend-test:
	cd backend && uv run pytest

frontend-install:
	cd frontend && pnpm install

frontend-typecheck:
	cd frontend && pnpm -r typecheck

frontend-lint:
	cd frontend && pnpm -r lint

frontend-test:
	cd frontend && pnpm -r test

frontend-build:
	cd frontend && pnpm -r build

functions-test:
	cd functions && uv run pytest

db-current:
	cd backend && uv run alembic current

db-upgrade:
	cd backend && uv run alembic upgrade head

docker-validate:
	docker compose config -q

docker-up:
	docker compose up -d mssql azurite

docker-down:
	docker compose down

bicep-validate:
	az bicep build --file infrastructure/bicep/main.bicep --outfile /tmp/mediconnect-main.json

check: backend-lint backend-typecheck backend-test functions-test frontend-typecheck frontend-lint frontend-test frontend-build docker-validate
