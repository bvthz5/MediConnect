# MediConnect — Complete Foreign Key & Relationship Mapping (`RELATIONSHIP_MAPPING.md`)

**Baseline:** `docs/reference/MediConnect_Database_Design_v2.docx` Section 4.2 (**37 Foreign Key Relationships**) & Section 9.2 (**Referential Integrity**)

> [!IMPORTANT]
> **Universal Referential Integrity Rule (Database Design v2.0 Section 9.2):**
> - Every single one of the **37 foreign keys** uses **`ON DELETE NO ACTION`** and **`ON UPDATE NO ACTION`**.
> - **Zero cascade deletes** anywhere in the database or SQLAlchemy ORM (`passive_deletes=True`, never `cascade="all, delete-orphan"`).
> - Historical clinical, scheduling, identity, and audit records are preserved via `IsActive`, status transitions, `ConsultationNote.VersionNo`, and `Prescription.SupersedesPrescriptionID`.
> - Note on SQL Server multiple cascade paths: Because every FK uses `NO ACTION`, SQL Server's multiple-cascade-path restriction (`Msg 1785`) is naturally satisfied across diamond relationships (e.g., `UserAccount` -> `Doctor`/`Patient` -> `Appointment` -> `Consultation` -> `Prescription` / `MedicalDocument`).

---

## 1. Complete 37-Foreign-Key Catalogue

| # | Parent Table (One) | Child Table (Many / One) | Child FK Column | Nullable? | Cardinality | Constraint Name (`NAMING_CONVENTION`) | Delete / Update Rule | SQLAlchemy Relationships (Parent <-> Child) |
|---:|---|---|---|---|---|---|---|---|
| 1 | `Doctor` | `DoctorDepartment` | `DoctorID` | NOT NULL | 1 : N | `FK_DoctorDepartment_DoctorID_Doctor` | `NO ACTION` / `NO ACTION` | `Doctor.department_links` <-> `DoctorDepartment.doctor` |
| 2 | `Department` | `DoctorDepartment` | `DepartmentID` | NOT NULL | 1 : N | `FK_DoctorDepartment_DepartmentID_Department` | `NO ACTION` / `NO ACTION` | `Department.doctor_links` <-> `DoctorDepartment.department` |
| 3 | `Doctor` | `DoctorSpecialization` | `DoctorID` | NOT NULL | 1 : N | `FK_DoctorSpecialization_DoctorID_Doctor` | `NO ACTION` / `NO ACTION` | `Doctor.specialization_links` <-> `DoctorSpecialization.doctor` |
| 4 | `Specialization` | `DoctorSpecialization` | `SpecializationID` | NOT NULL | 1 : N | `FK_DoctorSpecialization_SpecializationID_Specialization` | `NO ACTION` / `NO ACTION` | `Specialization.doctor_links` <-> `DoctorSpecialization.specialization` |
| 5 | `Doctor` | `DoctorWorkingHour` | `DoctorID` | NOT NULL | 1 : N | `FK_DoctorWorkingHour_DoctorID_Doctor` | `NO ACTION` / `NO ACTION` | `Doctor.working_hours` <-> `DoctorWorkingHour.doctor` |
| 6 | `Doctor` | `DoctorLeave` | `DoctorID` | NOT NULL | 1 : N | `FK_DoctorLeave_DoctorID_Doctor` | `NO ACTION` / `NO ACTION` | `Doctor.leaves` <-> `DoctorLeave.doctor` |
| 7 | `UserAccount` | `Doctor` | `UserID` | NOT NULL | **1 : 1** (`UK`) | `FK_Doctor_UserID_UserAccount` | `NO ACTION` / `NO ACTION` | `UserAccount.doctor_profile` (`uselist=False`) <-> `Doctor.user_account` |
| 8 | `Doctor` | `AppointmentSlot` | `DoctorID` | NOT NULL | 1 : N | `FK_AppointmentSlot_DoctorID_Doctor` | `NO ACTION` / `NO ACTION` | `Doctor.appointment_slots` <-> `AppointmentSlot.doctor` |
| 9 | `Appointment` | `Consultation` | `AppointmentID` | NOT NULL | **1 : 1** (`UK`) | `FK_Consultation_AppointmentID_Appointment` | `NO ACTION` / `NO ACTION` | `Appointment.consultation` (`uselist=False`) <-> `Consultation.appointment` |
| 10 | `Patient` | `Consultation` | `PatientID` | NOT NULL | 1 : N | `FK_Consultation_PatientID_Patient` | `NO ACTION` / `NO ACTION` | `Patient.consultations` <-> `Consultation.patient` |
| 11 | `Doctor` | `Consultation` | `DoctorID` | NOT NULL | 1 : N | `FK_Consultation_DoctorID_Doctor` | `NO ACTION` / `NO ACTION` | `Doctor.consultations` <-> `Consultation.doctor` |
| 12 | `Consultation` | `ConsultationNote` | `ConsultationID` | NOT NULL | 1 : N | `FK_ConsultationNote_ConsultationID_Consultation` | `NO ACTION` / `NO ACTION` | `Consultation.notes` <-> `ConsultationNote.consultation` |
| 13 | `Doctor` | `ConsultationNote` | `AuthorDoctorID` | NOT NULL | 1 : N | `FK_ConsultationNote_AuthorDoctorID_Doctor` | `NO ACTION` / `NO ACTION` | `Doctor.authored_notes` <-> `ConsultationNote.author_doctor` |
| 14 | `Consultation` | `Prescription` | `ConsultationID` | NOT NULL | 1 : N | `FK_Prescription_ConsultationID_Consultation` | `NO ACTION` / `NO ACTION` | `Consultation.prescriptions` <-> `Prescription.consultation` |
| 15 | `Patient` | `Prescription` | `PatientID` | NOT NULL | 1 : N | `FK_Prescription_PatientID_Patient` | `NO ACTION` / `NO ACTION` | `Patient.prescriptions` <-> `Prescription.patient` |
| 16 | `Doctor` | `Prescription` | `DoctorID` | NOT NULL | 1 : N | `FK_Prescription_DoctorID_Doctor` | `NO ACTION` / `NO ACTION` | `Doctor.prescriptions` <-> `Prescription.doctor` |
| 17 | `Prescription` | `Prescription` | `SupersedesPrescriptionID` | **NULL** | **1 : N (self)** | `FK_Prescription_SupersedesPrescriptionID_Prescription` | `NO ACTION` / `NO ACTION` | `Prescription.supersedes_prescription` (`remote_side=[prescription_id]`) <-> `Prescription.amended_by` |
| 18 | `Prescription` | `PrescriptionItem` | `PrescriptionID` | NOT NULL | 1 : N | `FK_PrescriptionItem_PrescriptionID_Prescription` | `NO ACTION` / `NO ACTION` | `Prescription.items` <-> `PrescriptionItem.prescription` |
| 19 | `Appointment` | `TelehealthSession` | `AppointmentID` | NOT NULL | **1 : 1** (`UK`) | `FK_TelehealthSession_AppointmentID_Appointment` | `NO ACTION` / `NO ACTION` | `Appointment.telehealth_session` (`uselist=False`) <-> `TelehealthSession.appointment` |
| 20 | `UserAccount` | `Patient` | `UserID` | NOT NULL | **1 : 1** (`UK`) | `FK_Patient_UserID_UserAccount` | `NO ACTION` / `NO ACTION` | `UserAccount.patient_profile` (`uselist=False`) <-> `Patient.user_account` |
| 21 | `Patient` | `PatientConsent` | `PatientID` | NOT NULL | 1 : N | `FK_PatientConsent_PatientID_Patient` | `NO ACTION` / `NO ACTION` | `Patient.consents` <-> `PatientConsent.patient` |
| 22 | `Patient` | `Appointment` | `PatientID` | NOT NULL | 1 : N | `FK_Appointment_PatientID_Patient` | `NO ACTION` / `NO ACTION` | `Patient.appointments` <-> `Appointment.patient` |
| 23 | `Doctor` | `Appointment` | `DoctorID` | NOT NULL | 1 : N | `FK_Appointment_DoctorID_Doctor` | `NO ACTION` / `NO ACTION` | `Doctor.appointments` <-> `Appointment.doctor` |
| 24 | `AppointmentSlot` | `Appointment` | `SlotID` | NOT NULL | 1 : N *(1 active)* | `FK_Appointment_SlotID_AppointmentSlot` | `NO ACTION` / `NO ACTION` | `AppointmentSlot.appointments` <-> `Appointment.slot` |
| 25 | `Patient` | `WaitingListEntry` | `PatientID` | NOT NULL | 1 : N | `FK_WaitingListEntry_PatientID_Patient` | `NO ACTION` / `NO ACTION` | `Patient.waiting_list_entries` <-> `WaitingListEntry.patient` |
| 26 | `Doctor` | `WaitingListEntry` | `DoctorID` | NOT NULL | 1 : N | `FK_WaitingListEntry_DoctorID_Doctor` | `NO ACTION` / `NO ACTION` | `Doctor.waiting_list_entries` <-> `WaitingListEntry.doctor` |
| 27 | `Patient` | `MedicalDocument` | `PatientID` | NOT NULL | 1 : N | `FK_MedicalDocument_PatientID_Patient` | `NO ACTION` / `NO ACTION` | `Patient.medical_documents` <-> `MedicalDocument.patient` |
| 28 | `Consultation` | `MedicalDocument` | `ConsultationID` | **NULL** | 1 : N (opt) | `FK_MedicalDocument_ConsultationID_Consultation` | `NO ACTION` / `NO ACTION` | `Consultation.medical_documents` <-> `MedicalDocument.consultation` |
| 29 | `UserAccount` | `MedicalDocument` | `UploadedByUserID` | NOT NULL | 1 : N | `FK_MedicalDocument_UploadedByUserID_UserAccount` | `NO ACTION` / `NO ACTION` | `UserAccount.uploaded_documents` <-> `MedicalDocument.uploaded_by_user` |
| 30 | `UserAccount` | `UserRole` | `UserID` | NOT NULL | 1 : N | `FK_UserRole_UserID_UserAccount` | `NO ACTION` / `NO ACTION` | `UserAccount.user_roles` <-> `UserRole.user_account` |
| 31 | `Role` | `UserRole` | `RoleID` | NOT NULL | 1 : N | `FK_UserRole_RoleID_Role` | `NO ACTION` / `NO ACTION` | `Role.user_roles` <-> `UserRole.role` |
| 32 | `UserAccount` | `Notification` | `RecipientUserID` | NOT NULL | 1 : N | `FK_Notification_RecipientUserID_UserAccount` | `NO ACTION` / `NO ACTION` | `UserAccount.notifications` <-> `Notification.recipient_user` |
| 33 | `Appointment` | `Notification` | `AppointmentID` | **NULL** | 1 : N (opt) | `FK_Notification_AppointmentID_Appointment` | `NO ACTION` / `NO ACTION` | `Appointment.notifications` <-> `Notification.appointment` |
| 34 | `Notification` | `NotificationDelivery` | `NotificationID` | NOT NULL | 1 : N | `FK_NotificationDelivery_NotificationID_Notification` | `NO ACTION` / `NO ACTION` | `Notification.deliveries` <-> `NotificationDelivery.notification` |
| 35 | `Patient` | `PatientRecordAccessLog` | `PatientID` | NOT NULL | 1 : N | `FK_PatientRecordAccessLog_PatientID_Patient` | `NO ACTION` / `NO ACTION` | `Patient.access_logs` <-> `PatientRecordAccessLog.patient` |
| 36 | `UserAccount` | `PatientRecordAccessLog` | `ActorUserID` | NOT NULL | 1 : N | `FK_PatientRecordAccessLog_ActorUserID_UserAccount` | `NO ACTION` / `NO ACTION` | `UserAccount.record_access_logs` <-> `PatientRecordAccessLog.actor_user` |
| 37 | `UserAccount` | `AuditEvent` | `ActorUserID` | **NULL** | 1 : N (opt) | `FK_AuditEvent_ActorUserID_UserAccount` | `NO ACTION` / `NO ACTION` | `UserAccount.audit_events` <-> `AuditEvent.actor_user` |

---

## 2. Entity-Relationship Diagram (All 27 Tables & 37 Relationships)

```mermaid
erDiagram
    UserAccount ||--o{ UserRole : "holds"
    Role ||--o{ UserRole : "assigned via"
    UserAccount ||--o| Doctor : "staff login"
    UserAccount ||--o| Patient : "patient login"
    UserAccount ||--o{ MedicalDocument : "uploads"
    UserAccount ||--o{ Notification : "receives"
    UserAccount ||--o{ PatientRecordAccessLog : "actor"
    UserAccount ||--o{ AuditEvent : "actor (optional)"

    Department ||--o{ DoctorDepartment : "contains"
    Doctor ||--o{ DoctorDepartment : "belongs to"
    Specialization ||--o{ DoctorSpecialization : "classifies"
    Doctor ||--o{ DoctorSpecialization : "specializes in"

    Doctor ||--o{ DoctorWorkingHour : "recurring hours"
    Doctor ||--o{ DoctorLeave : "leave periods"
    Doctor ||--o{ AppointmentSlot : "owns slots"

    Patient ||--o{ PatientConsent : "records consent"
    Patient ||--o{ Appointment : "books"
    Doctor ||--o{ Appointment : "treats"
    AppointmentSlot ||--o{ Appointment : "reserved by (1 active)"
    Patient ||--o{ WaitingListEntry : "waits"
    Doctor ||--o{ WaitingListEntry : "requested doctor"

    Appointment ||--o| Consultation : "results in"
    Patient ||--o{ Consultation : "seen in"
    Doctor ||--o{ Consultation : "conducts"
    Consultation ||--o{ ConsultationNote : "versioned notes"
    Doctor ||--o{ ConsultationNote : "authors"

    Consultation ||--o{ Prescription : "issues"
    Patient ||--o{ Prescription : "prescribed to"
    Doctor ||--o{ Prescription : "prescribes"
    Prescription ||--o{ Prescription : "supersedes (optional)"
    Prescription ||--o{ PrescriptionItem : "contains lines"

    Appointment ||--o| TelehealthSession : "video call"
    Patient ||--o{ MedicalDocument : "owns"
    Consultation ||--o{ MedicalDocument : "linked to (optional)"

    Appointment ||--o{ Notification : "triggers (optional)"
    Notification ||--o{ NotificationDelivery : "delivery attempts"
    Patient ||--o{ PatientRecordAccessLog : "audited access"

    HospitalHoliday {
        int HolidayID PK
        date HolidayDate UK
    }
    HospitalConfiguration {
        int ConfigID PK
        nvarchar ConfigKey UK
    }
```

---

## 3. Modular Monolith Model Discovery Rule

To avoid circular Python imports across vertical modules while keeping all 37 cross-module `ForeignKey("TableName.ColumnName")` and string-referenced `relationship("ModelName", ...)` declarations resolvable by SQLAlchemy and Alembic:
1. Every module defines only its owned table classes in `backend/app/modules/<module>/models.py`.
2. Foreign keys reference tables by SQL string name (`ForeignKey("UserAccount.UserID", ondelete="NO ACTION", onupdate="NO ACTION")`).
3. Cross-module `relationship()` annotations use `TYPE_CHECKING` imports + string class names (`relationship("Doctor", ...)`).
4. A single centralized registry module `backend/app/database/models.py` imports all 12 module `models.py` files in dependency order so `Base.metadata` and `backend/migrations/env.py` reliably discover all **27 tables, 177 columns, 37 FKs, and 14 indexes**.
