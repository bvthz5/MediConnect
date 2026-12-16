# MediConnect — Phase 2 Database Implementation Plan (`DATABASE_IMPLEMENTATION_PLAN.md`)

**Status:** Ready for Mapping Approval (**Models and Alembic migration will not be created until approved**)
**Target Schema:** Database Design v2.0 (**27 tables · 177 columns · 37 FKs · 14 explicit indexes · `AppointmentSlot.RowVersion`**)
**Target Local Database:** `THAZ\MSSQLSERVER04` (SQL Server 2022 Developer, fixed TCP port `64113`, database `MediConnectDev`, login `mediconnect_app`, SQL Server Authentication)

---

## 1. Pre-Implementation Connectivity Remediation (Must Pass Before Step 5)

Pre-flight verification against `THAZ\MSSQLSERVER04` (`127.0.0.1:64113`) confirmed TCP reachability, ODBC Driver 18, `pyodbc 5.5.0`, `SQLAlchemy 2.1.10`, `MediConnectDev` (`0` user tables), and SQL login `mediconnect_app`, while uncovering **three blockers** that must be resolved before SQL Server Authentication and Alembic migrations can run:

| # | Blocker Observed | Exact Fix Required |
|---|---|---|
| **B-1** | `SERVERPROPERTY('IsIntegratedSecurityOnly') = 1` — `THAZ\MSSQLSERVER04` is currently in **Windows Authentication only** mode; SQL login `mediconnect_app` cannot authenticate over TCP until Mixed Mode is enabled. | Enable **SQL Server and Windows Authentication mode (Mixed Mode)** (`LoginMode = 2`) in SSMS (`Server Properties -> Security`) or elevated PowerShell, then restart Windows service `MSSQL$MSSQLSERVER04`. |
| **B-2** | `mediconnect_app` holds `db_datareader` + `db_datawriter` only in `MediConnectDev` (no DDL privilege for `CREATE TABLE` / `CREATE INDEX` / `alembic_version`). | Grant `db_ddladmin` to `mediconnect_app` in `MediConnectDev` for local dev migrations (or configure a dedicated local migration login with `db_ddladmin` while keeping `mediconnect_app` read/write-only at runtime): `ALTER ROLE db_ddladmin ADD MEMBER mediconnect_app;` |
| **B-3** | Root `.env` / `backend/.env` do not yet contain `DB_HOST=localhost`, `DB_PORT=64113`, `DB_NAME=MediConnectDev`, `DB_USER=mediconnect_app`, and your private `DB_PASSWORD`. | Add `DB_*` settings and your private `mediconnect_app` password to git-ignored `.env` (or `backend/.env`). Never commit `.env` or share the password in chat/logs. |

### Post-Fix Connectivity Verification Command (Run From `backend/.venv`)
Once **B-1**, **B-2**, and **B-3** are completed, we will verify all 5 criteria directly from the FastAPI runtime environment (without printing passwords):
1. TCP `127.0.0.1:64113` reachable.
2. SQL Authentication succeeds via `ODBC Driver 18 for SQL Server` + `pyodbc` + `mediconnect_app`.
3. `SELECT DB_NAME(), SUSER_SNAME(), IS_MEMBER('db_ddladmin')` confirms `MediConnectDev` access.
4. `app.database.health.check_database_health()` returns `status="healthy"`.
5. Transaction commit & rollback probe succeeds cleanly.

---

## 2. Topological Model Implementation Order (12 Owning Modules -> 27 Tables)

Models will be implemented strictly in foreign-key dependency order (parents before children), strictly inside each owning module's `models.py`:

| Wave | Module (`backend/app/modules/<mod>/models.py`) | Tables Implemented | Table Count | Foreign Key Dependencies |
|---:|---|---|---:|---|
| **Wave 1** | `identity` | `UserAccount`, `Role`, `UserRole` | 3 | Root identity tables (0 external FKs) |
| **Wave 2** | `hospital` | `Department`, `Specialization`, `HospitalConfiguration` | 3 | Root master-data tables (0 external FKs) |
| **Wave 3** | `doctor` | `Doctor`, `DoctorDepartment`, `DoctorSpecialization` | 3 | Depends on `UserAccount`, `Department`, `Specialization` |
| **Wave 4** | `patient` | `Patient`, `PatientConsent` | 2 | Depends on `UserAccount` |
| **Wave 5** | `scheduling` | `DoctorWorkingHour`, `HospitalHoliday`, `DoctorLeave`, `AppointmentSlot` | 4 | Depends on `Doctor` (implements SQL Server `ROWVERSION` + `UX_AppointmentSlot_Doctor_StartAt`) |
| **Wave 6** | `appointment` | `Appointment`, `WaitingListEntry` | 2 | Depends on `Patient`, `Doctor`, `AppointmentSlot` (implements `UX_Appointment_ActiveSlot` filtered unique index) |
| **Wave 7** | `consultation` | `Consultation`, `ConsultationNote` | 2 | Depends on `Appointment`, `Patient`, `Doctor` |
| **Wave 8** | `prescription` | `Prescription`, `PrescriptionItem` | 2 | Depends on `Consultation`, `Patient`, `Doctor`, and self-FK `Prescription` |
| **Wave 9** | `telehealth` | `TelehealthSession` | 1 | Depends on `Appointment` (1:1) |
| **Wave 10** | `documents` | `MedicalDocument` | 1 | Depends on `Patient`, `Consultation` (opt), `UserAccount` |
| **Wave 11** | `notification` | `Notification`, `NotificationDelivery` | 2 | Depends on `UserAccount`, `Appointment` (opt) |
| **Wave 12** | `audit` | `PatientRecordAccessLog`, `AuditEvent` | 2 | Depends on `Patient`, `UserAccount` |
| **Registry** | `backend/app/database/models.py` | Imports all 27 model classes in topological order | — | Imported by `backend/migrations/env.py` for Alembic discovery |

**Total:** **27 tables**, **177 columns**, **37 FKs**, **14 secondary/filtered indexes**. `reporting` owns **0 tables**.

---

## 3. SQL Server Semantics Enforced in SQLAlchemy 2.x

- **`ROWVERSION` (`AppointmentSlot.RowVersion`):** Declared with `sqlalchemy.dialects.mssql.ROWVERSION`, `nullable=False`, `server_default=FetchedValue()`, `server_onupdate=FetchedValue()` — mapped as Python `bytes` (never `datetime`), never inserted/updated by client code, automatically regenerated by SQL Server on every `UPDATE`.
- **`UNIQUEIDENTIFIER` (`AuditEvent.CorrelationID`):** Native `sqlalchemy.dialects.mssql.UNIQUEIDENTIFIER(as_uuid=True)` mapped to Python `uuid.UUID | None`.
- **`NVARCHAR` / `NVARCHAR(MAX)`:** Native `mssql.NVARCHAR(n)` and `mssql.NVARCHAR(None)`.
- **`DATETIME2(3)` & `TIME(0)`:** Native `mssql.DATETIME2(precision=3)` (UTC with `server_default=text("SYSUTCDATETIME()")`) and `mssql.TIME(precision=0)` (local hospital working hours).
- **`BIT` & `TINYINT`:** Native `mssql.BIT` and `mssql.TINYINT`.
- **Filtered Unique Index:** `Index("UX_Appointment_ActiveSlot", "SlotID", unique=True, mssql_where=text("AppointmentStatus = N'Booked'"))`.
- **Covering Unique Index:** `Index("UX_AppointmentSlot_Doctor_StartAt", "DoctorID", "StartAt", unique=True, mssql_include=["EndAt", "SlotStatus"])`.
- **Zero Cascade Deletes:** Every `ForeignKey(..., ondelete="NO ACTION", onupdate="NO ACTION")`.

---

## 4. Safety, Backup & Alembic Migration Protocol

1. **Pre-Migration Backup:** Capture a local `.bak` backup of `MediConnectDev` (even while empty/baseline) before running structural migrations, and never drop/recreate `MediConnectDev`.
2. **Generate Initial Revision:** `uv run alembic revision --autogenerate -m "initial_database_design_v2_schema"`.
3. **Mandatory Manual Review of Generated Migration Script Before Execution:**
   - Verify all 27 `CREATE TABLE` statements and exact 177 columns match `TABLE_MODEL_MAPPING.md`.
   - Verify `Identity()` on all 27 PKs (`5 INT`, `22 BIGINT`).
   - Verify all 37 `ForeignKeyConstraint` definitions specify `ondelete="NO ACTION"`, `onupdate="NO ACTION"`.
   - Verify `AppointmentSlot.RowVersion` emits SQL Server `ROWVERSION NOT NULL` (not `TIMESTAMP` or `DATETIME`).
   - Verify `UX_Appointment_ActiveSlot` emits `WHERE AppointmentStatus = N'Booked'` and `UX_AppointmentSlot_Doctor_StartAt` emits `INCLUDE (EndAt, SlotStatus)`.
   - Verify all 26 `CHECK` constraints and all 17 `UNIQUE` constraints are present.
   - Verify **zero** unintended `DROP TABLE` or `DROP COLUMN` statements.
4. **Apply & Inspect on `MediConnectDev`:**
   - `uv run alembic heads` -> single head
   - `uv run alembic upgrade head`
   - `uv run alembic current` -> matches initial revision ID
   - Query `INFORMATION_SCHEMA.TABLES`, `INFORMATION_SCHEMA.COLUMNS`, `sys.foreign_keys`, `sys.indexes`, `sys.check_constraints`, `sys.columns` (`ROWVERSION` type check) to prove 100% parity with `FINAL_DATABASE_SCHEMA.md`.

---

## 5. Verification & Automated Test Suite (Step 9)

All tests use clearly marked fictional demonstration records (`test.local` / `DEMO-*`) and clean up inside rolled-back transactions or isolated test data:
1. **Model Metadata Tests (Unit — no DB required):** Assert exact counts on `Base.metadata` (`27` tables, `177` columns, `37` FKs all `NO ACTION`, `14` named indexes, `AppointmentSlot.RowVersion` type).
2. **SQL Server Live Schema Inspection Tests (Integration):** Verify live `MediConnectDev` metadata matches `Base.metadata` and `FINAL_DATABASE_SCHEMA.md`.
3. **Relationship & `NO ACTION` Enforcement Tests (Integration):** Verify 1:1 (`Doctor`, `Patient`, `Consultation`, `TelehealthSession`), 1:N, self-referential `Prescription.SupersedesPrescriptionID`, and confirm attempting to delete a referenced parent raises `IntegrityError` (`NO ACTION`).
4. **CHECK & UNIQUE Constraint Tests (Integration):** Verify invalid status strings, `EndTime <= StartTime`, `EndAt <= StartAt`, `VersionNo <= 0`, duplicate `DepartmentName`, duplicate `PrescriptionNumber`, and duplicate `(IdentityProvider, ExternalSubjectID)` are rejected by SQL Server.
5. **Appointment Double-Booking Concurrency Tests (Integration):**
   - Spawn **two concurrent database sessions/threads** targeting the exact same `Available` `AppointmentSlot` simultaneously using a `threading.Barrier(2)`.
   - Execute the atomic booking transaction (`UPDATE AppointmentSlot SET SlotStatus='Reserved' WHERE SlotID=:id AND SlotStatus='Available' AND RowVersion=:rv` + `INSERT INTO Appointment ...`).
   - Assert **exactly 1 booking succeeds** and **exactly 1 fails with `ConflictError` / `409`**.
   - Also verify directly that inserting a second `Booked` row for the same `SlotID` violates `UX_Appointment_ActiveSlot`, while cancelling the first booking (`AppointmentStatus='Cancelled'`) permits a new `Booked` appointment on that same `SlotID`!
6. **Transaction Rollback & `ROWVERSION` Mutation Tests (Integration):** Verify `RowVersion` binary token changes on `UPDATE`, and verify failed multi-step booking rolls back slot reservation atomically.
