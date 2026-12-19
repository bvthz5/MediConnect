"""SQLAlchemy 2.x ORM models for the patient module (Wave 4).

Owns: Patient, PatientConsent (2 tables, 16 columns).
"""

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Identity, Integer, text
from sqlalchemy.dialects.mssql import BIT, DATE, DATETIME2, NVARCHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.modules.appointment.models import Appointment, WaitingListEntry
    from app.modules.audit.models import PatientRecordAccessLog
    from app.modules.consultation.models import Consultation
    from app.modules.documents.models import MedicalDocument
    from app.modules.identity.models import UserAccount
    from app.modules.prescription.models import Prescription


class Patient(Base):
    """Patient demographic profile (Phone and NationalID are Always Encrypted targets)."""

    __tablename__ = "Patient"

    patient_id: Mapped[int] = mapped_column(
        "PatientID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        "UserID",
        BigInteger,
        ForeignKey("UserAccount.UserID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
        unique=True,
    )
    first_name: Mapped[str] = mapped_column("FirstName", NVARCHAR(100), nullable=False)
    last_name: Mapped[str] = mapped_column("LastName", NVARCHAR(100), nullable=False)
    date_of_birth: Mapped[date | None] = mapped_column("DateOfBirth", DATE, nullable=True)
    phone: Mapped[str | None] = mapped_column("Phone", NVARCHAR(20), nullable=True)
    national_id: Mapped[str | None] = mapped_column("NationalID", NVARCHAR(30), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        "IsActive", BIT, nullable=False, server_default=text("1")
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

    # Relationships (zero cascade deletes)
    user_account: Mapped["UserAccount"] = relationship(
        "UserAccount", back_populates="patient_profile", passive_deletes=True
    )
    consents: Mapped[list["PatientConsent"]] = relationship(
        "PatientConsent", back_populates="patient", passive_deletes=True
    )
    appointments: Mapped[list["Appointment"]] = relationship(
        "Appointment", back_populates="patient", passive_deletes=True
    )
    waiting_list_entries: Mapped[list["WaitingListEntry"]] = relationship(
        "WaitingListEntry", back_populates="patient", passive_deletes=True
    )
    consultations: Mapped[list["Consultation"]] = relationship(
        "Consultation", back_populates="patient", passive_deletes=True
    )
    prescriptions: Mapped[list["Prescription"]] = relationship(
        "Prescription", back_populates="patient", passive_deletes=True
    )
    medical_documents: Mapped[list["MedicalDocument"]] = relationship(
        "MedicalDocument", back_populates="patient", passive_deletes=True
    )
    access_logs: Mapped[list["PatientRecordAccessLog"]] = relationship(
        "PatientRecordAccessLog", back_populates="patient", passive_deletes=True
    )


class PatientConsent(Base):
    """Records patient privacy notice acknowledgement and SMS/email reminder consent."""

    __tablename__ = "PatientConsent"
    __table_args__ = (
        CheckConstraint(
            "ConsentType IN (N'PrivacyNotice', N'SmsReminders', N'EmailReminders')",
            name="ConsentType",
        ),
    )

    consent_id: Mapped[int] = mapped_column(
        "ConsentID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    patient_id: Mapped[int] = mapped_column(
        "PatientID",
        BigInteger,
        ForeignKey("Patient.PatientID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    consent_type: Mapped[str] = mapped_column("ConsentType", NVARCHAR(40), nullable=False)
    policy_version: Mapped[str] = mapped_column("PolicyVersion", NVARCHAR(30), nullable=False)
    is_granted: Mapped[bool] = mapped_column("IsGranted", BIT, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(
        "RecordedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )
    hospital_id: Mapped[int | None] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=True,
    )

    patient: Mapped["Patient"] = relationship(
        "Patient", back_populates="consents", passive_deletes=True
    )
