# MediConnect – Admin Module: Stage A1–A3 Initial Audit

**Project Root:** `C:\Users\binil\OneDrive\Desktop\MediConnect`  
**Scope:** Read-only audit of the Hospital Administrator Module (`frontend/apps/admin-portal` and supporting FastAPI Admin/Dashboard backend modules).  
**Status:** No source code, database schema, migrations, `.env` files, or Entra configurations were modified.

---

## 1. Existing Implementation Inventory & File Paths

### Frontend (`frontend/apps/admin-portal/` & Shared Packages)
- `frontend/apps/admin-portal/package.json` — Vite React 19 + TypeScript app (`@azure/msal-browser@^5.31.2`, `@azure/msal-react@^5.9.0`, `@tanstack/react-query`, `react-hook-form`, `@hookform/resolvers`, `zustand`, `react-router-dom`).
- `frontend/apps/admin-portal/.env` *(git-ignored)* & `.env.example` — Workforce Entra ID config (`tenantId: 0fce2308-ea37-48d6-9489-e2f6db9686ca`, `clientId: 7816ae89-ed31-482e-8a89-be62d2eb28d8`, `redirectUri: http://localhost:5175`, `apiScope: api://4103395f-96a3-4b31-98ba-3af1b69ddfc8/access_as_user`, `VITE_API_BASE_URL: http://127.0.0.1:8000`).
- `frontend/apps/admin-portal/src/auth/msalConfig.ts` — `PublicClientApplication` (`BrowserCacheLocation.SessionStorage`, `piiLoggingEnabled: false`), `initializeMsal()`, `acquireAdminApiAccessToken()`.
- `frontend/apps/admin-portal/src/main.tsx` — Calls `initializeMsal()` once before mounting `<App />`.
- `frontend/apps/admin-portal/src/App.tsx` — Wraps `MsalProvider`, `QueryClientProvider`, `BrowserRouter`; mounts `/` (`AdminOverviewPage`) and 6 `AdminRouteGuard`-protected placeholder routes (`/departments`, `/specializations`, `/doctors`, `/schedules`, `/configuration`, `/reporting`).
- `frontend/apps/admin-portal/src/lib/api.ts` — `adminApiClient` wired with `acquireAdminApiAccessToken`.
- `frontend/apps/admin-portal/src/layouts/AdminLayout.tsx` — Wraps `PortalShell` (`@mediconnect/ui`) with Sign In / Sign Out header controls and `Outlet`.
- `frontend/apps/admin-portal/src/routes/AdminRouteGuard.tsx` — UX-only guard checking `useIsAuthenticated()` and `inProgress`.
- `frontend/apps/admin-portal/src/features/overview/AdminOverviewPage.tsx` — Displays static foundation cards, `/api/v1/identity/me` verification status, and `/api/v1/health` connectivity status.
- `frontend/apps/admin-portal/src/features/planned/PlannedAdminModulePage.tsx` — Phase 1 empty-state placeholder component for all 6 admin routes.
- `frontend/apps/admin-portal/src/App.test.tsx` & `src/auth/msalConfig.test.ts` — 4 Vitest tests (2 MSAL unit tests, 2 App/RouteGuard tests).
- Shared packages: `frontend/packages/{ui,api-client,shared-types,validation,shared-config}`.

### Backend (`backend/app/`)
- `backend/app/core/security.py` — `TokenVerifier` (`RS256`, `iss`, `aud`, `tid`, `exp`, `nbf`, `sub`/`oid`, `amr` `"mfa"`).
- `backend/app/modules/identity/{dependencies.py,service.py,repository.py,router.py}` — `require_admin_mfa` dependency (`RoleName.ADMIN` + `mfa_verified=True` + `AccountStatus == 'Active'`), `IdentityService.ensure_resource_access` (`SDR-19` Admin restrictions), `GET /api/v1/identity/me`.
- `backend/app/modules/hospital/router.py` — Empty stub (`prefix="/hospital"`).
- `backend/app/modules/reporting/router.py` — Empty stub (`prefix="/reporting"`).
- `backend/app/modules/doctor/router.py` — Empty stub (`prefix="/doctors"`).
- `backend/app/modules/scheduling/router.py` — Empty stub (`prefix="/scheduling"`).
- `backend/app/modules/appointment/router.py` — Empty stub (`prefix="/appointments"`).
- `backend/app/modules/audit/router.py` — Empty stub (`prefix="/audit"`).

---

## 2. Audit Findings by Area (A–E)

### A. Admin Authentication
- **Working:**
  - Workforce Entra ID (`0fce2308-...`) MSAL Authorization Code + PKCE in `msalConfig.ts` with `SessionStorage` cache and `piiLoggingEnabled: false`.
  - `acquireAdminApiAccessToken()` uses `acquireTokenSilent` with `InteractionRequiredAuthError` redirect fallback and returns `accessToken` (never `idToken`).
  - `adminApiClient` attaches `Authorization: Bearer <token>` via `createApiClient` (`frontend/packages/api-client/src/index.ts`).
  - Backend `GET /api/v1/identity/me` + `require_admin_mfa` enforces `EntraID`, `tid`, `AccountStatus == 'Active'`, DB `UserRole('Admin')`, and `amr` containing `"mfa"` (`SDR-20`).
- **Incomplete / Missing:**
  - **Dedicated Admin Login Experience:** Unauthenticated visitors on `/` currently see the full top-nav shell (`AdminLayout.tsx`) with an inline Sign In button rather than a dedicated split-screen Admin Authentication landing screen.
  - **Admin Role / MFA Feedback on `/`:** If a non-Admin (e.g., `Doctor` or `Patient`) signs in on `localhost:5175` or lacks MFA, `AdminOverviewPage.tsx` calls `/api/v1/identity/me`, which succeeds for `Doctor` (`200`) without flagging that the user lacks the `Admin` role for the Admin Portal! `AdminRouteGuard.tsx` also only checks `useIsAuthenticated()` and does not check `/api/v1/identity/me` role (`Admin`) + `mfa_verified` UX state (while keeping backend as the sole security boundary).
  - **Session Expiration / `401` Recovery:** `api-client/src/index.ts` normalizes `401` into `ApiRequestError`, but `admin-portal` has no global `401` handler to trigger re-authentication when a session expires mid-use.

### B. Validation & Error Handling
- **Working:** `ApiRequestError` normalization (`frontend/packages/api-client/src/index.ts`), `StatePanel` accessible `role="alert"` / `aria-live` (`frontend/packages/ui/src/components/StatePanel.tsx`).
- **Missing:** No Admin forms or Zod schemas exist yet in `admin-portal` or `@mediconnect/validation` for department, specialization, doctor onboarding, or hospital configuration. No dedicated `401` vs `403` error recovery UI in `AdminLayout` / `AdminRouteGuard`.

### C. Dashboard & UI Layout
- **Working:** `PortalShell` (`frontend/packages/ui/src/components/PortalShell.tsx`) provides an accessible header and horizontal top navigation bar; responsive `SurfaceCard` grid in `AdminOverviewPage.tsx`.
- **Incomplete / Missing:**
  - **No Sidebar Layout:** `PortalShell` uses a top horizontal nav bar (`<nav>`), not an Admin collapsible sidebar + header user menu.
  - **No Operational Dashboard:** `AdminOverviewPage.tsx` shows Phase 1 foundation placeholders instead of real SQL Server-backed Admin KPIs (Active Departments, Active Doctors, Today's Scheduled Appointments [read-only count], Available Slots).
  - **No Charts, Data Tables, or User Profile Menu:** All 6 sub-routes render `PlannedAdminModulePage.tsx`.

### D. Backend Admin & Dashboard Readiness
- **Existing Endpoints:** Only `/api/v1/health`, `/health/live`, `/health/ready`, `/api/v1/identity/me`, and `/api/v1/identity/register/patient`.
- **Missing Endpoints:**
  - `GET /api/v1/reporting/admin-dashboard` (or `/api/v1/hospital/dashboard`) protected by `require_admin_mfa` returning real aggregated SQL Server counts (`Department`, `Specialization`, `Doctor`, read-only `Appointment` counts, `AppointmentSlot` counts) — zero fake metrics, zero PHI.
  - Hospital Master Data CRUD endpoints (`hospital/router.py`), Doctor Onboarding (`doctor/router.py`), Scheduling (`scheduling/router.py`), and Admin User Directory (`/api/v1/identity/users*`).
- **Authorized Boundaries (`SDR-19` Preserved):** `backend/app/modules/audit/router.py` and `appointment/router.py` must remain off-limits for Admin `AuditEvent`/`PatientRecordAccessLog`/`MedicalDocument` access and `Appointment` mutations.

### E. Security Issues & Gaps
1. **Portal Role Mismatch UX Gap (`Low`):** A `Doctor` with MFA can sign into `localhost:5175` and `/api/v1/identity/me` returns `200` (`roles: ["Doctor"]`), so `AdminRouteGuard` currently lets them view placeholder routes (though backend Admin endpoints will reject with `403`). Fix in Stage A1/A2 by validating `roles.includes("Admin") && mfa_verified` from `/api/v1/identity/me` in `AdminAuthContext` / `AdminRouteGuard` (UX only; backend `require_admin_mfa` remains authoritative).
2. **Stale `Phase 1 Foundation` Badge (`Cosmetic`):** `PortalShell.tsx` hardcodes `<StatusBadge tone="info">Phase 1 Foundation</StatusBadge>`.

---

## 3. Test Coverage Summary

| Area | Existing Coverage | Missing Coverage (Required for A1–A5) |
|---|---|---|
| Admin MSAL Config & Token | `msalConfig.test.ts` (2 tests: config, `accessToken`, `InteractionRequiredAuthError`) | Expired/revoked session `401` recovery test |
| Admin App & Route Guard | `App.test.tsx` (2 tests: shell sign-in, `/departments` guard) | Non-Admin role (`Doctor`/`Patient`) rejected in Admin UX & backend `403`; MFA-missing `403` handling |
| Backend Admin Auth & MFA | `test_entra_auth_foundation.py` (`adm-001` MFA, `SDR-19` boundaries) | Integration tests for Admin Dashboard API (`Admin` + MFA `200`, `Doctor` `403`, `Patient` `403`, unauthenticated `401`, no-MFA `403`, inactive `403`) |
| Admin Dashboard UI | None (`AdminOverviewPage` has only health + `/identity/me`) | Dashboard KPI cards, loading/empty/error states, responsive sidebar/header user menu |

---

## 4. Recommended Implementation Sequence (Stages A1–A5)

1. **Stage A1 — Admin Authentication & Login Experience:**
   - Add `AdminAuthProvider` (backed by MSAL + `GET /api/v1/identity/me`) verifying `Admin` role + `mfa_verified` in UX without trusting frontend claims as security.
   - Build the dedicated split-screen **Admin Authentication** login page (when unauthenticated) + clean `403 Access Denied / MFA Required` state + global `401` session-expired handling.
2. **Stage A2 — Admin Dashboard Shell & Navigation:**
   - Build a responsive Admin sidebar + top header with authenticated user menu (name, role badge `Admin · MFA Verified`, Sign Out) while keeping `PortalShell` intact for Patient/Doctor portals.
3. **Stage A3 — Backend Admin Dashboard Summary API:**
   - Implement `GET /api/v1/reporting/admin-dashboard` protected by `require_admin_mfa` querying real aggregate counts from `Department`, `Specialization`, `Doctor`, `Appointment` (read-only), and `AppointmentSlot` in `MediConnectDev`.
4. **Stage A4 — Live Admin Dashboard UI:**
   - Connect `AdminOverviewPage` to `/api/v1/reporting/admin-dashboard` with KPI cards, department/doctor status breakdown, quick actions, loading skeletons, and error/empty states.
5. **Stage A5 — End-to-End Verification & Regression Suite:**
   - Run backend `ruff`, `mypy`, `RUN_DB_INTEGRATION_TESTS=1 pytest -v`, and frontend `pnpm -r typecheck`, `lint`, `test`, `build`.

---

## 5. Proposed Admin Portal UI Design & Login Page Example

Inspired by the uploaded reference visuals (`Medical Center` illustration + split-screen `Admin Authentication` layout), adapted strictly for **Microsoft Entra ID + Mandatory MFA** (zero local password inputs):

### Login Page Concept (`AdminLoginPage.tsx` — Unauthenticated State)
- **Left Panel (50% desktop, hidden on mobile; `#0B132B` Midnight Navy):**
  - Top-left: `MediConnect` monogram (`MC`) + `Hospital Control` subtitle.
  - Center: Custom flat vector Medical Center reception/operations illustration (soft lavender/indigo `#A5B4FC` / `#6366F1` accents matching the uploaded Medical Center visual).
  - Bottom-left: `© 2026 MediConnect · Workforce Entra ID + MFA`.
- **Right Panel (50% desktop, full-width mobile; `#FFFFFF` with subtle dot-grid background):**
  - Pill badge: `● HOSPITAL ADMIN CONTROL PORTAL`
  - Heading: `Admin Authentication`
  - Subtitle: `Sign in with your Microsoft Entra ID workforce account. Multi-Factor Authentication (MFA) is enforced on the server.`
  - Primary CTA button (full-width, `#0B132B` midnight navy, rounded-xl): `SIGN IN WITH MICROSOFT ENTRA ID` (triggers `instance.loginRedirect(adminLoginRequest)`).
  - Security footer: `Protected by Microsoft Entra ID · Zero local password storage · SDR-20 MFA Enforced`.

```text
+-----------------------------------+-----------------------------------+
|  [MC] MediConnect                 |                                   |
|                                   |   (• HOSPITAL ADMIN CONTROL)      |
|      +---------------------+      |                                   |
|      |   MEDICAL CENTER    |      |      Admin Authentication         |
|      |  [flat illustration]|      |   Workforce Entra ID + MFA only   |
|      +---------------------+      |                                   |
|                                   |   [ SIGN IN WITH ENTRA ID  → ]    |
|                                   |                                   |
|  © 2026 MediConnect · v0.1.0      |   Protected by Microsoft Entra ID |
+-----------------------------------+-----------------------------------+
```

### Authenticated Admin Dashboard Layout (`AdminSidebarShell`)
- **Left Collapsible Sidebar (`#0F172A` Slate-900):** `Overview`, `Departments`, `Specializations`, `Doctors`, `Schedules & Holidays`, `Hospital Config`, `Reporting` (all active/planned badges clearly marked).
- **Top Header Bar:** Portal breadcrumb, `Entra ID · MFA Verified` pill, and User Menu (`MediConnect Admin`, `Sign Out`).
- **Dashboard Content:** 4 real-data KPI cards (`Active Departments`, `Active Doctors`, `Available Slots`, `Scheduled Appointments (Read-Only)`) + Doctor Status Summary & Quick Navigation cards.

---

**Ready for approval.** Please confirm if you would like me to proceed with implementing **Stages A1–A3** (Admin Authentication/Login UI, Admin Dashboard Sidebar Layout, and Backend Admin Dashboard Summary API + Tests).
