"""SQLAlchemy 2.x ORM models for the scheduling module (Wave 5).

Owns: DoctorWorkingHour, HospitalHoliday, DoctorLeave, AppointmentSlot,
DoctorAvailabilityRequest (5 tables).
"""

from datetime import date, datetime, time
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    FetchedValue,
    ForeignKey,
    Identity,
    Index,
    Integer,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.mssql import BIT, DATE, DATETIME2, NVARCHAR, ROWVERSION, TIME, TINYINT
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.modules.appointment.models import Appointment
    from app.modules.doctor.models import Doctor
    from app.modules.identity.models import UserAccount


class DoctorWorkingHour(Base):
    """Recurring weekday working hours of a doctor in local hospital TIME(0)."""

    __tablename__ = "DoctorWorkingHour"
    __table_args__ = (
        CheckConstraint("DayOfWeek BETWEEN 1 AND 7", name="DayOfWeek"),
        CheckConstraint("EndTime > StartTime", name="TimeRange"),
    )

    working_hour_id: Mapped[int] = mapped_column(
        "WorkingHourID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    doctor_id: Mapped[int] = mapped_column(
        "DoctorID",
        BigInteger,
        ForeignKey("Doctor.DoctorID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    day_of_week: Mapped[int] = mapped_column("DayOfWeek", TINYINT, nullable=False)
    start_time: Mapped[time] = mapped_column("StartTime", TIME(precision=0), nullable=False)
    end_time: Mapped[time] = mapped_column("EndTime", TIME(precision=0), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        "IsActive", BIT, nullable=False, server_default=text("1")
    )
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )

    doctor: Mapped["Doctor"] = relationship(
        "Doctor", back_populates="working_hours", passive_deletes=True
    )


class HospitalHoliday(Base):
    """Hospital closing days on which no appointment slots are offered."""

    __tablename__ = "HospitalHoliday"
    __table_args__ = (
        UniqueConstraint(
            "HospitalID",
            "HolidayDate",
            name="UQ_HospitalHoliday_HospitalID_HolidayDate",
        ),
    )

    holiday_id: Mapped[int] = mapped_column(
        "HolidayID", Integer, Identity(start=1, increment=1), primary_key=True
    )
    holiday_date: Mapped[date] = mapped_column("HolidayDate", DATE, nullable=False)
    holiday_name: Mapped[str] = mapped_column("HolidayName", NVARCHAR(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        "IsActive", BIT, nullable=False, server_default=text("1")
    )
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )


class DoctorLeave(Base):
    """Days on which a doctor is on leave."""

    __tablename__ = "DoctorLeave"
    __table_args__ = (CheckConstraint("EndDate >= StartDate", name="DateRange"),)

    leave_id: Mapped[int] = mapped_column(
        "LeaveID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    doctor_id: Mapped[int] = mapped_column(
        "DoctorID",
        BigInteger,
        ForeignKey("Doctor.DoctorID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    start_date: Mapped[date] = mapped_column("StartDate", DATE, nullable=False)
    end_date: Mapped[date] = mapped_column("EndDate", DATE, nullable=False)
    leave_reason: Mapped[str | None] = mapped_column("LeaveReason", NVARCHAR(200), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        "IsActive", BIT, nullable=False, server_default=text("1")
    )
    hospital_id: Mapped[int] = mapped_column(
        "HospitalID",
        Integer,
        ForeignKey("Hospital.HospitalID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )

    doctor: Mapped["Doctor"] = relationship("Doctor", back_populates="leaves", passive_deletes=True)


class AppointmentSlot(Base):
    """Bookable UTC time interval of a doctor with SQL Server ROWVERSION concurrency guard."""

    __tablename__ = "AppointmentSlot"
    __table_args__ = (
        CheckConstraint("EndAt > StartAt", name="TimeRange"),
        CheckConstraint(
            "SlotStatus IN (N'Available', N'Reserved', N'Blocked')",
            name="SlotStatus",
        ),
        Index(
            "UX_AppointmentSlot_Doctor_StartAt",
            "DoctorID",
            "StartAt",
            unique=True,
            mssql_include=["EndAt", "SlotStatus"],
        ),
    )

    slot_id: Mapped[int] = mapped_column(
        "SlotID", BigInteger, Identity(start=1, increment=1), primary_key=True
    )
    doctor_id: Mapped[int] = mapped_column(
        "DoctorID",
        BigInteger,
        ForeignKey("Doctor.DoctorID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    start_at: Mapped[datetime] = mapped_column("StartAt", DATETIME2(precision=3), nullable=False)
    end_at: Mapped[datetime] = mapped_column("EndAt", DATETIME2(precision=3), nullable=False)
    slot_status: Mapped[str] = mapped_column(
        "SlotStatus",
        NVARCHAR(20),
        nullable=False,
        server_default=text("N'Available'"),
    )
    row_version: Mapped[bytes] = mapped_column(
        "RowVersion",
        ROWVERSION,
        nullable=False,
        server_default=FetchedValue(),
        server_onupdate=FetchedValue(),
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

    doctor: Mapped["Doctor"] = relationship(
        "Doctor", back_populates="appointment_slots", passive_deletes=True
    )
    appointments: Mapped[list["Appointment"]] = relationship(
        "Appointment", back_populates="slot", passive_deletes=True
    )


class DoctorAvailabilityRequest(Base):
    """Doctor-submitted planned unavailability, emergency, or temporary change request."""

    __tablename__ = "DoctorAvailabilityRequest"
    __table_args__ = (
        CheckConstraint("EndAt > StartAt", name="TimeRange"),
        CheckConstraint(
            "RequestType IN ("
            "N'PlannedUnavailability', "
            "N'EmergencyUnavailability', "
            "N'TemporaryScheduleChange'"
            ")",
            name="RequestType",
        ),
        CheckConstraint(
            "RequestStatus IN ("
            "N'Pending', "
            "N'Approved', "
            "N'Rejected', "
            "N'EmergencyReported', "
            "N'Resolved', "
            "N'Withdrawn'"
            ")",
            name="RequestStatus",
        ),
        Index(
            "IX_DoctorAvailabilityRequest_Hospital_Status_StartAt",
            "HospitalID",
            "RequestStatus",
            "StartAt",
        ),
        Index("IX_DoctorAvailabilityRequest_Doctor_StartAt", "DoctorID", "StartAt"),
    )

    request_id: Mapped[int] = mapped_column(
        "RequestID", BigInteger, Identity(start=1, increment=1), primary_key=True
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
    request_type: Mapped[str] = mapped_column("RequestType", NVARCHAR(30), nullable=False)
    request_date: Mapped[date] = mapped_column("RequestDate", DATE, nullable=False)
    start_at: Mapped[datetime] = mapped_column("StartAt", DATETIME2(precision=3), nullable=False)
    end_at: Mapped[datetime] = mapped_column("EndAt", DATETIME2(precision=3), nullable=False)
    is_full_day: Mapped[bool] = mapped_column(
        "IsFullDay", BIT, nullable=False, server_default=text("0")
    )
    reason: Mapped[str] = mapped_column("Reason", NVARCHAR(500), nullable=False)
    request_status: Mapped[str] = mapped_column(
        "RequestStatus",
        NVARCHAR(30),
        nullable=False,
        server_default=text("N'Pending'"),
    )
    submitted_by_user_id: Mapped[int] = mapped_column(
        "SubmittedByUserID",
        BigInteger,
        ForeignKey("UserAccount.UserID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=False,
    )
    submitted_at: Mapped[datetime] = mapped_column(
        "SubmittedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )
    reviewed_by_user_id: Mapped[int | None] = mapped_column(
        "ReviewedByUserID",
        BigInteger,
        ForeignKey("UserAccount.UserID", ondelete="NO ACTION", onupdate="NO ACTION"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        "ReviewedAt", DATETIME2(precision=3), nullable=True
    )
    admin_comment: Mapped[str | None] = mapped_column(
        "AdminComment", NVARCHAR(500), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        "UpdatedAt",
        DATETIME2(precision=3),
        nullable=False,
        server_default=text("SYSUTCDATETIME()"),
    )

    doctor: Mapped["Doctor"] = relationship(
        "Doctor", back_populates="availability_requests", passive_deletes=True
    )
    submitted_by: Mapped["UserAccount"] = relationship(
        "UserAccount", foreign_keys=[submitted_by_user_id], passive_deletes=True
    )
    reviewed_by: Mapped["UserAccount | None"] = relationship(
        "UserAccount", foreign_keys=[reviewed_by_user_id], passive_deletes=True
    )
