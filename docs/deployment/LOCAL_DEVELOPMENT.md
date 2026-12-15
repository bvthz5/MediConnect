# MediConnect Local Development Guide

This guide covers setting up and running the full MediConnect monorepo locally on Windows (PowerShell) or Linux/macOS without requiring production Azure resources.

---

## 1. Prerequisites

| Tool | Required Version | Purpose |
|---|---|---|
| Python | 3.12+ (`py -3.12`) | FastAPI backend & Azure Functions workers |
| `uv` | 0.6+ | Fast, deterministic Python virtual environments |
| Node.js & `pnpm` | Node 20+ (24 tested), `pnpm` 11+ | Frontend 3-portal workspace monorepo |
| Microsoft ODBC Driver 18 for SQL Server | 18.x (64-bit) | Required for `pyodbc` + SQL Server / Azure SQL |
| Docker Desktop | Current | Local SQL Server 2022 Developer container + Azurite emulator |
| Azure CLI + Bicep | `az` 2.60+ & `az bicep` | Local Bicep template compilation & lint validation |

---

## 2. Environment Configuration

Copy the example files (real `.env` and `local.settings.json` files are git-ignored):

```powershell
Copy-Item .env.example .env
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\apps\patient-portal\.env.example frontend\apps\patient-portal\.env.local
Copy-Item frontend\apps\doctor-portal\.env.example frontend\apps\doctor-portal\.env.local
Copy-Item frontend\apps\admin-portal\.env.example frontend\apps\admin-portal\.env.local
Copy-Item functions\local.settings.example.json functions\local.settings.json
```

> [!IMPORTANT]
> Never commit real passwords, API keys, SAS tokens, or tenant secrets. Frontend `VITE_*` variables are compiled into public browser bundles and must **never** hold secrets.

---

## 3. Database Options (Azure SQL Compatible — Never PostgreSQL or SQLite)

### Option A: Local SQL Server 2022 Developer Container + Azurite (Recommended)
```powershell
docker compose up -d mssql azurite
```
- SQL Server 2022 listens on `localhost:1433` (T-SQL compatible with Azure SQL: `DATETIME2(3)`, `ROWVERSION`, filtered unique indexes).
- Uses `DB_AUTH_MODE=sql_password` + `DB_TRUST_SERVER_CERTIFICATE=true` **strictly in `ENVIRONMENT=local`**.
- Create the local database once SQL Server is healthy:
  ```powershell
  docker exec -it mediconnect-mssql /opt/mssql-tools18/bin/sqlcmd -S localhost -U sa -P "ChangeMe!LocalDev2026" -C -Q "IF DB_ID('MediConnectDev') IS NULL CREATE DATABASE MediConnectDev;"
  ```

### Option B: Secure Azure SQL Development Instance
Set in `backend/.env`:
```ini
DB_AUTH_MODE=entra_default
DB_HOST=<your-dev-sql-server>.database.windows.net
DB_NAME=MediConnect
DB_ENCRYPT=true
DB_TRUST_SERVER_CERTIFICATE=false
```
Sign in with `az login`; `DefaultAzureCredential` acquires an Entra OAuth2 token automatically and passes it to ODBC Driver 18 via `SQL_COPT_SS_ACCESS_TOKEN`.

---

## 4. Running Services Locally

### Backend (FastAPI on `http://localhost:8000`)
```powershell
cd backend
uv sync --python 3.12 --extra dev
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
Verify:
- Liveness: `http://localhost:8000/health/live`
- Readiness (SQL probe): `http://localhost:8000/health/ready`
- Versioned Health & Module Manifest: `http://localhost:8000/api/v1/health`
- Swagger UI: `http://localhost:8000/docs`

### Frontend Portals (Three Independent Apps)
```powershell
cd frontend
pnpm install

# Run in separate terminals:
pnpm dev:patient   # http://localhost:5173
pnpm dev:doctor    # http://localhost:5174
pnpm dev:admin     # http://localhost:5175
```

### Background Workers (Azure Functions + Azurite)
With `azurite` running via Docker Compose (`UseDevelopmentStorage=true` in `functions/local.settings.json`):
```powershell
cd functions
uv sync --python 3.12 --extra dev
uv run pytest
# With Azure Functions Core Tools (`func`) installed:
func start
```

---

## 5. Database Migrations (Alembic)

```powershell
# PowerShell helper:
.\scripts\db-migrate.ps1 -Action current
.\scripts\db-migrate.ps1 -Action heads
.\scripts\db-migrate.ps1 -Action upgrade

# Direct commands (inside backend/):
uv run alembic heads
uv run alembic current
uv run alembic upgrade head
```

---

## 6. Running All Validation & Tests

### Windows PowerShell (Single Command)
```powershell
.\scripts\dev-check.ps1
```

### Individual Commands
```powershell
# Backend
cd backend
uv run ruff check app tests migrations
uv run ruff format --check app tests migrations
uv run mypy app
uv run pytest

# Functions
cd functions
uv run ruff check .
uv run pytest

# Frontend
cd frontend
pnpm -r typecheck
pnpm -r lint
pnpm -r test
pnpm -r build

# Docker & Bicep
docker compose config -q
.\scripts\validate-bicep.ps1
```
