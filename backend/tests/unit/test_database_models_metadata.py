"""Comprehensive metadata validation for all 27 Database Design v2.0 SQLAlchemy models.

Verifies without executing DDL against SQL Server:
- Exactly 27 tables and 177 columns matching TABLE_MODEL_MAPPING.md
- Exactly 37 foreign keys with ON DELETE NO ACTION and ON UPDATE NO ACTION
- Exactly 17 explicit unique constraints and 26 CHECK constraints
- All 14 secondary, filtered, and covering indexes from INDEX_MAPPING.md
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
    "Department": ["DepartmentID", "DepartmentName", "Description", "IsActive"],
    "Specialization": ["SpecializationID", "SpecializationName", "IsActive"],
    "HospitalConfiguration": [
        "ConfigID",
        "ConfigKey",
        "ConfigValue",
        "Description",
        "UpdatedAt",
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
    "DoctorDepartment": ["DoctorDepartmentID", "DoctorID", "DepartmentID"],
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
    ],
    "DoctorWorkingHour": [
        "WorkingHourID",
        "DoctorID",
        "DayOfWeek",
        "StartTime",
        "EndTime",
        "IsActive",
    ],
    "HospitalHoliday": ["HolidayID", "HolidayDate", "HolidayName", "IsActive"],
    "DoctorLeave": ["LeaveID", "DoctorID", "StartDate", "EndDate", "LeaveReason", "IsActive"],
    "AppointmentSlot": [
        "SlotID",
        "DoctorID",
        "StartAt",
        "EndAt",
        "SlotStatus",
        "RowVersion",
        "CreatedAt",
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
    ],
    "WaitingListEntry": [
        "WaitingListID",
        "PatientID",
        "DoctorID",
        "PreferredDate",
        "EntryStatus",
        "CreatedAt",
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
    ],
    "ConsultationNote": [
        "NoteID",
        "ConsultationID",
        "AuthorDoctorID",
        "NoteText",
        "VersionNo",
        "CreatedAt",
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
    ],
    "NotificationDelivery": [
        "DeliveryID",
        "NotificationID",
        "AttemptNumber",
        "ProviderMessageRef",
        "AttemptedAt",
        "DeliveryStatus",
        "FailureCode",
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
    ],
}

EXPECTED_INDEXES = {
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


def test_registry_exports_all_27_models() -> None:
    assert len(registry.__all__) == 27
    assert set(Base.metadata.tables.keys()) == set(EXPECTED_TABLE_COLUMNS.keys())


def test_exact_27_tables_and_177_columns() -> None:
    tables = Base.metadata.tables
    assert len(tables) == 27
    total_columns = sum(len(t.columns) for t in tables.values())
    assert total_columns == 177

    for table_name, expected_cols in EXPECTED_TABLE_COLUMNS.items():
        actual_cols = [col.name for col in tables[table_name].columns]
        assert actual_cols == expected_cols, f"Column mismatch on {table_name}"


def test_exact_37_foreign_keys_all_no_action() -> None:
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
    assert len(actual_fks) == 37
    assert actual_fks == EXPECTED_FOREIGN_KEYS


def test_exact_17_unique_constraints_and_26_check_constraints() -> None:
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

    assert len(unique_constraints) == 17
    assert len(check_constraints) == 26


def test_exact_14_secondary_filtered_and_covering_indexes() -> None:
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
