# MediConnect – Identity & Security Architecture Audit

**Phase:** Phase 4, Step 2 — Identity Architecture Decision Approval  
**Baseline:** Database Design v2.0 (27 tables, 177 columns, 37 foreign keys; Alembic revision `874789f78b30`)  
**Scope:** Audit & approved decision register (`SDR-18` through `SDR-22`). No application code, ORM models, migrations, DDL, `.env` files, or database permissions were modified.

---

## 1. Inspected Source Documents & Existing Codebase

| Category | Artifact / Path | Key Findings |
|---|---|---|
| Business Requirements | `docs/reference/MediConnect_BRD.pdf`, `MediConnect_BRD_Professional.pdf` | Defines Patient Portal, Doctor Portal, and Hospital Administrator Portal; `BR-01` (Patient registration & authentication via Entra External ID), `BR-02` (Doctor authentication via Entra ID + MFA), `BR-04` (Admin authentication via Entra ID). |
| Database Baseline | `docs/reference/MediConnect_Database_Design_v2.docx` | Authoritative 27-table / 177-column / 37-FK schema. Table 8.1 (`UserAccount`) explicitly states passwords are never stored because sign-in is handled by Microsoft Entra. Section 11.1 defines the role-to-table access matrix (`Admin`, `Doctor`, `Patient`, `System / Functions`, `Security / operations`). |
| Portal & Project Specs | `docs/reference/MediConnect_End_to_End_Project_Description_and_4_Sprint_Plan_v1.0.pdf`, `MediConnect_Hospital_Admin_Portal_Features_and_Development_Plan_v1.0.pdf`, `MediConnect_Doctor_Portal_Features_and_Subfeatures.docx` | End-to-End Plan (Sec 4.1, 8) confirms Entra External ID + Entra ID + RBAC + audit logging. Admin Portal Spec (Sec 07, 12, 13) requests admin views for audit logs, document metadata, and administrative appointment cancellations, conflicting with DB Design v2.0 Sec 11.1 (`DEC-26` / `SDR-06` / `SDR-19`). |
| Architecture & Decisions | `AGENTS.md`, `docs/architecture/ARCHITECTURE_DECISIONS.md`, `docs/architecture/MODULAR_MONOLITH_DESIGN.md`, `docs/security/SECURITY_ARCHITECTURE.md`, `docs/database/SCHEMA_DECISION_REGISTER.md` | Enforces Entra External ID (patients) + Entra ID + MFA `amr` (doctors/admins), zero local password storage, `AUTH_MODE=dev_mock` double-lock (`ENVIRONMENT=local/development` AND `DEV_AUTH_ALLOW_INSECURE_LOCAL=true`), mandatory `PatientRecordAccessLog` / `AuditEvent` logging, and no unapproved tables/columns beyond v2.0. |
| Backend Implementation | `backend/app/core/{config.py,security.py,dependencies.py,logging.py,exceptions.py}`, `backend/app/modules/identity/{models.py,router.py}`, `backend/app/modules/{doctor,patient,hospital,audit}/models.py` | `TokenVerifier` supports `entra` (RS256 JWKS, `iss`, `aud`, `exp`, `sub`/`oid`, `roles`/`role`, `amr` `"mfa"`) and `dev_mock` (`dev:<role>:<subject>[:mfa]`). `GET /api/v1/identity/me` currently returns JWT claims only without resolving `UserAccount`, `UserRole`, `Doctor`, or `Patient` database rows. `enforce_roles` currently enforces MFA for `Doctor` only and must be extended to `Admin` per `SDR-20`. |
| Frontend Implementation | `frontend/packages/api-client/src/index.ts`, `frontend/apps/{patient,doctor,admin}-portal/src/routes/*RouteGuard.tsx` | Shared `createApiClient` injects `Authorization: Bearer <token>` and normalizes `ErrorEnvelope` into `ApiRequestError`. Portal route guards exist as UX-only checks (`DoctorRouteGuard` checks `isAuthenticated && mfaVerified`). All three portals currently return `null` from `getAccessToken` with no MSAL or login/onboarding flows wired yet. |

---

## 2. Existing Identity & Related Database Models (Database Design v2.0 Baseline)

No columns or tables are added or modified. The exact implemented SQLAlchemy 2.x models in the v2.0 baseline are:

### 2.1 `UserAccount` (`backend/app/modules/identity/models.py`)
- **Columns (7):** `UserID` (`BIGINT IDENTITY` PK), `IdentityProvider` (`NVARCHAR(30)` NOT NULL, `CK_UserAccount_IdentityProvider IN ('EntraID', 'EntraExternalID')`), `ExternalSubjectID` (`NVARCHAR(200)` NOT NULL), `Email` (`NVARCHAR(254)` NULL), `DisplayName` (`NVARCHAR(150)` NOT NULL), `AccountStatus` (`NVARCHAR(20)` NOT NULL DEFAULT `N'Active'`, `CK_UserAccount_AccountStatus IN ('Active', 'Disabled', 'Pending')`), `CreatedAt` (`DATETIME2(3)` NOT NULL).
- **Constraints:** `UQ(IdentityProvider, ExternalSubjectID)`.
- **Password / Token Fields:** **None.**

### 2.2 `Role` (`backend/app/modules/identity/models.py`)
- **Columns (3):** `RoleID` (`INT IDENTITY` PK), `RoleName` (`NVARCHAR(40)` NOT NULL UNIQUE, `CK_Role_RoleName IN ('Admin', 'Doctor', 'Patient')`), `Description` (`NVARCHAR(250)` NULL).
- **Approved Canonical Roles:** `Admin`, `Doctor`, `Patient`.

### 2.3 `UserRole` (`backend/app/modules/identity/models.py`)
- **Columns (5):** `UserRoleID` (`BIGINT IDENTITY` PK), `UserID` (`BIGINT` FK -> `UserAccount.UserID`, `NO ACTION`), `RoleID` (`INT` FK -> `Role.RoleID`, `NO ACTION`), `AssignedAt` (`DATETIME2(3)` NOT NULL), `IsActive` (`BIT` NOT NULL DEFAULT `1`).
- **Constraints:** `UQ(UserID, RoleID)`.

### 2.4 `Patient` & `PatientConsent` (`backend/app/modules/patient/models.py`)
- **`Patient` (10 cols):** `PatientID` (`BIGINT IDENTITY` PK), `UserID` (`BIGINT` FK/UQ -> `UserAccount.UserID`), `FirstName` (`NVARCHAR(100)` NOT NULL), `LastName` (`NVARCHAR(100)` NOT NULL), `DateOfBirth` (`DATE` NULL), `Phone` (`NVARCHAR(20)` NULL, Always Encrypted target), `NationalID` (`NVARCHAR(30)` NULL, Always Encrypted target), `IsActive` (`BIT` NOT NULL DEFAULT `1`), `CreatedAt` (`DATETIME2(3)`), `UpdatedAt` (`DATETIME2(3)`).
- **`PatientConsent` (6 cols):** `ConsentID` (`BIGINT IDENTITY` PK), `PatientID` (`BIGINT` FK -> `Patient.PatientID`), `ConsentType` (`NVARCHAR(40)` NOT NULL, `IN ('PrivacyNotice', 'SmsReminders', 'EmailReminders')`), `PolicyVersion` (`NVARCHAR(30)` NOT NULL), `IsGranted` (`BIT` NOT NULL), `RecordedAt` (`DATETIME2(3)`).

### 2.5 `Doctor` (`backend/app/modules/doctor/models.py`)
- **Linkage & Status:** `DoctorID` (`BIGINT` PK), `UserID` (`BIGINT` FK/UQ -> `UserAccount.UserID`), `FirstName`, `LastName`, `ProfessionalRegistrationNo` (UQ), `ProfileSummary`, `IsOnlineEnabled`, `DoctorStatus` (`IN ('Pending', 'Active', 'Inactive')`), `ActivatedAt`, `CreatedAt`.

### 2.6 `HospitalConfiguration` (`backend/app/modules/hospital/models.py`)
- **Columns:** `ConfigID` (`INT` PK), `ConfigKey` (UQ), `ConfigValue`, `Description`, `UpdatedAt`.

---

## 3. Authentication Requirements Classification Audit

| Capability | Classification | Source References | Resolution Status |
|---|---|---|---|
| **Patient registration & onboarding** | **(1) Explicitly required** | `MediConnect_BRD_Professional.pdf` (`BR-01`, `DEC-03`), `MediConnect_Database_Design_v2.docx` (Sec 8.1) | **Resolved (`SDR-21`):** Entra External ID sign-up + idempotent authenticated `Patient` profile provisioning. |
| **Doctor account provisioning** | **(1) Explicitly required** | `MediConnect_BRD_Professional.pdf` (`BR-02`), Admin Portal Spec, `AGENTS.md` | **Resolved (`SDR-18`, `SDR-20`):** Entra ID + MFA + `UserAccount` / `UserRole(Doctor)` / `Doctor`. |
| **Administrator account provisioning** | **(1) Explicitly required** | `MediConnect_BRD_Professional.pdf` (`BR-04`), `AGENTS.md`, DB Design v2.0 (Sec 8.1) | **Resolved (`SDR-18`, `SDR-20`):** Entra ID + MFA + `UserAccount` / `UserRole(Admin)`. |
| **External IdP JWT authentication & MFA** | **(1) Explicitly required** | `AGENTS.md` (Sec 4.1), `SECURITY_ARCHITECTURE.md`, `backend/app/core/security.py` | **Resolved (`SDR-18`, `SDR-20`):** RS256 JWKS JWT validation; `amr` `"mfa"` mandatory for both `Doctor` and `Admin`. |
| **Account activation & deactivation** | **(1) Explicitly required** | DB Design v2.0 (`UserAccount.AccountStatus`, `UserRole.IsActive`, `Doctor.DoctorStatus`, `Patient.IsActive`), `AGENTS.md` (Sec 3.3) | **Resolved (`SDR-18`):** Enforced on every authenticated request via DB `UserAccount` + `UserRole` lookup. |
| **Access tokens (short-lived bearer JWTs)** | **(2) Implied by existing requirement** | `AGENTS.md` (Sec 4.2), `backend/app/core/security.py` | **Resolved (`SDR-18`):** Issued by Entra, validated statelessly by FastAPI, paired with DB status check. |
| **Login and logout (portal session lifecycle)** | **(2) Implied by existing requirement** | `MediConnect_BRD_Professional.pdf` (`BR-01`, `BR-02`, `BR-04`), `frontend/apps/*` | **Resolved (`SDR-18`):** Handled via MSAL / Entra OIDC in the three React portals. |
| **Email/password authentication (local FastAPI)** | **(3) Not currently specified** *(Rejected)* | `AGENTS.md` (Sec 4.1), DB Design v2.0 (Table 8.1) | **Closed (`SDR-18`):** Explicitly excluded; no local password authentication. |
| **Password hashing (Argon2id / bcrypt)** | **(3) Not currently specified** *(Rejected)* | `AGENTS.md` (Sec 4.1), DB Design v2.0 (Table 8.1) | **Closed (`SDR-18`):** Explicitly excluded; no local password storage. |
| **Refresh tokens (backend-issued & stored)** | **(3) Not currently specified** *(Rejected)* | DB Design v2.0, `AGENTS.md` | **Closed (`SDR-18`):** Handled by Entra/MSAL; no application-managed refresh-token tables. |
| **Token expiration & immediate access revocation** | **(2) Implied by existing requirement** | `backend/app/core/security.py`, `SDR-18` | **Resolved (`SDR-18`):** JWT `exp` validated by `TokenVerifier`; immediate revocation on disablement enforced via `UserAccount.AccountStatus` check. |
| **Password reset** | **(3) Not currently specified** | `AGENTS.md` (Sec 4.1), DB Design v2.0 | **Closed (`SDR-18`):** Delegated to Microsoft Entra SSPR / External ID. |
| **Concurrent sessions** | **(3) Not currently specified** | DB Design v2.0 | **Closed (`SDR-18`):** Stateless JWT + `AccountStatus` check; no session table. |
| **Failed login handling / brute-force lockout** | **(2) Implied for API / Entra Smart Lockout** | `SECURITY_ARCHITECTURE.md`, DB Design v2.0 | **Resolved (`SDR-18`):** Credential lockout handled by Entra; edge/API rate-limiting handled by WAF v2 + FastAPI middleware. |

---

## 4. Identity Architecture Decision Register (`SDR-18` through `SDR-22`)

### `SDR-18` — Identity Provider & Authentication Model
- **Status:** **APPROVED**
- **Decision:**
  - Patients authenticate via **Microsoft Entra External ID**.
  - Doctors and Hospital Administrators authenticate via **Microsoft Entra ID**.
  - Backend validates bearer JWTs using trusted Entra issuer metadata and JWKS (`TokenVerifier`), resolves the authenticated external identity (`IdentityProvider`, `ExternalSubjectID`) against `UserAccount`, authorizes via `UserRole` and `Role`, and enforces `UserAccount.AccountStatus == 'Active'` (and `UserRole.IsActive == True`) before granting access.
  - Frontend portals use **Microsoft Authentication Library (MSAL)**.
  - Local password authentication, local password storage, and application-managed refresh-token tables **must not** be implemented.
- **Source References:** `MediConnect_BRD_Professional.pdf` (`BR-01`, `BR-02`, `BR-04`), `MediConnect_Database_Design_v2.docx` (Table 8.1), `AGENTS.md` (Sec 4.1–4.2), `docs/security/SECURITY_ARCHITECTURE.md`.
- **Rationale:** Preserves the locked 27-table Database Design v2.0 baseline, eliminates credential-storage risk, and aligns with Azure Entra native MFA and Smart Lockout.
- **Consequences:** All `/api/v1/` endpoints act as OAuth 2.0 Resource Server endpoints; `AUTH_MODE=dev_mock` remains strictly double-locked for local automated tests. No local `/login`, `/refresh`, or `/password-reset` backend endpoints or tables are created.

### `SDR-19` — Administrator Permissions & Conflict Resolution
- **Status:** **APPROVED**
- **Decision:** Follow `MediConnect_Database_Design_v2.docx` Section 11.1 and approved `SDR-06`:
  - `Appointment`: **Read-only (`R`)** for `Admin`.
  - `AuditEvent`: **No direct administrator access (`–`)**.
  - `PatientRecordAccessLog`: **No direct administrator access (`–`)**.
  - `MedicalDocument`: **No direct administrator access (`–`)**.
  - Do not silently expand administrator permissions.
- **Source References:** `MediConnect_Database_Design_v2.docx` (Sec 11.1), `docs/database/SCHEMA_DECISION_REGISTER.md` (`SDR-06`), `AGENTS.md` (Sec 4.3), `MediConnect_Hospital_Admin_Portal_Features_and_Development_Plan_v1.0.pdf` (Sec 07, 12, 13).
- **Rationale:** Enforces strict separation of duties and least privilege at the database/API boundary until formal change control reconciles portal feature requests.
- **Deferred Requirements (Require Formal Approval):**
  - Admin UI viewing of `AuditEvent` and `PatientRecordAccessLog` (Admin Portal Spec Sec 12).
  - Admin UI viewing of `MedicalDocument` metadata (Admin Portal Spec Sec 13).
  - Admin-initiated `Appointment` cancellation/rescheduling mutations (Admin Portal Spec Sec 07).

### `SDR-20` — Administrator & Doctor MFA Enforcement
- **Status:** **APPROVED**
- **Decision:**
  - Require verified Multi-Factor Authentication (MFA) for **both `Doctor` and `Admin`** identities.
  - Backend must validate Entra ID JWT `amr` claim (`"mfa"` present in `amr` array, case-insensitive) after RS256 JWKS signature, `iss`, `aud`, and `exp` verification.
  - Backend **must never** trust any frontend-provided MFA flag, header, or request-body boolean.
  - Missing or insufficient MFA assurance (when caller holds `Doctor` or `Admin` role) must be rejected with HTTP `403 Forbidden` (`AuthorizationError`), logged as a security event without leaking token contents.
  - Patients (`Patient` role via Entra External ID) follow the approved patient authentication policy (MFA not required by backend `amr` enforcement unless separately mandated in Entra External ID policy).
- **Source References:** `AGENTS.md` (Sec 4.1), `MediConnect_BRD_Professional.pdf` (`BR-02`, `BR-04`), `backend/app/core/security.py` (`_has_mfa_claim`, `enforce_roles`).
- **Rationale:** Protects privileged clinical and administrative workflows against compromised workforce credentials.
- **Consequences:** `enforce_roles` in `backend/app/core/security.py` (currently enforcing MFA only for `Doctor`) must be updated in Step 3 to enforce `mfa_verified` for `Admin` as well. Local `dev_mock` tests for `Doctor` and `Admin` must use `dev:<role>:<subject>:mfa` for authorized calls and omit `:mfa` for negative MFA tests.

### `SDR-21` — Patient Onboarding & Profile Provisioning
- **Status:** **APPROVED**
- **Decision:**
  - Patient identity creation occurs in **Microsoft Entra External ID**.
  - After successful Entra External ID authentication, support an **authenticated, idempotent** patient-profile provisioning workflow (`POST /api/v1/identity/register/patient`).
  - Backend must verify the Entra External ID bearer JWT before provisioning, prevent duplicate `(IdentityProvider, ExternalSubjectID)` or duplicate `Patient.UserID` rows, link the external identity to `UserAccount`, and create/associate `Patient` and `PatientConsent` using only existing Database Design v2.0 columns.
  - Unauthenticated callers or callers authenticating as another identity (`EntraID` staff tokens) **must never** be allowed to create a patient account for another identity.
- **Source References:** `MediConnect_BRD_Professional.pdf` (`BR-01`, `DEC-03`), `MediConnect_Database_Design_v2.docx` (Sec 8.1, `UserAccount`, `Patient`, `PatientConsent`).
- **BRD Requirement & Approved Implementation Rules (`SDR-21`):**
  - **Required by BRD:** **Yes** (`BR-01`: patient registration & authentication; `DEC-03`: patient self-registration with consent).
  - **Approved Decisions (Step 7):**
    1. **Mandatory `PrivacyNotice` Consent:** `POST /api/v1/identity/register/patient` requires explicit `PrivacyNotice` acknowledgment with `PolicyVersion = "1.0"`. `SmsReminders` and `EmailReminders` are optional and must never be auto-granted.
    2. **Name Collection:** `Patient.FirstName` and `Patient.LastName` are collected via the Patient Portal onboarding form; `IdentityProvider`, `ExternalSubjectID`, and `Email` (when present) are derived exclusively from the verified Entra External ID JWT.
    3. **Canonical Roles:** `Admin`, `Doctor`, and `Patient` are seeded idempotently in `dbo.Role`; `Patient` role is assigned exclusively by backend provisioning.

### `SDR-22` — Security / Operations Scope
- **Status:** **APPROVED**
- **Decision:** `Security / operations` remains an **Azure RBAC** and **Azure Monitor / Log Analytics** responsibility. Do **not** add a new `Role` row or create a new portal for `Security / operations`.
- **Source References:** `MediConnect_Database_Design_v2.docx` (Sec 6.2, Sec 11.1), `Role` table `CK_Role_RoleName IN ('Admin', 'Doctor', 'Patient')`.
- **Rationale:** Preserves the 3-role application model (`Admin`, `Doctor`, `Patient`) and leverages Azure-native telemetry/SIEM access controls for security operations.
- **Consequences:** No API endpoints or UI routes are created for `Security / operations`; `Role` table remains strictly 3 canonical roles.
