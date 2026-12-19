"""SQLAlchemy 2.x ORM model for the telehealth module (Wave 9).

Owns: TelehealthSession (1 table, 8 columns).
"""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Identity, Integer, text
from sqlalchemy.dialects.mssql import DATETIME2, NVARCHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.modules.appointment.models import Appointment


class TelehealthSession(Base):
    """Metadata of an online video consultation (media runs on Azure Communication Services)."""

    __tablename__ = "TelehealthSession"
    __table_args__ = (
        CheckConstraint(
            "SessionStatus IN (N'Scheduled', N'Started', N'Completed', N'Failed')",
            name="SessionStatus",
        ),
        CheckConstraint(
            "EndedAt IS NULL OR StartedAt IS NULL OR EndedAt >= StartedAt",
            name="EndedAt",
        ),
    )

    telehealth_session_id: Mapped[int] = mapped_column(
        "TelehealthSessionID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    appointment_id: Mapped[int] = mapped_column(
        "AppointmentID",
        BigInteger,
        ForeignKey("Appointment.AppointmentID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
        unique=True,
    )
    provider_session_ref: Mapped[str | None] = mapped_column(
        "ProviderSessionRef", NVARCHAR(250), nullable=True
    )
    session_status: Mapped[str] = mapped_column(
        "SessionStatus",
        NVARCHAR(20),
        nullable=False,
        server_default=text("N'Scheduled'"),
    )
    scheduled_start_at: Mapped[datetime] = mapped_column(
        "ScheduledStartAt", DATETIME2(precision=3), nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(
        "StartedAt", DATETIME2(precision=3), nullable=True
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        "EndedAt", DATETIME2(precision=3), nullable=True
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

    appointment: Mapped["Appointment"] = relationship(
        "Appointment", back_populates="telehealth_session", passive_deletes=True
    )
