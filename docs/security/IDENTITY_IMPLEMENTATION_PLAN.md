# MediConnect – Identity & Security Implementation Plan

**Phase:** Phase 4 — Identity & Security (Step 3+ Roadmap)  
**Approved Decisions:** `SDR-18`, `SDR-19`, `SDR-20`, `SDR-21`, `SDR-22` (all approved in Step 2).

---

## 1. Approved Architecture Baseline & Remaining Minor Details

All five architectural decisions (`SDR-18` through `SDR-22`) are **APPROVED**:
- **`SDR-18`:** Microsoft Entra External ID (patients) + Microsoft Entra ID (doctors & admins), JWKS JWT validation, MSAL frontend, DB-backed `UserAccount` / `UserRole` / `AccountStatus` enforcement, zero local passwords/refresh-token tables.
- **`SDR-19`:** Strict DB Design v2.0 Sec 11.1 Admin boundaries (`Appointment` read-only; no direct Admin access to `AuditEvent`, `PatientRecordAccessLog`, `MedicalDocument`; conflicting Admin Portal Spec features deferred).
- **`SDR-20`:** Mandatory MFA (`amr` contains `"mfa"`) enforced at the backend for **both `Doctor` and `Admin`**; frontend MFA flags never trusted.
- **`SDR-21`:** Authenticated, idempotent patient-profile provisioning (`POST /api/v1/identity/register/patient`) using Entra External ID JWT and existing `UserAccount`, `UserRole`, `Patient`, and `PatientConsent` columns.
- **`SDR-22`:** `Security / operations` remains Azure RBAC + Azure Monitor / Log Analytics (no new `Role` row or portal).

**Approved `SDR-21` Onboarding Rules (Step 7):**
1. Mandatory `PrivacyNotice` consent using `PolicyVersion = "1.0"`; `SmsReminders` and `EmailReminders` remain optional and never auto-granted.
2. `FirstName` and `LastName` collected via Patient Portal onboarding form; `IdentityProvider`, `ExternalSubjectID`, and `Email` derived exclusively from verified Entra External ID JWT.
3. Canonical `Admin`, `Doctor`, and `Patient` roles seeded idempotently in `dbo.Role`.

---

## 2. Phased Implementation Order (Post-Approval)

### Step 3 — Backend Identity, MFA & Database Linkage (`backend/app/core/` & `backend/app/modules/identity/`)
- Update `enforce_roles` in `backend/app/core/security.py` to enforce `mfa_verified=True` for **both `Doctor` and `Admin`** (`SDR-20`).
- Implement `IdentityRepository` (`UserAccount`, `Role`, `UserRole`, `Patient`, `Doctor` queries/writes).
- Implement `IdentityService` with transactional `AuditEvent` emission (`CorrelationID`) and idempotent patient provisioning (`SDR-21`).
- Upgrade `get_current_principal` dependency to resolve JWT -> `UserAccount` -> active `UserRole`s, enforcing `AccountStatus == 'Active'` and `UserRole.IsActive == True` (`SDR-18`).
- Implement `/api/v1/identity/me`, `/api/v1/identity/register/patient`, and MFA-protected Admin `/api/v1/identity/users*` routes.
- Seed canonical `Role` rows (`Admin`, `Doctor`, `Patient`) idempotently if not yet present.

### Step 4 — Resource-Level Authorization & Audit Enforcement
- Implement reusable entitlement helpers (patient ownership, doctor care-relationship, strict `SDR-19` Admin separation-of-duties guards).
- Wire `PatientRecordAccessLog` and `AuditEvent` logging helpers for downstream modules.
- Add rate-limiting middleware and verify `backend/app/core/logging.py` PII/token scrubbing.

### Step 5 — Shared Frontend Auth Package & Portal Integration (`SDR-18`)
- Create `frontend/packages/auth/` (`@mediconnect/auth`) wrapping `@azure/msal-browser` / `@azure/msal-react` + local `dev_mock` dev adapter.
- Wire `getAccessToken` in `patient-portal`, `doctor-portal`, and `admin-portal` `src/lib/api.ts` files.
- Connect `PatientRouteGuard`, `DoctorRouteGuard`, and `AdminRouteGuard` to `@mediconnect/auth` state and build login/onboarding/MFA-prompt/logout UX.

### Step 6 — Security Verification & Regression Suite (Completed for Phase 4 Identity Foundation)
- **Verified Live End-to-End Flows:**
  - Patient Entra External ID sign-in -> MSAL PKCE -> `POST /api/v1/identity/register/patient` -> `GET /api/v1/identity/me` (`200 OK`).
  - Doctor Entra ID + MFA sign-in -> MSAL PKCE -> `GET /api/v1/identity/me` (`200 OK`, `mfa_verified=true`).
  - Hospital Admin Entra ID + MFA sign-in -> MSAL PKCE -> `GET /api/v1/identity/me` (`200 OK`, `mfa_verified=true`).
- **Known Limitations & Pending Production Configuration:**
  - Formal legal sign-off on Privacy Notice `PolicyVersion = "1.0"` before production launch.
  - Per-IP / edge rate-limiting middleware and Azure Application Gateway WAF v2 tuning for staging/production.
  - Admin directory/status/role management HTTP endpoints (`/api/v1/identity/users*`) and `PatientRecordAccessLog` wiring in clinical/portal modules (Phase 4+ / Phase 5+).
  - Cloud deployment prerequisites: Azure Key Vault secrets, Managed Identity SQL auth (`entra_managed_identity`), and production Entra redirect URIs.
- **Verification Commands:**
  - `uv run ruff check app tests migrations`
  - `uv run ruff format --check app tests migrations`
  - `uv run mypy app`
  - `RUN_DB_INTEGRATION_TESTS=1 uv run pytest -v`
  - `pnpm -r typecheck`, `pnpm -r lint`, `pnpm -r test`, `pnpm -r build`
