"""SQLAlchemy 2.x ORM models for the appointment module (Wave 6).

Owns: Appointment, WaitingListEntry (2 tables, 14 columns).
"""

from datetime import date, datetime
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
from sqlalchemy.dialects.mssql import DATE, DATETIME2, NVARCHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.modules.consultation.models import Consultation
    from app.modules.doctor.models import Doctor
    from app.modules.notification.models import Notification
    from app.modules.patient.models import Patient
    from app.modules.scheduling.models import AppointmentSlot
    from app.modules.telehealth.models import TelehealthSession


class Appointment(Base):
    """Patient booking of one doctor slot; filtered unique index prevents double booking."""

    __tablename__ = "Appointment"
    __table_args__ = (
        CheckConstraint("AppointmentMode IN (N'InPerson', N'Online')", name="AppointmentMode"),
        CheckConstraint(
            "AppointmentStatus IN (N'Booked', N'Completed', N'Cancelled', N'NoShow')",
            name="AppointmentStatus",
        ),
        Index(
            "UX_Appointment_ActiveSlot",
            "SlotID",
            unique=True,
            mssql_where=text("AppointmentStatus = N'Booked'"),
        ),
        Index("IX_Appointment_Patient", "PatientID", desc("CreatedAt")),
        Index("IX_Appointment_Doctor_Status", "DoctorID", "AppointmentStatus"),
    )

    appointment_id: Mapped[int] = mapped_column(
        "AppointmentID", BigInteger, Identity(start=1, increment=1), primary_key=True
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
    slot_id: Mapped[int] = mapped_column(
        "SlotID",
        BigInteger,
        ForeignKey("AppointmentSlot.SlotID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    appointment_mode: Mapped[str] = mapped_column("AppointmentMode", NVARCHAR(20), nullable=False)
    appointment_status: Mapped[str] = mapped_column(
        "AppointmentStatus",
        NVARCHAR(20),
        nullable=False,
        server_default=text("N'Booked'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        "CreatedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        "UpdatedAt",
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
    patient: Mapped["Patient"] = relationship(
        "Patient", back_populates="appointments", passive_deletes=True
    )
    doctor: Mapped["Doctor"] = relationship(
        "Doctor", back_populates="appointments", passive_deletes=True
    )
    slot: Mapped["AppointmentSlot"] = relationship(
        "AppointmentSlot", back_populates="appointments", passive_deletes=True
    )
    consultation: Mapped["Consultation | None"] = relationship(
        "Consultation", back_populates="appointment", uselist=False, passive_deletes=True
    )
    telehealth_session: Mapped["TelehealthSession | None"] = relationship(
        "TelehealthSession", back_populates="appointment", uselist=False, passive_deletes=True
    )
    notifications: Mapped[list["Notification"]] = relationship(
        "Notification", back_populates="appointment", passive_deletes=True
    )


class WaitingListEntry(Base):
    """Patient request to be notified when a slot opens with a doctor on a preferred date."""

    __tablename__ = "WaitingListEntry"
    __table_args__ = (
        CheckConstraint(
            "EntryStatus IN (N'Waiting', N'Notified', N'Fulfilled', N'Cancelled')",
            name="EntryStatus",
        ),
        Index(
            "IX_WaitingListEntry_Doctor",
            "DoctorID",
            "PreferredDate",
            "EntryStatus",
            "CreatedAt",
        ),
    )

    waiting_list_id: Mapped[int] = mapped_column(
        "WaitingListID", BigInteger, Identity(start=1, increment=1), primary_key=True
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
    preferred_date: Mapped[date] = mapped_column("PreferredDate", DATE, nullable=False)
    entry_status: Mapped[str] = mapped_column(
        "EntryStatus",
        NVARCHAR(20),
        nullable=False,
        server_default=text("N'Waiting'"),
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

    patient: Mapped["Patient"] = relationship(
        "Patient", back_populates="waiting_list_entries", passive_deletes=True
    )
    doctor: Mapped["Doctor"] = relationship(
        "Doctor", back_populates="waiting_list_entries", passive_deletes=True
    )
