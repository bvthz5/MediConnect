"""M2.2H-C3.4: Composite unique constraints and tenant-consistent foreign keys.

Revision ID: e8f1c3d42a09
Revises: d7e4b2a91c03
Create Date: 2026-12-19 15:15:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e8f1c3d42a09"
down_revision: str | Sequence[str] | None = "d7e4b2a91c03"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PARENT_COMPOSITE_UQS: tuple[tuple[str, str, list[str]], ...] = (
    ("UQ_Department_DepartmentID_HospitalID", "Department", ["DepartmentID", "HospitalID"]),
    ("UQ_AppointmentSlot_SlotID_HospitalID", "AppointmentSlot", ["SlotID", "HospitalID"]),
    ("UQ_Appointment_AppointmentID_HospitalID", "Appointment", ["AppointmentID", "HospitalID"]),
    ("UQ_Consultation_ConsultationID_HospitalID", "Consultation", ["ConsultationID", "HospitalID"]),
    ("UQ_Prescription_PrescriptionID_HospitalID", "Prescription", ["PrescriptionID", "HospitalID"]),
    ("UQ_Notification_NotificationID_HospitalID", "Notification", ["NotificationID", "HospitalID"]),
)

_COMPOSITE_FKS: tuple[tuple[str, str, str, list[str], list[str]], ...] = (
    (
        "FK_DoctorDepartment_DepartmentID_HospitalID",
        "DoctorDepartment",
        "Department",
        ["DepartmentID", "HospitalID"],
        ["DepartmentID", "HospitalID"],
    ),
    (
        "FK_Appointment_SlotID_HospitalID",
        "Appointment",
        "AppointmentSlot",
        ["SlotID", "HospitalID"],
        ["SlotID", "HospitalID"],
    ),
    (
        "FK_Consultation_AppointmentID_HospitalID",
        "Consultation",
        "Appointment",
        ["AppointmentID", "HospitalID"],
        ["AppointmentID", "HospitalID"],
    ),
    (
        "FK_TelehealthSession_AppointmentID_HospitalID",
        "TelehealthSession",
        "Appointment",
        ["AppointmentID", "HospitalID"],
        ["AppointmentID", "HospitalID"],
    ),
    (
        "FK_Notification_AppointmentID_HospitalID",
        "Notification",
        "Appointment",
        ["AppointmentID", "HospitalID"],
        ["AppointmentID", "HospitalID"],
    ),
    (
        "FK_ConsultationNote_ConsultationID_HospitalID",
        "ConsultationNote",
        "Consultation",
        ["ConsultationID", "HospitalID"],
        ["ConsultationID", "HospitalID"],
    ),
    (
        "FK_Prescription_ConsultationID_HospitalID",
        "Prescription",
        "Consultation",
        ["ConsultationID", "HospitalID"],
        ["ConsultationID", "HospitalID"],
    ),
    (
        "FK_MedicalDocument_ConsultationID_HospitalID",
        "MedicalDocument",
        "Consultation",
        ["ConsultationID", "HospitalID"],
        ["ConsultationID", "HospitalID"],
    ),
    (
        "FK_PrescriptionItem_PrescriptionID_HospitalID",
        "PrescriptionItem",
        "Prescription",
        ["PrescriptionID", "HospitalID"],
        ["PrescriptionID", "HospitalID"],
    ),
    (
        "FK_Prescription_SupersedesPrescriptionID_HospitalID",
        "Prescription",
        "Prescription",
        ["SupersedesPrescriptionID", "HospitalID"],
        ["PrescriptionID", "HospitalID"],
    ),
    (
        "FK_NotificationDelivery_NotificationID_HospitalID",
        "NotificationDelivery",
        "Notification",
        ["NotificationID", "HospitalID"],
        ["NotificationID", "HospitalID"],
    ),
)


def upgrade() -> None:
    """Add 6 parent composite unique targets and 11 tenant-consistent composite FKs."""
    for uq_name, table_name, cols in _PARENT_COMPOSITE_UQS:
        op.create_unique_constraint(uq_name, table_name, cols, schema="dbo")

    for fk_name, child_table, parent_table, local_cols, remote_cols in _COMPOSITE_FKS:
        op.create_foreign_key(
            fk_name,
            child_table,
            parent_table,
            local_cols,
            remote_cols,
            source_schema="dbo",
            referent_schema="dbo",
            ondelete="NO ACTION",
            onupdate="NO ACTION",
        )


def downgrade() -> None:
    """Drop the 11 composite FKs and 6 parent composite unique constraints."""
    for fk_name, child_table, _parent_table, _local_cols, _remote_cols in reversed(_COMPOSITE_FKS):
        op.drop_constraint(fk_name, child_table, type_="foreignkey", schema="dbo")

    for uq_name, table_name, _cols in reversed(_PARENT_COMPOSITE_UQS):
        op.drop_constraint(uq_name, table_name, type_="unique", schema="dbo")
