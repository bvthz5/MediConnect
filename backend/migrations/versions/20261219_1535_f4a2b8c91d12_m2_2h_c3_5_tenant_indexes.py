"""M2.2H-C3.5: Tenant HospitalID-leading non-unique indexes.

Revision ID: f4a2b8c91d12
Revises: e8f1c3d42a09
Create Date: 2026-12-19 15:35:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f4a2b8c91d12"
down_revision: str | Sequence[str] | None = "e8f1c3d42a09"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TENANT_INDEXES: tuple[tuple[str, str, list[str]], ...] = (
    (
        "IX_DoctorWorkingHour_HospitalID_DoctorID",
        "DoctorWorkingHour",
        ["HospitalID", "DoctorID", "DayOfWeek"],
    ),
    (
        "IX_DoctorLeave_HospitalID_DoctorID",
        "DoctorLeave",
        ["HospitalID", "DoctorID", "StartDate"],
    ),
    (
        "IX_AppointmentSlot_HospitalID_Status_StartAt",
        "AppointmentSlot",
        ["HospitalID", "SlotStatus", "StartAt"],
    ),
    (
        "IX_WaitingListEntry_HospitalID_Status_DoctorID",
        "WaitingListEntry",
        ["HospitalID", "EntryStatus", "DoctorID"],
    ),
    (
        "IX_DoctorDepartment_HospitalID_DepartmentID",
        "DoctorDepartment",
        ["HospitalID", "DepartmentID", "DoctorID"],
    ),
    (
        "IX_Appointment_HospitalID_Status_SlotID",
        "Appointment",
        ["HospitalID", "AppointmentStatus", "SlotID"],
    ),
    (
        "IX_Consultation_HospitalID_PatientID_StartedAt",
        "Consultation",
        ["HospitalID", "PatientID", "StartedAt"],
    ),
    (
        "IX_ConsultationNote_HospitalID_ConsultationID",
        "ConsultationNote",
        ["HospitalID", "ConsultationID", "VersionNo"],
    ),
    (
        "IX_Prescription_HospitalID_PatientID_PrescribedAt",
        "Prescription",
        ["HospitalID", "PatientID", "PrescribedAt"],
    ),
    (
        "IX_PrescriptionItem_HospitalID_PrescriptionID",
        "PrescriptionItem",
        ["HospitalID", "PrescriptionID"],
    ),
    (
        "IX_TelehealthSession_HospitalID_SessionStatus",
        "TelehealthSession",
        ["HospitalID", "SessionStatus", "AppointmentID"],
    ),
    (
        "IX_MedicalDocument_HospitalID_PatientID_UploadedAt",
        "MedicalDocument",
        ["HospitalID", "PatientID", "UploadedAt"],
    ),
    (
        "IX_Notification_HospitalID_Status_ScheduledAt",
        "Notification",
        ["HospitalID", "NotificationStatus", "ScheduledAt"],
    ),
    (
        "IX_NotificationDelivery_HospitalID_NotificationID",
        "NotificationDelivery",
        ["HospitalID", "NotificationID", "AttemptNumber"],
    ),
    (
        "IX_PatientConsent_HospitalID_PatientID",
        "PatientConsent",
        ["HospitalID", "PatientID", "ConsentID"],
    ),
    (
        "IX_PatientRecordAccessLog_HospitalID_AccessedAt",
        "PatientRecordAccessLog",
        ["HospitalID", "AccessedAt", "PatientID"],
    ),
    (
        "IX_AuditEvent_HospitalID_OccurredAt",
        "AuditEvent",
        ["HospitalID", "OccurredAt", "EventType"],
    ),
)


def upgrade() -> None:
    """Create the 17 approved HospitalID-leading non-unique tenant indexes."""
    for index_name, table_name, cols in _TENANT_INDEXES:
        op.create_index(index_name, table_name, cols, unique=False, schema="dbo")


def downgrade() -> None:
    """Drop the 17 tenant indexes introduced by this migration."""
    for index_name, table_name, _cols in reversed(_TENANT_INDEXES):
        op.drop_index(index_name, table_name=table_name, schema="dbo")
