# MediConnect Architecture Decision Records (ADRs)

This document records the authoritative Phase 1 architectural decisions and resolves contradictions identified across the reference documents in `docs/reference/`.

---

## ADR-001: Python FastAPI Modular Monolith over Microservices and Legacy .NET
- **Status:** Accepted
- **Context:** Older requirement narrative referenced ASP.NET Core 8 + EF Core, while BRD CST-03 and End-to-End Plan Section 6.1 authorize Python FastAPI + SQLAlchemy 2.x + Alembic. End-to-End Plan Section 18 showed horizontal layers, whereas the architectural target requires clean domain isolation without microservices overhead.
- **Decision:** Build one FastAPI deployment structured as a **13-module Modular Monolith** with vertical domain ownership (`backend/app/modules/*`), paired with event-driven **Azure Functions** (`functions/*`) for asynchronous reminders, cancellations, waiting lists, and notification retries.
- **Consequences:** Preserves single-database ACID transactions for slot reservation while keeping strict module boundaries and zero-downtime App Service slot swaps.

## ADR-002: Microsoft Azure SQL Database as Sole Production RDBMS
- **Status:** Accepted
- **Context:** Database Design v2.0 defines 27 3NF tables, 177 columns, 37 FK relationships, SQL Server `ROWVERSION` optimistic concurrency, filtered unique indexes (`UX_Appointment_ActiveSlot`), TDE, and Always Encrypted (`Patient.Phone`, `Patient.NationalID`).
- **Decision:** Standardize on **Microsoft Azure SQL Database** accessed via **SQLAlchemy 2.x**, **Alembic**, and **Microsoft ODBC Driver 18 + pyodbc** using Entra-only Managed Identity authentication in cloud environments. For local development, use SQL Server 2022 Developer Edition in Docker (`docker-compose.yml`) or a dedicated Azure SQL dev database. **Never** substitute PostgreSQL or SQLite.
- **Consequences:** Local development exercises genuine T-SQL types (`NVARCHAR`, `DATETIME2(3)`, `ROWVERSION`, filtered unique indexes) matching Azure SQL production behavior.

## ADR-003: Three Independent React Portals in a pnpm Monorepo
- **Status:** Accepted
- **Context:** BRD v1.0 described a single React SPA on one Static Web App, while the Enterprise Phase 1 architecture specifies three independent React applications (`patient-portal`, `doctor-portal`, `admin-portal`) sharing common packages.
- **Decision:** Scaffold three independent Vite + React + TypeScript portals under `frontend/apps/` sharing `@mediconnect/{ui,api-client,shared-types,validation,shared-config}` under `frontend/packages/`. Provision three Static Web App targets in Bicep (`swa-mc-{patient,doctor,admin}-{env}`).
- **Consequences:** Isolates patient (Entra External ID) and staff (Workforce Entra ID) authentication redirect URIs, bundle sizes, and deployment blast radius while preventing UI/type duplication.

## ADR-004: Dual Identity Providers (Entra External ID for Patients; Entra ID for Staff)
- **Status:** Accepted
- **Context:** BRD Section 6.2 stated all three portals use Entra External ID, whereas Database Design v2.0 (`UserAccount.IdentityProvider`), Admin Portal Spec, Doctor Portal Spec, and End-to-End Plan specify Entra External ID for patients and Workforce Entra ID for doctors/admins.
- **Decision:** Validate JWTs from **both** trusted issuers in `backend/app/core/security.py`: `EntraExternalID` (patients) and `EntraID` (doctors with mandatory MFA `amr` claim + hospital admins). Never store passwords locally.
- **Consequences:** Matches Database Design v2.0 `UNIQUE(IdentityProvider, ExternalSubjectID)` and hospital staff governance.

## ADR-005: Safe Local Development Authentication Guardrail
- **Status:** Accepted
- **Context:** Developers need to run automated API tests locally without live Entra tenant tokens, without creating any risk of a production auth bypass.
- **Decision:** Default `AUTH_MODE=entra`. Support `AUTH_MODE=dev_mock` **only** when `ENVIRONMENT` is `local` or `development` **AND** `DEV_AUTH_ALLOW_INSECURE_LOCAL=true`. Violating either condition raises a Pydantic startup `ValidationError` and refuses to start the app.

## ADR-006: Four Private Endpoints Including Azure App Configuration
- **Status:** Accepted
- **Context:** The uploaded Architecture Diagram displays 4 private endpoints (`Storage`, `Key Vault`, `App Config`, `Azure SQL`) and BRD BR-11 specifies Azure App Configuration for feature flags.
- **Decision:** Include `infrastructure/bicep/modules/app-configuration.bicep` and wire all 4 Private Endpoints + Private DNS Zones in `infrastructure/bicep/main.bicep`.

## ADR-007: Dual Health Probe Paths (`/health/live`, `/health/ready`, `/api/v1/health`)
- **Status:** Accepted
- **Context:** BRD Section 6.1 specifies `/health/live` and `/health/ready` for App Service slot swaps and Application Gateway probes, while API consumers use `/api/v1/`.
- **Decision:** Expose `/health/live` (fast liveness, no DB call) and `/health/ready` (lightweight SQL `SELECT 1` probe returning 200 or 503) at root, plus `/api/v1/health` returning versioned service and registered module metadata.

## ADR-008: Preserve Database Design v2.0 Baseline Pending Stakeholder Schema Decisions
- **Status:** Accepted (Open for Phase 2 Refinement)
- **Context:** The Admin Portal and Doctor Portal feature specifications mention optional attributes (e.g., `DepartmentCode`, doctor `Qualifications`/`Languages`, `Draft` prescriptions, `NotificationTemplate`, `SupportTicket`) not yet present in Database Design v2.0 (27 tables, 177 columns).
- **Decision:** Treat Database Design v2.0 as the strict baseline for Phase 1 without inventing unapproved columns. Track all schema-vs-spec deltas in `docs/database/DATABASE_MODULE_MAPPING.md` for stakeholder resolution before Phase 2 migrations.
