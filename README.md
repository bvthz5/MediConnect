# MediConnect — Hospital Appointment Management & Telehealth Platform

**Project Code:** `ACAD-AZR-2026-01`
**Current Status:** **Phase 1 Complete** — Enterprise Repository Structure, Architecture Baseline, Local Development Stack, IaC & CI/CD Foundation.

MediConnect is a full-stack hospital outpatient appointment management and telehealth platform built on Microsoft Azure PaaS with three independent React portals, a Python FastAPI modular monolith API, Microsoft Azure SQL Database, and event-driven Azure Functions background workers.

---

## Architecture Summary

| Layer | Technology | Location |
|---|---|---|
| **Frontend Portals (3 Apps)** | React 19, TypeScript (strict), Vite, Tailwind CSS v4, React Router, TanStack Query, React Hook Form, Zod, Zustand | `frontend/apps/{patient,doctor,admin}-portal` |
| **Shared Frontend Packages** | Shared accessible UI, Axios API client, canonical types, Zod validators, shared config | `frontend/packages/{ui,api-client,shared-types,validation,shared-config}` |
| **Backend API** | Python 3.12, FastAPI (13-module Modular Monolith), Pydantic v2, structlog | `backend/app/` |
| **Database & Migrations** | Microsoft Azure SQL Database, SQLAlchemy 2.x, Alembic, ODBC Driver 18 + `pyodbc` | `backend/app/database/`, `backend/migrations/` |
| **Background Processing** | Azure Functions (Python v2 Flex Consumption) + Azure Queue Storage | `functions/` |
| **Identity & Security** | Microsoft Entra External ID (patients), Microsoft Entra ID + MFA (doctors/admins), Key Vault, Private Endpoints, WAF v2 | `backend/app/core/security.py`, `infrastructure/bicep/` |
| **Infrastructure as Code** | Modular Azure Bicep with `dev`/`test`/`prod` `.bicepparam` files | `infrastructure/bicep/` |
| **CI/CD** | Azure DevOps YAML pipelines with blue-green slot swap & automatic swap-back | `pipelines/` |

---

## Quick Start

### 1. Local Data & Storage Emulators (SQL Server 2022 + Azurite)
```powershell
Copy-Item .env.example .env
docker compose up -d mssql azurite
```

### 2. Backend API (`http://localhost:8000`)
```powershell
cd backend
Copy-Item .env.example .env
uv sync --python 3.12 --extra dev
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 3. Frontend Portals
```powershell
cd frontend
pnpm install
pnpm dev:patient   # http://localhost:5173
pnpm dev:doctor    # http://localhost:5174
pnpm dev:admin     # http://localhost:5175
```

### 4. Full Verification Suite
```powershell
.\scripts\dev-check.ps1
```

---

## Key Documentation

- [System Architecture](docs/architecture/SYSTEM_ARCHITECTURE.md)
- [Modular Monolith Design](docs/architecture/MODULAR_MONOLITH_DESIGN.md)
- [Project Structure](docs/architecture/PROJECT_STRUCTURE.md)
- [Architecture Decision Records (ADRs)](docs/architecture/ARCHITECTURE_DECISIONS.md)
- [Database Design v2.0 — Schema-to-Module Mapping](docs/database/DATABASE_MODULE_MAPPING.md)
- [REST API Standards](docs/api/API_STANDARDS.md)
- [Security Architecture](docs/security/SECURITY_ARCHITECTURE.md)
- [Local Development Guide](docs/deployment/LOCAL_DEVELOPMENT.md)
- [Azure Deployment & Blue-Green Release Guide](docs/deployment/AZURE_DEPLOYMENT.md)
- [Permanent Project Engineering Rules (`AGENTS.md`)](AGENTS.md)
