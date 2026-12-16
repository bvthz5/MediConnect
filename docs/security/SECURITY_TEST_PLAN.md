# MediConnect – Security Test Plan

**Phase:** Phase 4, Step 2 — Identity Architecture Decision Approval  
**Approved Decisions:** `SDR-18`, `SDR-19`, `SDR-20`, `SDR-21`, `SDR-22`  
**Constraint:** All tests must use clearly marked synthetic test data (never real PHI).

---

## 1. Test Scope & Strategy

Tests run via `pytest` against FastAPI `TestClient`, mocked OIDC/JWKS (`httpx.MockTransport` + synthetic RSA keys), `InMemoryIdentityRepository`, and live SQL Server 2022 (`RUN_DB_INTEGRATION_TESTS=1`), verifying `TokenVerifier` (`RS256`, `iss`, `aud`, `tid`, `exp`, `nbf`, `sub`), DB-backed `UserAccount`/`UserRole`/`AccountStatus` enforcement (`SDR-18`), Doctor & Admin MFA enforcement (`SDR-20`, including `amr=["fido","mfa"]` vs `amr=["pwd"]`/missing/`acrs`), idempotent patient onboarding (`SDR-21`), Workforce staff provisioning (`staff_cli`), and strict `SDR-19` Admin boundaries.

Live end-to-end Entra verification has also confirmed HTTP `200` on `GET /api/v1/identity/me` for Patient (Entra External ID), Doctor (Entra ID + MFA), and Admin (Entra ID + MFA).

---

## 2. Required Security Test Matrix

| # | Test Category | Synthetic Scenario & Assertions |
|---|---|---|
| 1 | **Valid & Invalid Tokens (`SDR-18`)** | Valid Entra RS256 JWT (mocked JWKS) & valid `dev_mock` token succeed (`200`); malformed bearer header, empty token, or invalid `dev_mock` format return `401 Unauthorized` without internal stack traces. |
| 2 | **No Local Password / Token Storage (`SDR-18`)** | Verify `UserAccount` metadata has zero password/refresh-token columns and no `/login`, `/refresh`, or `/password-reset` routes are exposed. |
| 3 | **Expired Access Tokens (`SDR-18`)** | JWT with `exp` in the past fails validation with `401 Unauthorized`. |
| 4 | **Invalid Token Signatures & Claims (`SDR-18`)** | JWT signed with wrong RSA key, `alg: none`, wrong `iss`, or wrong `aud` is rejected with `401 Unauthorized`. |
| 5 | **Immediate Revocation via `AccountStatus` / `UserRole` (`SDR-18`)** | Setting `UserAccount.AccountStatus = 'Disabled'` or `UserRole.IsActive = 0` immediately blocks subsequent requests (`403 Forbidden`) even with a syntactically valid, unexpired JWT. |
| 6 | **Disabled / Pending Accounts (`SDR-18`)** | `AccountStatus = 'Disabled'` is rejected on all protected endpoints (`403`); `DoctorStatus = 'Inactive'` or `'Pending'` is blocked from clinical/scheduling mutations (`403`). |
| 7 | **Missing Authentication (`SDR-18`)** | Calling `/api/v1/identity/me`, `/api/v1/identity/register/patient`, or any protected endpoint without `Authorization` returns `401 Unauthorized`. |
| 8 | **Insufficient Roles & Mandatory Doctor/Admin MFA (`SDR-20`)** | `Patient` calling `Admin` or `Doctor` routes returns `403`; `Doctor` or `Admin` token missing `"mfa"` in `amr` (or missing `:mfa` in `dev_mock`) returns `403 Forbidden`; frontend-supplied MFA headers/fields are ignored. |
| 9 | **Idempotent Patient Onboarding & Spoofing Prevention (`SDR-21`)** | Authenticated `EntraExternalID` caller provisions `UserAccount` + `UserRole(Patient)` + `Patient` + `PatientConsent` (`201`); repeating the call is idempotent (`200`, no duplicate rows); unauthenticated (`401`) or `EntraID` workforce caller (`403`) cannot provision a patient profile. |
| 10 | **Cross-Patient Data Access (IDOR)** | Authenticated `Patient A` requesting `Patient B`'s profile, appointments, prescriptions, or documents returns `403 Forbidden` and logs a denied `PatientRecordAccessLog` / `AuditEvent`. |
| 11 | **Cross-Doctor Data Access** | Authenticated `Doctor A` requesting or modifying `Doctor B`'s availability slots or a patient record with no care relationship returns `403 Forbidden`. |
| 12 | **Administrator Privilege Boundaries (`SDR-19`, `SDR-22`)** | Authenticated `Admin` (with MFA) attempting to mutate `Appointment`, read `AuditEvent` / `PatientRecordAccessLog` / `MedicalDocument`, or access `ConsultationNote` / `Prescription` returns `403 Forbidden`. Verify no `Security / operations` role exists in `Role`. |
| 13 | **Rate-Limit & `dev_mock` Guard (`SDR-18`)** | Rapid repeated requests to `/api/v1/identity/register/patient` trigger rate-limiting (`429`) once enabled; verify `dev_mock` raises `401` when `ENVIRONMENT=production` or `DEV_AUTH_ALLOW_INSECURE_LOCAL=false`. |
| 14 | **Sensitive Information Leakage** | Capture structured logs and `ErrorEnvelope` responses during `401`/`403`/`500` failures; assert bearer tokens, DB passwords, connection strings, `Phone`, `NationalID`, and SAS URLs never appear in logs or response bodies. |
