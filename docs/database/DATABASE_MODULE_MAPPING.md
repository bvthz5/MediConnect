# Database Design v2.0 — Schema-to-Module Mapping

**Authoritative Baseline:** `docs/reference/MediConnect_Database_Design_v2.docx`
**Database Engine:** Microsoft Azure SQL Database (`SQLAlchemy 2.x`, `Alembic`, `ODBC Driver 18 + pyodbc`)
**Baseline Counts:** **27 Tables · 177 Columns · 37 Relationships · 4 User Groups**

> [!NOTE]
> Phase 1 configures SQLAlchemy `Base` naming conventions, Azure SQL / SQL Server connectivity, and Alembic without creating tables or applying destructive migrations. All 27 ORM models and the initial Alembic migration are implemented in **Phase 2**.

---

## 1. Complete 27-Table to 13-Module Ownership Matrix

Every table has **exactly one owning backend module**. Only the owning module writes to its tables.

| # | Table (DB Design v2.0) | DB Group | Columns | Classification | Owning Backend Module | Key Integrity & Security Rules |
|---:|---|---|---:|---|---|---|
| 1 | `Department` | Admin | 4 | Public | `hospital` | `INT PK`, `UK(DepartmentName)`, `IsActive BIT` (no hard delete) |
| 2 | `Specialization` | Admin | 3 | Internal | `hospital` | `INT PK`, `UK(SpecializationName)`, `IsActive BIT` |
| 3 | `HospitalConfiguration` | Admin | 5 | Internal | `hospital` | `INT PK`, `UK(ConfigKey)`, `UpdatedAt DATETIME2(3)` UTC |
| 4 | `Doctor` | Doctor | 10 | Internal | `doctor` | `BIGINT PK`, `FK/UK(UserID)`, `UK(ProfessionalRegistrationNo)`, `DoctorStatus IN (Pending, Active, Inactive)` |
| 5 | `DoctorDepartment` | Admin | 3 | Internal | `doctor` | `BIGINT PK`, `UNIQUE(DoctorID, DepartmentID)`, `IX_DoctorDepartment_Department` |
| 6 | `DoctorSpecialization` | Admin | 3 | Internal | `doctor` | `BIGINT PK`, `UNIQUE(DoctorID, SpecializationID)`, `IX_DoctorSpecialization_Specialization` |
| 7 | `Patient` | Patient | 10 | Restricted | `patient` | `BIGINT PK`, `FK/UK(UserID)`, **Always Encrypted** on `Phone` & `NationalID` |
| 8 | `PatientConsent` | Patient | 6 | Restricted | `patient` | `BIGINT PK`, `ConsentType IN (PrivacyNotice, SmsReminders, EmailReminders)` |
| 9 | `DoctorWorkingHour` | Admin | 6 | Internal | `scheduling` | `BIGINT PK`, `CHECK(DayOfWeek BETWEEN 1 AND 7)`, `CHECK(EndTime > StartTime)`, local `TIME(0)` |
| 10 | `HospitalHoliday` | Admin | 4 | Internal | `scheduling` | `INT PK`, `UK(HolidayDate)`, `IsActive BIT` |
| 11 | `DoctorLeave` | Admin | 6 | Internal | `scheduling` | `BIGINT PK`, `CHECK(EndDate >= StartDate)`, `LeaveReason` restricted |
| 12 | `AppointmentSlot` | Doctor | 7 | Internal | `scheduling` | `BIGINT PK`, `UNIQUE(DoctorID, StartAt)`, `CHECK(EndAt > StartAt)`, **`RowVersion ROWVERSION`** concurrency guard |
| 13 | `Appointment` | Patient | 8 | Confidential | `appointment` | `BIGINT PK`, **Filtered Unique Index** `UX_Appointment_ActiveSlot (SlotID) WHERE AppointmentStatus = 'Booked'` |
| 14 | `WaitingListEntry` | Patient | 6 | Confidential | `appointment` | `BIGINT PK`, `EntryStatus IN (Waiting, Notified, Fulfilled, Cancelled)`, FIFO index on `CreatedAt` |
| 15 | `Consultation` | Doctor | 8 | Restricted | `consultation` | `BIGINT PK`, `FK/UK(AppointmentID)` (1:1), `ConsultationStatus IN (Open, Completed)` |
| 16 | `ConsultationNote` | Doctor | 6 | Restricted | `consultation` | `BIGINT PK`, `UNIQUE(ConsultationID, VersionNo)`, `CHECK(VersionNo > 0)`, append-only versions |
| 17 | `Prescription` | Doctor | 9 | Restricted | `prescription` | `BIGINT PK`, `UK(PrescriptionNumber)`, self-FK `SupersedesPrescriptionID`, private `PdfBlobKey` |
| 18 | `PrescriptionItem` | Doctor | 8 | Restricted | `prescription` | `BIGINT PK`, `CHECK(DisplayOrder > 0)` |
| 19 | `TelehealthSession` | Doctor | 8 | Confidential | `telehealth` | `BIGINT PK`, `FK/UK(AppointmentID)` (1:1), `CHECK(EndedAt >= StartedAt)`, metadata only |
| 20 | `MedicalDocument` | Patient | 10 | Restricted | `documents` | `BIGINT PK`, private `BlobObjectKey`, `IsReleased BIT` |
| 21 | `UserAccount` | System & Security | 7 | Restricted | `identity` | `BIGINT PK`, `UNIQUE(IdentityProvider, ExternalSubjectID)`, zero password storage |
| 22 | `Role` | System & Security | 3 | Internal | `identity` | `INT PK`, `UK(RoleName)` (`Admin`, `Doctor`, `Patient`) |
| 23 | `UserRole` | System & Security | 5 | Internal | `identity` | `BIGINT PK`, `UNIQUE(UserID, RoleID)`, `IsActive BIT` |
| 24 | `Notification` | System & Security | 8 | Confidential | `notification` | `BIGINT PK`, `Channel IN (SMS, Email)`, `IX_Notification_Status_Scheduled` |
| 25 | `NotificationDelivery` | System & Security | 7 | Confidential | `notification` | `BIGINT PK`, `UNIQUE(NotificationID, AttemptNumber)`, tracks ACS retries |
| 26 | `PatientRecordAccessLog` | System & Security | 9 | Restricted | `audit` | `BIGINT PK`, insert/read-only (update/delete denied), who/what/when/where |
| 27 | `AuditEvent` | System & Security | 8 | Restricted | `audit` | `BIGINT PK`, append-only, `CorrelationID UNIQUEIDENTIFIER` |

**Reporting Module (`reporting`):** Owns **0 tables** per Database Design v2.0 Appendix A (Module 10.13); performs read-only operational aggregations.

---

## 2. Mandatory Database Engineering Rules (Phase 2 Enforcement)

1. **Naming:** Singular PascalCase table names and PascalCase column names matching Database Design v2.0 verbatim.
2. **Referential Integrity:** `ON DELETE NO ACTION` and `ON UPDATE NO ACTION` on all 37 foreign keys. Zero cascade deletes.
3. **Deactivation & Versioning:** Deactivate rows with `IsActive` or status transitions; never hard-delete referenced clinical, scheduling, or audit records. `ConsultationNote` uses `VersionNo`; `Prescription` uses `SupersedesPrescriptionID`.
4. **Timestamps:** Store all timestamps in UTC using `DATETIME2(3)`. Store recurring working hours as local hospital `TIME(0)` interpreted using `HospitalConfiguration.HospitalTimeZone`.
5. **Double-Booking Defense in Depth:** Combine conditional `AppointmentSlot` update (`SlotStatus = 'Available'` + `RowVersion`) with Azure SQL filtered unique index `UX_Appointment_ActiveSlot`.
6. **Blue-Green Migration Safety:** All Alembic migrations follow **expand-and-contract** so production and staging App Service slots can safely share one Azure SQL database during swaps.

---

## 3. Portal Specification vs. Database Design v2.0 Gap Log (Resolve Before Phase 2)

Do not add unapproved columns during Phase 1. The following items appear in the Admin/Doctor Portal specs but are absent from Database Design v2.0 and require stakeholder sign-off before Phase 2 schema modeling:

| Area | Portal Spec Mention | Database Design v2.0 Baseline | Decision Needed |
|---|---|---|---|
| `Department` | Unique code, location, contact info, department head | 4 cols: `DepartmentID`, `DepartmentName`, `Description`, `IsActive` | Keep v2.0 strictly or approve v2.1 extension? |
| `Specialization` | Unique code, description, department link | 3 cols: `SpecializationID`, `SpecializationName`, `IsActive` | Keep independent or add Department link? |
| `Doctor` | Photo, qualifications, experience, languages, verification status | 10 cols (`ProfileSummary`, `ProfessionalRegistrationNo`, `DoctorStatus`) | Store in `ProfileSummary` or add structured columns? |
| `DoctorWorkingHour` / `DoctorLeave` | Breaks, buffers, slot duration, leave approval status | No break/buffer/approval columns; slot duration is `DEC-06` | Confirm `HospitalConfiguration` defaults vs. schema additions |
| `Prescription` / `PrescriptionItem` | `Draft` status, `Strength`, `Route` | `Issued/Amended/Withdrawn`; `Dosage`, `Frequency`, `Duration`, `Instructions` | Confirm whether `Strength`/`Route` stay inside `Dosage` or become columns |
| `Notification` & Support | In-app notifications, templates, Doctor Support tickets | `Channel IN ('SMS','Email')`; no template or ticket tables | Confirm deferral of in-app notifications & support tickets |
| Admin Access Matrix | Admin cancels/reschedules appointments; views audit logs & document metadata | DB v2.0 Sec 11.1 gives Admin `R` on `Appointment` and `-` on `AuditEvent`/`PatientRecordAccessLog`/`MedicalDocument` | Confirm exact RBAC policy (`DEC-26`) |
| Always Encrypted on Linux | `Patient.Phone` & `Patient.NationalID` Always Encrypted | ODBC Driver 18 + Key Vault + Entra MSI on Linux App Service | Execute Phase 2 connectivity spike (`R-07` / `ASM-04`) |
