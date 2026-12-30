"""SQLAlchemy 2.x ORM models for the patient module (Wave 4).

Owns: Patient, PatientConsent (2 tables, 16 columns).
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
    UniqueConstraint,
    desc,
    text,
)
from sqlalchemy.dialects.mssql import BIT, DATE, DATETIME2, NVARCHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.modules.appointment.models import Appointment, WaitingListEntry
    from app.modules.audit.models import PatientRecordAccessLog
    from app.modules.consultation.models import Consultation
    from app.modules.doctor.models import Doctor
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
    gender: Mapped[str | None] = mapped_column("Gender", NVARCHAR(30), nullable=True)
    preferred_language: Mapped[str | None] = mapped_column(
        "PreferredLanguage", NVARCHAR(40), nullable=True
    )
    address_line1: Mapped[str | None] = mapped_column(
        "AddressLine1", NVARCHAR(250), nullable=True
    )
    address_line2: Mapped[str | None] = mapped_column(
        "AddressLine2", NVARCHAR(250), nullable=True
    )
    city: Mapped[str | None] = mapped_column("City", NVARCHAR(100), nullable=True)
    district: Mapped[str | None] = mapped_column("District", NVARCHAR(100), nullable=True)
    state: Mapped[str | None] = mapped_column("State", NVARCHAR(100), nullable=True)
    postal_code: Mapped[str | None] = mapped_column("PostalCode", NVARCHAR(20), nullable=True)
    country: Mapped[str | None] = mapped_column("Country", NVARCHAR(100), nullable=True)
    emergency_contact_name: Mapped[str | None] = mapped_column(
        "EmergencyContactName", NVARCHAR(150), nullable=True
    )
    emergency_contact_relationship: Mapped[str | None] = mapped_column(
        "EmergencyContactRelationship", NVARCHAR(60), nullable=True
    )
    emergency_contact_phone: Mapped[str | None] = mapped_column(
        "EmergencyContactPhone", NVARCHAR(20), nullable=True
    )
    blood_group: Mapped[str | None] = mapped_column("BloodGroup", NVARCHAR(10), nullable=True)
    known_allergies_note: Mapped[str | None] = mapped_column(
        "KnownAllergiesNote", NVARCHAR(1000), nullable=True
    )
    chronic_conditions_note: Mapped[str | None] = mapped_column(
        "ChronicConditionsNote", NVARCHAR(1000), nullable=True
    )
    current_medications_note: Mapped[str | None] = mapped_column(
        "CurrentMedicationsNote", NVARCHAR(1000), nullable=True
    )
    onboarding_completed_at: Mapped[datetime | None] = mapped_column(
        "OnboardingCompletedAt", DATETIME2(precision=3), nullable=True
    )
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


class PatientAllergyAssessment(Base):
    """Per-hospital allergy assessment status for a patient (never defaults to NoKnownAllergies)."""

    __tablename__ = "PatientAllergyAssessment"
    __table_args__ = (
        UniqueConstraint(
            "HospitalID",
            "PatientID",
            name="UQ_PatientAllergyAssessment_Hospital_Patient",
        ),
        CheckConstraint(
            "AllergyStatus IN (N'NotAssessed', N'KnownAllergies', N'NoKnownAllergies', N'Unknown')",
            name="CK_PatientAllergyAssessment_Status",
        ),
    )

    assessment_id: Mapped[int] = mapped_column(
        "AssessmentID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    patient_id: Mapped[int] = mapped_column(
        "PatientID",
        BigInteger,
        ForeignKey("Patient.PatientID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    allergy_status: Mapped[str] = mapped_column(
        "AllergyStatus",
        NVARCHAR(30),
        nullable=False,
        server_default=text("N'NotAssessed'"),
    )
    clinical_notes: Mapped[str | None] = mapped_column(
        "ClinicalNotes", NVARCHAR(500), nullable=True
    )
    assessed_by_doctor_id: Mapped[int | None] = mapped_column(
        "AssessedByDoctorID",
        BigInteger,
        ForeignKey("Doctor.DoctorID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=True,
    )
    assessed_at: Mapped[datetime | None] = mapped_column(
        "AssessedAt", DATETIME2(precision=3), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        "UpdatedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )

    patient: Mapped["Patient"] = relationship("Patient", passive_deletes=True)
    assessed_by_doctor: Mapped["Doctor | None"] = relationship("Doctor", passive_deletes=True)


class PatientAllergy(Base):
    """Hospital-scoped patient allergy record with clinical reaction and verification status."""

    __tablename__ = "PatientAllergy"
    __table_args__ = (
        CheckConstraint(
            "AllergyCategory IN (N'Medication', N'Food', N'Environmental', N'Biologic', N'Other')",
            name="CK_PatientAllergy_Category",
        ),
        CheckConstraint(
            "Severity IN (N'Mild', N'Moderate', N'Severe', N'LifeThreatening', N'Unknown')",
            name="CK_PatientAllergy_Severity",
        ),
        CheckConstraint(
            "VerificationStatus IN (N'Unconfirmed', N'Confirmed', N'Refuted')",
            name="CK_PatientAllergy_VerificationStatus",
        ),
        Index(
            "IX_PatientAllergy_Patient_Hospital",
            "PatientID",
            "HospitalID",
            desc("RecordedAt"),
        ),
    )

    allergy_id: Mapped[int] = mapped_column(
        "AllergyID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    patient_id: Mapped[int] = mapped_column(
        "PatientID",
        BigInteger,
        ForeignKey("Patient.PatientID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    allergen_name: Mapped[str] = mapped_column("AllergenName", NVARCHAR(200), nullable=False)
    normalized_allergen_code: Mapped[str | None] = mapped_column(
        "NormalizedAllergenCode", NVARCHAR(100), nullable=True
    )
    allergy_category: Mapped[str] = mapped_column(
        "AllergyCategory", NVARCHAR(30), nullable=False
    )
    reaction: Mapped[str | None] = mapped_column("Reaction", NVARCHAR(300), nullable=True)
    severity: Mapped[str] = mapped_column("Severity", NVARCHAR(20), nullable=False)
    verification_status: Mapped[str] = mapped_column(
        "VerificationStatus",
        NVARCHAR(20),
        nullable=False,
        server_default=text("N'Unconfirmed'"),
    )
    clinical_notes: Mapped[str | None] = mapped_column(
        "ClinicalNotes", NVARCHAR(1000), nullable=True
    )
    recorded_at: Mapped[datetime] = mapped_column(
        "RecordedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )
    created_by_doctor_id: Mapped[int] = mapped_column(
        "CreatedByDoctorID",
        BigInteger,
        ForeignKey("Doctor.DoctorID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        "UpdatedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )
    is_active: Mapped[bool] = mapped_column(
        "IsActive", BIT, nullable=False, server_default=text("1")
    )

    patient: Mapped["Patient"] = relationship("Patient", passive_deletes=True)
    created_by_doctor: Mapped["Doctor"] = relationship("Doctor", passive_deletes=True)
