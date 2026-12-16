# MediConnect – Authentication & Identity API Specification

**Phase:** Phase 4, Step 2 — Identity Architecture Decision Approval  
**Approved Decisions:** `SDR-18`, `SDR-19`, `SDR-20`, `SDR-21`, `SDR-22`  
**Base Prefix:** `/api/v1/identity`  
**Status:** Specification only (no endpoints implemented yet beyond the existing `/api/v1/identity/me` stub).

---

## 1. Approved Entra + Database Design v2.0 Endpoints (`SDR-18`, `SDR-20`, `SDR-21`)

All endpoints use Pydantic v2 schemas, return standard `ErrorEnvelope` on failure, and validate bearer JWTs via `TokenVerifier`. Per `SDR-18`, **no local `/login`, `/refresh`, `/logout`, or `/password-reset` backend endpoints exist.**

### 1.1 `GET /api/v1/identity/me`
- **Purpose:** Resolve the authenticated caller's JWT identity against `UserAccount`, active `UserRole`s, and linked `PatientID` / `DoctorID` in `MediConnectDev`.
- **Authentication:** Required (`Authorization: Bearer <jwt>`).
- **Authorization:**
  - Any authenticated user with `AccountStatus == 'Active'`.
  - If caller has `Doctor` or `Admin` role, verified MFA (`amr` contains `"mfa"`) is **required** (`SDR-20`).
  - If first-time Entra External ID patient has no `UserAccount` yet, returns `is_registered: false` (`patient_id: null`, `user_id: null`) so the frontend can route to onboarding (`SDR-21`).
- **Request:** None (bearer token only).
- **Response (`200 OK`):**
  - `user_id` (`int | null`), `subject_id` (`str`), `identity_provider` (`'EntraID' | 'EntraExternalID'`), `email` (`str | null`), `display_name` (`str | null`), `account_status` (`'Active' | 'Disabled' | 'Pending' | null`), `roles` (`list[str]`), `mfa_verified` (`bool`), `patient_id` (`int | null`), `doctor_id` (`int | null`), `is_registered` (`bool`).
- **Validation & Errors:** `401 Unauthorized` (missing/expired/invalid JWT), `403 Forbidden` (`AccountStatus == 'Disabled'` or `Doctor`/`Admin` missing MFA).

### 1.2 `POST /api/v1/identity/register/patient` (`SDR-21`)
- **Purpose:** Authenticated, **idempotent** patient-profile provisioning after Entra External ID sign-up (`BR-01`, `DEC-03`, `SDR-21`). Creates/associates `UserAccount` (`IdentityProvider='EntraExternalID'`, `AccountStatus='Active'`), `UserRole` (`Patient`), `Patient`, and `PatientConsent` records using only existing Database Design v2.0 columns, and writes `AuditEvent`.
- **Authentication:** Required (valid Entra External ID bearer JWT).
- **Authorization:** Caller must have `IdentityProvider == 'EntraExternalID'` (or `dev_mock` `Patient` in local dev). Identity is derived strictly from the verified JWT `(IdentityProvider, ExternalSubjectID)` — callers can never provision an account for another identity.
- **Request Fields (mapped strictly to existing `Patient` & `PatientConsent` columns):**
  - `first_name` (`str`, 1–100, stripped/normalized -> `Patient.FirstName`)
  - `last_name` (`str`, 1–100, stripped/normalized -> `Patient.LastName`)
  - `privacy_notice_accepted` (`Literal[True]` -> creates `PatientConsent(ConsentType='PrivacyNotice', PolicyVersion='1.0', IsGranted=True)`)
  - `sms_reminders_consent` (`bool = False` -> optional; creates `PatientConsent(ConsentType='SmsReminders', PolicyVersion='1.0', IsGranted=...)` only if explicitly provided/granted)
  - `email_reminders_consent` (`bool = False` -> optional; creates `PatientConsent(ConsentType='EmailReminders', PolicyVersion='1.0', IsGranted=...)` only if explicitly provided/granted)
- **Idempotency & Response:**
  - `201 Created` on initial provisioning, or `200 OK` with existing `{ user_id, patient_id, subject_id, identity_provider, account_status, roles: ["Patient"], already_registered }` if `(EntraExternalID, ExternalSubjectID)` is already provisioned.
- **Validation & Errors:** `422` (blank names or `privacy_notice_accepted != true`), `401` (unauthenticated/invalid JWT), `403` (`EntraID` workforce token or `Disabled`/`Pending` `UserAccount`).

### 1.3 `GET /api/v1/identity/users`
- **Purpose:** Paginated directory of `UserAccount` records with active roles and status for Hospital Administrators.
- **Authentication:** Required (Entra ID JWT).
- **Authorization:** `Admin` role + verified MFA (`amr` contains `"mfa"`, `SDR-20`) + `AccountStatus == 'Active'`.
- **Request Query Params:** `page` (`int >= 1`), `page_size` (`int`, 1–100), `account_status` (`'Active' | 'Disabled' | 'Pending' | null`), `role` (`'Admin' | 'Doctor' | 'Patient' | null`), `search` (`str | null`).
- **Response (`200 OK`):** Paginated list of `{ user_id, identity_provider, email, display_name, account_status, roles, created_at }` + pagination metadata.
- **Validation & Errors:** `401`, `403` (non-Admin or missing MFA).

### 1.4 `PATCH /api/v1/identity/users/{user_id}/status`
- **Purpose:** Activate or soft-disable a `UserAccount` (`AccountStatus = 'Active' | 'Disabled' | 'Pending'`), writing an immutable `AuditEvent` with `CorrelationID`.
- **Authentication:** Required (Entra ID JWT).
- **Authorization:** `Admin` role + verified MFA (`SDR-20`). Admin cannot disable their own active `Admin` account (`409 Conflict`).
- **Request Fields:** `account_status` (`'Active' | 'Disabled' | 'Pending'`), `reason` (`str`, 3–500).
- **Response (`200 OK`):** `user_id`, `account_status`, `updated_at`.
- **Validation & Errors:** `401`, `403` (non-Admin or missing MFA), `404` (`UserAccount` not found), `409` (self-disablement blocked), `422`.

### 1.5 `PUT /api/v1/identity/users/{user_id}/roles`
- **Purpose:** Assign or deactivate `UserRole` entries (`Admin`, `Doctor`, `Patient`) via `UserRole.IsActive` without deleting history, writing `AuditEvent`.
- **Authentication:** Required (Entra ID JWT).
- **Authorization:** `Admin` role + verified MFA (`SDR-20`). Admin cannot strip their own `Admin` role (`409 Conflict`).
- **Request Fields:** `roles` (`list[Literal['Admin', 'Doctor', 'Patient']]`, non-empty), `reason` (`str`, 3–500).
- **Response (`200 OK`):** `user_id`, `active_roles` (`list[str]`).
- **Validation & Errors:** `401`, `403` (non-Admin or missing MFA), `404`, `409` (self-demotion blocked), `422`.
