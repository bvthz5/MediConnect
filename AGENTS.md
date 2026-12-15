# MediConnect — Permanent Engineering Rules (`AGENTS.md`)

All contributors and AI coding agents working in this repository MUST follow these permanent architectural, security, database, and quality rules without exception.

---

## 1. Non-Negotiable Architecture & Stack Decisions

1. **Modular Monolith Backend Only:** All synchronous API business logic lives in the single FastAPI deployment under `backend/app/modules/` (13 vertical modules). **Do not** split modules into independent microservices.
2. **Event-Driven Background Workers:** Slow or asynchronous work (24h/1h reminders, cancellation processing, waiting-list offers, ACS SMS/email retries) belongs exclusively in `functions/` triggered by Azure Timer / Azure Queue Storage — **never** inside synchronous HTTP booking requests.
3. **Microsoft Azure SQL Only:** Production and migration targets are **Microsoft Azure SQL Database** (`SQLAlchemy 2.x` + `Alembic` + `ODBC Driver 18` + `pyodbc`). Local development uses SQL Server 2022 Developer in Docker (`docker-compose.yml`) or a dev Azure SQL database. **Never** substitute PostgreSQL or SQLite.
4. **Three Independent React Portals:** Keep `patient-portal`, `doctor-portal`, and `admin-portal` as separate Vite apps under `frontend/apps/` sharing common code via `frontend/packages/{ui,api-client,shared-types,validation,shared-config}`. Never duplicate shared components or types across portals.
5. **Strict Scope Boundaries:** Do **not** implement pharmacy dispensing/inventory, lab/imaging management, inpatient/bed management, billing/payments, insurance claims, emergency/triage, HL7 FHIR interfaces, multi-hospital tenancy, or Receptionist portal features unless explicitly approved via formal change control.

---

## 2. Dependency Direction & Modular Monolith Boundaries

Enforce unidirectional dependencies:
- **Presentation (`frontend/`)** -> calls `/api/v1/` only via `@mediconnect/api-client`.
- **API Routers (`modules/*/router.py`)** -> validate requests with Pydantic v2, enforce auth/RBAC dependencies, delegate to `service.py`.
- **Services (`modules/*/service.py`)** -> own business rules and transactions. **Never** import FastAPI `Request`/`Response` or concrete Azure SDK clients directly; depend on `Protocol` ports in `backend/app/integrations/`.
- **Single Table Ownership:** Only the owning module writes to its Database Design v2.0 tables (`docs/database/DATABASE_MODULE_MAPPING.md`). Cross-module access goes through the owning module's public service interface.

---

## 3. Database & Migration Rules (Database Design v2.0 Baseline)

1. Preserve the 27-table, 177-column, 37-relationship Database Design v2.0 schema baseline. Do not silently invent contradicting columns; log proposed schema extensions for approval first.
2. Follow Database Design v2.0 conventions: Singular PascalCase table names, PascalCase columns, `BIGINT`/`INT IDENTITY` PKs, `BIT` with `Is` prefix, `NVARCHAR(20)` statuses with `CHECK` constraints, UTC `DATETIME2(3)` timestamps, local `TIME(0)` working hours.
3. **Zero Cascade Deletes:** All foreign keys use `ON DELETE NO ACTION` / `ON UPDATE NO ACTION`. Preserve clinical, scheduling, and audit history via `IsActive` deactivation, `ConsultationNote.VersionNo`, and `Prescription.SupersedesPrescriptionID`.
4. **Double-Booking Protection:** Always reserve `AppointmentSlot` atomically inside one short SQL transaction checking `SlotStatus = 'Available'` and `RowVersion`, backed by filtered unique index `UX_Appointment_ActiveSlot`. Never display booking success in the UI before the backend transaction commits.
5. **Blue-Green Safe Migrations:** Write expand-and-contract Alembic migrations so staging and production App Service slots can safely share one Azure SQL database during swaps. Never run destructive migrations against remote Azure SQL without explicit review and approval.

---

## 4. Security & Healthcare Data Protection Rules

1. **Identity:** Microsoft Entra External ID for patients; Microsoft Entra ID for doctors (with mandatory MFA `amr` verification) and hospital administrators. Never build custom password storage.
2. **Backend Authorization Is Mandatory:** Frontend route guards are UX-only. Every protected FastAPI route must verify bearer JWTs, roles, Doctor MFA, and record-level entitlement independently on the server.
3. **Separation of Duties:** Hospital administrators cannot edit clinical notes or prescriptions. Doctors access patient records strictly where a care relationship exists. Patients access only their own records and released prescriptions/documents.
4. **Mandatory Audit Logging:** Every read and write of a patient record must create an immutable `PatientRecordAccessLog` entry (who, what, when, role, source IP). Sensitive administrative/clinical changes write to `AuditEvent` with `CorrelationID`.
5. **Sensitive Data & Secrets:**
   - Never commit `.env`, `local.settings.json`, private keys, tokens, or connection strings.
   - Never place secrets in `VITE_*` frontend variables.
   - Never log tokens, passwords, phone numbers, national IDs, or SAS URLs.
   - Never expose raw Blob keys publicly; issue short-lived authorized SAS links after RBAC verification.
   - Keep `AUTH_MODE=dev_mock` strictly locked behind `ENVIRONMENT=local/development` AND `DEV_AUTH_ALLOW_INSECURE_LOCAL=true`.
6. **No Real Patient Data:** Use clearly marked fictional demonstration data only (never real PHI) until formal privacy approval is granted.

---

## 5. Quality, Honesty & Verification Standards

1. **No Fake Features:** Do not build mock dashboards, fabricated metrics, or empty dummy module files and present them as implemented capabilities.
2. **Verify Before Reporting:** Never claim a command, lint check, type check, build, migration, or Bicep compile passed unless you actually executed it and inspected exit code `0`.
3. **No Unapproved Cloud Deployments:** Never execute `az deployment group create` or provision billable Azure resources without explicit user approval. Validate IaC locally with `az bicep build` and `what-if`.
4. **Required Checks Before Completing Changes:**
   - Backend: `uv run ruff check app tests migrations`, `uv run ruff format --check app tests migrations`, `uv run mypy app`, `uv run pytest`
   - Functions: `uv run ruff check .`, `uv run pytest`
   - Frontend: `pnpm -r typecheck`, `pnpm -r lint`, `pnpm -r test`, `pnpm -r build`
   - Infra / Containers: `docker compose config -q`, `.\scripts\validate-bicep.ps1`
