# MediConnect — Complete Table-to-Model & Column-to-Field Mapping (`TABLE_MODEL_MAPPING.md`)

**Baseline:** `docs/reference/MediConnect_Database_Design_v2.docx` (**Approved Option A — `SDR-01` through `SDR-16`**)
**Totals Verified:** **27 Tables · 177 Columns · 12 Owning Modules (`reporting` owns 0 tables)**
**ORM Standard:** SQLAlchemy 2.x `DeclarativeBase` + `Mapped[...]` + `mapped_column(...)` with explicit SQL Server dialect types (`sqlalchemy.dialects.mssql`).

> [!NOTE]
> **Python vs. SQL Server Naming Rule:**
> - **SQL Server Table Names:** Exact Singular PascalCase from Database Design v2.0 (e.g., `__tablename__ = "AppointmentSlot"`).
> - **SQL Server Column Names:** Exact PascalCase from Database Design v2.0 passed explicitly as the first argument to `mapped_column("SlotID", ...)` so DDL matches Database Design v2.0 verbatim.
> - **Python Model Attributes:** Idiomatic PEP 8 `snake_case` (e.g., `slot_id: Mapped[int] = mapped_column("SlotID", BigInteger, Identity(), primary_key=True)`), keeping Python/Pydantic code clean without altering a single SQL column name.
> - **Note on `DECIMAL`:** Database Design v2.0 contains **zero** `DECIMAL` columns (billing/payments are out of scope per Section 1.2). All exact SQL Server types present in the 177 columns are preserved natively: `BIGINT IDENTITY`, `INT IDENTITY`, `TINYINT`, `NVARCHAR(n)`, `NVARCHAR(MAX)`, `BIT`, `DATE`, `TIME(0)`, `DATETIME2(3)`, `ROWVERSION`, and `UNIQUEIDENTIFIER`.

---

## 1. Table-to-Module & Model Class Inventory (All 27 Tables)

| # | SQL Table (`__tablename__`) | DB Group | Cols | Owning Module (`backend/app/modules/<mod>/models.py`) | SQLAlchemy Class | Classification |
|---:|---|---|---:|---|---|---|
| 1 | `UserAccount` | System & Security | 7 | `identity` | `UserAccount` | Restricted |
| 2 | `Role` | System & Security | 3 | `identity` | `Role` | Internal |
| 3 | `UserRole` | System & Security | 5 | `identity` | `UserRole` | Internal |
| 4 | `Department` | Admin | 4 | `hospital` | `Department` | Public |
| 5 | `Specialization` | Admin | 3 | `hospital` | `Specialization` | Internal |
| 6 | `HospitalConfiguration` | Admin | 5 | `hospital` | `HospitalConfiguration` | Internal |
| 7 | `Doctor` | Doctor | 10 | `doctor` | `Doctor` | Internal |
| 8 | `DoctorDepartment` | Admin | 3 | `doctor` | `DoctorDepartment` | Internal |
| 9 | `DoctorSpecialization` | Admin | 3 | `doctor` | `DoctorSpecialization` | Internal |
| 10 | `Patient` | Patient | 10 | `patient` | `Patient` | Restricted |
| 11 | `PatientConsent` | Patient | 6 | `patient` | `PatientConsent` | Restricted |
| 12 | `DoctorWorkingHour` | Admin | 6 | `scheduling` | `DoctorWorkingHour` | Internal |
| 13 | `HospitalHoliday` | Admin | 4 | `scheduling` | `HospitalHoliday` | Internal |
| 14 | `DoctorLeave` | Admin | 6 | `scheduling` | `DoctorLeave` | Internal |
| 15 | `AppointmentSlot` | Doctor | 7 | `scheduling` | `AppointmentSlot` | Internal |
| 16 | `Appointment` | Patient | 8 | `appointment` | `Appointment` | Confidential |
| 17 | `WaitingListEntry` | Patient | 6 | `appointment` | `WaitingListEntry` | Confidential |
| 18 | `Consultation` | Doctor | 8 | `consultation` | `Consultation` | Restricted |
| 19 | `ConsultationNote` | Doctor | 6 | `consultation` | `ConsultationNote` | Restricted |
| 20 | `Prescription` | Doctor | 9 | `prescription` | `Prescription` | Restricted |
| 21 | `PrescriptionItem` | Doctor | 8 | `prescription` | `PrescriptionItem` | Restricted |
| 22 | `TelehealthSession` | Doctor | 8 | `telehealth` | `TelehealthSession` | Confidential |
| 23 | `MedicalDocument` | Patient | 10 | `documents` | `MedicalDocument` | Restricted |
| 24 | `Notification` | System & Security | 8 | `notification` | `Notification` | Confidential |
| 25 | `NotificationDelivery` | System & Security | 7 | `notification` | `NotificationDelivery` | Confidential |
| 26 | `PatientRecordAccessLog` | System & Security | 9 | `audit` | `PatientRecordAccessLog` | Restricted |
| 27 | `AuditEvent` | System & Security | 8 | `audit` | `AuditEvent` | Restricted |
| — | *(None)* | Reporting | 0 | `reporting` | *(Read-only aggregations)* | — |
| **Total** | **27 Tables** | **4 Groups** | **177** | **13 Modules (12 owning tables)** | **27 Models** | — |

---

## 2. Complete Column-to-Field Mapping (All 177 Columns)

### Module 1: `identity` (`backend/app/modules/identity/models.py`) — 3 Tables, 15 Columns

#### 1.1 `UserAccount` (7 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `UserID` | `user_id` | `BIGINT IDENTITY(1,1)` | `BigInteger`, `Identity()` | NOT NULL | PK (`PK_UserAccount`) |
| 2 | `IdentityProvider` | `identity_provider` | `NVARCHAR(30)` | `NVARCHAR(30)` | NOT NULL | UK1, `CHECK IN ('EntraID','EntraExternalID')` |
| 3 | `ExternalSubjectID` | `external_subject_id` | `NVARCHAR(200)` | `NVARCHAR(200)` | NOT NULL | UK1 (`UQ_UserAccount_IdentityProvider_ExternalSubjectID`) |
| 4 | `Email` | `email` | `NVARCHAR(254)` | `NVARCHAR(254)` | NULL | — |
| 5 | `DisplayName` | `display_name` | `NVARCHAR(150)` | `NVARCHAR(150)` | NOT NULL | — |
| 6 | `AccountStatus` | `account_status` | `NVARCHAR(20)` | `NVARCHAR(20)` | NOT NULL | `CHECK IN ('Active','Disabled','Pending')`, DEFAULT `'Active'` |
| 7 | `CreatedAt` | `created_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | DEFAULT `SYSUTCDATETIME()` |

#### 1.2 `Role` (3 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `RoleID` | `role_id` | `INT IDENTITY(1,1)` | `Integer`, `Identity()` | NOT NULL | PK (`PK_Role`) |
| 2 | `RoleName` | `role_name` | `NVARCHAR(40)` | `NVARCHAR(40)` | NOT NULL | UK (`UQ_Role_RoleName`), `CHECK IN ('Admin','Doctor','Patient')` |
| 3 | `Description` | `description` | `NVARCHAR(250)` | `NVARCHAR(250)` | NULL | — |

#### 1.3 `UserRole` (5 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `UserRoleID` | `user_role_id` | `BIGINT IDENTITY(1,1)` | `BigInteger`, `Identity()` | NOT NULL | PK (`PK_UserRole`) |
| 2 | `UserID` | `user_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `UserAccount.UserID` (`NO ACTION`), UK1 |
| 3 | `RoleID` | `role_id` | `INT` | `Integer` | NOT NULL | FK -> `Role.RoleID` (`NO ACTION`), UK1 (`UQ_UserRole_UserID_RoleID`) |
| 4 | `AssignedAt` | `assigned_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | DEFAULT `SYSUTCDATETIME()` |
| 5 | `IsActive` | `is_active` | `BIT` | `BIT` | NOT NULL | DEFAULT `1` |

---

### Module 2: `hospital` (`backend/app/modules/hospital/models.py`) — 3 Tables, 12 Columns

#### 2.1 `Department` (4 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `DepartmentID` | `department_id` | `INT IDENTITY(1,1)` | `Integer`, `Identity()` | NOT NULL | PK (`PK_Department`) |
| 2 | `DepartmentName` | `department_name` | `NVARCHAR(100)` | `NVARCHAR(100)` | NOT NULL | UK (`UQ_Department_DepartmentName`) |
| 3 | `Description` | `description` | `NVARCHAR(300)` | `NVARCHAR(300)` | NULL | — |
| 4 | `IsActive` | `is_active` | `BIT` | `BIT` | NOT NULL | DEFAULT `1` |

#### 2.2 `Specialization` (3 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `SpecializationID` | `specialization_id` | `INT IDENTITY(1,1)` | `Integer`, `Identity()` | NOT NULL | PK (`PK_Specialization`) |
| 2 | `SpecializationName` | `specialization_name` | `NVARCHAR(100)` | `NVARCHAR(100)` | NOT NULL | UK (`UQ_Specialization_SpecializationName`) |
| 3 | `IsActive` | `is_active` | `BIT` | `BIT` | NOT NULL | DEFAULT `1` |

#### 2.3 `HospitalConfiguration` (5 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `ConfigID` | `config_id` | `INT IDENTITY(1,1)` | `Integer`, `Identity()` | NOT NULL | PK (`PK_HospitalConfiguration`) |
| 2 | `ConfigKey` | `config_key` | `NVARCHAR(100)` | `NVARCHAR(100)` | NOT NULL | UK (`UQ_HospitalConfiguration_ConfigKey`) |
| 3 | `ConfigValue` | `config_value` | `NVARCHAR(500)` | `NVARCHAR(500)` | NOT NULL | — |
| 4 | `Description` | `description` | `NVARCHAR(250)` | `NVARCHAR(250)` | NULL | — |
| 5 | `UpdatedAt` | `updated_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | DEFAULT `SYSUTCDATETIME()` |

---

### Module 3: `doctor` (`backend/app/modules/doctor/models.py`) — 3 Tables, 16 Columns

#### 3.1 `Doctor` (10 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `DoctorID` | `doctor_id` | `BIGINT IDENTITY(1,1)` | `BigInteger`, `Identity()` | NOT NULL | PK (`PK_Doctor`) |
| 2 | `UserID` | `user_id` | `BIGINT` | `BigInteger` | NOT NULL | FK/UK -> `UserAccount.UserID` (`NO ACTION`, 1:1) |
| 3 | `FirstName` | `first_name` | `NVARCHAR(100)` | `NVARCHAR(100)` | NOT NULL | — |
| 4 | `LastName` | `last_name` | `NVARCHAR(100)` | `NVARCHAR(100)` | NOT NULL | — |
| 5 | `ProfessionalRegistrationNo` | `professional_registration_no` | `NVARCHAR(80)` | `NVARCHAR(80)` | NOT NULL | UK (`UQ_Doctor_ProfessionalRegistrationNo`) |
| 6 | `ProfileSummary` | `profile_summary` | `NVARCHAR(1000)` | `NVARCHAR(1000)` | NULL | — |
| 7 | `IsOnlineEnabled` | `is_online_enabled` | `BIT` | `BIT` | NOT NULL | DEFAULT `0` |
| 8 | `DoctorStatus` | `doctor_status` | `NVARCHAR(20)` | `NVARCHAR(20)` | NOT NULL | `CHECK IN ('Pending','Active','Inactive')`, DEFAULT `'Pending'`, IX |
| 9 | `ActivatedAt` | `activated_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NULL | — |
| 10 | `CreatedAt` | `created_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | DEFAULT `SYSUTCDATETIME()` |

#### 3.2 `DoctorDepartment` (3 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `DoctorDepartmentID` | `doctor_department_id` | `BIGINT IDENTITY(1,1)` | `BigInteger`, `Identity()` | NOT NULL | PK (`PK_DoctorDepartment`) |
| 2 | `DoctorID` | `doctor_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `Doctor.DoctorID`, UK1 |
| 3 | `DepartmentID` | `department_id` | `INT` | `Integer` | NOT NULL | FK -> `Department.DepartmentID`, UK1 (`UQ_DoctorDepartment_DoctorID_DepartmentID`) |

#### 3.3 `DoctorSpecialization` (3 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `DoctorSpecializationID` | `doctor_specialization_id` | `BIGINT IDENTITY(1,1)` | `BigInteger`, `Identity()` | NOT NULL | PK (`PK_DoctorSpecialization`) |
| 2 | `DoctorID` | `doctor_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `Doctor.DoctorID`, UK1 |
| 3 | `SpecializationID` | `specialization_id` | `INT` | `Integer` | NOT NULL | FK -> `Specialization.SpecializationID`, UK1 (`UQ_DoctorSpecialization_DoctorID_SpecializationID`) |

---

### Module 4: `patient` (`backend/app/modules/patient/models.py`) — 2 Tables, 16 Columns

#### 4.1 `Patient` (10 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `PatientID` | `patient_id` | `BIGINT IDENTITY(1,1)` | `BigInteger`, `Identity()` | NOT NULL | PK (`PK_Patient`) |
| 2 | `UserID` | `user_id` | `BIGINT` | `BigInteger` | NOT NULL | FK/UK -> `UserAccount.UserID` (`NO ACTION`, 1:1) |
| 3 | `FirstName` | `first_name` | `NVARCHAR(100)` | `NVARCHAR(100)` | NOT NULL | — |
| 4 | `LastName` | `last_name` | `NVARCHAR(100)` | `NVARCHAR(100)` | NOT NULL | — |
| 5 | `DateOfBirth` | `date_of_birth` | `DATE` | `DATE` | NULL | API enforces `<= today` |
| 6 | `Phone` | `phone` | `NVARCHAR(20)` | `NVARCHAR(20)` | NULL | Always Encrypted target (`SDR-15`) |
| 7 | `NationalID` | `national_id` | `NVARCHAR(30)` | `NVARCHAR(30)` | NULL | Always Encrypted target (`SDR-15`) |
| 8 | `IsActive` | `is_active` | `BIT` | `BIT` | NOT NULL | DEFAULT `1` |
| 9 | `CreatedAt` | `created_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | DEFAULT `SYSUTCDATETIME()` |
| 10 | `UpdatedAt` | `updated_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | DEFAULT `SYSUTCDATETIME()` |

#### 4.2 `PatientConsent` (6 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `ConsentID` | `consent_id` | `BIGINT IDENTITY(1,1)` | `BigInteger`, `Identity()` | NOT NULL | PK (`PK_PatientConsent`) |
| 2 | `PatientID` | `patient_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `Patient.PatientID` (`NO ACTION`) |
| 3 | `ConsentType` | `consent_type` | `NVARCHAR(40)` | `NVARCHAR(40)` | NOT NULL | `CHECK IN ('PrivacyNotice','SmsReminders','EmailReminders')` |
| 4 | `PolicyVersion` | `policy_version` | `NVARCHAR(30)` | `NVARCHAR(30)` | NOT NULL | — |
| 5 | `IsGranted` | `is_granted` | `BIT` | `BIT` | NOT NULL | — |
| 6 | `RecordedAt` | `recorded_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | DEFAULT `SYSUTCDATETIME()` |

---

### Module 5: `scheduling` (`backend/app/modules/scheduling/models.py`) — 4 Tables, 23 Columns

#### 5.1 `DoctorWorkingHour` (6 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `WorkingHourID` | `working_hour_id` | `BIGINT IDENTITY(1,1)` | `BigInteger`, `Identity()` | NOT NULL | PK (`PK_DoctorWorkingHour`) |
| 2 | `DoctorID` | `doctor_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `Doctor.DoctorID` (`NO ACTION`) |
| 3 | `DayOfWeek` | `day_of_week` | `TINYINT` | `TINYINT` | NOT NULL | `CHECK (DayOfWeek BETWEEN 1 AND 7)` |
| 4 | `StartTime` | `start_time` | `TIME(0)` | `TIME(precision=0)` | NOT NULL | Local hospital time |
| 5 | `EndTime` | `end_time` | `TIME(0)` | `TIME(precision=0)` | NOT NULL | `CHECK (EndTime > StartTime)` |
| 6 | `IsActive` | `is_active` | `BIT` | `BIT` | NOT NULL | DEFAULT `1` |

#### 5.2 `HospitalHoliday` (4 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `HolidayID` | `holiday_id` | `INT IDENTITY(1,1)` | `Integer`, `Identity()` | NOT NULL | PK (`PK_HospitalHoliday`) |
| 2 | `HolidayDate` | `holiday_date` | `DATE` | `DATE` | NOT NULL | UK (`UQ_HospitalHoliday_HolidayDate`) |
| 3 | `HolidayName` | `holiday_name` | `NVARCHAR(120)` | `NVARCHAR(120)` | NOT NULL | — |
| 4 | `IsActive` | `is_active` | `BIT` | `BIT` | NOT NULL | DEFAULT `1` |

#### 5.3 `DoctorLeave` (6 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `LeaveID` | `leave_id` | `BIGINT IDENTITY(1,1)` | `BigInteger`, `Identity()` | NOT NULL | PK (`PK_DoctorLeave`) |
| 2 | `DoctorID` | `doctor_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `Doctor.DoctorID` (`NO ACTION`) |
| 3 | `StartDate` | `start_date` | `DATE` | `DATE` | NOT NULL | — |
| 4 | `EndDate` | `end_date` | `DATE` | `DATE` | NOT NULL | `CHECK (EndDate >= StartDate)` |
| 5 | `LeaveReason` | `leave_reason` | `NVARCHAR(200)` | `NVARCHAR(200)` | NULL | — |
| 6 | `IsActive` | `is_active` | `BIT` | `BIT` | NOT NULL | DEFAULT `1` |

#### 5.4 `AppointmentSlot` (7 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `SlotID` | `slot_id` | `BIGINT IDENTITY(1,1)` | `BigInteger`, `Identity()` | NOT NULL | PK (`PK_AppointmentSlot`) |
| 2 | `DoctorID` | `doctor_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `Doctor.DoctorID`, UK1 (`UX_AppointmentSlot_Doctor_StartAt`) |
| 3 | `StartAt` | `start_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | UTC, UK1 |
| 4 | `EndAt` | `end_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | UTC, `CHECK (EndAt > StartAt)` |
| 5 | `SlotStatus` | `slot_status` | `NVARCHAR(20)` | `NVARCHAR(20)` | NOT NULL | `CHECK IN ('Available','Reserved','Blocked')`, DEFAULT `'Available'` |
| 6 | `RowVersion` | `row_version` | `ROWVERSION` | `ROWVERSION` (`server_default=FetchedValue()`, `server_onupdate=FetchedValue()`) | NOT NULL | SQL Server auto-generated 8-byte binary concurrency token (`bytes`) |
| 7 | `CreatedAt` | `created_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | DEFAULT `SYSUTCDATETIME()` |

---

### Module 6: `appointment` (`backend/app/modules/appointment/models.py`) — 2 Tables, 14 Columns

#### 6.1 `Appointment` (8 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `AppointmentID` | `appointment_id` | `BIGINT IDENTITY(1,1)` | `BigInteger`, `Identity()` | NOT NULL | PK (`PK_Appointment`) |
| 2 | `PatientID` | `patient_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `Patient.PatientID` (`NO ACTION`) |
| 3 | `DoctorID` | `doctor_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `Doctor.DoctorID` (`NO ACTION`) |
| 4 | `SlotID` | `slot_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `AppointmentSlot.SlotID` (`NO ACTION`), Filtered Unique `UX_Appointment_ActiveSlot` |
| 5 | `AppointmentMode` | `appointment_mode` | `NVARCHAR(20)` | `NVARCHAR(20)` | NOT NULL | `CHECK IN ('InPerson','Online')` |
| 6 | `AppointmentStatus` | `appointment_status` | `NVARCHAR(20)` | `NVARCHAR(20)` | NOT NULL | `CHECK IN ('Booked','Completed','Cancelled','NoShow')`, DEFAULT `'Booked'` |
| 7 | `CreatedAt` | `created_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | DEFAULT `SYSUTCDATETIME()` |
| 8 | `UpdatedAt` | `updated_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | DEFAULT `SYSUTCDATETIME()` |

#### 6.2 `WaitingListEntry` (6 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `WaitingListID` | `waiting_list_id` | `BIGINT IDENTITY(1,1)` | `BigInteger`, `Identity()` | NOT NULL | PK (`PK_WaitingListEntry`) |
| 2 | `PatientID` | `patient_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `Patient.PatientID` (`NO ACTION`) |
| 3 | `DoctorID` | `doctor_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `Doctor.DoctorID` (`NO ACTION`) |
| 4 | `PreferredDate` | `preferred_date` | `DATE` | `DATE` | NOT NULL | — |
| 5 | `EntryStatus` | `entry_status` | `NVARCHAR(20)` | `NVARCHAR(20)` | NOT NULL | `CHECK IN ('Waiting','Notified','Fulfilled','Cancelled')`, DEFAULT `'Waiting'` |
| 6 | `CreatedAt` | `created_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | DEFAULT `SYSUTCDATETIME()` |

---

### Module 7: `consultation` (`backend/app/modules/consultation/models.py`) — 2 Tables, 14 Columns

#### 7.1 `Consultation` (8 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `ConsultationID` | `consultation_id` | `BIGINT IDENTITY(1,1)` | `BigInteger`, `Identity()` | NOT NULL | PK (`PK_Consultation`) |
| 2 | `AppointmentID` | `appointment_id` | `BIGINT` | `BigInteger` | NOT NULL | FK/UK -> `Appointment.AppointmentID` (`NO ACTION`, 1:1) |
| 3 | `PatientID` | `patient_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `Patient.PatientID` (`NO ACTION`) |
| 4 | `DoctorID` | `doctor_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `Doctor.DoctorID` (`NO ACTION`) |
| 5 | `StartedAt` | `started_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | DEFAULT `SYSUTCDATETIME()` |
| 6 | `CompletedAt` | `completed_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NULL | `CHECK (CompletedAt IS NULL OR CompletedAt >= StartedAt)` |
| 7 | `ConsultationStatus` | `consultation_status` | `NVARCHAR(20)` | `NVARCHAR(20)` | NOT NULL | `CHECK IN ('Open','Completed')`, DEFAULT `'Open'` |
| 8 | `CreatedAt` | `created_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | DEFAULT `SYSUTCDATETIME()` |

#### 7.2 `ConsultationNote` (6 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `NoteID` | `note_id` | `BIGINT IDENTITY(1,1)` | `BigInteger`, `Identity()` | NOT NULL | PK (`PK_ConsultationNote`) |
| 2 | `ConsultationID` | `consultation_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `Consultation.ConsultationID`, UK1 |
| 3 | `AuthorDoctorID` | `author_doctor_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `Doctor.DoctorID` (`NO ACTION`) |
| 4 | `NoteText` | `note_text` | `NVARCHAR(MAX)` | `NVARCHAR(None)` | NOT NULL | Restricted health data |
| 5 | `VersionNo` | `version_no` | `INT` | `Integer` | NOT NULL | UK1 (`UQ_ConsultationNote_ConsultationID_VersionNo`), `CHECK (VersionNo > 0)` |
| 6 | `CreatedAt` | `created_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | DEFAULT `SYSUTCDATETIME()` |

---

### Module 8: `prescription` (`backend/app/modules/prescription/models.py`) — 2 Tables, 17 Columns

#### 8.1 `Prescription` (9 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `PrescriptionID` | `prescription_id` | `BIGINT IDENTITY(1,1)` | `BigInteger`, `Identity()` | NOT NULL | PK (`PK_Prescription`) |
| 2 | `PrescriptionNumber` | `prescription_number` | `NVARCHAR(30)` | `NVARCHAR(30)` | NOT NULL | UK (`UQ_Prescription_PrescriptionNumber`) |
| 3 | `ConsultationID` | `consultation_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `Consultation.ConsultationID` (`NO ACTION`) |
| 4 | `PatientID` | `patient_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `Patient.PatientID` (`NO ACTION`) |
| 5 | `DoctorID` | `doctor_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `Doctor.DoctorID` (`NO ACTION`) |
| 6 | `PrescribedAt` | `prescribed_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | DEFAULT `SYSUTCDATETIME()` |
| 7 | `PrescriptionStatus` | `prescription_status` | `NVARCHAR(20)` | `NVARCHAR(20)` | NOT NULL | `CHECK IN ('Issued','Amended','Withdrawn')`, DEFAULT `'Issued'` |
| 8 | `SupersedesPrescriptionID` | `supersedes_prescription_id` | `BIGINT` | `BigInteger` | NULL | Self-FK -> `Prescription.PrescriptionID` (`NO ACTION`) |
| 9 | `PdfBlobKey` | `pdf_blob_key` | `NVARCHAR(512)` | `NVARCHAR(512)` | NULL | Private Azure Blob key |

#### 8.2 `PrescriptionItem` (8 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `PrescriptionItemID` | `prescription_item_id` | `BIGINT IDENTITY(1,1)` | `BigInteger`, `Identity()` | NOT NULL | PK (`PK_PrescriptionItem`) |
| 2 | `PrescriptionID` | `prescription_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `Prescription.PrescriptionID` (`NO ACTION`) |
| 3 | `MedicationName` | `medication_name` | `NVARCHAR(200)` | `NVARCHAR(200)` | NOT NULL | — |
| 4 | `Dosage` | `dosage` | `NVARCHAR(100)` | `NVARCHAR(100)` | NOT NULL | — |
| 5 | `Frequency` | `frequency` | `NVARCHAR(100)` | `NVARCHAR(100)` | NOT NULL | — |
| 6 | `Duration` | `duration` | `NVARCHAR(100)` | `NVARCHAR(100)` | NULL | — |
| 7 | `Instructions` | `instructions` | `NVARCHAR(500)` | `NVARCHAR(500)` | NULL | — |
| 8 | `DisplayOrder` | `display_order` | `INT` | `Integer` | NOT NULL | `CHECK (DisplayOrder > 0)` |

---

### Module 9: `telehealth` (`backend/app/modules/telehealth/models.py`) — 1 Table, 8 Columns

#### 9.1 `TelehealthSession` (8 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `TelehealthSessionID` | `telehealth_session_id` | `BIGINT IDENTITY(1,1)` | `BigInteger`, `Identity()` | NOT NULL | PK (`PK_TelehealthSession`) |
| 2 | `AppointmentID` | `appointment_id` | `BIGINT` | `BigInteger` | NOT NULL | FK/UK -> `Appointment.AppointmentID` (`NO ACTION`, 1:1) |
| 3 | `ProviderSessionRef` | `provider_session_ref` | `NVARCHAR(250)` | `NVARCHAR(250)` | NULL | ACS session ref only (never token/secret) |
| 4 | `SessionStatus` | `session_status` | `NVARCHAR(20)` | `NVARCHAR(20)` | NOT NULL | `CHECK IN ('Scheduled','Started','Completed','Failed')`, DEFAULT `'Scheduled'` |
| 5 | `ScheduledStartAt` | `scheduled_start_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | UTC |
| 6 | `StartedAt` | `started_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NULL | UTC |
| 7 | `EndedAt` | `ended_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NULL | UTC, `CHECK (EndedAt IS NULL OR StartedAt IS NULL OR EndedAt >= StartedAt)` |
| 8 | `CreatedAt` | `created_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | DEFAULT `SYSUTCDATETIME()` |

---

### Module 10: `documents` (`backend/app/modules/documents/models.py`) — 1 Table, 10 Columns

#### 10.1 `MedicalDocument` (10 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `MedicalDocumentID` | `medical_document_id` | `BIGINT IDENTITY(1,1)` | `BigInteger`, `Identity()` | NOT NULL | PK (`PK_MedicalDocument`) |
| 2 | `PatientID` | `patient_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `Patient.PatientID` (`NO ACTION`) |
| 3 | `ConsultationID` | `consultation_id` | `BIGINT` | `BigInteger` | NULL | FK -> `Consultation.ConsultationID` (`NO ACTION`) |
| 4 | `UploadedByUserID` | `uploaded_by_user_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `UserAccount.UserID` (`NO ACTION`) |
| 5 | `DocumentType` | `document_type` | `NVARCHAR(50)` | `NVARCHAR(50)` | NOT NULL | — |
| 6 | `OriginalFileName` | `original_file_name` | `NVARCHAR(255)` | `NVARCHAR(255)` | NOT NULL | — |
| 7 | `BlobObjectKey` | `blob_object_key` | `NVARCHAR(512)` | `NVARCHAR(512)` | NOT NULL | Private Blob key only |
| 8 | `ContentType` | `content_type` | `NVARCHAR(100)` | `NVARCHAR(100)` | NOT NULL | — |
| 9 | `UploadedAt` | `uploaded_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | DEFAULT `SYSUTCDATETIME()` |
| 10 | `IsReleased` | `is_released` | `BIT` | `BIT` | NOT NULL | DEFAULT `0` |

---

### Module 11: `notification` (`backend/app/modules/notification/models.py`) — 2 Tables, 15 Columns

#### 11.1 `Notification` (8 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `NotificationID` | `notification_id` | `BIGINT IDENTITY(1,1)` | `BigInteger`, `Identity()` | NOT NULL | PK (`PK_Notification`) |
| 2 | `RecipientUserID` | `recipient_user_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `UserAccount.UserID` (`NO ACTION`) |
| 3 | `AppointmentID` | `appointment_id` | `BIGINT` | `BigInteger` | NULL | FK -> `Appointment.AppointmentID` (`NO ACTION`) |
| 4 | `NotificationType` | `notification_type` | `NVARCHAR(40)` | `NVARCHAR(40)` | NOT NULL | `CHECK IN ('Confirmation','Reminder24h','Reminder1h','Cancellation','WaitingList')` |
| 5 | `Channel` | `channel` | `NVARCHAR(20)` | `NVARCHAR(20)` | NOT NULL | `CHECK IN ('SMS','Email')` |
| 6 | `ScheduledAt` | `scheduled_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | UTC |
| 7 | `NotificationStatus` | `notification_status` | `NVARCHAR(20)` | `NVARCHAR(20)` | NOT NULL | `CHECK IN ('Queued','Sent','Failed','Cancelled')`, DEFAULT `'Queued'` |
| 8 | `CreatedAt` | `created_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | DEFAULT `SYSUTCDATETIME()` |

#### 11.2 `NotificationDelivery` (7 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `DeliveryID` | `delivery_id` | `BIGINT IDENTITY(1,1)` | `BigInteger`, `Identity()` | NOT NULL | PK (`PK_NotificationDelivery`) |
| 2 | `NotificationID` | `notification_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `Notification.NotificationID`, UK1 |
| 3 | `AttemptNumber` | `attempt_number` | `INT` | `Integer` | NOT NULL | UK1 (`UQ_NotificationDelivery_NotificationID_AttemptNumber`), `CHECK (AttemptNumber > 0)` |
| 4 | `ProviderMessageRef` | `provider_message_ref` | `NVARCHAR(200)` | `NVARCHAR(200)` | NULL | ACS message reference |
| 5 | `AttemptedAt` | `attempted_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | DEFAULT `SYSUTCDATETIME()` |
| 6 | `DeliveryStatus` | `delivery_status` | `NVARCHAR(20)` | `NVARCHAR(20)` | NOT NULL | `CHECK IN ('Accepted','Delivered','Failed')` |
| 7 | `FailureCode` | `failure_code` | `NVARCHAR(80)` | `NVARCHAR(80)` | NULL | — |

---

### Module 12: `audit` (`backend/app/modules/audit/models.py`) — 2 Tables, 17 Columns

#### 12.1 `PatientRecordAccessLog` (9 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `AccessLogID` | `access_log_id` | `BIGINT IDENTITY(1,1)` | `BigInteger`, `Identity()` | NOT NULL | PK (`PK_PatientRecordAccessLog`) |
| 2 | `PatientID` | `patient_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `Patient.PatientID` (`NO ACTION`) |
| 3 | `ActorUserID` | `actor_user_id` | `BIGINT` | `BigInteger` | NOT NULL | FK -> `UserAccount.UserID` (`NO ACTION`) |
| 4 | `ActorRole` | `actor_role` | `NVARCHAR(40)` | `NVARCHAR(40)` | NOT NULL | Role at access time |
| 5 | `ResourceType` | `resource_type` | `NVARCHAR(50)` | `NVARCHAR(50)` | NOT NULL | e.g. `ConsultationNote` |
| 6 | `ResourceID` | `resource_id` | `NVARCHAR(80)` | `NVARCHAR(80)` | NOT NULL | — |
| 7 | `AccessAction` | `access_action` | `NVARCHAR(30)` | `NVARCHAR(30)` | NOT NULL | `CHECK IN ('View','Create','Update')` |
| 8 | `SourceIPAddress` | `source_ip_address` | `NVARCHAR(45)` | `NVARCHAR(45)` | NOT NULL | IPv4 / IPv6 |
| 9 | `AccessedAt` | `accessed_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | DEFAULT `SYSUTCDATETIME()` |

#### 12.2 `AuditEvent` (8 columns)
| # | SQL Column | Python Field | SQL Server Type | SQLAlchemy Type | Null | Key / Default / Rule |
|---:|---|---|---|---|---|---|
| 1 | `AuditEventID` | `audit_event_id` | `BIGINT IDENTITY(1,1)` | `BigInteger`, `Identity()` | NOT NULL | PK (`PK_AuditEvent`) |
| 2 | `ActorUserID` | `actor_user_id` | `BIGINT` | `BigInteger` | NULL | FK -> `UserAccount.UserID` (`NO ACTION`; NULL for system jobs) |
| 3 | `EventType` | `event_type` | `NVARCHAR(60)` | `NVARCHAR(60)` | NOT NULL | e.g. `DoctorActivated` |
| 4 | `EntityName` | `entity_name` | `NVARCHAR(128)` | `NVARCHAR(128)` | NOT NULL | Table changed |
| 5 | `EntityID` | `entity_id` | `NVARCHAR(80)` | `NVARCHAR(80)` | NULL | Row ID |
| 6 | `EventSummary` | `event_summary` | `NVARCHAR(500)` | `NVARCHAR(500)` | NOT NULL | — |
| 7 | `OccurredAt` | `occurred_at` | `DATETIME2(3)` | `DATETIME2(precision=3)` | NOT NULL | DEFAULT `SYSUTCDATETIME()` |
| 8 | `CorrelationID` | `correlation_id` | `UNIQUEIDENTIFIER` | `UNIQUEIDENTIFIER` (`uuid.UUID`) | NULL | Request trace UUID |

---

## 3. Column Count Reconciliation Check

| Module | Tables | Columns |
|---|---:|---:|
| `identity` | 3 | 15 (`7 + 3 + 5`) |
| `hospital` | 3 | 12 (`4 + 3 + 5`) |
| `doctor` | 3 | 16 (`10 + 3 + 3`) |
| `patient` | 2 | 16 (`10 + 6`) |
| `scheduling` | 4 | 23 (`6 + 4 + 6 + 7`) |
| `appointment` | 2 | 14 (`8 + 6`) |
| `consultation` | 2 | 14 (`8 + 6`) |
| `prescription` | 2 | 17 (`9 + 8`) |
| `telehealth` | 1 | 8 |
| `documents` | 1 | 10 |
| `notification` | 2 | 15 (`8 + 7`) |
| `audit` | 2 | 17 (`9 + 8`) |
| `reporting` | 0 | 0 |
| **Total** | **27** | **177** *(exact match with Database Design v2.0)* |
