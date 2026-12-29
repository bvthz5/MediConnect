"""SQLAlchemy 2.x ORM models for secure doctor-patient messaging."""

from datetime import datetime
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
from sqlalchemy.dialects.mssql import BIT, DATETIME2, NVARCHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.modules.consultation.models import Consultation
    from app.modules.doctor.models import Doctor
    from app.modules.identity.models import UserAccount
    from app.modules.patient.models import Patient


class ConversationThread(Base):
    """Hospital-scoped secure clinical conversation thread between a doctor and entitled patient."""

    __tablename__ = "ConversationThread"
    __table_args__ = (
        CheckConstraint(
            "ThreadStatus IN (N'Open', N'Closed')",
            name="CK_ConversationThread_Status",
        ),
        Index(
            "IX_ConversationThread_Doctor_Hospital",
            "DoctorID",
            "HospitalID",
            desc("LastMessageAt"),
        ),
    )

    thread_id: Mapped[int] = mapped_column(
        "ThreadID", BigInteger, Identity(start=1, increment=1), primary_key=True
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
    patient_id: Mapped[int] = mapped_column(
        "PatientID",
        BigInteger,
        ForeignKey("Patient.PatientID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    consultation_id: Mapped[int | None] = mapped_column(
        "ConsultationID",
        BigInteger,
        ForeignKey("Consultation.ConsultationID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=True,
    )
    subject: Mapped[str] = mapped_column("Subject", NVARCHAR(200), nullable=False)
    thread_status: Mapped[str] = mapped_column(
        "ThreadStatus",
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
    last_message_at: Mapped[datetime] = mapped_column(
        "LastMessageAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )

    doctor: Mapped["Doctor"] = relationship("Doctor", passive_deletes=True)
    patient: Mapped["Patient"] = relationship("Patient", passive_deletes=True)
    consultation: Mapped["Consultation | None"] = relationship("Consultation", passive_deletes=True)
    messages: Mapped[list["ThreadMessage"]] = relationship(
        "ThreadMessage", back_populates="thread", passive_deletes=True
    )


class ThreadMessage(Base):
    """Single encrypted-at-rest message inside a ConversationThread."""

    __tablename__ = "ThreadMessage"
    __table_args__ = (
        CheckConstraint(
            "SenderRole IN (N'Doctor', N'Patient')",
            name="CK_ThreadMessage_SenderRole",
        ),
        Index("IX_ThreadMessage_Thread_SentAt", "ThreadID", "SentAt"),
    )

    message_id: Mapped[int] = mapped_column(
        "MessageID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    thread_id: Mapped[int] = mapped_column(
        "ThreadID",
        BigInteger,
        ForeignKey("ConversationThread.ThreadID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    sender_user_id: Mapped[int] = mapped_column(
        "SenderUserID",
        BigInteger,
        ForeignKey("UserAccount.UserID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    sender_role: Mapped[str] = mapped_column("SenderRole", NVARCHAR(30), nullable=False)
    body: Mapped[str] = mapped_column("Body", NVARCHAR(2000), nullable=False)
    is_read: Mapped[bool] = mapped_column(
        "IsRead", BIT, nullable=False, server_default=text("0")
    )
    sent_at: Mapped[datetime] = mapped_column(
        "SentAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )

    thread: Mapped["ConversationThread"] = relationship(
        "ConversationThread", back_populates="messages", passive_deletes=True
    )
    sender_user: Mapped["UserAccount"] = relationship("UserAccount", passive_deletes=True)
