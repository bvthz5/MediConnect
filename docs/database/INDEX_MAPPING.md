# MediConnect — Complete Index, Unique Constraint & Concurrency Mapping (`INDEX_MAPPING.md`)

**Baseline:** `docs/reference/MediConnect_Database_Design_v2.docx` Section 9.1 (**14 Explicit Indexes**), Table Rules (Unique Constraints & Check Constraints), and Section 10.2 (**Atomic Booking**).

---

## 1. Explicit Secondary, Filtered & Covering Indexes (All 14 from Section 9.1)

| # | Exact Index Name (DB v2.0) | Table | Key Columns & Direction | Type / SQL Server Clause | SQLAlchemy 2.x Definition | Purpose |
|---:|---|---|---|---|---|---|
| 1 | `UX_Appointment_ActiveSlot` | `Appointment` | `SlotID` | **Filtered Unique** (`WHERE AppointmentStatus = N'Booked'`) | `Index("UX_Appointment_ActiveSlot", "SlotID", unique=True, mssql_where=text("AppointmentStatus = N'Booked'"))` | **Prevents double booking at DB engine level** |
| 2 | `UX_AppointmentSlot_Doctor_StartAt` | `AppointmentSlot` | `DoctorID`, `StartAt` | **Unique Covering** (`INCLUDE (EndAt, SlotStatus)`) | `Index("UX_AppointmentSlot_Doctor_StartAt", "DoctorID", "StartAt", unique=True, mssql_include=["EndAt", "SlotStatus"])` | Unique slot per doctor/time + covering read for free-slot search |
| 3 | `IX_Doctor_Status` | `Doctor` | `DoctorStatus` | Non-clustered | `Index("IX_Doctor_Status", "DoctorStatus")` | Active doctor directory filtering |
| 4 | `IX_DoctorDepartment_Department` | `DoctorDepartment` | `DepartmentID`, `DoctorID` | Non-clustered | `Index("IX_DoctorDepartment_Department", "DepartmentID", "DoctorID")` | Search doctors by department |
| 5 | `IX_DoctorSpecialization_Specialization` | `DoctorSpecialization` | `SpecializationID`, `DoctorID` | Non-clustered | `Index("IX_DoctorSpecialization_Specialization", "SpecializationID", "DoctorID")` | Search doctors by specialization |
| 6 | `IX_Appointment_Patient` | `Appointment` | `PatientID`, `CreatedAt DESC` | Non-clustered (descending) | `Index("IX_Appointment_Patient", "PatientID", desc("CreatedAt"))` | Patient appointment history |
| 7 | `IX_Appointment_Doctor_Status` | `Appointment` | `DoctorID`, `AppointmentStatus` | Non-clustered | `Index("IX_Appointment_Doctor_Status", "DoctorID", "AppointmentStatus")` | Doctor daily schedule & status filter |
| 8 | `IX_WaitingListEntry_Doctor` | `WaitingListEntry` | `DoctorID`, `PreferredDate`, `EntryStatus`, `CreatedAt` | Non-clustered | `Index("IX_WaitingListEntry_Doctor", "DoctorID", "PreferredDate", "EntryStatus", "CreatedAt")` | FIFO waiting-list processing on cancellation |
| 9 | `IX_Consultation_Patient` | `Consultation` | `PatientID`, `StartedAt DESC` | Non-clustered (descending) | `Index("IX_Consultation_Patient", "PatientID", desc("StartedAt"))` | Entitled patient clinical history |
| 10 | `IX_Prescription_Patient` | `Prescription` | `PatientID`, `PrescribedAt DESC` | Non-clustered (descending) | `Index("IX_Prescription_Patient", "PatientID", desc("PrescribedAt"))` | Patient prescription history |
| 11 | `IX_MedicalDocument_Patient` | `MedicalDocument` | `PatientID`, `UploadedAt DESC` | Non-clustered (descending) | `Index("IX_MedicalDocument_Patient", "PatientID", desc("UploadedAt"))` | Patient medical document list |
| 12 | `IX_Notification_Status_Scheduled` | `Notification` | `NotificationStatus`, `ScheduledAt` | Non-clustered | `Index("IX_Notification_Status_Scheduled", "NotificationStatus", "ScheduledAt")` | Timer worker 24h / 1h reminder scan |
| 13 | `IX_PatientRecordAccessLog_Patient` | `PatientRecordAccessLog` | `PatientID`, `AccessedAt DESC` | Non-clustered (descending) | `Index("IX_PatientRecordAccessLog_Patient", "PatientID", desc("AccessedAt"))` | Patient record access audit review |
| 14 | `IX_AuditEvent_OccurredAt` | `AuditEvent` | `OccurredAt DESC` | Non-clustered (descending) | `Index("IX_AuditEvent_OccurredAt", desc("OccurredAt"))` | Chronological audit event review |

> [!NOTE]
> `AppointmentSlot(DoctorID, StartAt)` uniqueness is satisfied directly by `UX_AppointmentSlot_Doctor_StartAt` (Index #2, `UNIQUE ... INCLUDE (EndAt, SlotStatus)`) so we do **not** create a redundant duplicate `UQ_AppointmentSlot_DoctorID_StartAt` constraint.

---

## 2. Primary Key Clustered Indexes (All 27 Tables)

All 27 tables have explicit single-column surrogate `IDENTITY(1,1)` primary keys (`PK_<TableName>`):
- **`INT IDENTITY(1,1)` (5 lookup/config tables):** `Department`, `Specialization`, `HospitalHoliday`, `HospitalConfiguration`, `Role`.
- **`BIGINT IDENTITY(1,1)` (22 operational/transactional/audit tables):** `DoctorDepartment`, `DoctorSpecialization`, `DoctorWorkingHour`, `DoctorLeave`, `Doctor`, `AppointmentSlot`, `Consultation`, `ConsultationNote`, `Prescription`, `PrescriptionItem`, `TelehealthSession`, `Patient`, `PatientConsent`, `Appointment`, `WaitingListEntry`, `MedicalDocument`, `UserAccount`, `UserRole`, `Notification`, `NotificationDelivery`, `PatientRecordAccessLog`, `AuditEvent`.

---

## 3. Explicit Unique Constraints (14 Table-Level Constraints)

| # | Table | Constraint Name | Columns | Purpose |
|---:|---|---|---|---|
| 1 | `UserAccount` | `UQ_UserAccount_IdentityProvider_ExternalSubjectID` | `(IdentityProvider, ExternalSubjectID)` | Unique Entra identity per provider |
| 2 | `Role` | `UQ_Role_RoleName` | `(RoleName)` | Fixed unique role catalog |
| 3 | `UserRole` | `UQ_UserRole_UserID_RoleID` | `(UserID, RoleID)` | Prevent duplicate role assignments |
| 4 | `Department` | `UQ_Department_DepartmentName` | `(DepartmentName)` | Unique hospital department names |
| 5 | `Specialization` | `UQ_Specialization_SpecializationName` | `(SpecializationName)` | Unique specialization names |
| 6 | `HospitalConfiguration` | `UQ_HospitalConfiguration_ConfigKey` | `(ConfigKey)` | Unique setting keys |
| 7 | `HospitalHoliday` | `UQ_HospitalHoliday_HolidayDate` | `(HolidayDate)` | One holiday entry per date |
| 8 | `Doctor` | `UQ_Doctor_UserID` | `(UserID)` | 1:1 link to `UserAccount` |
| 9 | `Doctor` | `UQ_Doctor_ProfessionalRegistrationNo` | `(ProfessionalRegistrationNo)` | Unique medical license/reg number |
| 10 | `DoctorDepartment` | `UQ_DoctorDepartment_DoctorID_DepartmentID` | `(DoctorID, DepartmentID)` | Prevent duplicate doctor-department links |
| 11 | `DoctorSpecialization` | `UQ_DoctorSpecialization_DoctorID_SpecializationID` | `(DoctorID, SpecializationID)` | Prevent duplicate doctor-specialization links |
| 12 | `Patient` | `UQ_Patient_UserID` | `(UserID)` | 1:1 link to `UserAccount` |
| 13 | `Consultation` | `UQ_Consultation_AppointmentID` | `(AppointmentID)` | At most 1 consultation per appointment |
| 14 | `ConsultationNote` | `UQ_ConsultationNote_ConsultationID_VersionNo` | `(ConsultationID, VersionNo)` | Strictly unique monotonic note versions |
| 15 | `Prescription` | `UQ_Prescription_PrescriptionNumber` | `(PrescriptionNumber)` | Unique printed prescription identifier |
| 16 | `TelehealthSession` | `UQ_TelehealthSession_AppointmentID` | `(AppointmentID)` | At most 1 telehealth session per appointment |
| 17 | `NotificationDelivery` | `UQ_NotificationDelivery_NotificationID_AttemptNumber` | `(NotificationID, AttemptNumber)` | Unique attempt sequence per notification |

*(Total: 17 unique constraints + `UX_AppointmentSlot_Doctor_StartAt` unique covering index + `UX_Appointment_ActiveSlot` filtered unique index.)*

---

## 4. Check Constraints Catalogue (All 22 Explicit CHECK Rules)

| # | Table | Constraint Name | T-SQL Expression |
|---:|---|---|---|
| 1 | `UserAccount` | `CK_UserAccount_IdentityProvider` | `IdentityProvider IN (N'EntraID', N'EntraExternalID')` |
| 2 | `UserAccount` | `CK_UserAccount_AccountStatus` | `AccountStatus IN (N'Active', N'Disabled', N'Pending')` |
| 3 | `Role` | `CK_Role_RoleName` | `RoleName IN (N'Admin', N'Doctor', N'Patient')` |
| 4 | `Doctor` | `CK_Doctor_DoctorStatus` | `DoctorStatus IN (N'Pending', N'Active', N'Inactive')` |
| 5 | `DoctorWorkingHour` | `CK_DoctorWorkingHour_DayOfWeek` | `DayOfWeek BETWEEN 1 AND 7` |
| 6 | `DoctorWorkingHour` | `CK_DoctorWorkingHour_TimeRange` | `EndTime > StartTime` |
| 7 | `DoctorLeave` | `CK_DoctorLeave_DateRange` | `EndDate >= StartDate` |
| 8 | `AppointmentSlot` | `CK_AppointmentSlot_TimeRange` | `EndAt > StartAt` |
| 9 | `AppointmentSlot` | `CK_AppointmentSlot_SlotStatus` | `SlotStatus IN (N'Available', N'Reserved', N'Blocked')` |
| 10 | `PatientConsent` | `CK_PatientConsent_ConsentType` | `ConsentType IN (N'PrivacyNotice', N'SmsReminders', N'EmailReminders')` |
| 11 | `Appointment` | `CK_Appointment_AppointmentMode` | `AppointmentMode IN (N'InPerson', N'Online')` |
| 12 | `Appointment` | `CK_Appointment_AppointmentStatus` | `AppointmentStatus IN (N'Booked', N'Completed', N'Cancelled', N'NoShow')` |
| 13 | `WaitingListEntry` | `CK_WaitingListEntry_EntryStatus` | `EntryStatus IN (N'Waiting', N'Notified', N'Fulfilled', N'Cancelled')` |
| 14 | `Consultation` | `CK_Consultation_ConsultationStatus` | `ConsultationStatus IN (N'Open', N'Completed')` |
| 15 | `Consultation` | `CK_Consultation_CompletedAt` | `CompletedAt IS NULL OR CompletedAt >= StartedAt` |
| 16 | `ConsultationNote` | `CK_ConsultationNote_VersionNo` | `VersionNo > 0` |
| 17 | `Prescription` | `CK_Prescription_PrescriptionStatus` | `PrescriptionStatus IN (N'Issued', N'Amended', N'Withdrawn')` |
| 18 | `PrescriptionItem` | `CK_PrescriptionItem_DisplayOrder` | `DisplayOrder > 0` |
| 19 | `TelehealthSession` | `CK_TelehealthSession_SessionStatus` | `SessionStatus IN (N'Scheduled', N'Started', N'Completed', N'Failed')` |
| 20 | `TelehealthSession` | `CK_TelehealthSession_EndedAt` | `EndedAt IS NULL OR StartedAt IS NULL OR EndedAt >= StartedAt` |
| 21 | `Notification` | `CK_Notification_NotificationType` | `NotificationType IN (N'Confirmation', N'Reminder24h', N'Reminder1h', N'Cancellation', N'WaitingList')` |
| 22 | `Notification` | `CK_Notification_Channel` | `Channel IN (N'SMS', N'Email')` |
| 23 | `Notification` | `CK_Notification_NotificationStatus` | `NotificationStatus IN (N'Queued', N'Sent', N'Failed', N'Cancelled')` |
| 24 | `NotificationDelivery` | `CK_NotificationDelivery_AttemptNumber` | `AttemptNumber > 0` |
| 25 | `NotificationDelivery` | `CK_NotificationDelivery_DeliveryStatus` | `DeliveryStatus IN (N'Accepted', N'Delivered', N'Failed')` |
| 26 | `PatientRecordAccessLog` | `CK_PatientRecordAccessLog_AccessAction` | `AccessAction IN (N'View', N'Create', N'Update')` |

---

## 5. Double-Booking Concurrency Architecture (`ROWVERSION` + Filtered Unique Index)

Booking uses **two independent database-enforced concurrency layers** inside one short SQL Server transaction:
1. **Optimistic Concurrency Guard (`AppointmentSlot.RowVersion`):**
   - `AppointmentSlot.RowVersion` is a native SQL Server `ROWVERSION` column (`8-byte` auto-incrementing database binary token, **never** a datetime).
   - The booking transaction executes a conditional `UPDATE AppointmentSlot SET SlotStatus = N'Reserved' WHERE SlotID = :slot_id AND SlotStatus = N'Available' AND RowVersion = :expected_row_version`.
   - If `rowcount == 0`, the slot was concurrently modified or reserved -> immediately roll back and raise `ConflictError` (`HTTP 409`).
2. **Hard Structural Guard (`UX_Appointment_ActiveSlot`):**
   - Even if two callers attempted an insert directly, SQL Server's filtered unique index `CREATE UNIQUE NONCLUSTERED INDEX UX_Appointment_ActiveSlot ON Appointment(SlotID) WHERE AppointmentStatus = N'Booked'` physically blocks a second active `Booked` row for the same `SlotID` (`SQL Server Error 2601`), while still allowing historical `Cancelled`/`Completed` rows for that `SlotID`.
