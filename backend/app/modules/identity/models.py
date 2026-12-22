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
