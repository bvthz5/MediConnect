"""SQLAlchemy 2.x ORM models for the doctor module (Wave 3).

Owns: Doctor, DoctorDepartment, DoctorSpecialization (3 tables, 16 columns).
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
    text,
)
from sqlalchemy.dialects.mssql import BIT, DATETIME2, NVARCHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.modules.appointment.models import Appointment, WaitingListEntry
    from app.modules.consultation.models import Consultation, ConsultationNote
    from app.modules.hospital.models import Department, Specialization
    from app.modules.identity.models import UserAccount
    from app.modules.prescription.models import Prescription
    from app.modules.scheduling.models import (
        AppointmentSlot,
        DoctorAvailabilityRequest,
        DoctorLeave,
        DoctorWorkingHour,
    )


class Doctor(Base):
    """Professional profile of a doctor; only Active doctors can be searched and booked."""

    __tablename__ = "Doctor"
    __table_args__ = (
        CheckConstraint(
            "DoctorStatus IN (N'Pending', N'Active', N'Inactive')",
            name="DoctorStatus",
        ),
        Index("IX_Doctor_Status", "DoctorStatus"),
    )

    doctor_id: Mapped[int] = mapped_column(
        "DoctorID", BigInteger, Identity(start=1, increment=1), primary_key=True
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
    professional_registration_no: Mapped[str] = mapped_column(
        "ProfessionalRegistrationNo", NVARCHAR(80), nullable=False, unique=True
    )
    profile_summary: Mapped[str | None] = mapped_column(
        "ProfileSummary", NVARCHAR(1000), nullable=True
    )
    qualifications: Mapped[str | None] = mapped_column(
        "Qualifications", NVARCHAR(500), nullable=True
    )
    experience_years: Mapped[int | None] = mapped_column(
        "ExperienceYears", Integer, nullable=True
    )
    languages_spoken: Mapped[str | None] = mapped_column(
        "LanguagesSpoken", NVARCHAR(300), nullable=True
    )
    profile_photo_blob_key: Mapped[str | None] = mapped_column(
        "ProfilePhotoBlobKey", NVARCHAR(512), nullable=True
    )
    profile_photo_content_type: Mapped[str | None] = mapped_column(
        "ProfilePhotoContentType", NVARCHAR(100), nullable=True
    )
    is_online_enabled: Mapped[bool] = mapped_column(
        "IsOnlineEnabled", BIT, nullable=False, server_default=text("0")
    )
    doctor_status: Mapped[str] = mapped_column(
        "DoctorStatus",
        NVARCHAR(20),
        nullable=False,
        server_default=text("N'Pending'"),
    )
    activated_at: Mapped[datetime | None] = mapped_column(
        "ActivatedAt", DATETIME2(precision=3), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        "CreatedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )

    # Relationships (zero cascade deletes)
    user_account: Mapped["UserAccount"] = relationship(
        "UserAccount", back_populates="doctor_profile", passive_deletes=True
    )
    department_links: Mapped[list["DoctorDepartment"]] = relationship(
        "DoctorDepartment", back_populates="doctor", passive_deletes=True
    )
    specialization_links: Mapped[list["DoctorSpecialization"]] = relationship(
        "DoctorSpecialization", back_populates="doctor", passive_deletes=True
    )
    working_hours: Mapped[list["DoctorWorkingHour"]] = relationship(
        "DoctorWorkingHour", back_populates="doctor", passive_deletes=True
    )
    leaves: Mapped[list["DoctorLeave"]] = relationship(
        "DoctorLeave", back_populates="doctor", passive_deletes=True
    )
    availability_requests: Mapped[list["DoctorAvailabilityRequest"]] = relationship(
        "DoctorAvailabilityRequest", back_populates="doctor", passive_deletes=True
    )
    appointment_slots: Mapped[list["AppointmentSlot"]] = relationship(
        "AppointmentSlot", back_populates="doctor", passive_deletes=True
    )
    appointments: Mapped[list["Appointment"]] = relationship(
        "Appointment", back_populates="doctor", passive_deletes=True
    )
    waiting_list_entries: Mapped[list["WaitingListEntry"]] = relationship(
        "WaitingListEntry", back_populates="doctor", passive_deletes=True
    )
    consultations: Mapped[list["Consultation"]] = relationship(
        "Consultation", back_populates="doctor", passive_deletes=True
    )
    authored_notes: Mapped[list["ConsultationNote"]] = relationship(
        "ConsultationNote", back_populates="author_doctor", passive_deletes=True
    )
    prescriptions: Mapped[list["Prescription"]] = relationship(
        "Prescription", back_populates="doctor", passive_deletes=True
    )


class DoctorDepartment(Base):
    """Links a doctor to one or more hospital departments."""

    __tablename__ = "DoctorDepartment"
    __table_args__ = (
        UniqueConstraint("DoctorID", "DepartmentID"),
        Index("IX_DoctorDepartment_Department", "DepartmentID", "DoctorID"),
    )

    doctor_department_id: Mapped[int] = mapped_column(
        "DoctorDepartmentID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    doctor_id: Mapped[int] = mapped_column(
        "DoctorID",
        BigInteger,
        ForeignKey("Doctor.DoctorID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    department_id: Mapped[int] = mapped_column(
        "DepartmentID",
        Integer,
        ForeignKey("Department.DepartmentID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )

    doctor: Mapped["Doctor"] = relationship(
        "Doctor", back_populates="department_links", passive_deletes=True
    )
    department: Mapped["Department"] = relationship(
        "Department", back_populates="doctor_links", passive_deletes=True
    )


class DoctorSpecialization(Base):
    """Links a doctor to one or more clinical specializations."""

    __tablename__ = "DoctorSpecialization"
    __table_args__ = (
        UniqueConstraint("DoctorID", "SpecializationID"),
        Index("IX_DoctorSpecialization_Specialization", "SpecializationID", "DoctorID"),
    )

    doctor_specialization_id: Mapped[int] = mapped_column(
        "DoctorSpecializationID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    doctor_id: Mapped[int] = mapped_column(
        "DoctorID",
        BigInteger,
        ForeignKey("Doctor.DoctorID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    specialization_id: Mapped[int] = mapped_column(
        "SpecializationID",
        Integer,
        ForeignKey("Specialization.SpecializationID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )

    doctor: Mapped["Doctor"] = relationship(
        "Doctor", back_populates="specialization_links", passive_deletes=True
    )
    specialization: Mapped["Specialization"] = relationship(
        "Specialization", back_populates="doctor_links", passive_deletes=True
    )
