"""Comprehensive metadata validation for all 32 Database Design v2.0 + M1 SQLAlchemy models.

Verifies without executing DDL against SQL Server:
- Exactly 32 tables and 226 columns matching TABLE_MODEL_MAPPING.md + M1 additive schema
- Exactly 46 foreign keys with ON DELETE NO ACTION and ON UPDATE NO ACTION
- Exactly 23 explicit unique constraints and 28 CHECK constraints
- All 16 secondary, filtered, and covering indexes
- Native SQL Server types, IDENTITY PKs, and AppointmentSlot.RowVersion ROWVERSION semantics
- Zero ORM cascade deletes across all relationships
"""

from sqlalchemy import CheckConstraint, UniqueConstraint, inspect
from sqlalchemy.dialects import mssql
from sqlalchemy.schema import CreateIndex, CreateTable

from app.database import models as registry
from app.database.base import Base

EXPECTED_TABLE_COLUMNS: dict[str, list[str]] = {
    "UserAccount": [
        "UserID",
        "IdentityProvider",
        "ExternalSubjectID",
        "Email",
        "DisplayName",
        "AccountStatus",
        "CreatedAt",
    ],
    "Role": ["RoleID", "RoleName", "Description"],
    "UserRole": ["UserRoleID", "UserID", "RoleID", "AssignedAt", "IsActive"],
    "Hospital": [
        "HospitalID",
        "HospitalCode",
        "HospitalName",
        "RegistrationNumber",
        "HospitalStatus",
        "CreatedAt",
        "UpdatedAt",
    ],
    "HospitalMembership": [
        "MembershipID",
        "HospitalID",
        "UserID",
        "RoleID",
        "IsActive",
        "CreatedAt",
    ],
    "HospitalDoctor": [
        "HospitalDoctorID",
        "HospitalID",
        "DoctorID",
        "DoctorStatus",
        "IsOnlineEnabled",
        "JoinedAt",
    ],
    "HospitalPatient": [
        "HospitalPatientID",
        "HospitalID",
        "PatientID",
        "MedicalRecordNumber",
        "IsActive",
        "EnrolledAt",
    ],
    "HospitalSpecialization": [
        "HospitalSpecializationID",
        "HospitalID",
        "SpecializationID",
        "IsActive",
    ],
    "Department": ["DepartmentID", "DepartmentName", "Description", "IsActive", "HospitalID"],
    "Specialization": ["SpecializationID", "SpecializationName", "IsActive"],
    "HospitalConfiguration": [
        "ConfigID",
        "ConfigKey",
        "ConfigValue",
        "Description",
        "UpdatedAt",
        "HospitalID",
    ],
    "Doctor": [
        "DoctorID",
        "UserID",
        "FirstName",
        "LastName",
        "ProfessionalRegistrationNo",
        "ProfileSummary",
        "IsOnlineEnabled",
        "DoctorStatus",
        "ActivatedAt",
        "CreatedAt",
    ],
    "DoctorDepartment": ["DoctorDepartmentID", "DoctorID", "DepartmentID", "HospitalID"],
    "DoctorSpecialization": ["DoctorSpecializationID", "DoctorID", "SpecializationID"],
    "Patient": [
        "PatientID",
        "UserID",
        "FirstName",
        "LastName",
        "DateOfBirth",
        "Phone",
        "NationalID",
        "IsActive",
        "CreatedAt",
        "UpdatedAt",
    ],
    "PatientConsent": [
        "ConsentID",
        "PatientID",
        "ConsentType",
        "PolicyVersion",
        "IsGranted",
        "RecordedAt",
        "HospitalID",
    ],
    "DoctorWorkingHour": [
        "WorkingHourID",
        "DoctorID",
        "DayOfWeek",
        "StartTime",
        "EndTime",
        "IsActive",
        "HospitalID",
    ],
    "HospitalHoliday": ["HolidayID", "HolidayDate", "HolidayName", "IsActive", "HospitalID"],
    "DoctorLeave": [
        "LeaveID",
        "DoctorID",
        "StartDate",
        "EndDate",
        "LeaveReason",
        "IsActive",
        "HospitalID",
    ],
    "AppointmentSlot": [
        "SlotID",
        "DoctorID",
        "StartAt",
        "EndAt",
        "SlotStatus",
        "RowVersion",
        "CreatedAt",
        "HospitalID",
    ],
    "Appointment": [
        "AppointmentID",
        "PatientID",
        "DoctorID",
        "SlotID",
        "AppointmentMode",
        "AppointmentStatus",
        "CreatedAt",
        "UpdatedAt",
        "HospitalID",
    ],
    "WaitingListEntry": [
        "WaitingListID",
        "PatientID",
        "DoctorID",
        "PreferredDate",
        "EntryStatus",
        "CreatedAt",
        "HospitalID",
    ],
    "Consultation": [
        "ConsultationID",
        "AppointmentID",
        "PatientID",
        "DoctorID",
        "StartedAt",
        "CompletedAt",
        "ConsultationStatus",
        "CreatedAt",
        "HospitalID",
    ],
    "ConsultationNote": [
        "NoteID",
        "ConsultationID",
        "AuthorDoctorID",
        "NoteText",
        "VersionNo",
        "CreatedAt",
        "HospitalID",
    ],
    "Prescription": [
        "PrescriptionID",
        "PrescriptionNumber",
        "ConsultationID",
        "PatientID",
        "DoctorID",
        "PrescribedAt",
        "PrescriptionStatus",
        "SupersedesPrescriptionID",
        "PdfBlobKey",
        "HospitalID",
    ],
    "PrescriptionItem": [
        "PrescriptionItemID",
        "PrescriptionID",
        "MedicationName",
        "Dosage",
        "Frequency",
        "Duration",
        "Instructions",
        "DisplayOrder",
        "HospitalID",
    ],
    "TelehealthSession": [
        "TelehealthSessionID",
        "AppointmentID",
        "ProviderSessionRef",
        "SessionStatus",
        "ScheduledStartAt",
        "StartedAt",
        "EndedAt",
        "CreatedAt",
        "HospitalID",
    ],
    "MedicalDocument": [
        "MedicalDocumentID",
        "PatientID",
        "ConsultationID",
        "UploadedByUserID",
        "DocumentType",
        "OriginalFileName",
        "BlobObjectKey",
        "ContentType",
        "UploadedAt",
        "IsReleased",
        "HospitalID",
    ],
    "Notification": [
        "NotificationID",
        "RecipientUserID",
        "AppointmentID",
        "NotificationType",
        "Channel",
        "ScheduledAt",
        "NotificationStatus",
        "CreatedAt",
        "HospitalID",
    ],
    "NotificationDelivery": [
        "DeliveryID",
        "NotificationID",
        "AttemptNumber",
        "ProviderMessageRef",
        "AttemptedAt",
        "DeliveryStatus",
        "FailureCode",
        "HospitalID",
    ],
    "PatientRecordAccessLog": [
        "AccessLogID",
        "PatientID",
        "ActorUserID",
        "ActorRole",
        "ResourceType",
        "ResourceID",
        "AccessAction",
        "SourceIPAddress",
        "AccessedAt",
        "HospitalID",
    ],
    "AuditEvent": [
        "AuditEventID",
        "ActorUserID",
        "EventType",
        "EntityName",
        "EntityID",
        "EventSummary",
        "OccurredAt",
        "CorrelationID",
        "HospitalID",
    ],
}

EXPECTED_INDEXES = {
    "IX_HospitalMembership_UserID_IsActive",
    "UX_HospitalPatient_HospitalID_MedicalRecordNumber",
    "UX_Appointment_ActiveSlot",
    "UX_AppointmentSlot_Doctor_StartAt",
    "IX_Doctor_Status",
    "IX_DoctorDepartment_Department",
    "IX_DoctorSpecialization_Specialization",
    "IX_Appointment_Patient",
    "IX_Appointment_Doctor_Status",
    "IX_WaitingListEntry_Doctor",
    "IX_Consultation_Patient",
    "IX_Prescription_Patient",
    "IX_MedicalDocument_Patient",
    "IX_Notification_Status_Scheduled",
    "IX_PatientRecordAccessLog_Patient",
    "IX_AuditEvent_OccurredAt",
}

EXPECTED_FOREIGN_KEYS: set[tuple[str, str, str, str]] = {
    ("HospitalMembership", "HospitalID", "Hospital", "HospitalID"),
    ("HospitalMembership", "UserID", "UserAccount", "UserID"),
    ("HospitalMembership", "RoleID", "Role", "RoleID"),
    ("HospitalDoctor", "HospitalID", "Hospital", "HospitalID"),
    ("HospitalDoctor", "DoctorID", "Doctor", "DoctorID"),
    ("HospitalPatient", "HospitalID", "Hospital", "HospitalID"),
    ("HospitalPatient", "PatientID", "Patient", "PatientID"),
    ("HospitalSpecialization", "HospitalID", "Hospital", "HospitalID"),
    ("HospitalSpecialization", "SpecializationID", "Specialization", "SpecializationID"),
    ("Department", "HospitalID", "Hospital", "HospitalID"),
    ("HospitalConfiguration", "HospitalID", "Hospital", "HospitalID"),
    ("HospitalHoliday", "HospitalID", "Hospital", "HospitalID"),
    ("DoctorWorkingHour", "HospitalID", "Hospital", "HospitalID"),
    ("DoctorLeave", "HospitalID", "Hospital", "HospitalID"),
    ("AppointmentSlot", "HospitalID", "Hospital", "HospitalID"),
    ("WaitingListEntry", "HospitalID", "Hospital", "HospitalID"),
    ("DoctorDepartment", "HospitalID", "Hospital", "HospitalID"),
    ("Appointment", "HospitalID", "Hospital", "HospitalID"),
    ("Consultation", "HospitalID", "Hospital", "HospitalID"),
    ("TelehealthSession", "HospitalID", "Hospital", "HospitalID"),
    ("Notification", "HospitalID", "Hospital", "HospitalID"),
    ("ConsultationNote", "HospitalID", "Hospital", "HospitalID"),
    ("Prescription", "HospitalID", "Hospital", "HospitalID"),
    ("MedicalDocument", "HospitalID", "Hospital", "HospitalID"),
    ("NotificationDelivery", "HospitalID", "Hospital", "HospitalID"),
    ("PrescriptionItem", "HospitalID", "Hospital", "HospitalID"),
    ("PatientConsent", "HospitalID", "Hospital", "HospitalID"),
    ("PatientRecordAccessLog", "HospitalID", "Hospital", "HospitalID"),
    ("AuditEvent", "HospitalID", "Hospital", "HospitalID"),
    ("DoctorDepartment", "DoctorID", "Doctor", "DoctorID"),
    ("DoctorDepartment", "DepartmentID", "Department", "DepartmentID"),
    ("DoctorSpecialization", "DoctorID", "Doctor", "DoctorID"),
    ("DoctorSpecialization", "SpecializationID", "Specialization", "SpecializationID"),
    ("DoctorWorkingHour", "DoctorID", "Doctor", "DoctorID"),
    ("DoctorLeave", "DoctorID", "Doctor", "DoctorID"),
    ("Doctor", "UserID", "UserAccount", "UserID"),
    ("AppointmentSlot", "DoctorID", "Doctor", "DoctorID"),
    ("Consultation", "AppointmentID", "Appointment", "AppointmentID"),
    ("Consultation", "PatientID", "Patient", "PatientID"),
    ("Consultation", "DoctorID", "Doctor", "DoctorID"),
    ("ConsultationNote", "ConsultationID", "Consultation", "ConsultationID"),
    ("ConsultationNote", "AuthorDoctorID", "Doctor", "DoctorID"),
    ("Prescription", "ConsultationID", "Consultation", "ConsultationID"),
    ("Prescription", "PatientID", "Patient", "PatientID"),
    ("Prescription", "DoctorID", "Doctor", "DoctorID"),
    ("Prescription", "SupersedesPrescriptionID", "Prescription", "PrescriptionID"),
    ("PrescriptionItem", "PrescriptionID", "Prescription", "PrescriptionID"),
    ("TelehealthSession", "AppointmentID", "Appointment", "AppointmentID"),
    ("Patient", "UserID", "UserAccount", "UserID"),
    ("PatientConsent", "PatientID", "Patient", "PatientID"),
    ("Appointment", "PatientID", "Patient", "PatientID"),
    ("Appointment", "DoctorID", "Doctor", "DoctorID"),
    ("Appointment", "SlotID", "AppointmentSlot", "SlotID"),
    ("WaitingListEntry", "PatientID", "Patient", "PatientID"),
    ("WaitingListEntry", "DoctorID", "Doctor", "DoctorID"),
    ("MedicalDocument", "PatientID", "Patient", "PatientID"),
    ("MedicalDocument", "ConsultationID", "Consultation", "ConsultationID"),
    ("MedicalDocument", "UploadedByUserID", "UserAccount", "UserID"),
    ("UserRole", "UserID", "UserAccount", "UserID"),
    ("UserRole", "RoleID", "Role", "RoleID"),
    ("Notification", "RecipientUserID", "UserAccount", "UserID"),
    ("Notification", "AppointmentID", "Appointment", "AppointmentID"),
    ("NotificationDelivery", "NotificationID", "Notification", "NotificationID"),
    ("PatientRecordAccessLog", "PatientID", "Patient", "PatientID"),
    ("PatientRecordAccessLog", "ActorUserID", "UserAccount", "UserID"),
    ("AuditEvent", "ActorUserID", "UserAccount", "UserID"),
}


def test_registry_exports_all_32_models() -> None:
    assert len(registry.__all__) == 32
    assert set(Base.metadata.tables.keys()) == set(EXPECTED_TABLE_COLUMNS.keys())


def test_exact_32_tables_and_226_columns() -> None:
    tables = Base.metadata.tables
    assert len(tables) == 32
    total_columns = sum(len(t.columns) for t in tables.values())
    assert total_columns == 226

    for table_name, expected_cols in EXPECTED_TABLE_COLUMNS.items():
        actual_cols = [col.name for col in tables[table_name].columns]
        assert actual_cols == expected_cols, f"Column mismatch on {table_name}"


def test_exact_66_foreign_keys_all_no_action() -> None:
    actual_fks: set[tuple[str, str, str, str]] = set()
    for table_name, table in Base.metadata.tables.items():
        for fk in table.foreign_keys:
            assert fk.ondelete == "NO ACTION", f"{table_name}.{fk.parent.name} missing NO ACTION"
            assert fk.onupdate == "NO ACTION", f"{table_name}.{fk.parent.name} missing NO ACTION"
            actual_fks.add(
                (
                    table_name,
                    fk.parent.name,
                    fk.column.table.name,
                    fk.column.name,
                )
            )
    assert len(actual_fks) == 66
    assert actual_fks == EXPECTED_FOREIGN_KEYS


def test_exact_23_unique_constraints_and_28_check_constraints() -> None:
    unique_constraints: list[str] = []
    check_constraints: list[str] = []

    for table in Base.metadata.tables.values():
        for constraint in table.constraints:
            if isinstance(constraint, UniqueConstraint):
                assert constraint.name is not None
                unique_constraints.append(constraint.name)
            elif isinstance(constraint, CheckConstraint):
                assert constraint.name is not None
                check_constraints.append(str(constraint.name))

    assert len(unique_constraints) == 23
    assert len(check_constraints) == 28


def test_exact_16_secondary_filtered_and_covering_indexes() -> None:
    dialect = mssql.dialect()
    actual_indexes: dict[str, object] = {}
    for table in Base.metadata.tables.values():
        for idx in table.indexes:
            assert idx.name is not None
            actual_indexes[idx.name] = idx

    assert set(actual_indexes.keys()) == EXPECTED_INDEXES

    active_slot_ddl = str(
        CreateIndex(actual_indexes["UX_Appointment_ActiveSlot"]).compile(dialect=dialect)  # type: ignore[arg-type]
    )
    assert "CREATE UNIQUE INDEX [UX_Appointment_ActiveSlot] ON [Appointment] ([SlotID])" in (
        active_slot_ddl
    )
    assert "WHERE AppointmentStatus = N'Booked'" in active_slot_ddl

    slot_covering_ddl = str(
        CreateIndex(actual_indexes["UX_AppointmentSlot_Doctor_StartAt"]).compile(dialect=dialect)  # type: ignore[arg-type]
    )
    assert (
        "CREATE UNIQUE INDEX [UX_AppointmentSlot_Doctor_StartAt] "
        "ON [AppointmentSlot] ([DoctorID], [StartAt])"
    ) in slot_covering_ddl
    assert "INCLUDE ([EndAt], [SlotStatus])" in slot_covering_ddl


def test_sql_server_specific_types_and_rowversion_semantics() -> None:
    dialect = mssql.dialect()
    tables = Base.metadata.tables

    # AppointmentSlot.RowVersion must be SQL Server ROWVERSION NOT NULL with FetchedValue
    slot_table = tables["AppointmentSlot"]
    rv_col = slot_table.c["RowVersion"]
    assert isinstance(rv_col.type, mssql.ROWVERSION)
    assert rv_col.nullable is False
    assert rv_col.server_default is not None
    assert rv_col.server_onupdate is not None
    slot_ddl = str(CreateTable(slot_table).compile(dialect=dialect))
    assert "[RowVersion] ROWVERSION NOT NULL" in slot_ddl

    # AuditEvent.CorrelationID must be UNIQUEIDENTIFIER
    corr_col = tables["AuditEvent"].c["CorrelationID"]
    assert isinstance(corr_col.type, mssql.UNIQUEIDENTIFIER)
    assert corr_col.nullable is True

    # DoctorWorkingHour.DayOfWeek TINYINT and StartTime/EndTime TIME(0)
    wh_table = tables["DoctorWorkingHour"]
    assert isinstance(wh_table.c["DayOfWeek"].type, mssql.TINYINT)
    assert isinstance(wh_table.c["StartTime"].type, mssql.TIME)
    assert wh_table.c["StartTime"].type.precision == 0

    # ConsultationNote.NoteText NVARCHAR(MAX)
    note_ddl = str(CreateTable(tables["ConsultationNote"]).compile(dialect=dialect))
    assert "[NoteText] NVARCHAR(max) NOT NULL" in note_ddl

    # BIT and DATETIME2(3)
    user_ddl = str(CreateTable(tables["UserAccount"]).compile(dialect=dialect))
    assert "[CreatedAt] DATETIME2(3) NOT NULL DEFAULT SYSUTCDATETIME()" in user_ddl
    assert isinstance(tables["Department"].c["IsActive"].type, mssql.BIT)

    # All 27 tables have single-column IDENTITY PKs
    for table in tables.values():
        pk_cols = list(table.primary_key.columns)
        assert len(pk_cols) == 1
        assert pk_cols[0].identity is not None


def test_no_orm_cascade_deletes_configured() -> None:
    for cls in (
        registry.UserAccount,
        registry.Role,
        registry.UserRole,
        registry.Hospital,
        registry.HospitalMembership,
        registry.HospitalDoctor,
        registry.HospitalPatient,
        registry.HospitalSpecialization,
        registry.Department,
        registry.Specialization,
        registry.HospitalConfiguration,
        registry.Doctor,
        registry.DoctorDepartment,
        registry.DoctorSpecialization,
        registry.Patient,
        registry.PatientConsent,
        registry.DoctorWorkingHour,
        registry.HospitalHoliday,
        registry.DoctorLeave,
        registry.AppointmentSlot,
        registry.Appointment,
        registry.WaitingListEntry,
        registry.Consultation,
        registry.ConsultationNote,
        registry.Prescription,
        registry.PrescriptionItem,
        registry.TelehealthSession,
        registry.MedicalDocument,
        registry.Notification,
        registry.NotificationDelivery,
        registry.PatientRecordAccessLog,
        registry.AuditEvent,
    ):
        mapper = inspect(cls)
        for rel in mapper.relationships:
            assert "delete" not in rel.cascade, f"{cls.__name__}.{rel.key} must not cascade delete"
            assert rel.passive_deletes is True
