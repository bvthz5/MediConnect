"""SQLAlchemy 2.x ORM models for the hospital master data module (Wave 2 + M1 multi-hospital).

Owns:
- Hospital, HospitalMembership, HospitalDoctor, HospitalPatient, HospitalSpecialization
- Department, Specialization, HospitalConfiguration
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
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.database.base import Base

if TYPE_CHECKING:
    from app.modules.doctor.models import Doctor, DoctorDepartment, DoctorSpecialization
    from app.modules.identity.models import Role, UserAccount
    from app.modules.patient.models import Patient


class Hospital(Base):
    """Hospital tenant organization in the multi-hospital MediConnect platform."""

    __tablename__ = "Hospital"
    __table_args__ = (
        UniqueConstraint("HospitalCode", name="UQ_Hospital_HospitalCode"),
        UniqueConstraint("RegistrationNumber", name="UQ_Hospital_RegistrationNumber"),
        CheckConstraint(
            "HospitalStatus IN (N'Pending', N'Active', N'Suspended', N'Inactive')",
            name="CK_Hospital_HospitalStatus",
        ),
    )

    hospital_id: Mapped[int] = mapped_column(
        "HospitalID", Integer, Identity(start=1, increment=1), primary_key=True
    )
    hospital_code: Mapped[str] = mapped_column("HospitalCode", NVARCHAR(40), nullable=False)
    hospital_name: Mapped[str] = mapped_column("HospitalName", NVARCHAR(150), nullable=False)
    registration_number: Mapped[str] = mapped_column(
        "RegistrationNumber", NVARCHAR(80), nullable=False
    )
    hospital_status: Mapped[str] = mapped_column(
        "HospitalStatus",
        NVARCHAR(20),
        nullable=False,
        server_default=text("N'Active'"),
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

    memberships: Mapped[list["HospitalMembership"]] = relationship(
        "HospitalMembership", back_populates="hospital", passive_deletes=True
    )
    hospital_doctors: Mapped[list["HospitalDoctor"]] = relationship(
        "HospitalDoctor", back_populates="hospital", passive_deletes=True
    )
    hospital_patients: Mapped[list["HospitalPatient"]] = relationship(
        "HospitalPatient", back_populates="hospital", passive_deletes=True
    )
    hospital_specializations: Mapped[list["HospitalSpecialization"]] = relationship(
        "HospitalSpecialization", back_populates="hospital", passive_deletes=True
    )


class HospitalMembership(Base):
    """Scoped user-role membership binding a UserAccount to a Hospital."""

    __tablename__ = "HospitalMembership"
    __table_args__ = (
        UniqueConstraint(
            "HospitalID",
            "UserID",
            "RoleID",
            name="UQ_HospitalMembership_HospitalID_UserID_RoleID",
        ),
        Index("IX_HospitalMembership_UserID_IsActive", "UserID", "IsActive"),
    )

    membership_id: Mapped[int] = mapped_column(
        "MembershipID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        "UserID",
        BigInteger,
        ForeignKey("UserAccount.UserID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    role_id: Mapped[int] = mapped_column(
        "RoleID",
        Integer,
        ForeignKey("Role.RoleID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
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

    hospital: Mapped["Hospital"] = relationship(
        "Hospital", back_populates="memberships", passive_deletes=True
    )
    user_account: Mapped["UserAccount"] = relationship("UserAccount", passive_deletes=True)
    role: Mapped["Role"] = relationship("Role", passive_deletes=True)


class HospitalDoctor(Base):
    """Hospital-scoped affiliation and operational status of a global Doctor profile."""

    __tablename__ = "HospitalDoctor"
    __table_args__ = (
        UniqueConstraint(
            "HospitalID",
            "DoctorID",
            name="UQ_HospitalDoctor_HospitalID_DoctorID",
        ),
        CheckConstraint(
            "DoctorStatus IN (N'Pending', N'Active', N'Inactive')",
            name="CK_HospitalDoctor_DoctorStatus",
        ),
    )

    hospital_doctor_id: Mapped[int] = mapped_column(
        "HospitalDoctorID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    doctor_id: Mapped[int] = mapped_column(
        "DoctorID",
        BigInteger,
        ForeignKey("Doctor.DoctorID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    doctor_status: Mapped[str] = mapped_column(
        "DoctorStatus",
        NVARCHAR(20),
        nullable=False,
        server_default=text("N'Pending'"),
    )
    is_online_enabled: Mapped[bool] = mapped_column(
        "IsOnlineEnabled", BIT, nullable=False, server_default=text("0")
    )
    joined_at: Mapped[datetime] = mapped_column(
        "JoinedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )

    hospital: Mapped["Hospital"] = relationship(
        "Hospital", back_populates="hospital_doctors", passive_deletes=True
    )
    doctor: Mapped["Doctor"] = relationship("Doctor", passive_deletes=True)


class HospitalPatient(Base):
    """Hospital-scoped enrollment and MRN of a global Patient profile."""

    __tablename__ = "HospitalPatient"
    __table_args__ = (
        UniqueConstraint(
            "HospitalID",
            "PatientID",
            name="UQ_HospitalPatient_HospitalID_PatientID",
        ),
        Index(
            "UX_HospitalPatient_HospitalID_MedicalRecordNumber",
            "HospitalID",
            "MedicalRecordNumber",
            unique=True,
            mssql_where=text("MedicalRecordNumber IS NOT NULL"),
        ),
    )

    hospital_patient_id: Mapped[int] = mapped_column(
        "HospitalPatientID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    patient_id: Mapped[int] = mapped_column(
        "PatientID",
        BigInteger,
        ForeignKey("Patient.PatientID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    medical_record_number: Mapped[str | None] = mapped_column(
        "MedicalRecordNumber", NVARCHAR(50), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(
        "IsActive", BIT, nullable=False, server_default=text("1")
    )
    enrolled_at: Mapped[datetime] = mapped_column(
        "EnrolledAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )

    hospital: Mapped["Hospital"] = relationship(
        "Hospital", back_populates="hospital_patients", passive_deletes=True
    )
    patient: Mapped["Patient"] = relationship("Patient", passive_deletes=True)


class HospitalSpecialization(Base):
    """Hospital-scoped activation of global clinical specializations."""

    __tablename__ = "HospitalSpecialization"
    __table_args__ = (
        UniqueConstraint(
            "HospitalID",
            "SpecializationID",
            name="UQ_HospitalSpecialization_HospitalID_SpecializationID",
        ),
    )

    hospital_specialization_id: Mapped[int] = mapped_column(
        "HospitalSpecializationID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    specialization_id: Mapped[int] = mapped_column(
        "SpecializationID",
        Integer,
        ForeignKey("Specialization.SpecializationID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(
        "IsActive", BIT, nullable=False, server_default=text("1")
    )

    hospital: Mapped["Hospital"] = relationship(
        "Hospital", back_populates="hospital_specializations", passive_deletes=True
    )
    specialization: Mapped["Specialization"] = relationship("Specialization", passive_deletes=True)


class Department(Base):
    """Hospital departments. Only active departments are shown to patients."""

    __tablename__ = "Department"
    __table_args__ = (
        UniqueConstraint(
            "HospitalID",
            "DepartmentName",
            name="UQ_Department_HospitalID_DepartmentName",
        ),
    )

    department_id: Mapped[int] = mapped_column(
        "DepartmentID", Integer, Identity(start=1, increment=1), primary_key=True
    )
    department_name: Mapped[str] = mapped_column("DepartmentName", NVARCHAR(100), nullable=False)
    description: Mapped[str | None] = mapped_column("Description", NVARCHAR(300), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        "IsActive", BIT, nullable=False, server_default=text("1")
    )
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )

    doctor_links: Mapped[list["DoctorDepartment"]] = relationship(
        "DoctorDepartment", back_populates="department", passive_deletes=True
    )


class Specialization(Base):
    """Clinical specializations (SuperAdmin global catalog or hospital-local records)."""

    __tablename__ = "Specialization"
    __table_args__ = (
        CheckConstraint(
            "SourceType IN (N'Global', N'HospitalLocal')",
            name="CK_Specialization_SourceType",
        ),
        CheckConstraint(
            "(SourceType = N'Global' AND HospitalID IS NULL) OR "
            "(SourceType = N'HospitalLocal' AND HospitalID IS NOT NULL)",
            name="CK_Specialization_SourceHospitalConsistency",
        ),
        Index(
            "UX_Specialization_Global_NormalizedName",
            "NormalizedName",
            unique=True,
            sqlite_where=text("HospitalID IS NULL"),
            mssql_where=text("HospitalID IS NULL"),
        ),
        Index(
            "UX_Specialization_HospitalLocal_NormalizedName",
            "HospitalID",
            "NormalizedName",
            unique=True,
            sqlite_where=text("HospitalID IS NOT NULL"),
            mssql_where=text("HospitalID IS NOT NULL"),
        ),
    )

    specialization_id: Mapped[int] = mapped_column(
        "SpecializationID", Integer, Identity(start=1, increment=1), primary_key=True
    )
    hospital_id: Mapped[int | None] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=True,
    )
    specialization_name: Mapped[str] = mapped_column(
        "SpecializationName", NVARCHAR(100), nullable=False
    )
    normalized_name: Mapped[str] = mapped_column(
        "NormalizedName", NVARCHAR(100), nullable=False, default=""
    )
    description: Mapped[str | None] = mapped_column(
        "Description", NVARCHAR(300), nullable=True
    )
    source_type: Mapped[str] = mapped_column(
        "SourceType",
        NVARCHAR(20),
        nullable=False,
        default="Global",
        server_default=text("N'Global'"),
    )
    is_active: Mapped[bool] = mapped_column(
        "IsActive", BIT, nullable=False, server_default=text("1")
    )
    created_by_user_id: Mapped[int | None] = mapped_column(
        "CreatedByUserID",
        BigInteger,
        ForeignKey("UserAccount.UserID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=True,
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

    @validates("specialization_name")
    def _sync_normalized_name(self, _key: str, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        self.normalized_name = cleaned.lower()
        return cleaned

    doctor_links: Mapped[list["DoctorSpecialization"]] = relationship(
        "DoctorSpecialization", back_populates="specialization", passive_deletes=True
    )


class HospitalConfiguration(Base):
    """Hospital-level key/value configuration (time zone, reminder hours, slot duration)."""

    __tablename__ = "HospitalConfiguration"
    __table_args__ = (
        UniqueConstraint(
            "HospitalID",
            "ConfigKey",
            name="UQ_HospitalConfiguration_HospitalID_ConfigKey",
        ),
    )

    config_id: Mapped[int] = mapped_column(
        "ConfigID", Integer, Identity(start=1, increment=1), primary_key=True
    )
    config_key: Mapped[str] = mapped_column("ConfigKey", NVARCHAR(100), nullable=False)
    config_value: Mapped[str] = mapped_column("ConfigValue", NVARCHAR(500), nullable=False)
    description: Mapped[str | None] = mapped_column("Description", NVARCHAR(250), nullable=True)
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


class HospitalAdminInvitation(Base):
    """Tracks Microsoft Graph B2B HospitalAdmin invitations and delivery/redemption lifecycle."""

    __tablename__ = "HospitalAdminInvitation"
    __table_args__ = (
        CheckConstraint(
            "InvitationStatus IN (N'Pending', N'Accepted', N'Expired', N'Revoked', N'Failed')",
            name="CK_HospitalAdminInvitation_InvitationStatus",
        ),
        CheckConstraint(
            "DeliveryStatus IN ("
            "N'not_configured', N'graph_request_accepted', N'invitation_created', "
            "N'invitation_redeemed', N'account_provisioned', N'membership_active', "
            "N'delivery_failed', N'local_activation_sent', N'local_activation_pending')",
            name="CK_HospitalAdminInvitation_DeliveryStatus",
        ),
        Index("IX_HospitalAdminInvitation_MembershipID", "MembershipID"),
        Index("IX_HospitalAdminInvitation_InvitedEmail", "InvitedEmail"),
        Index("IX_HospitalAdminInvitation_InvitedUserEntraOID", "InvitedUserEntraOID"),
        Index(
            "UX_HospitalAdminInvitation_ActivePerMembership",
            "MembershipID",
            unique=True,
            mssql_where=text(
                "InvitationStatus IN (N'Pending', N'Failed') AND RedeemedAt IS NULL"
            ),
            sqlite_where=text(
                "InvitationStatus IN ('Pending', 'Failed') AND RedeemedAt IS NULL"
            ),
        ),
    )

    invitation_id: Mapped[int] = mapped_column(
        "InvitationID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    membership_id: Mapped[int] = mapped_column(
        "MembershipID",
        BigInteger,
        ForeignKey("HospitalMembership.MembershipID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        "UserID",
        BigInteger,
        ForeignKey("UserAccount.UserID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    invited_email: Mapped[str] = mapped_column("InvitedEmail", NVARCHAR(254), nullable=False)
    display_name: Mapped[str] = mapped_column("DisplayName", NVARCHAR(150), nullable=False)
    invitation_status: Mapped[str] = mapped_column(
        "InvitationStatus",
        NVARCHAR(30),
        nullable=False,
        server_default=text("N'Pending'"),
    )
    delivery_status: Mapped[str] = mapped_column(
        "DeliveryStatus",
        NVARCHAR(40),
        nullable=False,
        server_default=text("N'not_configured'"),
    )
    delivery_detail: Mapped[str | None] = mapped_column(
        "DeliveryDetail", NVARCHAR(500), nullable=True
    )
    graph_invitation_id: Mapped[str | None] = mapped_column(
        "GraphInvitationID", NVARCHAR(120), nullable=True
    )
    graph_request_id: Mapped[str | None] = mapped_column(
        "GraphRequestID", NVARCHAR(120), nullable=True
    )
    graph_correlation_id: Mapped[str | None] = mapped_column(
        "GraphCorrelationID", NVARCHAR(120), nullable=True
    )
    graph_error_code: Mapped[str | None] = mapped_column(
        "GraphErrorCode", NVARCHAR(100), nullable=True
    )
    invite_redeem_url_protected: Mapped[str | None] = mapped_column(
        "InviteRedeemUrlProtected", NVARCHAR(1500), nullable=True
    )
    email_delivery_status: Mapped[str | None] = mapped_column(
        "EmailDeliveryStatus", NVARCHAR(40), nullable=True
    )
    email_provider: Mapped[str | None] = mapped_column(
        "EmailProvider", NVARCHAR(40), nullable=True
    )
    email_provider_message_id: Mapped[str | None] = mapped_column(
        "EmailProviderMessageID", NVARCHAR(160), nullable=True
    )
    email_delivery_detail: Mapped[str | None] = mapped_column(
        "EmailDeliveryDetail", NVARCHAR(500), nullable=True
    )
    email_last_attempt_at: Mapped[datetime | None] = mapped_column(
        "EmailLastAttemptAt", DATETIME2(precision=3), nullable=True
    )
    invited_user_entra_oid: Mapped[str | None] = mapped_column(
        "InvitedUserEntraOID", NVARCHAR(200), nullable=True
    )
    redirect_url: Mapped[str] = mapped_column("RedirectURL", NVARCHAR(500), nullable=False)
    send_count: Mapped[int] = mapped_column(
        "SendCount", Integer, nullable=False, server_default=text("1")
    )
    last_sent_at: Mapped[datetime | None] = mapped_column(
        "LastSentAt", DATETIME2(precision=3), nullable=True
    )
    expires_at: Mapped[datetime] = mapped_column(
        "ExpiresAt", DATETIME2(precision=3), nullable=False
    )
    redeemed_at: Mapped[datetime | None] = mapped_column(
        "RedeemedAt", DATETIME2(precision=3), nullable=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        "RevokedAt", DATETIME2(precision=3), nullable=True
    )
    invited_by_user_id: Mapped[int | None] = mapped_column(
        "InvitedByUserID",
        BigInteger,
        ForeignKey("UserAccount.UserID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=True,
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


class HospitalNameChangeRequest(Base):
    """Formal HospitalAdmin request to rename an official hospital, approved by SuperAdmin."""

    __tablename__ = "HospitalNameChangeRequest"
    __table_args__ = (
        CheckConstraint(
            "RequestStatus IN (N'Draft', N'Pending', N'UnderReview', "
            "N'Approved', N'Rejected', N'Cancelled')",
            name="CK_HospitalNameChangeRequest_RequestStatus",
        ),
        Index("IX_HospitalNameChangeRequest_HospitalID", "HospitalID"),
        Index("IX_HospitalNameChangeRequest_RequestStatus", "RequestStatus"),
        Index(
            "UX_HospitalNameChangeRequest_ActivePerHospital",
            "HospitalID",
            unique=True,
            mssql_where=text("RequestStatus IN (N'Pending', N'UnderReview')"),
        ),
    )

    request_id: Mapped[int] = mapped_column(
        "RequestID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    requested_by_user_id: Mapped[int] = mapped_column(
        "RequestedByUserID",
        BigInteger,
        ForeignKey("UserAccount.UserID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    current_hospital_name: Mapped[str] = mapped_column(
        "CurrentHospitalName", NVARCHAR(150), nullable=False
    )
    proposed_hospital_name: Mapped[str] = mapped_column(
        "ProposedHospitalName", NVARCHAR(150), nullable=False
    )
    reason: Mapped[str] = mapped_column("Reason", NVARCHAR(500), nullable=False)
    supporting_document_ref: Mapped[str | None] = mapped_column(
        "SupportingDocumentRef", NVARCHAR(500), nullable=True
    )
    request_status: Mapped[str] = mapped_column(
        "RequestStatus",
        NVARCHAR(30),
        nullable=False,
        server_default=text("N'Pending'"),
    )
    reviewed_by_user_id: Mapped[int | None] = mapped_column(
        "ReviewedByUserID",
        BigInteger,
        ForeignKey("UserAccount.UserID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=True,
    )
    decision_reason: Mapped[str | None] = mapped_column(
        "DecisionReason", NVARCHAR(500), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        "ReviewedAt", DATETIME2(precision=3), nullable=True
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


class DepartmentSpecialization(Base):
    """Hospital-scoped many-to-many link between Department and Specialization."""

    __tablename__ = "DepartmentSpecialization"
    __table_args__ = (
        UniqueConstraint(
            "HospitalID",
            "DepartmentID",
            "SpecializationID",
            name="UQ_DepartmentSpecialization_Hospital_Dept_Spec",
        ),
        Index(
            "IX_DepartmentSpecialization_Hospital_Dept",
            "HospitalID",
            "DepartmentID",
        ),
        Index(
            "IX_DepartmentSpecialization_Hospital_Spec",
            "HospitalID",
            "SpecializationID",
        ),
    )

    department_specialization_id: Mapped[int] = mapped_column(
        "DepartmentSpecializationID",
        BigInteger,
        Identity(start=1, increment=1),
        primary_key=True,
    )
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    department_id: Mapped[int] = mapped_column(
        "DepartmentID",
        Integer,
        ForeignKey("Department.DepartmentID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    specialization_id: Mapped[int] = mapped_column(
        "SpecializationID",
        Integer,
        ForeignKey("Specialization.SpecializationID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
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

    department: Mapped["Department"] = relationship("Department", passive_deletes=True)
    specialization: Mapped["Specialization"] = relationship(
        "Specialization", passive_deletes=True
    )


class GraphCircuitBreakerState(Base):
    """Durable, tenant-scoped circuit breaker state for Microsoft Graph B2B invitations."""

    __tablename__ = "GraphCircuitBreakerState"
    __table_args__ = (
        UniqueConstraint(
            "Provider",
            "TenantFingerprint",
            "Operation",
            name="UQ_GraphCircuitBreakerState_Key",
        ),
        CheckConstraint(
            "State IN (N'CLOSED', N'OPEN', N'HALF_OPEN')",
            name="CK_GraphCircuitBreakerState_State",
        ),
        CheckConstraint(
            "ConsecutiveFailures >= 0",
            name="CK_GraphCircuitBreakerState_ConsecutiveFailures",
        ),
    )

    circuit_id: Mapped[int] = mapped_column(
        "CircuitID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    provider: Mapped[str] = mapped_column("Provider", NVARCHAR(40), nullable=False)
    tenant_fingerprint: Mapped[str] = mapped_column(
        "TenantFingerprint", NVARCHAR(64), nullable=False
    )
    operation: Mapped[str] = mapped_column("Operation", NVARCHAR(60), nullable=False)
    state: Mapped[str] = mapped_column(
        "State",
        NVARCHAR(20),
        nullable=False,
        server_default=text("N'CLOSED'"),
    )
    opened_at: Mapped[datetime | None] = mapped_column(
        "OpenedAt", DATETIME2(precision=3), nullable=True
    )
    next_probe_at: Mapped[datetime | None] = mapped_column(
        "NextProbeAt", DATETIME2(precision=3), nullable=True
    )
    last_failure_category: Mapped[str | None] = mapped_column(
        "LastFailureCategory", NVARCHAR(60), nullable=True
    )
    last_http_status: Mapped[int | None] = mapped_column(
        "LastHTTPStatus", Integer, nullable=True
    )
    last_graph_request_id: Mapped[str | None] = mapped_column(
        "LastGraphRequestID", NVARCHAR(120), nullable=True
    )
    consecutive_failures: Mapped[int] = mapped_column(
        "ConsecutiveFailures", Integer, nullable=False, server_default=text("0")
    )
    probe_lease_owner: Mapped[str | None] = mapped_column(
        "ProbeLeaseOwner", NVARCHAR(120), nullable=True
    )
    probe_lease_expires_at: Mapped[datetime | None] = mapped_column(
        "ProbeLeaseExpiresAt", DATETIME2(precision=3), nullable=True
    )
    reset_by_user_id: Mapped[int | None] = mapped_column(
        "ResetByUserID",
        BigInteger,
        ForeignKey("UserAccount.UserID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=True,
    )
    reset_at: Mapped[datetime | None] = mapped_column(
        "ResetAt", DATETIME2(precision=3), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        "UpdatedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )
