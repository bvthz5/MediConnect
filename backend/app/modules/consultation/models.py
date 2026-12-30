"""SQLAlchemy 2.x ORM models for the consultation module (Wave 7).

Owns: Consultation, ConsultationNote (2 tables, 14 columns).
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
    UniqueConstraint,
    desc,
    text,
)
from sqlalchemy.dialects.mssql import DATETIME2, NVARCHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.modules.appointment.models import Appointment
    from app.modules.doctor.models import Doctor
    from app.modules.documents.models import MedicalDocument
    from app.modules.patient.models import Patient
    from app.modules.prescription.models import Prescription


class Consultation(Base):
    """Clinical encounter for a booked appointment (1:1 with Appointment)."""

    __tablename__ = "Consultation"
    __table_args__ = (
        CheckConstraint(
            "ConsultationStatus IN (N'Open', N'Completed')",
            name="ConsultationStatus",
        ),
        CheckConstraint(
            "CompletedAt IS NULL OR CompletedAt >= StartedAt",
            name="CompletedAt",
        ),
        Index("IX_Consultation_Patient", "PatientID", desc("StartedAt")),
    )

    consultation_id: Mapped[int] = mapped_column(
        "ConsultationID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    appointment_id: Mapped[int] = mapped_column(
        "AppointmentID",
        BigInteger,
        ForeignKey("Appointment.AppointmentID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
        unique=True,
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
    started_at: Mapped[datetime] = mapped_column(
        "StartedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        "CompletedAt", DATETIME2(precision=3), nullable=True
    )
    consultation_status: Mapped[str] = mapped_column(
        "ConsultationStatus",
        NVARCHAR(20),
        nullable=False,
        server_default=text("N'Open'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        "CreatedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )

    # Relationships (zero cascade deletes)
    appointment: Mapped["Appointment"] = relationship(
        "Appointment", back_populates="consultation", passive_deletes=True
    )
    patient: Mapped["Patient"] = relationship(
        "Patient", back_populates="consultations", passive_deletes=True
    )
    doctor: Mapped["Doctor"] = relationship(
        "Doctor", back_populates="consultations", passive_deletes=True
    )
    notes: Mapped[list["ConsultationNote"]] = relationship(
        "ConsultationNote", back_populates="consultation", passive_deletes=True
    )
    prescriptions: Mapped[list["Prescription"]] = relationship(
        "Prescription", back_populates="consultation", passive_deletes=True
    )
    medical_documents: Mapped[list["MedicalDocument"]] = relationship(
        "MedicalDocument", back_populates="consultation", passive_deletes=True
    )


class ConsultationNote(Base):
    """Append-only versioned clinical notes with draft lifecycle and controlled amendments."""

    __tablename__ = "ConsultationNote"
    __table_args__ = (
        UniqueConstraint("ConsultationID", "VersionNo"),
        CheckConstraint("VersionNo > 0", name="VersionNo"),
        CheckConstraint(
            "NoteStatus IN (N'Draft', N'Finalized', N'Amended')",
            name="CK_ConsultationNote_NoteStatus",
        ),
    )

    note_id: Mapped[int] = mapped_column(
        "NoteID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    consultation_id: Mapped[int] = mapped_column(
        "ConsultationID",
        BigInteger,
        ForeignKey("Consultation.ConsultationID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    author_doctor_id: Mapped[int] = mapped_column(
        "AuthorDoctorID",
        BigInteger,
        ForeignKey("Doctor.DoctorID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    note_text: Mapped[str] = mapped_column("NoteText", NVARCHAR(None), nullable=False)
    version_no: Mapped[int] = mapped_column("VersionNo", Integer, nullable=False)
    note_status: Mapped[str] = mapped_column(
        "NoteStatus",
        NVARCHAR(20),
        nullable=False,
        server_default=text("N'Finalized'"),
    )
    amended_from_note_id: Mapped[int | None] = mapped_column(
        "AmendedFromNoteID",
        BigInteger,
        ForeignKey("ConsultationNote.NoteID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=True,
    )
    amendment_reason: Mapped[str | None] = mapped_column(
        "AmendmentReason", NVARCHAR(500), nullable=True
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        "UpdatedAt", DATETIME2(precision=3), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        "CreatedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )

    consultation: Mapped["Consultation"] = relationship(
        "Consultation", back_populates="notes", passive_deletes=True
    )
    author_doctor: Mapped["Doctor"] = relationship(
        "Doctor", back_populates="authored_notes", passive_deletes=True
    )
