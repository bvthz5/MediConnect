"""SQLAlchemy 2.x ORM models for the identity module (Wave 1).

Owns: UserAccount, Role, UserRole (3 tables, 15 columns).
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
    from app.modules.audit.models import AuditEvent, PatientRecordAccessLog
    from app.modules.doctor.models import Doctor
    from app.modules.documents.models import MedicalDocument
    from app.modules.notification.models import Notification
    from app.modules.patient.models import Patient


class UserAccount(Base):
    """Login identity of every person who signs in (admin, doctor, or patient)."""

    __tablename__ = "UserAccount"
    __table_args__ = (
        UniqueConstraint("IdentityProvider", "ExternalSubjectID"),
        CheckConstraint(
            "IdentityProvider IN (N'EntraID', N'EntraExternalID')",
            name="IdentityProvider",
        ),
        CheckConstraint(
            "AccountStatus IN (N'Active', N'Disabled', N'Pending', N'Suspended', N'Deprovisioned')",
            name="AccountStatus",
        ),
        Index(
            "UX_UserAccount_IdentityProvider_Email",
            "IdentityProvider",
            "Email",
            unique=True,
            mssql_where=text("Email IS NOT NULL"),
            sqlite_where=text("Email IS NOT NULL"),
        ),
    )

    user_id: Mapped[int] = mapped_column(
        "UserID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    identity_provider: Mapped[str] = mapped_column("IdentityProvider", NVARCHAR(30), nullable=False)
    external_subject_id: Mapped[str] = mapped_column(
        "ExternalSubjectID", NVARCHAR(200), nullable=False
    )
    email: Mapped[str | None] = mapped_column("Email", NVARCHAR(254), nullable=True)
    display_name: Mapped[str] = mapped_column("DisplayName", NVARCHAR(150), nullable=False)
    account_status: Mapped[str] = mapped_column(
        "AccountStatus",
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

    # Relationships (zero cascade deletes)
    user_roles: Mapped[list["UserRole"]] = relationship(
        "UserRole", back_populates="user_account", passive_deletes=True
    )
    doctor_profile: Mapped["Doctor | None"] = relationship(
        "Doctor", back_populates="user_account", uselist=False, passive_deletes=True
    )
    patient_profile: Mapped["Patient | None"] = relationship(
        "Patient", back_populates="user_account", uselist=False, passive_deletes=True
    )
    uploaded_documents: Mapped[list["MedicalDocument"]] = relationship(
        "MedicalDocument", back_populates="uploaded_by_user", passive_deletes=True
    )
    notifications: Mapped[list["Notification"]] = relationship(
        "Notification", back_populates="recipient_user", passive_deletes=True
    )
    record_access_logs: Mapped[list["PatientRecordAccessLog"]] = relationship(
        "PatientRecordAccessLog", back_populates="actor_user", passive_deletes=True
    )
    audit_events: Mapped[list["AuditEvent"]] = relationship(
        "AuditEvent", back_populates="actor_user", passive_deletes=True
    )
    local_credential: Mapped["UserLocalCredential | None"] = relationship(
        "UserLocalCredential",
        back_populates="user_account",
        uselist=False,
        passive_deletes=True,
    )
    oauth_identities: Mapped[list["UserOAuthIdentity"]] = relationship(
        "UserOAuthIdentity",
        back_populates="user_account",
        passive_deletes=True,
    )


class Role(Base):
    """Fixed list of application roles used for role-based access control."""

    __tablename__ = "Role"
    __table_args__ = (
        CheckConstraint(
            "RoleName IN (N'SuperAdmin', N'HospitalAdmin', N'Doctor', N'Patient')",
            name="RoleName",
        ),
    )

    role_id: Mapped[int] = mapped_column(
        "RoleID", Integer, Identity(start=1, increment=1), primary_key=True
    )
    role_name: Mapped[str] = mapped_column("RoleName", NVARCHAR(40), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column("Description", NVARCHAR(250), nullable=True)

    user_roles: Mapped[list["UserRole"]] = relationship(
        "UserRole", back_populates="role", passive_deletes=True
    )


class UserRole(Base):
    """Assigns one or more application roles to a UserAccount."""

    __tablename__ = "UserRole"
    __table_args__ = (UniqueConstraint("UserID", "RoleID"),)

    user_role_id: Mapped[int] = mapped_column(
        "UserRoleID", BigInteger, Identity(start=1, increment=1), primary_key=True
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
    assigned_at: Mapped[datetime] = mapped_column(
        "AssignedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )
    is_active: Mapped[bool] = mapped_column(
        "IsActive", BIT, nullable=False, server_default=text("1")
    )

    user_account: Mapped["UserAccount"] = relationship(
        "UserAccount", back_populates="user_roles", passive_deletes=True
    )
    role: Mapped["Role"] = relationship("Role", back_populates="user_roles", passive_deletes=True)


class UserLocalCredential(Base):
    """Optional MediConnect local password credential linked to a UserAccount."""

    __tablename__ = "UserLocalCredential"
    __table_args__ = (
        UniqueConstraint("UserID", name="UQ_UserLocalCredential_UserID"),
        CheckConstraint(
            "HashAlgorithm IN (N'argon2id')",
            name="CK_UserLocalCredential_HashAlgorithm",
        ),
        CheckConstraint(
            "FailedLoginAttempts >= 0",
            name="CK_UserLocalCredential_FailedLoginAttempts",
        ),
    )

    credential_id: Mapped[int] = mapped_column(
        "CredentialID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        "UserID",
        BigInteger,
        ForeignKey("UserAccount.UserID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    password_hash: Mapped[str] = mapped_column("PasswordHash", NVARCHAR(500), nullable=False)
    hash_algorithm: Mapped[str] = mapped_column(
        "HashAlgorithm",
        NVARCHAR(40),
        nullable=False,
        server_default=text("N'argon2id'"),
    )
    is_enabled: Mapped[bool] = mapped_column(
        "IsEnabled", BIT, nullable=False, server_default=text("1")
    )
    must_change_password: Mapped[bool] = mapped_column(
        "MustChangePassword", BIT, nullable=False, server_default=text("0")
    )
    email_verified_at: Mapped[datetime | None] = mapped_column(
        "EmailVerifiedAt", DATETIME2(precision=3), nullable=True
    )
    password_updated_at: Mapped[datetime | None] = mapped_column(
        "PasswordUpdatedAt", DATETIME2(precision=3), nullable=True
    )
    failed_login_attempts: Mapped[int] = mapped_column(
        "FailedLoginAttempts", Integer, nullable=False, server_default=text("0")
    )
    locked_until: Mapped[datetime | None] = mapped_column(
        "LockedUntil", DATETIME2(precision=3), nullable=True
    )
    last_failed_login_at: Mapped[datetime | None] = mapped_column(
        "LastFailedLoginAt", DATETIME2(precision=3), nullable=True
    )
    last_login_at: Mapped[datetime | None] = mapped_column(
        "LastLoginAt", DATETIME2(precision=3), nullable=True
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

    user_account: Mapped["UserAccount"] = relationship(
        "UserAccount", back_populates="local_credential", passive_deletes=True
    )


class AuthActionToken(Base):
    """Single-use, time-limited, hash-stored tokens for doctor activation, reset, and linking."""

    __tablename__ = "AuthActionToken"
    __table_args__ = (
        UniqueConstraint("TokenHash", name="UQ_AuthActionToken_TokenHash"),
        CheckConstraint(
            "TokenType IN (N'DoctorActivation', N'HospitalAdminActivation', "
            "N'PatientEmailVerification', N'PasswordReset', N'LocalAuthEnrollment')",
            name="CK_AuthActionToken_TokenType",
        ),
        CheckConstraint(
            "Status IN (N'Pending', N'Consumed', N'Revoked', N'Expired')",
            name="CK_AuthActionToken_Status",
        ),
        Index(
            "IX_AuthActionToken_UserID_Type_Status",
            "UserID",
            "TokenType",
            "Status",
        ),
        Index("IX_AuthActionToken_MembershipID", "MembershipID"),
        Index("IX_AuthActionToken_InvitationID", "InvitationID"),
    )

    token_id: Mapped[int] = mapped_column(
        "TokenID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        "UserID",
        BigInteger,
        ForeignKey("UserAccount.UserID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    hospital_id: Mapped[int | None] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=True,
    )
    membership_id: Mapped[int | None] = mapped_column(
        "MembershipID",
        BigInteger,
        ForeignKey("HospitalMembership.MembershipID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=True,
    )
    invitation_id: Mapped[int | None] = mapped_column(
        "InvitationID",
        BigInteger,
        ForeignKey(
            "HospitalAdminInvitation.InvitationID", ondelete="NO ACTION", onupdate="NO ACTION"
        ),
        nullable=True,
    )
    token_type: Mapped[str] = mapped_column("TokenType", NVARCHAR(40), nullable=False)
    token_hash: Mapped[str] = mapped_column("TokenHash", NVARCHAR(128), nullable=False)
    target_email: Mapped[str] = mapped_column("TargetEmail", NVARCHAR(254), nullable=False)
    status: Mapped[str] = mapped_column(
        "Status",
        NVARCHAR(20),
        nullable=False,
        server_default=text("N'Pending'"),
    )
    expires_at: Mapped[datetime] = mapped_column(
        "ExpiresAt", DATETIME2(precision=3), nullable=False
    )
    consumed_at: Mapped[datetime | None] = mapped_column(
        "ConsumedAt", DATETIME2(precision=3), nullable=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        "RevokedAt", DATETIME2(precision=3), nullable=True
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


class UserOAuthIdentity(Base):
    """Immutable external OAuth identity (e.g. Google `sub`) linked to a UserAccount."""

    __tablename__ = "UserOAuthIdentity"
    __table_args__ = (
        UniqueConstraint(
            "Provider",
            "ProviderSubject",
            name="UQ_UserOAuthIdentity_Provider_Subject",
        ),
        UniqueConstraint(
            "UserID",
            "Provider",
            name="UQ_UserOAuthIdentity_UserID_Provider",
        ),
        CheckConstraint(
            "Provider IN (N'Google')",
            name="CK_UserOAuthIdentity_Provider",
        ),
    )

    oauth_identity_id: Mapped[int] = mapped_column(
        "OAuthIdentityID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        "UserID",
        BigInteger,
        ForeignKey("UserAccount.UserID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    provider: Mapped[str] = mapped_column("Provider", NVARCHAR(30), nullable=False)
    provider_subject: Mapped[str] = mapped_column(
        "ProviderSubject", NVARCHAR(255), nullable=False
    )
    verified_email: Mapped[str] = mapped_column("VerifiedEmail", NVARCHAR(254), nullable=False)
    email_verified_at: Mapped[datetime | None] = mapped_column(
        "EmailVerifiedAt", DATETIME2(precision=3), nullable=True
    )
    linked_at: Mapped[datetime] = mapped_column(
        "LinkedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )
    last_login_at: Mapped[datetime | None] = mapped_column(
        "LastLoginAt", DATETIME2(precision=3), nullable=True
    )

    user_account: Mapped["UserAccount"] = relationship(
        "UserAccount", back_populates="oauth_identities", passive_deletes=True
    )


class MFAFactor(Base):
    """Per-user TOTP MFA factor with encrypted secret and verification status."""

    __tablename__ = "MFAFactor"
    __table_args__ = (
        UniqueConstraint("UserID", "FactorType", name="UQ_MFAFactor_UserID_FactorType"),
        CheckConstraint("FactorType IN (N'TOTP')", name="CK_MFAFactor_FactorType"),
        CheckConstraint(
            "Status IN (N'Pending', N'Active', N'Disabled')",
            name="CK_MFAFactor_Status",
        ),
    )

    mfa_factor_id: Mapped[int] = mapped_column(
        "MFAFactorID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        "UserID",
        BigInteger,
        ForeignKey("UserAccount.UserID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    factor_type: Mapped[str] = mapped_column(
        "FactorType", NVARCHAR(20), nullable=False, server_default=text("N'TOTP'")
    )
    encrypted_secret: Mapped[str] = mapped_column(
        "EncryptedSecret", NVARCHAR(512), nullable=False
    )
    status: Mapped[str] = mapped_column(
        "Status", NVARCHAR(20), nullable=False, server_default=text("N'Pending'")
    )
    verified_at: Mapped[datetime | None] = mapped_column(
        "VerifiedAt", DATETIME2(precision=3), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        "CreatedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )


class MFARecoveryCode(Base):
    """Single-use SHA-256 hashed MFA recovery codes per user."""

    __tablename__ = "MFARecoveryCode"
    __table_args__ = (
        UniqueConstraint("UserID", "CodeHash", name="UQ_MFARecoveryCode_UserID_CodeHash"),
        Index("IX_MFARecoveryCode_UserID", "UserID"),
    )

    recovery_code_id: Mapped[int] = mapped_column(
        "RecoveryCodeID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        "UserID",
        BigInteger,
        ForeignKey("UserAccount.UserID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    code_hash: Mapped[str] = mapped_column("CodeHash", NVARCHAR(128), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(
        "UsedAt", DATETIME2(precision=3), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        "CreatedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )


class DoctorInvitationAuthMethod(Base):
    """Permitted authentication methods for a doctor invitation."""

    __tablename__ = "DoctorInvitationAuthMethod"
    __table_args__ = (
        UniqueConstraint(
            "InvitationID",
            "AuthMethod",
            name="UQ_DoctorInvitationAuthMethod_Inv_Method",
        ),
        CheckConstraint(
            "AuthMethod IN (N'local_password', N'google_oauth', N'entra_b2b')",
            name="CK_DoctorInvitationAuthMethod_Method",
        ),
    )

    invitation_auth_method_id: Mapped[int] = mapped_column(
        "InvitationAuthMethodID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    invitation_id: Mapped[int] = mapped_column(
        "InvitationID",
        BigInteger,
        ForeignKey(
            "HospitalAdminInvitation.InvitationID", ondelete="NO ACTION", onupdate="NO ACTION"
        ),
        nullable=False,
    )
    auth_method: Mapped[str] = mapped_column("AuthMethod", NVARCHAR(30), nullable=False)
    is_enabled: Mapped[bool] = mapped_column(
        "IsEnabled", BIT, nullable=False, server_default=text("1")
    )
