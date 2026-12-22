# MediConnect — Hospital Appointment Management & Telehealth Platform

**Project Code:** `ACAD-AZR-2026-01`  
**Architecture:** Modular Monolith (FastAPI) · Three Independent React Portals · Microsoft Azure SQL Database (Cloud-Only) · Event-Driven Azure Functions

MediConnect is an enterprise hospital outpatient appointment management and telehealth platform built for Microsoft Azure PaaS. It separates **Patient**, **Doctor**, and **Hospital Administrator** workflows across dedicated React portals backed by a 13-module Python FastAPI API, a cloud-only Microsoft Azure SQL Database schema with strict multi-hospital tenant isolation, and Microsoft Entra authentication with server-side MFA enforcement.

---

## Architecture & Setup Overview

![MediConnect Architecture & Setup](assets/mediconnect-architecture-setup.jpg)

| Layer | Technology | Location |
|---|---|---|
| **Frontend Portals (3 Apps)** | React 19, TypeScript (strict), Vite 6, Tailwind CSS v4, MSAL (`@azure/msal-react`), TanStack Query, React Router, Zod | `frontend/apps/{patient,doctor,admin}-portal` |
| **Shared Frontend Packages** | Shared UI primitives, Axios API client (`401` handling), canonical TypeScript contracts, Zod schemas, Tailwind tokens | `frontend/packages/{ui,api-client,shared-types,validation,shared-config}` |
| **Backend API** | Python 3.12, FastAPI (13-module Modular Monolith), Pydantic v2, `structlog` (redacted logging) | `backend/app/` |
| **Database & Migrations** | Microsoft Azure SQL Database (Cloud-Only), SQLAlchemy 2.x, Alembic, ODBC Driver 18 + `pyodbc` | `backend/app/database/`, `backend/migrations/` |
| **Background Workers** | Azure Functions (Python v2) + Azure Queue Storage / Azurite | `functions/` |
| **Identity & Security** | Microsoft Entra External ID (Patients), Microsoft Entra ID + mandatory MFA (Doctors & Admins) | `backend/app/core/security.py`, `backend/app/modules/identity/` |
| **Infrastructure as Code** | Modular Azure Bicep (`dev` / `test` / `prod` parameter files) | `infrastructure/` |
| **CI/CD Pipelines** | Azure DevOps YAML pipelines (build, test, DB migration, blue-green slot swap) | `pipelines/` |

---

## Project Structure & Folder Use Cases

```text
MediConnect/
├── assets/                          # README diagrams and static repository visual assets
├── backend/                         # Python 3.12 FastAPI modular monolith API
│   ├── app/
│   │   ├── api/                     # Versioned API router mounting (/api/v1/*) and health probes
│   │   ├── core/                    # Config (root .env), JWT/JWKS security, exceptions, logging, dependencies
│   │   ├── database/                # SQLAlchemy Base, engine/session factory, central 27-model registry
│   │   ├── integrations/            # External service adapters (Microsoft Entra JWKS & OIDC clients)
│   │   ├── modules/                 # 13 domain modules (models, repositories, services, schemas, routers)
│   │   └── shared/                  # Canonical enums, status constants, correlation-id middleware, pagination
│   ├── migrations/                  # Alembic environment & versioned SQL Server schema migrations
│   └── tests/                       # Unit, API security, and live SQL Server integration test suites
├── frontend/                        # pnpm monorepo for all React + TypeScript portals
│   ├── apps/
│   │   ├── patient-portal/          # Patient self-service portal (Port 5173 · Entra External ID)
│   │   ├── doctor-portal/           # Doctor clinical & schedule portal (Port 5174 · Entra ID + MFA)
│   │   └── admin-portal/            # Hospital Admin Command Center (Port 5175 · Entra ID + MFA)
│   └── packages/
│       ├── api-client/              # Centralized Axios client with MSAL token injection & 401 recovery
│       ├── shared-config/           # Shared Tailwind v4 design tokens (tokens.css)
│       ├── shared-types/            # TypeScript contracts aligned with FastAPI schemas & DB v2.0
│       ├── ui/                      # Shared accessible UI primitives (StatePanel, StatusBadge, SurfaceCard)
│       └── validation/              # Reusable Zod form & payload validation schemas
├── functions/                       # Event-driven Azure Functions workers (reminders, notifications, waitlist)
├── infrastructure/                  # Azure Bicep IaC templates, networking, and environment parameters
├── pipelines/                       # Azure DevOps CI/CD YAML definitions
├── scripts/                         # PowerShell automation helpers (dev checks, DB migration, Bicep lint)
├── tests/                           # Cross-portal Playwright end-to-end smoke tests (tests/e2e/)
├── .env.example                     # Safe environment template (copy to root .env for local setup)
├── docker-compose.yml               # Local Azurite storage emulator (and optional API container)
└── Makefile                         # Developer task shortcuts
```

### Detailed Folder Purpose

| Folder | Primary Use Case |
|---|---|
| `backend/app/modules/` | Houses the 13 domain modules: `identity`, `hospital`, `doctor`, `patient`, `scheduling`, `appointment`, `consultation`, `prescription`, `telehealth`, `documents`, `notification`, `audit`, and `reporting`. Each owns its SQLAlchemy models and business logic. |
| `backend/migrations/` | Manages deterministic DDL via Alembic targeting Microsoft Azure SQL Database using a dedicated Entra migration identity (`DATABASE_MIGRATION_URL`, separated from least-privilege runtime `DATABASE_URL`). |
| `frontend/apps/patient-portal/` | Allows patients to sign up/sign in via Entra External ID, complete onboarding (`PrivacyNotice` v1.0), and manage their profile & communication consents. |
| `frontend/apps/doctor-portal/` | Dedicated workspace for MFA-verified doctors authenticated through Workforce Entra ID. |
| `frontend/apps/admin-portal/` | Hospital Operations Command Center for MFA-verified Admins: live SQL Server KPI dashboard (`GET /api/v1/reporting/admin-dashboard`), 7-day trends, slot utilization, and governance views. |
| `frontend/packages/` | Eliminates duplication across all three portals by sharing API clients, TypeScript interfaces, validation rules, and accessible UI components. |
| `functions/` | Asynchronous workers (`reminder_worker`, `notification_worker`, `cancellation_worker`, `waiting_list_worker`) decoupled from synchronous API requests. |
| `infrastructure/` | Provisions Azure App Service, Azure SQL, Key Vault, Private Endpoints, Storage, and WAF via modular Bicep. |
| `pipelines/` | Automates linting, typechecking, testing, DB migrations, and blue-green production deployments in Azure DevOps. |
| `scripts/` | Local developer automation (`dev-check.ps1`, `db-migrate.ps1`, `validate-bicep.ps1`). |
| `tests/e2e/` | Playwright browser smoke tests verifying cross-portal availability. |

---

## Prerequisites

- **Python 3.12+** and **[uv](https://docs.astral.sh/uv/)** (Python package & environment manager)
- **Node.js 20+** and **[pnpm 10/11](https://pnpm.io/)** (`corepack enable`)
- **Microsoft Azure SQL Database** access (developer IP allowlisted on the Azure SQL firewall) + **ODBC Driver 18 for SQL Server**
- **Azure CLI (`az login`)** for Microsoft Entra authentication against Azure SQL (`DB_AUTH_MODE=entra` / `entra_default`)
- **Docker Desktop** *(optional, required only if running the local Azurite storage emulator via `docker-compose.yml`)*

---

## Step-by-Step Local Setup

### Step 1 — Clone & Configure Environment Variables

MediConnect reads all backend, database, and Entra settings from the **root `.env`** file (never commit `.env`; it is Git-ignored).

```powershell
git clone https://github.com/bvthz5/MediConnect.git
cd MediConnect

# 1. Create root .env from template and fill in your local SQL Server & Entra values
Copy-Item .env.example .env

# 2. Create frontend portal .env files from their templates
Copy-Item frontend\apps\patient-portal\.env.example frontend\apps\patient-portal\.env
Copy-Item frontend\apps\doctor-portal\.env.example  frontend\apps\doctor-portal\.env
Copy-Item frontend\apps\admin-portal\.env.example   frontend\apps\admin-portal\.env
```

> **Security Note:** `.env.example` files contain safe placeholders only. Store real passwords, tenant IDs, and client IDs strictly in your local `.env` files.

### Step 2 — Configure Azure SQL Connectivity & Verify Migrations

MediConnect uses a **cloud-only Azure SQL Database architecture**. Local SQL Server, Docker SQL Server, and SQLite fallbacks are disabled.

1. Sign in to Azure CLI and select your MediConnect subscription:
   ```powershell
   az login
   az account set --subscription "<YOUR_SUBSCRIPTION_ID>"
   ```
2. Set `DATABASE_PROVIDER=azure_sql`, `DATABASE_URL`, and `DATABASE_MIGRATION_URL` in your local `.env` pointing to your Microsoft Azure SQL Database (`*.database.windows.net`) with `Encrypt=yes&TrustServerCertificate=no`.
3. Verify (or idempotently provision if missing) Azure SQL infrastructure via the dedicated infrastructure workflow:
   ```powershell
   # Verify existing Azure SQL server, firewall, Entra admin, database state, and connectivity
   .\infrastructure\scripts\provision-azure-sql.ps1

   # Optional: update your current developer workstation IP on the Azure SQL firewall
   .\infrastructure\scripts\provision-azure-sql.ps1 -EnsureFirewallRule
   ```
4. Run the Azure SQL diagnostic CLI to confirm connectivity, TLS, Alembic revision, transaction commit/rollback, and connection pool recovery:
   ```powershell
   cd backend
   uv sync --python 3.12 --extra dev
   uv run python -m app.cli.check_database
   ```
5. Apply approved migrations directly against Azure SQL (uses `DATABASE_MIGRATION_URL` / Entra auth):
   ```powershell
   cd backend
   uv run alembic current
   uv run alembic upgrade head
   ```
6. Optionally start Azurite if testing local Blob/Queue storage:
   ```powershell
   docker compose up -d azurite
   ```
7. Or run the unified cloud-only startup workflow (Azure login → resource check → diagnostics → Alembic → FastAPI + portals):
   ```powershell
   .\scripts\dev-cloud.ps1 -CheckOnly        # Preflight verification only
   .\scripts\dev-cloud.ps1 -StartPortals     # Preflight + FastAPI + all 3 portals
   # or from frontend/: pnpm dev:cloud
   ```
8. Verify live cloud database health via `GET /health/live`, `GET /health/ready`, and `GET /health/db`.

### Step 3 — Provision Workforce Staff (`Admin` / `Doctor`)

Workforce accounts (`IdentityProvider = 'EntraID'`) must be explicitly provisioned by an administrator (never self-assigned from JWT claims or frontend requests).

```powershell
cd backend

# Dry-run first to verify inputs and role mapping
uv run python -m app.modules.identity.staff_cli `
  --oid "<ENTRA_OBJECT_ID>" `
  --display-name "<FULL_NAME>" `
  --email "<WORKFORCE_EMAIL>" `
  --role Admin `
  --dry-run

# Execute provisioning (use --role Doctor for doctor accounts)
uv run python -m app.modules.identity.staff_cli `
  --oid "<ENTRA_OBJECT_ID>" `
  --display-name "<FULL_NAME>" `
  --email "<WORKFORCE_EMAIL>" `
  --role Admin
```

#### Bootstrapping Your Own Initial SuperAdmin (Team-Safe Local Onboarding)

Each developer keeps their own personal `.env` (git-ignored; **never** commit real Object IDs, emails, or secrets):

1. Obtain your immutable **Object ID (`oid`)** from **Microsoft Entra admin center -> Users -> Your User -> Object ID** (or from a decoded Entra ID token's `oid` claim).
2. Provision your account via the one-time CLI **or** optional local startup config:
   - **Option 1 — One-time CLI:**
     ```powershell
     cd backend
     uv run python -m app.modules.identity.bootstrap_superadmin `
       --oid "<YOUR_ENTRA_OBJECT_ID>" `
       --email "<YOUR_WORKFORCE_EMAIL>" `
       --display-name "<YOUR_NAME>"
     ```
   - **Option 2 — Automatic Local Startup Bootstrap (prohibited in `staging`/`production`):**
     ```env
     MEDICONNECT_BOOTSTRAP_ADMIN_ENABLED=true
     MEDICONNECT_BOOTSTRAP_ADMIN_OID=<your-entra-object-id-guid>
     MEDICONNECT_BOOTSTRAP_ADMIN_EMAIL=<your-workforce-email>
     MEDICONNECT_BOOTSTRAP_ADMIN_NAME=<your-display-name>
     ```
3. **Shared development database safety:** Keep `MEDICONNECT_BOOTSTRAP_ADMIN_ENABLED=false` by default in shared environments so only explicitly configured developer identities are provisioned, and existing accounts/roles are never overwritten. Once provisioned, normal sign-in always resolves from `dbo.UserAccount` and `dbo.UserRole` — never from bootstrap env vars.

### Step 4 — Start the Backend API & Frontend Portals

Open separate terminals for the API and each portal you want to run:

```powershell
# Terminal 1 — FastAPI Backend (http://127.0.0.1:8000)
cd backend
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# Terminal 2 — Install frontend workspace dependencies (first time only)
cd frontend
pnpm install

# Start any portal individually:
pnpm dev:patient   # http://localhost:5173
pnpm dev:doctor    # http://localhost:5174
pnpm dev:admin     # http://localhost:5175
```

Interactive OpenAPI documentation is available at `http://127.0.0.1:8000/docs` when running in local mode.

---

## Authentication & Security Model

- **Zero Local Passwords:** MediConnect stores no passwords or refresh tokens.
- **Patients:** Authenticate via **Microsoft Entra External ID** (MSAL Authorization Code + PKCE) and complete idempotent self-service onboarding (`POST /api/v1/identity/register/patient`) with explicit `PrivacyNotice` v1.0 consent.
- **Doctors & Administrators:** Authenticate via **Microsoft Entra ID** (Workforce tenant) with mandatory server-verified MFA (`amr` claim containing `mfa`), database-backed `UserRole` checks, and `AccountStatus = 'Active'` enforcement.
- **SDR-19 Clinical Boundary:** Administrators have read-only operational reporting (`GET /api/v1/reporting/admin-dashboard`) and no direct access to clinical notes, prescriptions, medical documents, `PatientRecordAccessLog`, or `AuditEvent`.

---

## Verification & Quality Checks

### Backend Checks (`backend/`)

```powershell
cd backend
uv run ruff check app tests migrations
uv run ruff format --check app tests migrations
uv run mypy app

# Unit + API tests (mocked auth/DB)
uv run pytest -v

# Full suite including live SQL Server integration tests
$env:RUN_DB_INTEGRATION_TESTS = "1"
uv run pytest -v
```

### Frontend Checks (`frontend/`)

```powershell
cd frontend
pnpm -r typecheck
pnpm -r lint
pnpm -r test
pnpm -r build
```

### Full Workspace Check

```powershell
.\scripts\dev-check.ps1
```

---

## Azure SQL Troubleshooting

- **Serverless Auto-Pause Wake-Up (`40613` / `Login timeout expired`):** The dev database uses General Purpose Serverless with a 60-minute auto-pause delay. The first connection after idle automatically resumes compute (~20–45 seconds). `backend/app/database/connection.py` automatically retries transient Serverless wake-up errors; re-run `python -m app.cli.check_database` if a cold wake-up exceeds the initial window.
- **Firewall Blocked (`40615` / Client IP not allowed):** If your workstation public IP changes, update the explicit single-IP firewall rule without opening public ranges:
  ```powershell
  .\infrastructure\scripts\provision-azure-sql.ps1 -EnsureFirewallRule
  ```
- **Entra Token / Migration Auth Failure (`18456`):** Refresh your Azure CLI session in the workforce tenant (`az login --tenant <ENTRA_STAFF_TENANT_ID>`) and verify the selected subscription (`az account show`).
- **Missing or Local `DATABASE_URL`:** MediConnect fails closed if `DATABASE_URL` is missing, points to `localhost`/`127.0.0.1`/`mssql`/`sqlite`, or disables TLS verification. Always configure `DATABASE_URL` in root `.env` pointing to `*.database.windows.net`.
