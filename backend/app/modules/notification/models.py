"""SQLAlchemy 2.x ORM models for the notification module (Wave 11).

Owns: Notification, NotificationDelivery (2 tables, 15 columns).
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
    desc,
    text,
)
from sqlalchemy.dialects.mssql import BIT, DATETIME2, NVARCHAR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.modules.appointment.models import Appointment
    from app.modules.identity.models import UserAccount


class Notification(Base):
    """Scheduled or queued notification message (confirmation, 24h/1h reminder, etc.)."""

    __tablename__ = "Notification"
    __table_args__ = (
        CheckConstraint(
            "NotificationType IN "
            "(N'Confirmation', N'Reminder24h', N'Reminder1h', N'Cancellation', N'WaitingList')",
            name="NotificationType",
        ),
        CheckConstraint("Channel IN (N'SMS', N'Email')", name="Channel"),
        CheckConstraint(
            "NotificationStatus IN (N'Queued', N'Sent', N'Failed', N'Cancelled')",
            name="NotificationStatus",
        ),
        Index("IX_Notification_Status_Scheduled", "NotificationStatus", "ScheduledAt"),
    )

    notification_id: Mapped[int] = mapped_column(
        "NotificationID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    recipient_user_id: Mapped[int] = mapped_column(
        "RecipientUserID",
        BigInteger,
        ForeignKey("UserAccount.UserID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    appointment_id: Mapped[int | None] = mapped_column(
        "AppointmentID",
        BigInteger,
        ForeignKey("Appointment.AppointmentID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=True,
    )
    notification_type: Mapped[str] = mapped_column("NotificationType", NVARCHAR(40), nullable=False)
    channel: Mapped[str] = mapped_column("Channel", NVARCHAR(20), nullable=False)
    scheduled_at: Mapped[datetime] = mapped_column(
        "ScheduledAt", DATETIME2(precision=3), nullable=False
    )
    notification_status: Mapped[str] = mapped_column(
        "NotificationStatus",
        NVARCHAR(20),
        nullable=False,
        server_default=text("N'Queued'"),
    )
    read_at: Mapped[datetime | None] = mapped_column(
        "ReadAt", DATETIME2(precision=3), nullable=True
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

    recipient_user: Mapped["UserAccount"] = relationship(
        "UserAccount", back_populates="notifications", passive_deletes=True
    )
    appointment: Mapped["Appointment | None"] = relationship(
        "Appointment", back_populates="notifications", passive_deletes=True
    )
    deliveries: Mapped[list["NotificationDelivery"]] = relationship(
        "NotificationDelivery", back_populates="notification", passive_deletes=True
    )


class NotificationDelivery(Base):
    """Individual delivery attempt and ACS provider outcome for a Notification."""

    __tablename__ = "NotificationDelivery"
    __table_args__ = (
        UniqueConstraint("NotificationID", "AttemptNumber"),
        CheckConstraint("AttemptNumber > 0", name="AttemptNumber"),
        CheckConstraint(
            "DeliveryStatus IN (N'Accepted', N'Delivered', N'Failed')",
            name="DeliveryStatus",
        ),
    )

    delivery_id: Mapped[int] = mapped_column(
        "DeliveryID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    notification_id: Mapped[int] = mapped_column(
        "NotificationID",
        BigInteger,
        ForeignKey("Notification.NotificationID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    attempt_number: Mapped[int] = mapped_column("AttemptNumber", Integer, nullable=False)
    provider_message_ref: Mapped[str | None] = mapped_column(
        "ProviderMessageRef", NVARCHAR(200), nullable=True
    )
    attempted_at: Mapped[datetime] = mapped_column(
        "AttemptedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )
    delivery_status: Mapped[str] = mapped_column("DeliveryStatus", NVARCHAR(20), nullable=False)
    failure_code: Mapped[str | None] = mapped_column("FailureCode", NVARCHAR(80), nullable=True)
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )

    notification: Mapped["Notification"] = relationship(
        "Notification", back_populates="deliveries", passive_deletes=True
    )


class HospitalAnnouncement(Base):
    """Hospital-scoped operational or clinical announcement published by HospitalAdmin."""

    __tablename__ = "HospitalAnnouncement"
    __table_args__ = (
        CheckConstraint(
            "TargetAudience IN (N'All', N'Doctors', N'Admins')",
            name="CK_HospitalAnnouncement_Audience",
        ),
        CheckConstraint(
            "Priority IN (N'Normal', N'Important', N'Urgent')",
            name="CK_HospitalAnnouncement_Priority",
        ),
        Index(
            "IX_HospitalAnnouncement_Hospital_Active",
            "HospitalID",
            "IsActive",
            desc("PublishedAt"),
        ),
    )

    announcement_id: Mapped[int] = mapped_column(
        "AnnouncementID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    created_by_user_id: Mapped[int] = mapped_column(
        "CreatedByUserID",
        BigInteger,
        ForeignKey("UserAccount.UserID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column("Title", NVARCHAR(160), nullable=False)
    body: Mapped[str] = mapped_column("Body", NVARCHAR(2000), nullable=False)
    target_audience: Mapped[str] = mapped_column(
        "TargetAudience",
        NVARCHAR(20),
        nullable=False,
        server_default=text("N'Doctors'"),
    )
    priority: Mapped[str] = mapped_column(
        "Priority",
        NVARCHAR(20),
        nullable=False,
        server_default=text("N'Normal'"),
    )
    is_active: Mapped[bool] = mapped_column(
        "IsActive", BIT, nullable=False, server_default=text("1")
    )
    published_at: Mapped[datetime] = mapped_column(
        "PublishedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        "ExpiresAt", DATETIME2(precision=3), nullable=True
    )

    created_by_user: Mapped["UserAccount"] = relationship("UserAccount", passive_deletes=True)


class DoctorNotificationReceipt(Base):
    """Persistent hospital-scoped read receipt for a doctor portal notification item."""

    __tablename__ = "DoctorNotificationReceipt"
    __table_args__ = (
        UniqueConstraint(
            "DoctorID",
            "HospitalID",
            "NotificationKey",
            name="UQ_DoctorNotificationReceipt_Doctor_Hospital_Key",
        ),
        Index("IX_DoctorNotificationReceipt_Doctor_Hospital", "DoctorID", "HospitalID"),
    )

    receipt_id: Mapped[int] = mapped_column(
        "ReceiptID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    doctor_id: Mapped[int] = mapped_column(
        "DoctorID",
        BigInteger,
        ForeignKey("Doctor.DoctorID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    notification_key: Mapped[str] = mapped_column("NotificationKey", NVARCHAR(120), nullable=False)
    read_at: Mapped[datetime] = mapped_column(
        "ReadAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )


class DoctorPreference(Base):
    """Hospital-scoped doctor portal notification and display preferences."""

    __tablename__ = "DoctorPreference"
    __table_args__ = (
        UniqueConstraint(
            "DoctorID",
            "HospitalID",
            name="UQ_DoctorPreference_Doctor_Hospital",
        ),
        CheckConstraint(
            "TimeFormat IN (N'12h', N'24h')",
            name="CK_DoctorPreference_TimeFormat",
        ),
        CheckConstraint(
            "ThemePreference IN (N'light', N'dark', N'system')",
            name="CK_DoctorPreference_ThemePreference",
        ),
    )

    preference_id: Mapped[int] = mapped_column(
        "PreferenceID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    doctor_id: Mapped[int] = mapped_column(
        "DoctorID",
        BigInteger,
        ForeignKey("Doctor.DoctorID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    notify_appointments: Mapped[bool] = mapped_column(
        "NotifyAppointments", BIT, nullable=False, server_default=text("1")
    )
    notify_investigations: Mapped[bool] = mapped_column(
        "NotifyInvestigations", BIT, nullable=False, server_default=text("1")
    )
    notify_leave_decisions: Mapped[bool] = mapped_column(
        "NotifyLeaveDecisions", BIT, nullable=False, server_default=text("1")
    )
    notify_credentials: Mapped[bool] = mapped_column(
        "NotifyCredentials", BIT, nullable=False, server_default=text("1")
    )
    compact_schedule_view: Mapped[bool] = mapped_column(
        "CompactScheduleView", BIT, nullable=False, server_default=text("0")
    )
    preferred_language: Mapped[str] = mapped_column(
        "PreferredLanguage", NVARCHAR(20), nullable=False, server_default=text("N'en'")
    )
    date_format: Mapped[str] = mapped_column(
        "DateFormat", NVARCHAR(20), nullable=False, server_default=text("N'DD/MM/YYYY'")
    )
    time_format: Mapped[str] = mapped_column(
        "TimeFormat", NVARCHAR(10), nullable=False, server_default=text("N'12h'")
    )
    theme_preference: Mapped[str] = mapped_column(
        "ThemePreference", NVARCHAR(20), nullable=False, server_default=text("N'light'")
    )
    updated_at: Mapped[datetime] = mapped_column(
        "UpdatedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )
