"""Shared hospital-isolated slot protection and impact helpers for availability requests."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import inspect, select, text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, ServiceUnavailableError
from app.core.logging import get_logger
from app.modules.appointment.models import Appointment, WaitingListEntry
from app.modules.doctor.models import Doctor
from app.modules.hospital.models import HospitalConfiguration, HospitalDoctor, HospitalPatient
from app.modules.hospital.registry import KEY_REGIONAL_TIMEZONE
from app.modules.patient.models import Patient
from app.modules.scheduling.models import (
    AppointmentSlot,
    DoctorAvailabilityRequest,
    DoctorLeave,
    HospitalHoliday,
)
from app.shared.constants.statuses import (
    AccountStatus,
    AppointmentStatus,
    AvailabilityRequestStatus,
    SlotStatus,
    WaitingListStatus,
)

logger = get_logger(__name__)

AVAILABILITY_LOCK_TIMEOUT_MS = 5000

ACTIVE_BLOCKING_REQUEST_STATUSES: tuple[str, ...] = (
    AvailabilityRequestStatus.APPROVED.value,
    AvailabilityRequestStatus.EMERGENCY_REPORTED.value,
)

ACTIVE_NON_TERMINAL_REQUEST_STATUSES: tuple[str, ...] = (
    AvailabilityRequestStatus.PENDING.value,
    AvailabilityRequestStatus.APPROVED.value,
    AvailabilityRequestStatus.EMERGENCY_REPORTED.value,
)


@dataclass(frozen=True, slots=True)
class SlotBlockingOutcome:
    """Result summary from atomically blocking overlapping Available slots."""

    newly_blocked_count: int
    already_blocked_count: int
    preserved_booked_or_reserved_count: int


@dataclass(frozen=True, slots=True)
class AffectedAppointmentRecord:
    """Booked appointment overlapping an unavailability window."""

    appointment_id: int
    patient_id: int
    patient_name: str
    medical_record_number: str | None
    slot_id: int
    slot_date: date
    start_time: time
    end_time: time
    appointment_mode: str
    appointment_status: str


@dataclass(frozen=True, slots=True)
class AffectedWaitingListRecord:
    """Waiting-list entry potentially affected by doctor unavailability."""

    waiting_list_id: int
    patient_id: int
    patient_name: str
    medical_record_number: str | None
    preferred_date: date
    entry_status: str
    queue_position: int
    created_at: datetime


@dataclass(frozen=True, slots=True)
class AlternativeSlotRecord:
    """Available slot in the same hospital usable for manual rescheduling."""

    slot_id: int
    doctor_id: int
    doctor_name: str
    slot_date: date
    start_time: time
    end_time: time
    slot_status: str


def parse_correlation_uuid(value: str | None) -> uuid.UUID | None:
    """Parse a correlation header string to UUID or return None."""
    if not value:
        return None
    try:
        return uuid.UUID(str(value))
    except ValueError:
        return None


def resolve_hospital_timezone(session: Session, hospital_id: int) -> str:
    """Return the IANA timezone name configured for the hospital, defaulting to UTC."""
    raw = session.execute(
        select(HospitalConfiguration.config_value).where(
            HospitalConfiguration.hospital_id == hospital_id,
            HospitalConfiguration.config_key == KEY_REGIONAL_TIMEZONE,
        )
    ).scalar_one_or_none()
    return str(raw or "").strip() or "UTC"


def hospital_local_now(tz_name: str) -> datetime:
    """Return naive wall-clock datetime in the hospital's configured timezone."""
    try:
        tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        tz = ZoneInfo("UTC")
    return datetime.now(tz).replace(tzinfo=None)


def compute_request_window(
    *,
    request_date: date,
    is_full_day: bool,
    start_time: time | None,
    end_time: time | None,
) -> tuple[datetime, datetime]:
    """Compute naive local hospital [start_at, end_at) timestamps matching AppointmentSlot."""
    if is_full_day:
        start_at = datetime.combine(request_date, time.min)
        end_at = datetime.combine(request_date + timedelta(days=1), time.min)
        return start_at, end_at
    if start_time is None or end_time is None:
        raise ValueError("start_time and end_time are required when is_full_day is False.")
    start_at = datetime.combine(request_date, start_time)
    end_at = datetime.combine(request_date, end_time)
    if end_at <= start_at:
        raise ValueError("End time must be after start time.")
    return start_at, end_at


def inclusive_request_date_span(request: DoctorAvailabilityRequest) -> tuple[date, date]:
    """Return inclusive local dates covered by a request without spilling midnight boundaries."""
    start_d = request.start_at.date()
    adjusted_end = request.end_at - timedelta(microseconds=1)
    end_d = max(start_d, adjusted_end.date())
    return start_d, end_d


def build_doctor_availability_lock_resource(hospital_id: int, doctor_id: int) -> str:
    """Build a deterministic per-hospital, per-doctor sp_getapplock resource key."""
    return f"mc_avail:h{hospital_id}:d{doctor_id}"


def acquire_doctor_availability_write_lock(
    session: Session,
    *,
    hospital_id: int,
    doctor_id: int,
) -> None:
    """Acquire a transaction-scoped lock serializing availability requests per doctor.

    - Azure SQL / SQL Server (`mssql`): uses transaction-scoped `sp_getapplock` on
      `mc_avail:h{hospital_id}:d{doctor_id}` so requests for the same doctor serialize cleanly
      while requests for different doctors or hospitals execute concurrently.
    - SQLite (`sqlite`): starts a `BEGIN IMMEDIATE` write transaction so concurrent threads/workers
      serialize cleanly before overlap evaluation.
    """
    bind = session.get_bind()
    dialect = bind.dialect.name if bind is not None else ""
    resource = build_doctor_availability_lock_resource(hospital_id, doctor_id)

    if dialect == "mssql":
        if not session.in_transaction():
            session.begin()
        try:
            rc: Any = session.execute(
                text(
                    "SET NOCOUNT ON; "
                    "DECLARE @rc INT; "
                    "EXEC @rc = sp_getapplock "
                    "@Resource = :res, @LockMode = 'Exclusive', "
                    "@LockOwner = 'Transaction', @LockTimeout = :timeout_ms; "
                    "SELECT @rc AS rc;"
                ),
                {"res": resource, "timeout_ms": AVAILABILITY_LOCK_TIMEOUT_MS},
            ).scalar_one()
        except SQLAlchemyError as exc:
            session.rollback()
            logger.warning(
                "doctor_availability_lock_sql_error",
                dialect="mssql",
                hospital_id=hospital_id,
                doctor_id=doctor_id,
                exc_type=type(exc).__name__,
            )
            raise ServiceUnavailableError(
                "Database lock acquisition failed while creating availability request."
            ) from exc
        if rc is None or int(rc) < 0:
            session.rollback()
            raise ConflictError(
                "Another availability request submission for this doctor is already in progress. "
                "Please retry."
            )
    elif dialect == "sqlite":
        if session.in_transaction():
            session.rollback()
        try:
            session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        except OperationalError as exc:
            session.rollback()
            raise ConflictError(
                "Another availability request submission for this doctor is already in progress. "
                "Please retry."
            ) from exc


def find_overlapping_active_request(
    session: Session,
    *,
    hospital_id: int,
    doctor_id: int,
    start_at: datetime,
    end_at: datetime,
    exclude_request_id: int | None = None,
    lock_for_update: bool = False,
) -> DoctorAvailabilityRequest | None:
    """Find any overlapping non-terminal request (Pending, Approved, EmergencyReported)."""
    stmt = select(DoctorAvailabilityRequest).where(
        DoctorAvailabilityRequest.hospital_id == hospital_id,
        DoctorAvailabilityRequest.doctor_id == doctor_id,
        DoctorAvailabilityRequest.request_status.in_(ACTIVE_NON_TERMINAL_REQUEST_STATUSES),
        DoctorAvailabilityRequest.start_at < end_at,
        DoctorAvailabilityRequest.end_at > start_at,
    )
    if exclude_request_id is not None:
        stmt = stmt.where(DoctorAvailabilityRequest.request_id != exclude_request_id)
    if lock_for_update:
        stmt = stmt.with_for_update().with_hint(
            DoctorAvailabilityRequest, "WITH (UPDLOCK, HOLDLOCK)", dialect_name="mssql"
        )
    return (
        session.execute(stmt.order_by(DoctorAvailabilityRequest.start_at.asc()))
        .scalars()
        .first()
    )


def has_active_blocking_request_for_slot(
    session: Session,
    *,
    hospital_id: int,
    doctor_id: int,
    slot_start_at: datetime,
    slot_end_at: datetime,
) -> bool:
    """Return True if an Approved or EmergencyReported request overlaps this slot window."""
    if not inspect(session.get_bind()).has_table("DoctorAvailabilityRequest"):
        return False
    found = session.execute(
        select(DoctorAvailabilityRequest.request_id).where(
            DoctorAvailabilityRequest.hospital_id == hospital_id,
            DoctorAvailabilityRequest.doctor_id == doctor_id,
            DoctorAvailabilityRequest.request_status.in_(ACTIVE_BLOCKING_REQUEST_STATUSES),
            DoctorAvailabilityRequest.start_at < slot_end_at,
            DoctorAvailabilityRequest.end_at > slot_start_at,
        )
    ).scalar_one_or_none()
    return found is not None


def is_slot_blocked_by_hospital_schedule(
    session: Session,
    *,
    hospital_id: int,
    doctor_id: int,
    slot_start_at: datetime,
    slot_end_at: datetime,
) -> bool:
    """Return True if slot overlaps an active holiday, doctor leave, or unavailability request."""
    slot_date = slot_start_at.date()
    holiday = session.execute(
        select(HospitalHoliday.holiday_id).where(
            HospitalHoliday.hospital_id == hospital_id,
            HospitalHoliday.holiday_date == slot_date,
            HospitalHoliday.is_active == True,  # noqa: E712
        )
    ).scalar_one_or_none()
    if holiday is not None:
        return True

    leave = session.execute(
        select(DoctorLeave.leave_id).where(
            DoctorLeave.hospital_id == hospital_id,
            DoctorLeave.doctor_id == doctor_id,
            DoctorLeave.is_active == True,  # noqa: E712
            DoctorLeave.start_date <= slot_date,
            DoctorLeave.end_date >= slot_date,
        )
    ).scalar_one_or_none()
    if leave is not None:
        return True

    return has_active_blocking_request_for_slot(
        session,
        hospital_id=hospital_id,
        doctor_id=doctor_id,
        slot_start_at=slot_start_at,
        slot_end_at=slot_end_at,
    )


def release_or_block_slot_after_appointment_release(
    session: Session,
    *,
    hospital_id: int,
    slot: AppointmentSlot,
) -> None:
    """Set a vacated Reserved slot to Blocked if covered by unavailability, else Available."""
    if slot.slot_status != SlotStatus.RESERVED.value:
        return
    if is_slot_blocked_by_hospital_schedule(
        session,
        hospital_id=hospital_id,
        doctor_id=slot.doctor_id,
        slot_start_at=slot.start_at,
        slot_end_at=slot.end_at,
    ):
        slot.slot_status = SlotStatus.BLOCKED.value
    else:
        slot.slot_status = SlotStatus.AVAILABLE.value


def block_overlapping_available_slots(
    session: Session,
    *,
    hospital_id: int,
    doctor_id: int,
    start_at: datetime,
    end_at: datetime,
) -> SlotBlockingOutcome:
    """Lock overlapping slots and transition Available slots to Blocked safely.

    Never modifies or overwrites Reserved slots or slots with Booked appointments.
    """
    locked_slots = list(
        session.execute(
            select(AppointmentSlot)
            .where(
                AppointmentSlot.hospital_id == hospital_id,
                AppointmentSlot.doctor_id == doctor_id,
                AppointmentSlot.start_at < end_at,
                AppointmentSlot.end_at > start_at,
            )
            .order_by(AppointmentSlot.start_at.asc())
            .with_for_update()
            .with_hint(AppointmentSlot, "WITH (UPDLOCK, ROWLOCK)", dialect_name="mssql")
        ).scalars()
    )
    if not locked_slots:
        return SlotBlockingOutcome(
            newly_blocked_count=0,
            already_blocked_count=0,
            preserved_booked_or_reserved_count=0,
        )

    slot_ids = [s.slot_id for s in locked_slots]
    booked_slot_ids = set(
        session.execute(
            select(Appointment.slot_id)
            .where(
                Appointment.hospital_id == hospital_id,
                Appointment.slot_id.in_(slot_ids),
                Appointment.appointment_status == AppointmentStatus.BOOKED.value,
            )
            .with_for_update()
            .with_hint(Appointment, "WITH (UPDLOCK, ROWLOCK)", dialect_name="mssql")
        ).scalars()
    )

    newly_blocked = 0
    already_blocked = 0
    preserved = 0
    for slot in locked_slots:
        if slot.slot_id in booked_slot_ids or slot.slot_status == SlotStatus.RESERVED.value:
            preserved += 1
        elif slot.slot_status == SlotStatus.AVAILABLE.value:
            slot.slot_status = SlotStatus.BLOCKED.value
            newly_blocked += 1
        else:
            already_blocked += 1

    return SlotBlockingOutcome(
        newly_blocked_count=newly_blocked,
        already_blocked_count=already_blocked,
        preserved_booked_or_reserved_count=preserved,
    )


def count_blocked_slots_in_window(
    session: Session,
    *,
    hospital_id: int,
    doctor_id: int,
    start_at: datetime,
    end_at: datetime,
) -> int:
    """Count Blocked slots overlapping the request window."""
    rows = session.execute(
        select(AppointmentSlot.slot_id).where(
            AppointmentSlot.hospital_id == hospital_id,
            AppointmentSlot.doctor_id == doctor_id,
            AppointmentSlot.slot_status == SlotStatus.BLOCKED.value,
            AppointmentSlot.start_at < end_at,
            AppointmentSlot.end_at > start_at,
        )
    ).all()
    return len(rows)


def list_affected_booked_appointments(
    session: Session,
    *,
    hospital_id: int,
    doctor_id: int,
    start_at: datetime,
    end_at: datetime,
) -> list[AffectedAppointmentRecord]:
    """List Booked appointments for the doctor overlapping [start_at, end_at)."""
    rows = session.execute(
        select(
            Appointment.appointment_id,
            Appointment.patient_id,
            Appointment.appointment_mode,
            Appointment.appointment_status,
            AppointmentSlot.slot_id,
            AppointmentSlot.start_at,
            AppointmentSlot.end_at,
            Patient.first_name,
            Patient.last_name,
            HospitalPatient.medical_record_number,
        )
        .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
        .join(Patient, Patient.patient_id == Appointment.patient_id)
        .outerjoin(
            HospitalPatient,
            (HospitalPatient.patient_id == Patient.patient_id)
            & (HospitalPatient.hospital_id == hospital_id),
        )
        .where(
            Appointment.hospital_id == hospital_id,
            Appointment.doctor_id == doctor_id,
            Appointment.appointment_status == AppointmentStatus.BOOKED.value,
            AppointmentSlot.start_at < end_at,
            AppointmentSlot.end_at > start_at,
        )
        .order_by(AppointmentSlot.start_at.asc(), Appointment.appointment_id.asc())
    ).all()

    return [
        AffectedAppointmentRecord(
            appointment_id=int(row.appointment_id),
            patient_id=int(row.patient_id),
            patient_name=f"{row.first_name} {row.last_name}".strip(),
            medical_record_number=row.medical_record_number,
            slot_id=int(row.slot_id),
            slot_date=row.start_at.date(),
            start_time=row.start_at.time(),
            end_time=row.end_at.time(),
            appointment_mode=str(row.appointment_mode),
            appointment_status=str(row.appointment_status),
        )
        for row in rows
    ]


def list_affected_waiting_list(
    session: Session,
    *,
    hospital_id: int,
    doctor_id: int,
    start_date: date,
    end_date: date,
) -> list[AffectedWaitingListRecord]:
    """Identify Waiting/Notified waiting-list entries preserving queue order without mutation."""
    rows = session.execute(
        select(
            WaitingListEntry.waiting_list_id,
            WaitingListEntry.patient_id,
            WaitingListEntry.preferred_date,
            WaitingListEntry.entry_status,
            WaitingListEntry.created_at,
            Patient.first_name,
            Patient.last_name,
            HospitalPatient.medical_record_number,
        )
        .join(Patient, Patient.patient_id == WaitingListEntry.patient_id)
        .outerjoin(
            HospitalPatient,
            (HospitalPatient.patient_id == Patient.patient_id)
            & (HospitalPatient.hospital_id == hospital_id),
        )
        .where(
            WaitingListEntry.hospital_id == hospital_id,
            WaitingListEntry.doctor_id == doctor_id,
            WaitingListEntry.entry_status.in_(
                (WaitingListStatus.WAITING.value, WaitingListStatus.NOTIFIED.value)
            ),
            WaitingListEntry.preferred_date >= start_date,
            WaitingListEntry.preferred_date <= end_date,
        )
        .order_by(
            WaitingListEntry.preferred_date.asc(),
            WaitingListEntry.created_at.asc(),
            WaitingListEntry.waiting_list_id.asc(),
        )
    ).all()

    return [
        AffectedWaitingListRecord(
            waiting_list_id=int(row.waiting_list_id),
            patient_id=int(row.patient_id),
            patient_name=f"{row.first_name} {row.last_name}".strip(),
            medical_record_number=row.medical_record_number,
            preferred_date=row.preferred_date,
            entry_status=str(row.entry_status),
            queue_position=idx + 1,
            created_at=row.created_at,
        )
        for idx, row in enumerate(rows)
    ]


def list_alternative_slots(
    session: Session,
    *,
    hospital_id: int,
    anchor_date: date,
    limit: int = 30,
) -> list[AlternativeSlotRecord]:
    """Return available slots across active doctors in the same hospital near anchor_date."""
    window_start = datetime.combine(anchor_date, time.min)
    window_end = datetime.combine(anchor_date + timedelta(days=7), time.min)

    holidays = set(
        session.execute(
            select(HospitalHoliday.holiday_date).where(
                HospitalHoliday.hospital_id == hospital_id,
                HospitalHoliday.is_active == True,  # noqa: E712
                HospitalHoliday.holiday_date >= anchor_date,
                HospitalHoliday.holiday_date <= anchor_date + timedelta(days=6),
            )
        ).scalars()
    )

    candidate_rows = session.execute(
        select(
            AppointmentSlot.slot_id,
            AppointmentSlot.doctor_id,
            AppointmentSlot.start_at,
            AppointmentSlot.end_at,
            AppointmentSlot.slot_status,
            Doctor.first_name,
            Doctor.last_name,
        )
        .join(Doctor, Doctor.doctor_id == AppointmentSlot.doctor_id)
        .join(
            HospitalDoctor,
            (HospitalDoctor.doctor_id == Doctor.doctor_id)
            & (HospitalDoctor.hospital_id == hospital_id),
        )
        .where(
            AppointmentSlot.hospital_id == hospital_id,
            AppointmentSlot.slot_status == SlotStatus.AVAILABLE.value,
            AppointmentSlot.start_at >= window_start,
            AppointmentSlot.start_at < window_end,
            Doctor.doctor_status == AccountStatus.ACTIVE.value,
            HospitalDoctor.doctor_status == AccountStatus.ACTIVE.value,
        )
        .order_by(AppointmentSlot.start_at.asc(), AppointmentSlot.doctor_id.asc())
        .limit(limit * 2)
    ).all()

    results: list[AlternativeSlotRecord] = []
    for row in candidate_rows:
        slot_d = row.start_at.date()
        if slot_d in holidays:
            continue
        on_leave = session.execute(
            select(DoctorLeave.leave_id).where(
                DoctorLeave.hospital_id == hospital_id,
                DoctorLeave.doctor_id == row.doctor_id,
                DoctorLeave.is_active == True,  # noqa: E712
                DoctorLeave.start_date <= slot_d,
                DoctorLeave.end_date >= slot_d,
            )
        ).scalar_one_or_none()
        if on_leave is not None:
            continue
        if has_active_blocking_request_for_slot(
            session,
            hospital_id=hospital_id,
            doctor_id=int(row.doctor_id),
            slot_start_at=row.start_at,
            slot_end_at=row.end_at,
        ):
            continue

        results.append(
            AlternativeSlotRecord(
                slot_id=int(row.slot_id),
                doctor_id=int(row.doctor_id),
                doctor_name=f"Dr. {row.first_name} {row.last_name}".strip(),
                slot_date=slot_d,
                start_time=row.start_at.time(),
                end_time=row.end_at.time(),
                slot_status=str(row.slot_status),
            )
        )
        if len(results) >= limit:
            break
    return results
