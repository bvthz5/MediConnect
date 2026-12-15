# MediConnect Security Architecture

Aligned with BRD `BR-04`, Database Design v2.0 Section 11, and the uploaded Architecture Diagram.

---

## 1. Identity & Authentication Architecture

| User / Workload | Identity Provider | Protocol / Credential | Notes |
|---|---|---|---|
| **Patient** | Microsoft Entra External ID (`EntraExternalID`) | OIDC Authorization Code + PKCE -> RS256 Bearer JWT | Self-service sign-up; mapped via `UserAccount(IdentityProvider, ExternalSubjectID)` |
| **Doctor** | Microsoft Entra ID (`EntraID`) | OIDC + **Mandatory MFA (`amr` contains `mfa`)** -> RS256 Bearer JWT | Backend rejects Doctor requests without MFA verification |
| **Hospital Administrator** | Microsoft Entra ID (`EntraID`) | OIDC -> RS256 Bearer JWT | Business administration only; separate from IT cloud administration |
| **IT Operations / DevOps** | Workforce Entra ID + Workload Identity Federation | Azure RBAC & OIDC Federation | Zero stored client secrets in Azure DevOps pipelines |
| **App Service & Functions** | System/User-Assigned Managed Identities | Azure AD OAuth2 tokens (`SQL_COPT_SS_ACCESS_TOKEN`, Storage/KV RBAC) | Zero hardcoded passwords or connection secrets |

**No Local Passwords:** MediConnect never stores, hashes, or resets user passwords. Microsoft Entra is the sole identity authority.

---

## 2. Authorization & Separation of Duties

1. **Backend Is the Sole Security Boundary:** Frontend route guards (`PatientRouteGuard`, `DoctorRouteGuard`, `AdminRouteGuard`) exist purely for user experience. Every protected FastAPI endpoint validates the bearer JWT signature via cached JWKS (`backend/app/integrations/entra/jwks.py`) and enforces `require_roles(...)` plus resource-level ownership/care-relationship checks.
2. **Separation of Duties:**
   - **Hospital Administrators** manage master data, doctor onboarding, schedules, and configuration — they **cannot** edit clinical notes or prescriptions.
   - **Doctors** access patient history strictly where an authorized care relationship exists (`BRL-19`, `DEC-26`).
   - **Patients** access only their own profile, appointments, and explicitly released prescriptions/documents (`IsReleased = 1`).
3. **No Self-Elevation:** Users cannot assign or alter their own `UserRole` records.

---

## 3. Data Protection & Encryption

| Layer | Control | Implementation |
|---|---|---|
| **In Transit** | TLS 1.2+ everywhere | `httpsOnly: true`, `minimalTlsVersion: '1.2'`, `DB_ENCRYPT=true`, `DB_TRUST_SERVER_CERTIFICATE=false` in cloud |
| **At Rest (Database)** | Transparent Data Encryption (TDE) | Enabled by default in `infrastructure/bicep/modules/sql-database.bicep` |
| **Column-Level PII** | SQL Server **Always Encrypted** | Designed for `Patient.Phone` and `Patient.NationalID` (`DB_ALWAYS_ENCRYPTED=true` -> `ColumnEncryption=Enabled` in ODBC Driver 18; early Linux + Key Vault verification spike scheduled in Phase 2) |
| **Files & PDFs** | Private Azure Blob Storage | `allowBlobPublicAccess: false`, `publicNetworkAccess: 'Disabled'`, short-lived authorized SAS URLs only; raw `BlobObjectKey` never exposed publicly |
| **Secrets** | Azure Key Vault (RBAC) | Soft delete (90d), purge protection, private endpoint; zero secrets in code, `.env` committed files, or `VITE_*` variables |
| **Logging** | PII & Token Scrubbing | `backend/app/core/logging.py` automatically redacts `authorization`, `password`, `token`, `phone`, `national_id`, `sas_token`, etc. |

---

## 4. Network Isolation

- **Public Entry Only at Edge:** Application Gateway WAF v2 (`OWASP 3.2`) in `snet-appgw` is the sole public API ingress.
- **Private Data Plane:** Azure SQL, Azure Storage, Azure Key Vault, and Azure App Configuration all disable public network access and expose Private Endpoints inside `snet-private-endpoints` with linked Private DNS Zones.
- **Outbound VNet Integration:** App Service Linux and Azure Functions integrate with `snet-app-integration` (`vnetRouteAllEnabled: true`).

---

## 5. Audit & Accountability (`BR-04`)

- **`PatientRecordAccessLog`:** Every read (`View`) and write (`Create`, `Update`) of a patient record logs `PatientID`, `ActorUserID`, `ActorRole`, `ResourceType`, `ResourceID`, `AccessAction`, `SourceIPAddress`, and UTC `AccessedAt`.
- **`AuditEvent`:** Append-only log of sensitive changes (roles, doctor activation, prescriptions, consultations, hospital config) correlated with `X-Correlation-ID`.
- **Immutability:** The application database principal receives `INSERT` and `SELECT` only on audit tables (`UPDATE`/`DELETE` denied).

---

## 6. Safe Local Development Authentication Guardrail

For local automated testing without live Entra tenants, `backend/app/core/config.py` supports `AUTH_MODE=dev_mock`, protected by **two mandatory runtime locks**:
1. `ENVIRONMENT` **must** be `local` or `development`, **AND**
2. `DEV_AUTH_ALLOW_INSECURE_LOCAL` **must** be explicitly set to `true`.

If `AUTH_MODE=dev_mock` is configured in `test`, `staging`, or `production` — or without the explicit opt-in flag — the FastAPI application **refuses to start** with a Pydantic `ValidationError` (verified by unit tests in `backend/tests/unit/test_config_and_database.py`).
