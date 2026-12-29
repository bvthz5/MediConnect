"""Repository port and SQLAlchemy 2.x implementation for Doctor self-service scheduling."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Protocol

from sqlalchemy import and_, delete, select
from sqlalchemy.orm import Session

import app.database.models  # noqa: F401
from app.core.exceptions import ConflictError
from app.modules.appointment.models import Appointment
from app.modules.audit.models import AuditEvent
from app.modules.doctor.models import Doctor
from app.modules.hospital.models import Hospital, HospitalConfiguration, HospitalDoctor
from app.modules.hospital.registry import (
    KEY_APPT_DEFAULT_SLOT_MINUTES,
    KEY_REGIONAL_TIMEZONE,
    KEY_SCHED_BUFFER_MINUTES,
)
from app.modules.identity.models import UserAccount
from app.modules.scheduling.availability_helpers import (
    ACTIVE_BLOCKING_REQUEST_STATUSES,
    AffectedAppointmentRecord,
    SlotBlockingOutcome,
    acquire_doctor_availability_write_lock,
    block_overlapping_available_slots,
    compute_request_window,
    count_blocked_slots_in_window,
    find_overlapping_active_request,
    list_affected_booked_appointments,
    parse_correlation_uuid,
    resolve_hospital_timezone,
)
from app.modules.scheduling.models import (
    AppointmentSlot,
    DoctorAvailabilityRequest,
    DoctorLeave,
    DoctorWorkingHour,
    HospitalHoliday,
)
from app.shared.constants.statuses import (
    AccountStatus,
    AvailabilityRequestStatus,
    AvailabilityRequestType,
)


@dataclass(frozen=True, slots=True)
class SchedulingSettingsRecord:
    """Hospital scheduling configuration values."""

    timezone: str
    slot_duration_minutes: int
    buffer_minutes: int


@dataclass(frozen=True, slots=True)
class WorkingHourRecord:
    """Recurring working interval row."""

    working_hour_id: int
    day_of_week: int
    start_time: time
    end_time: time
    is_active: bool


@dataclass(frozen=True, slots=True)
class HolidayRecord:
    """Hospital holiday row."""

    holiday_id: int
    holiday_date: date
    holiday_name: str
    is_active: bool


@dataclass(frozen=True, slots=True)
class LeaveRecord:
    """Doctor leave row."""

    leave_id: int
    start_date: date
    end_date: date
    leave_reason: str | None
    is_active: bool


@dataclass(frozen=True, slots=True)
class SlotRecord:
    """Slot + non-PHI appointment mode projection."""

    slot_id: int
    start_at: datetime
    end_at: datetime
    slot_status: str
    appointment_mode: str | None


@dataclass(frozen=True, slots=True)
class DoctorScheduleBundleRecord:
    """Hospital-scoped schedule bundle for one authenticated doctor."""

    doctor_id: int
    hospital_id: int
    hospital_name: str
    settings: SchedulingSettingsRecord
    working_hours: list[WorkingHourRecord]
    holidays: list[HolidayRecord]
    leaves: list[LeaveRecord]
    slots: list[SlotRecord]


@dataclass(frozen=True, slots=True)
class AvailabilityRequestRecord:
    """Persisted doctor availability request with impact metrics."""

    request_id: int
    doctor_id: int
    hospital_id: int
    request_type: str
    request_date: date
    start_at: datetime
    end_at: datetime
    is_full_day: bool
    reason: str
    request_status: str
    submitted_at: datetime
    reviewed_at: datetime | None
    reviewed_by_name: str | None
    admin_comment: str | None
    updated_at: datetime
    blocked_slots_count: int
    affected_appointments: list[AffectedAppointmentRecord]


@dataclass(frozen=True, slots=True)
class AvailabilityRequestCollectionRecord:
    """Doctor availability request collection with hospital timezone."""

    hospital_timezone: str
    items: list[AvailabilityRequestRecord]


@dataclass(frozen=True, slots=True)
class AvailabilityRequestCreateResultRecord:
    """Result returned after creating an availability request."""

    record: AvailabilityRequestRecord
    blocked_slots_created: int
    preserved_slots_count: int


@dataclass(frozen=True)
class WorkingHourInputRecord:
    """Validated recurring working interval input for repository persistence."""

    day_of_week: int
    start_time: time
    end_time: time
    is_active: bool = True


class SchedulingRepositoryProtocol(Protocol):
    """Port for Doctor self-service scheduling queries."""

    def get_doctor_schedule(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        date_from: date,
        date_to: date,
    ) -> DoctorScheduleBundleRecord | None: ...

    def list_availability_requests(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        request_status: str | None = None,
        request_type: str | None = None,
    ) -> AvailabilityRequestCollectionRecord | None: ...

    def create_availability_request(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        request_type: str,
        request_date: date,
        is_full_day: bool,
        start_time: time | None,
        end_time: time | None,
        reason: str,
        correlation_id: str | None,
    ) -> AvailabilityRequestCreateResultRecord | None: ...

    def withdraw_availability_request(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        request_id: int,
        correlation_id: str | None,
    ) -> AvailabilityRequestRecord | None: ...

    def update_working_hours(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        working_hours: list[WorkingHourInputRecord],
        correlation_id: str | None,
    ) -> list[WorkingHourRecord] | None: ...

    def create_slot(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        slot_date: date,
        start_time: time,
        end_time: time,
        correlation_id: str | None,
    ) -> SlotRecord | None: ...

    def update_slot_status(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        slot_id: int,
        slot_status: str,
        correlation_id: str | None,
    ) -> SlotRecord | None: ...


class SqlSchedulingRepository:
    """SQLAlchemy 2.x repository reading existing schedule tables strictly per doctor & hospital."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_doctor_schedule(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        date_from: date,
        date_to: date,
    ) -> DoctorScheduleBundleRecord | None:
        """Load the authenticated doctor's schedule, slots (no PHI), holidays, and leaves."""
        doctor_row = self._session.execute(
            select(Doctor, Hospital)
            .join(HospitalDoctor, HospitalDoctor.doctor_id == Doctor.doctor_id)
            .join(Hospital, Hospital.hospital_id == HospitalDoctor.hospital_id)
            .where(
                Doctor.user_id == user_id,
                Doctor.doctor_id == expected_doctor_id,
                HospitalDoctor.hospital_id == hospital_id,
            )
        ).first()
        if doctor_row is None:
            return None

        doctor, hospital = doctor_row

        cfg_rows = self._session.execute(
            select(HospitalConfiguration.config_key, HospitalConfiguration.config_value).where(
                HospitalConfiguration.hospital_id == hospital_id,
                HospitalConfiguration.config_key.in_(
                    (
                        KEY_REGIONAL_TIMEZONE,
                        KEY_APPT_DEFAULT_SLOT_MINUTES,
                        KEY_SCHED_BUFFER_MINUTES,
                    )
                ),
            )
        ).all()
        cfg_map = {key: value for key, value in cfg_rows}

        def _parse_int(key: str, default: int) -> int:
            raw = cfg_map.get(key)
            if raw is None:
                return default
            try:
                parsed = int(str(raw).strip())
                return parsed if parsed >= 0 else default
            except ValueError:
                return default

        timezone_val = str(cfg_map.get(KEY_REGIONAL_TIMEZONE) or "").strip() or "UTC"
        settings = SchedulingSettingsRecord(
            timezone=timezone_val,
            slot_duration_minutes=_parse_int(KEY_APPT_DEFAULT_SLOT_MINUTES, 30) or 30,
            buffer_minutes=_parse_int(KEY_SCHED_BUFFER_MINUTES, 0),
        )

        working_hours = [
            WorkingHourRecord(
                working_hour_id=wh.working_hour_id,
                day_of_week=int(wh.day_of_week),
                start_time=wh.start_time,
                end_time=wh.end_time,
                is_active=bool(wh.is_active),
            )
            for wh in self._session.execute(
                select(DoctorWorkingHour)
                .where(
                    DoctorWorkingHour.hospital_id == hospital_id,
                    DoctorWorkingHour.doctor_id == doctor.doctor_id,
                )
                .order_by(
                    DoctorWorkingHour.day_of_week.asc(),
                    DoctorWorkingHour.start_time.asc(),
                )
            ).scalars()
        ]

        holidays = [
            HolidayRecord(
                holiday_id=h.holiday_id,
                holiday_date=h.holiday_date,
                holiday_name=h.holiday_name,
                is_active=bool(h.is_active),
            )
            for h in self._session.execute(
                select(HospitalHoliday)
                .where(
                    HospitalHoliday.hospital_id == hospital_id,
                    HospitalHoliday.is_active == True,  # noqa: E712
                    HospitalHoliday.holiday_date >= date_from,
                    HospitalHoliday.holiday_date <= date_to,
                )
                .order_by(HospitalHoliday.holiday_date.asc())
            ).scalars()
        ]

        leaves = [
            LeaveRecord(
                leave_id=lv.leave_id,
                start_date=lv.start_date,
                end_date=lv.end_date,
                leave_reason=lv.leave_reason,
                is_active=bool(lv.is_active),
            )
            for lv in self._session.execute(
                select(DoctorLeave)
                .where(
                    DoctorLeave.hospital_id == hospital_id,
                    DoctorLeave.doctor_id == doctor.doctor_id,
                    DoctorLeave.is_active == True,  # noqa: E712
                    DoctorLeave.start_date <= date_to,
                    DoctorLeave.end_date >= date_from,
                )
                .order_by(DoctorLeave.start_date.asc())
            ).scalars()
        ]

        start_dt = datetime.combine(date_from, time.min)
        end_dt = datetime.combine(date_to + timedelta(days=1), time.min)
        # Join only non-PHI AppointmentMode for active Booked rows; never query Patient data.
        slot_rows = self._session.execute(
            select(
                AppointmentSlot,
                Appointment.appointment_mode,
                Appointment.appointment_status,
            )
            .outerjoin(
                Appointment,
                and_(
                    Appointment.slot_id == AppointmentSlot.slot_id,
                    Appointment.hospital_id == hospital_id,
                    Appointment.doctor_id == doctor.doctor_id,
                    Appointment.appointment_status == "Booked",
                ),
            )
            .where(
                AppointmentSlot.hospital_id == hospital_id,
                AppointmentSlot.doctor_id == doctor.doctor_id,
                AppointmentSlot.start_at >= start_dt,
                AppointmentSlot.start_at < end_dt,
            )
            .order_by(AppointmentSlot.start_at.asc())
        ).all()

        slots: list[SlotRecord] = []
        for slot, appt_mode, appt_status in slot_rows:
            if appt_status == "Booked":
                effective_status = "Booked"
                effective_mode: str | None = str(appt_mode) if appt_mode is not None else None
            else:
                effective_status = str(slot.slot_status)
                effective_mode = None

            slots.append(
                SlotRecord(
                    slot_id=slot.slot_id,
                    start_at=slot.start_at,
                    end_at=slot.end_at,
                    slot_status=effective_status,
                    appointment_mode=effective_mode,
                )
            )

        return DoctorScheduleBundleRecord(
            doctor_id=doctor.doctor_id,
            hospital_id=hospital.hospital_id,
            hospital_name=hospital.hospital_name,
            settings=settings,
            working_hours=working_hours,
            holidays=holidays,
            leaves=leaves,
            slots=slots,
        )

    def _verify_doctor_membership(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        lock_for_update: bool = False,
    ) -> Doctor | None:
        stmt = (
            select(Doctor)
            .join(HospitalDoctor, HospitalDoctor.doctor_id == Doctor.doctor_id)
            .where(
                Doctor.user_id == user_id,
                Doctor.doctor_id == expected_doctor_id,
                HospitalDoctor.hospital_id == hospital_id,
                HospitalDoctor.doctor_status == AccountStatus.ACTIVE.value,
            )
        )
        if lock_for_update:
            stmt = stmt.with_for_update().with_hint(
                HospitalDoctor, "WITH (UPDLOCK, ROWLOCK)", dialect_name="mssql"
            )
        return self._session.execute(stmt).scalar_one_or_none()

    def _hydrate_availability_request(
        self,
        req: DoctorAvailabilityRequest,
        *,
        reviewer_names: dict[int, str],
    ) -> AvailabilityRequestRecord:
        blocked_count = 0
        if req.request_status in (
            *ACTIVE_BLOCKING_REQUEST_STATUSES,
            AvailabilityRequestStatus.RESOLVED.value,
        ):
            blocked_count = count_blocked_slots_in_window(
                self._session,
                hospital_id=req.hospital_id,
                doctor_id=req.doctor_id,
                start_at=req.start_at,
                end_at=req.end_at,
            )

        affected_appts: list[AffectedAppointmentRecord] = []
        if req.request_status != AvailabilityRequestStatus.WITHDRAWN.value:
            affected_appts = list_affected_booked_appointments(
                self._session,
                hospital_id=req.hospital_id,
                doctor_id=req.doctor_id,
                start_at=req.start_at,
                end_at=req.end_at,
            )

        reviewed_by_name = (
            reviewer_names.get(req.reviewed_by_user_id)
            if req.reviewed_by_user_id is not None
            else None
        )
        return AvailabilityRequestRecord(
            request_id=req.request_id,
            doctor_id=req.doctor_id,
            hospital_id=req.hospital_id,
            request_type=req.request_type,
            request_date=req.request_date,
            start_at=req.start_at,
            end_at=req.end_at,
            is_full_day=bool(req.is_full_day),
            reason=req.reason,
            request_status=req.request_status,
            submitted_at=req.submitted_at,
            reviewed_at=req.reviewed_at,
            reviewed_by_name=reviewed_by_name,
            admin_comment=req.admin_comment,
            updated_at=req.updated_at,
            blocked_slots_count=blocked_count,
            affected_appointments=affected_appts,
        )

    def _load_reviewer_names(self, requests: list[DoctorAvailabilityRequest]) -> dict[int, str]:
        reviewer_ids = sorted(
            {req.reviewed_by_user_id for req in requests if req.reviewed_by_user_id is not None}
        )
        if not reviewer_ids:
            return {}
        rows = self._session.execute(
            select(UserAccount.user_id, UserAccount.display_name).where(
                UserAccount.user_id.in_(reviewer_ids)
            )
        ).all()
        return {int(uid): str(name) for uid, name in rows}

    def list_availability_requests(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        request_status: str | None = None,
        request_type: str | None = None,
    ) -> AvailabilityRequestCollectionRecord | None:
        """List authenticated doctor's availability requests strictly inside active hospital."""
        doctor = self._verify_doctor_membership(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
        )
        if doctor is None:
            return None

        tz_name = resolve_hospital_timezone(self._session, hospital_id)
        stmt = select(DoctorAvailabilityRequest).where(
            DoctorAvailabilityRequest.hospital_id == hospital_id,
            DoctorAvailabilityRequest.doctor_id == doctor.doctor_id,
        )
        if request_status is not None:
            stmt = stmt.where(DoctorAvailabilityRequest.request_status == request_status)
        if request_type is not None:
            stmt = stmt.where(DoctorAvailabilityRequest.request_type == request_type)

        rows = list(
            self._session.execute(
                stmt.order_by(
                    DoctorAvailabilityRequest.submitted_at.desc(),
                    DoctorAvailabilityRequest.request_id.desc(),
                )
            ).scalars()
        )
        reviewer_names = self._load_reviewer_names(rows)
        items = [
            self._hydrate_availability_request(row, reviewer_names=reviewer_names) for row in rows
        ]
        return AvailabilityRequestCollectionRecord(hospital_timezone=tz_name, items=items)

    def create_availability_request(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        request_type: str,
        request_date: date,
        is_full_day: bool,
        start_time: time | None,
        end_time: time | None,
        reason: str,
        correlation_id: str | None,
    ) -> AvailabilityRequestCreateResultRecord | None:
        """Create availability request and immediately block Available slots for emergency."""
        acquire_doctor_availability_write_lock(
            self._session,
            hospital_id=hospital_id,
            doctor_id=expected_doctor_id,
        )

        try:
            doctor = self._verify_doctor_membership(
                user_id=user_id,
                hospital_id=hospital_id,
                expected_doctor_id=expected_doctor_id,
                lock_for_update=True,
            )
            if doctor is None:
                self._session.rollback()
                return None

            start_at, end_at = compute_request_window(
                request_date=request_date,
                is_full_day=is_full_day,
                start_time=start_time,
                end_time=end_time,
            )
            overlap = find_overlapping_active_request(
                self._session,
                hospital_id=hospital_id,
                doctor_id=doctor.doctor_id,
                start_at=start_at,
                end_at=end_at,
                lock_for_update=True,
            )
            if overlap is not None:
                raise ConflictError(
                    f"Selected window overlaps active request #{overlap.request_id} "
                    f"({overlap.request_status})."
                )

            now_utc = datetime.now(UTC)
            is_emergency = request_type == AvailabilityRequestType.EMERGENCY_UNAVAILABILITY.value
            initial_status = (
                AvailabilityRequestStatus.EMERGENCY_REPORTED.value
                if is_emergency
                else AvailabilityRequestStatus.PENDING.value
            )

            req = DoctorAvailabilityRequest(
                doctor_id=doctor.doctor_id,
                hospital_id=hospital_id,
                request_type=request_type,
                request_date=request_date,
                start_at=start_at,
                end_at=end_at,
                is_full_day=is_full_day,
                reason=reason,
                request_status=initial_status,
                submitted_by_user_id=user_id,
                submitted_at=now_utc,
                updated_at=now_utc,
            )
            self._session.add(req)
            self._session.flush()

            blocking_outcome = SlotBlockingOutcome(0, 0, 0)
            if is_emergency:
                blocking_outcome = block_overlapping_available_slots(
                    self._session,
                    hospital_id=hospital_id,
                    doctor_id=doctor.doctor_id,
                    start_at=start_at,
                    end_at=end_at,
                )

            event_type = (
                "DoctorEmergencyUnavailabilityReported"
                if is_emergency
                else "DoctorAvailabilityRequestSubmitted"
            )
            summary = (
                f"Doctor reported emergency unavailability #{req.request_id} on {request_date} "
                f"(blocked {blocking_outcome.newly_blocked_count} available slot(s), preserved "
                f"{blocking_outcome.preserved_booked_or_reserved_count} booked/reserved slot(s))."
                if is_emergency
                else (
                    f"Doctor submitted {request_type} request #{req.request_id} "
                    f"for {request_date}."
                )
            )
            self._session.add(
                AuditEvent(
                    actor_user_id=user_id,
                    event_type=event_type,
                    entity_name="DoctorAvailabilityRequest",
                    entity_id=str(req.request_id),
                    event_summary=summary[:500],
                    correlation_id=parse_correlation_uuid(correlation_id),
                    hospital_id=hospital_id,
                )
            )
            self._session.commit()
            self._session.refresh(req)
        except Exception:
            self._session.rollback()
            raise

        hydrated = self._hydrate_availability_request(req, reviewer_names={})
        return AvailabilityRequestCreateResultRecord(
            record=hydrated,
            blocked_slots_created=blocking_outcome.newly_blocked_count,
            preserved_slots_count=blocking_outcome.preserved_booked_or_reserved_count,
        )

    def withdraw_availability_request(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        request_id: int,
        correlation_id: str | None,
    ) -> AvailabilityRequestRecord | None:
        """Withdraw a Pending availability request owned by the authenticated doctor."""
        doctor = self._verify_doctor_membership(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
        )
        if doctor is None:
            return None

        req = self._session.execute(
            select(DoctorAvailabilityRequest)
            .where(
                DoctorAvailabilityRequest.hospital_id == hospital_id,
                DoctorAvailabilityRequest.doctor_id == doctor.doctor_id,
                DoctorAvailabilityRequest.request_id == request_id,
            )
            .with_for_update()
            .with_hint(
                DoctorAvailabilityRequest, "WITH (UPDLOCK, ROWLOCK)", dialect_name="mssql"
            )
        ).scalar_one_or_none()
        if req is None:
            self._session.rollback()
            return None

        if req.request_status != AvailabilityRequestStatus.PENDING.value:
            self._session.rollback()
            raise ConflictError(
                f"Cannot withdraw a request with status '{req.request_status}'. "
                "Only Pending requests can be withdrawn by the doctor."
            )

        now_utc = datetime.now(UTC)
        req.request_status = AvailabilityRequestStatus.WITHDRAWN.value
        req.updated_at = now_utc

        self._session.add(
            AuditEvent(
                actor_user_id=user_id,
                event_type="DoctorAvailabilityRequestWithdrawn",
                entity_name="DoctorAvailabilityRequest",
                entity_id=str(req.request_id),
                event_summary=(
                    f"Doctor withdrew Pending {req.request_type} request #{req.request_id} "
                    f"for {req.request_date}."
                )[:500],
                correlation_id=parse_correlation_uuid(correlation_id),
                hospital_id=hospital_id,
            )
        )
        self._session.commit()
        self._session.refresh(req)

        reviewer_names = self._load_reviewer_names([req])
        return self._hydrate_availability_request(req, reviewer_names=reviewer_names)

    def update_working_hours(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        working_hours: list[WorkingHourInputRecord],
        correlation_id: str | None,
    ) -> list[WorkingHourRecord] | None:
        doctor = self._verify_doctor_membership(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
            lock_for_update=True,
        )
        if doctor is None:
            self._session.rollback()
            return None

        self._session.execute(
            delete(DoctorWorkingHour).where(
                DoctorWorkingHour.hospital_id == hospital_id,
                DoctorWorkingHour.doctor_id == doctor.doctor_id,
            )
        )

        new_rows: list[DoctorWorkingHour] = []
        for item in working_hours:
            row = DoctorWorkingHour(
                doctor_id=doctor.doctor_id,
                hospital_id=hospital_id,
                day_of_week=item.day_of_week,
                start_time=item.start_time,
                end_time=item.end_time,
                is_active=item.is_active,
            )
            self._session.add(row)
            new_rows.append(row)

        self._session.flush()
        self._session.add(
            AuditEvent(
                actor_user_id=user_id,
                event_type="DoctorWorkingHoursUpdated",
                entity_name="Doctor",
                entity_id=str(doctor.doctor_id),
                event_summary=(
                    f"Doctor updated weekly working hours ({len(new_rows)} interval(s)) "
                    f"for hospital #{hospital_id}."
                )[:500],
                correlation_id=parse_correlation_uuid(correlation_id),
                hospital_id=hospital_id,
            )
        )
        self._session.commit()

        ordered = sorted(new_rows, key=lambda r: (int(r.day_of_week), r.start_time, r.end_time))
        return [
            WorkingHourRecord(
                working_hour_id=int(row.working_hour_id),
                day_of_week=int(row.day_of_week),
                start_time=row.start_time,
                end_time=row.end_time,
                is_active=bool(row.is_active),
            )
            for row in ordered
        ]

    def create_slot(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        slot_date: date,
        start_time: time,
        end_time: time,
        correlation_id: str | None,
    ) -> SlotRecord | None:
        doctor = self._verify_doctor_membership(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
            lock_for_update=True,
        )
        if doctor is None:
            self._session.rollback()
            return None

        holiday = self._session.execute(
            select(HospitalHoliday).where(
                HospitalHoliday.hospital_id == hospital_id,
                HospitalHoliday.holiday_date == slot_date,
                HospitalHoliday.is_active.is_(True),
            )
        ).scalar_one_or_none()
        if holiday is not None:
            self._session.rollback()
            raise ConflictError(
                f"Cannot create a slot on hospital holiday ({holiday.holiday_name})."
            )

        leave = self._session.execute(
            select(DoctorLeave).where(
                DoctorLeave.hospital_id == hospital_id,
                DoctorLeave.doctor_id == doctor.doctor_id,
                DoctorLeave.is_active.is_(True),
                DoctorLeave.start_date <= slot_date,
                DoctorLeave.end_date >= slot_date,
            )
        ).scalar_one_or_none()
        if leave is not None:
            self._session.rollback()
            raise ConflictError("Cannot create a slot during an approved leave period.")

        start_at = datetime.combine(slot_date, start_time)
        end_at = datetime.combine(slot_date, end_time)

        overlapping = self._session.execute(
            select(AppointmentSlot).where(
                AppointmentSlot.doctor_id == doctor.doctor_id,
                AppointmentSlot.start_at < end_at,
                AppointmentSlot.end_at > start_at,
            )
        ).scalar_one_or_none()
        if overlapping is not None:
            self._session.rollback()
            if overlapping.hospital_id != hospital_id:
                raise ConflictError(
                    "This time slot conflicts with an existing slot at another affiliated hospital."
                )
            raise ConflictError(
                "This time slot overlaps with an existing slot on your schedule."
            )

        slot = AppointmentSlot(
            doctor_id=doctor.doctor_id,
            hospital_id=hospital_id,
            start_at=start_at,
            end_at=end_at,
            slot_status="Available",
        )
        self._session.add(slot)
        self._session.flush()
        self._session.add(
            AuditEvent(
                actor_user_id=user_id,
                event_type="DoctorSlotCreated",
                entity_name="AppointmentSlot",
                entity_id=str(slot.slot_id),
                event_summary=(
                    f"Doctor created individual slot #{slot.slot_id} on {slot_date.isoformat()} "
                    f"({start_time.strftime('%H:%M')}-{end_time.strftime('%H:%M')})."
                )[:500],
                correlation_id=parse_correlation_uuid(correlation_id),
                hospital_id=hospital_id,
            )
        )
        self._session.commit()
        self._session.refresh(slot)

        return SlotRecord(
            slot_id=int(slot.slot_id),
            start_at=slot.start_at,
            end_at=slot.end_at,
            slot_status=slot.slot_status,
            appointment_mode=None,
        )

    def update_slot_status(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        slot_id: int,
        slot_status: str,
        correlation_id: str | None,
    ) -> SlotRecord | None:
        doctor = self._verify_doctor_membership(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
            lock_for_update=True,
        )
        if doctor is None:
            self._session.rollback()
            return None

        slot = self._session.execute(
            select(AppointmentSlot)
            .where(
                AppointmentSlot.slot_id == slot_id,
                AppointmentSlot.doctor_id == doctor.doctor_id,
                AppointmentSlot.hospital_id == hospital_id,
            )
            .with_for_update()
            .with_hint(AppointmentSlot, "WITH (UPDLOCK, ROWLOCK)", dialect_name="mssql")
        ).scalar_one_or_none()
        if slot is None:
            self._session.rollback()
            return None

        active_appt = self._session.execute(
            select(Appointment).where(
                Appointment.slot_id == slot.slot_id,
                Appointment.appointment_status.in_(("Booked", "Confirmed")),
            )
        ).scalar_one_or_none()
        if active_appt is not None:
            self._session.rollback()
            raise ConflictError(
                "Cannot modify a slot that has an active booked appointment. "
                "Submit an availability request instead."
            )

        slot.slot_status = slot_status
        self._session.add(
            AuditEvent(
                actor_user_id=user_id,
                event_type="DoctorSlotStatusUpdated",
                entity_name="AppointmentSlot",
                entity_id=str(slot.slot_id),
                event_summary=(
                    f"Doctor updated slot #{slot.slot_id} status to {slot_status}."
                )[:500],
                correlation_id=parse_correlation_uuid(correlation_id),
                hospital_id=hospital_id,
            )
        )
        self._session.commit()
        self._session.refresh(slot)

        return SlotRecord(
            slot_id=int(slot.slot_id),
            start_at=slot.start_at,
            end_at=slot.end_at,
            slot_status=slot.slot_status,
            appointment_mode=None,
        )
