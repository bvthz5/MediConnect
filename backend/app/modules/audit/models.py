"""SQLAlchemy 2.x ORM models for the audit module (Wave 12).

Owns: PatientRecordAccessLog, AuditEvent (2 tables, 17 columns).
"""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Identity, Index, Integer, desc, text
from sqlalchemy.dialects.mssql import DATETIME2, NVARCHAR, UNIQUEIDENTIFIER
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.modules.identity.models import UserAccount
    from app.modules.patient.models import Patient


class PatientRecordAccessLog(Base):
    """Immutable audit log of every read and write of a patient record."""

    __tablename__ = "PatientRecordAccessLog"
    __table_args__ = (
        CheckConstraint("AccessAction IN (N'View', N'Create', N'Update')", name="AccessAction"),
        Index("IX_PatientRecordAccessLog_Patient", "PatientID", desc("AccessedAt")),
    )

    access_log_id: Mapped[int] = mapped_column(
        "AccessLogID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    patient_id: Mapped[int] = mapped_column(
        "PatientID",
        BigInteger,
        ForeignKey("Patient.PatientID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    actor_user_id: Mapped[int] = mapped_column(
        "ActorUserID",
        BigInteger,
        ForeignKey("UserAccount.UserID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    actor_role: Mapped[str] = mapped_column("ActorRole", NVARCHAR(40), nullable=False)
    resource_type: Mapped[str] = mapped_column("ResourceType", NVARCHAR(50), nullable=False)
    resource_id: Mapped[str] = mapped_column("ResourceID", NVARCHAR(80), nullable=False)
    access_action: Mapped[str] = mapped_column("AccessAction", NVARCHAR(30), nullable=False)
    source_ip_address: Mapped[str] = mapped_column("SourceIPAddress", NVARCHAR(45), nullable=False)
    accessed_at: Mapped[datetime] = mapped_column(
        "AccessedAt",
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
        "Patient", back_populates="access_logs", passive_deletes=True
    )
    actor_user: Mapped["UserAccount"] = relationship(
        "UserAccount", back_populates="record_access_logs", passive_deletes=True
    )


class AuditEvent(Base):
    """Append-only log of changes to prescriptions, consultations, roles, and configuration."""

    __tablename__ = "AuditEvent"
    __table_args__ = (Index("IX_AuditEvent_OccurredAt", desc("OccurredAt")),)

    audit_event_id: Mapped[int] = mapped_column(
        "AuditEventID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    actor_user_id: Mapped[int | None] = mapped_column(
        "ActorUserID",
        BigInteger,
        ForeignKey("UserAccount.UserID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=True,
    )
    event_type: Mapped[str] = mapped_column("EventType", NVARCHAR(60), nullable=False)
    entity_name: Mapped[str] = mapped_column("EntityName", NVARCHAR(128), nullable=False)
    entity_id: Mapped[str | None] = mapped_column("EntityID", NVARCHAR(80), nullable=True)
    event_summary: Mapped[str] = mapped_column("EventSummary", NVARCHAR(500), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        "OccurredAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )
    correlation_id: Mapped[uuid.UUID | None] = mapped_column(
        "CorrelationID", UNIQUEIDENTIFIER(as_uuid=True), nullable=True
    )
    hospital_id: Mapped[int | None] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=True,
    )

    actor_user: Mapped["UserAccount | None"] = relationship(
        "UserAccount", back_populates="audit_events", passive_deletes=True
    )
