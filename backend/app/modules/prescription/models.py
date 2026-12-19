"""SQLAlchemy 2.x ORM models for the prescription module (Wave 8).

Owns: Prescription, PrescriptionItem (2 tables, 17 columns).
"""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Identity,
    Index,
    Integer,
    desc,
    text,
)
from sqlalchemy.dialects.mssql import DATETIME2, NVARCHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.modules.consultation.models import Consultation
    from app.modules.doctor.models import Doctor
    from app.modules.patient.models import Patient


class Prescription(Base):
    """Electronic prescription header; amendments create a new row superseding the original."""

    __tablename__ = "Prescription"
    __table_args__ = (
        CheckConstraint(
            "PrescriptionStatus IN (N'Issued', N'Amended', N'Withdrawn')",
            name="PrescriptionStatus",
        ),
        Index("IX_Prescription_Patient", "PatientID", desc("PrescribedAt")),
    )

    prescription_id: Mapped[int] = mapped_column(
        "PrescriptionID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    prescription_number: Mapped[str] = mapped_column(
        "PrescriptionNumber", NVARCHAR(30), nullable=False, unique=True
    )
    consultation_id: Mapped[int] = mapped_column(
        "ConsultationID",
        BigInteger,
        ForeignKey("Consultation.ConsultationID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    patient_id: Mapped[int] = mapped_column(
        "PatientID",
        BigInteger,
        ForeignKey("Patient.PatientID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    doctor_id: Mapped[int] = mapped_column(
        "DoctorID",
        BigInteger,
        ForeignKey("Doctor.DoctorID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    prescribed_at: Mapped[datetime] = mapped_column(
        "PrescribedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )
    prescription_status: Mapped[str] = mapped_column(
        "PrescriptionStatus",
        NVARCHAR(20),
        nullable=False,
        server_default=text("N'Issued'"),
    )
    supersedes_prescription_id: Mapped[int | None] = mapped_column(
        "SupersedesPrescriptionID",
        BigInteger,
        ForeignKey("Prescription.PrescriptionID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=True,
    )
    pdf_blob_key: Mapped[str | None] = mapped_column("PdfBlobKey", NVARCHAR(512), nullable=True)
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )

    # Relationships (zero cascade deletes)
    consultation: Mapped["Consultation"] = relationship(
        "Consultation", back_populates="prescriptions", passive_deletes=True
    )
    patient: Mapped["Patient"] = relationship(
        "Patient", back_populates="prescriptions", passive_deletes=True
    )
    doctor: Mapped["Doctor"] = relationship(
        "Doctor", back_populates="prescriptions", passive_deletes=True
    )
    supersedes_prescription: Mapped["Prescription | None"] = relationship(
        "Prescription",
        remote_side=[prescription_id],
        back_populates="amended_by",
        passive_deletes=True,
    )
    amended_by: Mapped[list["Prescription"]] = relationship(
        "Prescription",
        back_populates="supersedes_prescription",
        passive_deletes=True,
    )
    items: Mapped[list["PrescriptionItem"]] = relationship(
        "PrescriptionItem", back_populates="prescription", passive_deletes=True
    )


class PrescriptionItem(Base):
    """Single medicine line of a Prescription."""

    __tablename__ = "PrescriptionItem"
    __table_args__ = (CheckConstraint("DisplayOrder > 0", name="DisplayOrder"),)

    prescription_item_id: Mapped[int] = mapped_column(
        "PrescriptionItemID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    prescription_id: Mapped[int] = mapped_column(
        "PrescriptionID",
        BigInteger,
        ForeignKey("Prescription.PrescriptionID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    medication_name: Mapped[str] = mapped_column("MedicationName", NVARCHAR(200), nullable=False)
    dosage: Mapped[str] = mapped_column("Dosage", NVARCHAR(100), nullable=False)
    frequency: Mapped[str] = mapped_column("Frequency", NVARCHAR(100), nullable=False)
    duration: Mapped[str | None] = mapped_column("Duration", NVARCHAR(100), nullable=True)
    instructions: Mapped[str | None] = mapped_column("Instructions", NVARCHAR(500), nullable=True)
    display_order: Mapped[int] = mapped_column("DisplayOrder", Integer, nullable=False)
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )

    prescription: Mapped["Prescription"] = relationship(
        "Prescription", back_populates="items", passive_deletes=True
    )
