# MediConnect — Phase 2 Schema Decision Register (`SCHEMA_DECISION_REGISTER.md`)

**Status:** **APPROVED** (`SDR-01` – `SDR-16`: Option A; `SDR-17`: Option 1) — Mapping Review Gate Active (**no SQLAlchemy models or migrations executed yet**)
**Authoritative Schema Baseline:** `docs/reference/MediConnect_Database_Design_v2.docx` (**27 tables · 177 columns · 37 foreign keys · 14 secondary/filtered indexes · `AppointmentSlot.RowVersion`**)
**Approved Target Local Database:** Windows SQL Server 2022 Developer Edition (`THAZ\MSSQLSERVER04`, fixed TCP port `64113`, database `MediConnectDev`, login `mediconnect_app`, SQL Server Authentication)

> [!IMPORTANT]
> **Locked Governance Rule:** Phase 2 implements **Database Design v2.0 verbatim** (27 tables, 177 columns, 37 `NO ACTION` foreign keys, 14 secondary/filtered indexes, `ROWVERSION`). All portal-specific schema extensions are formally deferred to a controlled **v2.1** migration after stakeholder review.

---

## Approved Decision Matrix

| ID | Topic | Baseline Table(s) | Decision Status | Approved Resolution |
|---|---|---|---|---|
| `SDR-01` | Department Code, Location, Contact & Head | `Department` | **APPROVED (Option A)** | Keep DB v2.0 4-column baseline (`DepartmentID`, `DepartmentName`, `Description`, `IsActive`). Defer `DepartmentCode`/metadata to v2.1. |
| `SDR-02` | Specialization Code, Description & Dept Link | `Specialization` | **APPROVED (Option A)** | Keep DB v2.0 3-column baseline (`SpecializationID`, `SpecializationName`, `IsActive`) independent of `Department`. Defer v2.1 linkage. |
| `SDR-03` | Doctor Qualifications, Experience, Photo & Verification | `Doctor` | **APPROVED (Option A)** | Keep DB v2.0 10-column baseline (`ProfileSummary` + `DoctorStatus` activation lifecycle). Defer structured fields to v2.1. |
| `SDR-04` | Doctor Languages Spoken | `Doctor` | **APPROVED (Option A)** | Keep DB v2.0 baseline (languages captured in `ProfileSummary` if needed). Defer normalized language tables to v2.1. |
| `SDR-05` | Draft Prescription Status & `Strength`/`Route` | `Prescription`, `PrescriptionItem` | **APPROVED (Option A)** | Keep DB v2.0 (`PrescriptionStatus IN ('Issued','Amended','Withdrawn')`; 8-column `PrescriptionItem` with strength inside `Dosage`). |
| `SDR-06` | Admin Access to Audit Logs, Documents & Appt Edits | `AuditEvent`, `PatientRecordAccessLog`, `MedicalDocument`, `Appointment` | **APPROVED (Option A)** | Zero schema changes in Phase 2. Record administrative action reasons in `AuditEvent.EventSummary`. Finalize RBAC matrix (`DEC-26`) in Phase 3/4. |
| `SDR-07` | Appointment Slot Duration, Breaks, Buffers & Limits (`DEC-06`) | `DoctorWorkingHour`, `AppointmentSlot`, `HospitalConfiguration` | **APPROVED (Option A)** | Keep DB v2.0 6-column `DoctorWorkingHour`; store `DefaultSlotDurationMinutes=30` & `BookingWindowDays` in `HospitalConfiguration`; split intervals model breaks. |
| `SDR-08` | Doctor Leave Requests & Approval Workflow | `DoctorLeave` | **APPROVED (Option A)** | Keep DB v2.0 6-column admin-managed `DoctorLeave`. Defer doctor self-service approval workflow to v2.1. |
| `SDR-09` | Consultation Note Drafts & Structured Assessment | `ConsultationNote` | **APPROVED (Option A)** | Keep DB v2.0 append-only `ConsultationNote` (`NoteText NVARCHAR(MAX)`, `VersionNo INT`). |
| `SDR-10` | In-App Notifications & Configurable Templates | `Notification` | **APPROVED (Option A)** | Keep DB v2.0 `Channel IN ('SMS','Email')` and 5 `NotificationType` values. Defer in-app notifications & templates to v2.1. |
| `SDR-11` | Doctor Support & Assistance Tickets (Proposed) | *(None)* | **APPROVED (Option A)** | Explicitly deferred out of Release 1. Zero support-ticket tables added. |
| `SDR-12` | Waiting-List Ordering & Offer Expiry (`DEC-28`) | `WaitingListEntry`, `HospitalConfiguration` | **APPROVED (Option A)** | Keep DB v2.0 6-column FIFO `WaitingListEntry` (`IX_WaitingListEntry_Doctor`); store offer window in `HospitalConfiguration`. |
| `SDR-13` | Staff Identity Provider (`EntraID` vs `EntraExternalID`) | `UserAccount` | **RESOLVED & APPROVED (ADR-004)** | Enforce `CHECK (IdentityProvider IN ('EntraID','EntraExternalID'))` + `UNIQUE (IdentityProvider, ExternalSubjectID)`. |
| `SDR-14` | Standalone Patient Portal Spec Missing | Patient tables (`5`) | **NOTED (Authoritative)** | Patient schema governed by Database Design v2.0 Section 7, BRD, and End-to-End Plan. |
| `SDR-15` | Always Encrypted (`Phone`, `NationalID`) in Local Dev | `Patient` | **APPROVED (Option A)** | Standard `NVARCHAR(20)` / `NVARCHAR(30)` in Phase 2 Alembic migration; Always Encrypted CMK/CEK provisioning & ODBC 18 spike executed for Azure SQL in Phase 3/10. |
| `SDR-16` | Table Audit Columns & SQL Server `DEFAULT` Constraints | Master-data & timestamp tables | **APPROVED (Option A)** | Zero extra audit columns added (centralized in `AuditEvent`); safe SQL Server `DEFAULT` constraints (`SYSUTCDATETIME()` on UTC timestamps, `1` on `IsActive`, `0` on opt-in flags where explicit). |
| `SDR-17` | Local SQL Server Target | Local Dev Connectivity | **APPROVED (Option 1)** | Target Windows SQL Server 2022 Developer (`THAZ\MSSQLSERVER04`, fixed TCP port `64113`, `MediConnectDev`, `mediconnect_app`, SQL Server Auth). Explicit TCP connection without SQL Browser. |

---

## Remaining Open Operational / Business Policies (Non-Blocking for Phase 2 Schema)

These business rules from Database Design v2.0 Appendix B do **not** alter the 27-table Phase 2 schema and remain tracked for Phases 3–9:
- `DEC-03`: Patient duplicate-registration verification rule (API/service rule in Phase 6).
- `DEC-12`: Teleconsultation eligibility rules using `Doctor.IsOnlineEnabled` (Phase 9).
- `DEC-13`: Prescription amendment permissions (Phase 8).
- `DEC-14` & `DEC-23`: Data retention period and approved RPO/RTO targets (Phase 10).
- `DEC-15`: Allowed `MedicalDocument.DocumentType` & `ContentType` allow-list + upload size limit (Phase 8).
- `DEC-19`: Confirmed hospital time zone value in `HospitalConfiguration` (default sample `Asia/Kolkata`, Phase 4).
- `DEC-26`: Exact care-relationship entitlement and Admin read-access policy for audit logs (Phases 3–4).
- `DEC-28`: Waiting-list response window duration in `HospitalConfiguration` (Phase 7).

---

## Verified Local SQL Server Pre-Flight Findings (`SDR-17`)

Verified directly against `THAZ\MSSQLSERVER04` (`127.0.0.1:64113`):
1. **TCP Port `64113`:** Reachable (`127.0.0.1:64113` LISTEN).
2. **ODBC Driver 18 & Python Stack (`backend/.venv`):** `pyodbc 5.5.0`, `SQLAlchemy 2.1.10`, `Alembic 1.20.1`, `ODBC Driver 18 for SQL Server` confirmed installed.
3. **Database & Login Objects:** `MediConnectDev` exists (`0` user tables), `mediconnect_app` SQL login exists (`is_disabled = 0`), mapped in `MediConnectDev` with `db_datareader` and `db_datawriter`.
4. **Blocking Issues Found Before SQL Authentication / Migrations Can Succeed:**
   - **Blocker A — Windows-Only Authentication Mode:** `SERVERPROPERTY('IsIntegratedSecurityOnly') = 1` on `Thaz\MSSQLSERVER04`. SQL Server Authentication (`mediconnect_app`) requires switching `MSSQLSERVER04` to **SQL Server and Windows Authentication mode (Mixed Mode)** and restarting the `MSSQL$MSSQLSERVER04` service.
   - **Blocker B — Missing DDL Privilege for Migrations:** `mediconnect_app` currently holds `db_datareader` and `db_datawriter` only. Running Alembic migrations (`CREATE TABLE`, `CREATE INDEX`, `alembic_version`) requires granting `db_ddladmin` (or designating a migration login) on `MediConnectDev`.
   - **Blocker C — Missing `DB_*` Runtime Credentials in `.env` / `backend/.env`:** Neither root `.env` nor `backend/.env` currently contains `DB_HOST=localhost`, `DB_PORT=64113`, `DB_USER=mediconnect_app`, and the user's real `DB_PASSWORD`.
