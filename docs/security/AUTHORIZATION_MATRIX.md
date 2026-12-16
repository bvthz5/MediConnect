# MediConnect – Authorization Matrix

**Phase:** Phase 4, Step 2 — Identity Architecture Decision Approval  
**Approved Decisions:** `SDR-18`, `SDR-19`, `SDR-20`, `SDR-21`, `SDR-22`  
**Sources:** `MediConnect_Database_Design_v2.docx` (Sec 11.1), `AGENTS.md` (Sec 4.2–4.3), `docs/database/SCHEMA_DECISION_REGISTER.md` (`SDR-06`)

---

## 1. Three-Layer Authorization Model

Backend routes must enforce all three layers independently (frontend route guards are UX-only):

1. **Authentication (`SDR-18`):** Validated via `TokenVerifier` + DB `UserAccount` lookup verifying `AccountStatus == 'Active'` (except during `/identity/register/patient` onboarding before `UserAccount` exists).
2. **Role-Based Access Control & MFA (`SDR-18`, `SDR-20`):** Enforced via `require_roles(...)` against active `UserRole` records (`UserRole.IsActive == True`) and JWT `roles` claims, plus mandatory `mfa_verified == True` (`amr` contains `"mfa"`) for **both `Doctor` and `Admin`**.
3. **Resource-Level Entitlement:**
   - **Patient:** `record.PatientID == current_patient.PatientID` (and released flags where applicable).
   - **Doctor:** Active care relationship exists (`Appointment`, `Consultation`, or `Prescription` for that `PatientID` / `DoctorID`) or self-owned profile/schedule (`record.DoctorID == current_doctor.DoctorID`).
   - **Admin:** Hospital configuration, department/specialization/doctor administration, and operational reporting — **strictly barred** from clinical notes, prescriptions, medical documents, audit logs, and appointment mutations per `SDR-19` & `AGENTS.md` Sec 4.3.

---

## 2. Approved Roles (`SDR-22`)

From `Role` table CHECK constraint (`CK_Role_RoleName IN ('Admin', 'Doctor', 'Patient')`):
- **`Admin`** — Hospital Administrator (Entra ID + mandatory MFA per `SDR-20`).
- **`Doctor`** — Licensed Physician (Entra ID + mandatory MFA per `SDR-20`).
- **`Patient`** — Registered Patient (Entra External ID per `SDR-18` / `SDR-21`).
- **`System / Functions` (Non-Portal):** Azure Functions background workers operating via Managed Identity.
- **`Security / operations` (`SDR-22` Approved):** Remains an **Azure RBAC** and **Azure Monitor / Log Analytics** responsibility. No `Role` row and no portal are created for this purpose.

---

## 3. Portal & Resource Authorization Matrix (`SDR-19` Enforced)

Legend: **C** = Create, **R** = Read, **U** = Update, **D** = Soft-Deactivate / Cancel, **–** = Denied (`403 Forbidden`).

| Resource / Capability | Patient (`Patient`) | Doctor (`Doctor` + MFA) | Hospital Admin (`Admin` + MFA) | Resource-Level / Decision Rule |
|---|---|---|---|---|
| **Patient Portal Routes** | Allowed | – | – | Requires active `UserRole('Patient')`. |
| **Doctor Portal Routes** | – | Allowed (MFA req.) | – | Requires active `UserRole('Doctor')` + `mfa_verified=True`. |
| **Admin Portal Routes** | – | – | Allowed (MFA req.) | Requires active `UserRole('Admin')` + `mfa_verified=True` (`SDR-20`). |
| **Own Identity (`/identity/me`)** | R | R | R | Returns caller's `UserAccount`, active roles, and linked `PatientID`/`DoctorID`. |
| **Patient Onboarding (`/identity/register/patient`)** | C (idempotent self) | – | – | Entra External ID token required; caller provisions only their own profile (`SDR-21`). |
| **User Accounts & Roles (`UserAccount`, `UserRole`)** | – | – | R / U (status & role assignment) | Only `Admin` (with MFA) can activate/disable accounts or assign/revoke roles (`AuditEvent` logged). |
| **Hospital Config, Departments, Specializations** | R | R | C / R / U / D | Discovery for Patients & Doctors; Admin-only mutation. |
| **Doctor Profiles & Schedules (`Doctor`, `DoctorAvailability`, `AppointmentSlot`)** | R (Active doctors & Available slots) | R / U (own profile & schedule) | C / R / U / D (onboard, approve, deactivate) | Doctors mutate only their own availability/slots. |
| **Patient Profile & Medical History (`Patient`, `PatientConsent`, `PatientMedicalHistory`)** | C / R / U (own record only) | R (care-relationship patients only) | **R** (directory/admin metadata only; **no clinical edits**) | Logs `PatientRecordAccessLog`. Cross-patient access returns `403`. |
| **Appointments (`Appointment`)** | C / R / U / D (own appointments) | R / U (assigned appointments) | **R** *(Read-only per `SDR-19` / `SDR-06`)* | Admin cancellation/rescheduling is **deferred** pending formal change control (`SDR-19`). |
| **Consultation Notes (`Consultation`, `ConsultationNote`)** | R (own released/summary view) | C / R / U (own authored notes via `VersionNo`) | **–** *(Strictly denied)* | `AGENTS.md` Sec 4.3. Logs `PatientRecordAccessLog`. |
| **Electronic Prescriptions (`Prescription`, `PrescriptionItem`)** | R (own released prescriptions) | C / R / U (supersede via `SupersedesPrescriptionID`) | **–** *(Strictly denied)* | `AGENTS.md` Sec 4.3. Logs `PatientRecordAccessLog`. |
| **Telehealth Sessions (`TelehealthSession`)** | R (join own session) | C / R / U (host/manage assigned session) | **–** | Strictly scoped to the appointment's `PatientID` and `DoctorID`. |
| **Medical Documents (`MedicalDocument`)** | C / R (own documents) | R (care-relationship patient docs) | **–** *(No direct access per `SDR-19`)* | Admin metadata view is **deferred** pending formal approval (`SDR-19`). |
| **Audit Logs (`AuditEvent`, `PatientRecordAccessLog`)** | **–** | **–** | **–** *(No direct access per `SDR-19`)* | Accessed by `Security / operations` via Azure Monitor / Log Analytics (`SDR-22`). Admin portal audit UI is **deferred** (`SDR-19`). |
| **Operational Reporting** | – | – | R (aggregated metrics) | Aggregated non-PHI operational metrics only. |
