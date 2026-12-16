# MediConnect – Authentication Architecture

**Phase:** Phase 4, Step 2 — Identity Architecture Decision Approval  
**Approved Decisions:** `SDR-18`, `SDR-19`, `SDR-20`, `SDR-21`, `SDR-22`  
**Baseline:** Modular Monolith (`backend/app/modules/identity/`), Database Design v2.0 (27 tables), `AGENTS.md`

---

## 1. Approved Identity & Authentication Architecture (`SDR-18`, `SDR-20`)

Per `SDR-18`, `SDR-20`, `AGENTS.md`, `MediConnect_BRD_Professional.pdf`, and `MediConnect_Database_Design_v2.docx` (Table 8.1):
- **Patients:** Authenticate with **Microsoft Entra External ID** (OIDC / OAuth 2.0 Authorization Code + PKCE via MSAL in `patient-portal`).
- **Doctors & Hospital Administrators:** Authenticate with **Microsoft Entra ID** (workforce tenant via MSAL in `doctor-portal` and `admin-portal`).
- **Mandatory Workforce MFA (`SDR-20`):** Both `Doctor` and `Admin` identities MUST present verified MFA in their Entra ID JWT.
  - **Exact Accepted Token Claim:** `amr` (Authentication Methods References) claim must be a JSON array containing `"mfa"` (case-insensitive check in `_has_mfa_claim`).
  - **Zero Frontend Trust:** Backend never trusts any frontend-supplied MFA flag, header, or body field; MFA assurance is derived solely from the signature-verified Entra JWT `amr` claim (or `:mfa` suffix in local `dev_mock` mode).
  - **Insufficient MFA Handling:** Missing `"mfa"` in `amr` for a `Doctor` or `Admin` caller is rejected with HTTP `403 Forbidden` (`AuthorizationError`), logged with `CorrelationID`, and denied access to protected routes.
  - **Patients:** Follow Entra External ID patient authentication policy (backend does not require `"mfa"` in `amr` for `Patient`).
- **Backend Identity Resolution (`SDR-18`):** FastAPI validates RS256 JWKS bearer JWTs via `TokenVerifier`, resolves `(IdentityProvider, ExternalSubjectID)` against `UserAccount`, loads active `UserRole` + `Role` rows, and enforces `UserAccount.AccountStatus == 'Active'` and `UserRole.IsActive == True` before granting access.
- **No Local Credentials (`SDR-18`):** Local password authentication, local password hashing/storage, and application-managed refresh-token tables are **not** part of MediConnect.
- **Local Development (`dev_mock`):** Strictly double-locked behind `ENVIRONMENT in ('local', 'development')` **AND** `DEV_AUTH_ALLOW_INSECURE_LOCAL=true` (`backend/app/core/config.py`), accepting `dev:<role>:<subject>[:mfa]`.

---

## 2. Patient Onboarding Architecture (`SDR-21`)

- **Identity Creation:** Handled by Microsoft Entra External ID self-service sign-up.
- **Authenticated Profile Provisioning:** After Entra External ID sign-in, `patient-portal` invokes `POST /api/v1/identity/register/patient` with the caller's Entra External ID bearer JWT.
- **Server-Side Guarantees:**
  1. Verifies the Entra External ID JWT (`IdentityProvider == 'EntraExternalID'`); rejects unauthenticated callers (`401`) and workforce `EntraID` tokens (`403`).
  2. Derives `(IdentityProvider, ExternalSubjectID)` exclusively from the verified JWT (`oid` / `sub`)—never from request body fields—preventing any caller from provisioning an account for another identity.
  3. Executes **idempotently** within a single SQL transaction: if `UserAccount` + `UserRole(Patient)` + `Patient` already exist for `(EntraExternalID, ExternalSubjectID)`, returns the existing linked profile (`200 OK`) without creating duplicates (`UQ(IdentityProvider, ExternalSubjectID)` and `UQ(Patient.UserID)`).
  4. Uses only existing Database Design v2.0 columns on `UserAccount`, `UserRole`, `Patient`, and `PatientConsent`.

---

## 3. Security Controls Summary

| Control | Approved Design & Implementation |
|---|---|
| **JWT Validation** | `TokenVerifier._verify_entra_jwt` verifies RS256 signature via cached JWKS (`jwks_cache_ttl_seconds=3600`), `iss`, `aud`, `exp`, `sub`/`oid`, `roles`/`role`, and `amr` (`"mfa"`). Rejects `alg: none`, expired tokens, and untrusted issuers with `401`. |
| **Account Status & Immediate Revocation** | Every protected request checks `UserAccount.AccountStatus == 'Active'` and `UserRole.IsActive == True` in SQL Server so disabling an account or revoking a role takes effect immediately even before JWT `exp`. |
| **Brute-Force & Rate Limiting** | Credential brute-force protection is handled by Microsoft Entra Smart Lockout. Edge rate limiting is provided by Azure Application Gateway WAF v2; FastAPI adds rate limiting on `/api/v1/identity/register/patient` and public discovery endpoints. |
| **CORS Configuration** | Explicitly configured via `Settings.cors_origins` per portal origin (`patient-portal`, `doctor-portal`, `admin-portal`). |
| **Security-Sensitive Logging** | `backend/app/core/logging.py` scrubs `Authorization` headers, bearer tokens, `Phone`, `NationalID`, and SAS URLs. Logs include `CorrelationID` and failure reason codes only. |
| **AuditEvent & Access Logging** | Account status changes, role assignments, patient onboarding, and authorization/MFA denials emit immutable `AuditEvent` rows with `CorrelationID`. Patient record reads/writes emit `PatientRecordAccessLog`. |
| **Secret Management & SQL Injection** | Secrets reside in Azure Key Vault (cloud) or git-ignored `.env` (local). All SQL queries use SQLAlchemy 2.x parameterized queries (`pyodbc`). |

---

## 4. Backend Module Architecture (`backend/app/modules/identity/`)

```text
backend/app/
├── core/
│   ├── config.py           # Settings (Entra tenants/issuers/audiences, dev_mock double-lock, CORS)
│   ├── security.py         # AuthenticatedUser, TokenVerifier, enforce_roles (Doctor + Admin MFA)
│   └── dependencies.py     # bearer_scheme, get_token_verifier, get_current_user, require_roles
└── modules/identity/
    ├── models.py           # [Existing] UserAccount, Role, UserRole
    ├── schemas.py          # CurrentPrincipalResponse, PatientOnboardingRequest/Response, UserSummaryResponse, StatusUpdateRequest, RoleUpdateRequest
    ├── repository.py       # IdentityRepository (UserAccount, Role, UserRole, Patient, Doctor queries)
    ├── service.py          # IdentityService (principal resolution, idempotent patient provisioning, role/status updates + AuditEvent)
    ├── dependencies.py     # get_identity_service, get_current_principal (DB-backed AccountStatus + Role + MFA check)
    └── router.py           # /api/v1/identity/* endpoints
```

---

## 5. Shared Frontend Authentication Architecture (`SDR-18`)

- **Shared Package (`frontend/packages/auth/`):** Wraps `@azure/msal-browser` / `@azure/msal-react` (plus local `dev_mock` adapter behind `VITE_AUTH_MODE=dev_mock` in local dev only).
- **API Client Integration:** Passes `getAccessToken` into `createApiClient({ baseUrl, getAccessToken })` in `@mediconnect/api-client`, handling `acquireTokenSilent` and standardized `401` (re-authenticate) / `403` (access denied / MFA required) handling.
- **Portal Route Guards:** `PatientRouteGuard`, `DoctorRouteGuard`, and `AdminRouteGuard` remain UX-only convenience guards; backend enforces all authentication, MFA, RBAC, and resource entitlement independently.
