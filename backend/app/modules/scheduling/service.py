"""Service layer for authenticated Doctor self-service schedule & availability views."""

from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise

from app.core.exceptions import AuthorizationError, DomainValidationError, NotFoundError
from app.modules.hospital.context import HospitalContext
from app.modules.scheduling.repository import (
    AvailabilityRequestRecord,
    SchedulingRepositoryProtocol,
    WorkingHourInputRecord,
    WorkingHourRecord,
)
from app.modules.scheduling.schemas import (
    DoctorAffectedAppointmentSummary,
    DoctorAvailabilityRequestActionResponse,
    DoctorAvailabilityRequestCreate,
    DoctorAvailabilityRequestItem,
    DoctorAvailabilityRequestListResponse,
    DoctorAvailabilityRequestSummary,
    DoctorScheduleBreakItem,
    DoctorScheduleHolidayItem,
    DoctorScheduleLeaveItem,
    DoctorScheduleResponse,
    DoctorScheduleSettings,
    DoctorScheduleSlotItem,
    DoctorScheduleSummary,
    DoctorScheduleWorkingHourItem,
    DoctorSlotCreateRequest,
    DoctorSlotStatusUpdateRequest,
    DoctorWorkingHoursUpdateRequest,
)
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import AvailabilityRequestStatus, AvailabilityRequestType

MAX_SCHEDULE_WINDOW_DAYS = 62

_REQUEST_WORKFLOW_MESSAGE = (
    "Submit planned unavailability, temporary schedule changes, or immediate emergency "
    "unavailability requests below. Planned changes require hospital administrator approval; "
    "emergency reports protect available slots immediately."
)


def _derive_breaks(working_hours: list[WorkingHourRecord]) -> list[DoctorScheduleBreakItem]:
    """Derive daily break intervals from gaps between consecutive active working blocks."""
    by_day: dict[int, list[WorkingHourRecord]] = defaultdict(list)
    for item in working_hours:
        if item.is_active:
            by_day[item.day_of_week].append(item)

    breaks: list[DoctorScheduleBreakItem] = []
    for day_of_week in sorted(by_day):
        intervals = sorted(by_day[day_of_week], key=lambda row: (row.start_time, row.end_time))
        for prev, curr in pairwise(intervals):
            if curr.start_time > prev.end_time:
                breaks.append(
                    DoctorScheduleBreakItem(
                        day_of_week=day_of_week,
                        start_time=prev.end_time,
                        end_time=curr.start_time,
                    )
                )
    return breaks


class DoctorSchedulingService:
    """Enforces authenticated doctor ownership and hospital-scoped schedule reads."""

    def __init__(self, repository: SchedulingRepositoryProtocol) -> None:
        self._repository = repository

    def _require_doctor(self, context: HospitalContext) -> int:
        if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
            raise AuthorizationError("Authenticated doctor hospital context is required.")
        return context.doctor_id

    def get_my_schedule(
        self,
        *,
        context: HospitalContext,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> DoctorScheduleResponse:
        """Return working hours, breaks, holidays, active leaves, and non-PHI slots."""
        doctor_id = self._require_doctor(context)
        start_d = date_from or datetime.now(UTC).date()
        end_d = date_to or (start_d + timedelta(days=30))

        if end_d < start_d:
            raise DomainValidationError("End date must be on or after start date.")
        if (end_d - start_d).days > MAX_SCHEDULE_WINDOW_DAYS:
            raise DomainValidationError(
                f"Schedule window cannot exceed {MAX_SCHEDULE_WINDOW_DAYS} days per request."
            )

        bundle = self._repository.get_doctor_schedule(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            date_from=start_d,
            date_to=end_d,
        )
        if bundle is None or bundle.doctor_id != doctor_id:
            raise NotFoundError("Doctor schedule was not found in the active hospital.")

        slot_items = [
            DoctorScheduleSlotItem(
                slot_id=slot.slot_id,
                slot_date=slot.start_at.date(),
                start_time=slot.start_at.time(),
                end_time=slot.end_at.time(),
                start_at=slot.start_at,
                end_at=slot.end_at,
                slot_status=slot.slot_status,
                appointment_mode=slot.appointment_mode,
            )
            for slot in bundle.slots
        ]

        summary = DoctorScheduleSummary(
            available_slots=sum(1 for s in slot_items if s.slot_status == "Available"),
            booked_slots=sum(1 for s in slot_items if s.slot_status == "Booked"),
            reserved_slots=sum(1 for s in slot_items if s.slot_status == "Reserved"),
            blocked_slots=sum(1 for s in slot_items if s.slot_status == "Blocked"),
            holiday_days=len(bundle.holidays),
            leave_periods=len(bundle.leaves),
        )

        return DoctorScheduleResponse(
            doctor_id=bundle.doctor_id,
            hospital_id=bundle.hospital_id,
            hospital_name=bundle.hospital_name,
            date_from=start_d,
            date_to=end_d,
            settings=DoctorScheduleSettings(
                timezone=bundle.settings.timezone,
                slot_duration_minutes=bundle.settings.slot_duration_minutes,
                buffer_minutes=bundle.settings.buffer_minutes,
            ),
            working_hours=[
                DoctorScheduleWorkingHourItem(
                    working_hour_id=wh.working_hour_id,
                    day_of_week=wh.day_of_week,
                    start_time=wh.start_time,
                    end_time=wh.end_time,
                    is_active=wh.is_active,
                )
                for wh in bundle.working_hours
            ],
            breaks=_derive_breaks(bundle.working_hours),
            holidays=[
                DoctorScheduleHolidayItem(
                    holiday_id=h.holiday_id,
                    holiday_date=h.holiday_date,
                    holiday_name=h.holiday_name,
                    is_active=h.is_active,
                )
                for h in bundle.holidays
            ],
            leaves=[
                DoctorScheduleLeaveItem(
                    leave_id=lv.leave_id,
                    start_date=lv.start_date,
                    end_date=lv.end_date,
                    leave_reason=lv.leave_reason,
                    is_active=lv.is_active,
                    approval_status="Approved",
                )
                for lv in bundle.leaves
            ],
            slots=slot_items,
            summary=summary,
            request_workflow_supported=True,
            request_workflow_message=_REQUEST_WORKFLOW_MESSAGE,
        )

    @staticmethod
    def _to_request_item(record: AvailabilityRequestRecord) -> DoctorAvailabilityRequestItem:
        return DoctorAvailabilityRequestItem(
            request_id=record.request_id,
            doctor_id=record.doctor_id,
            hospital_id=record.hospital_id,
            request_type=record.request_type,
            request_date=record.request_date,
            start_at=record.start_at,
            end_at=record.end_at,
            is_full_day=record.is_full_day,
            reason=record.reason,
            request_status=record.request_status,
            submitted_at=record.submitted_at,
            reviewed_at=record.reviewed_at,
            reviewed_by_name=record.reviewed_by_name,
            admin_comment=record.admin_comment,
            updated_at=record.updated_at,
            blocked_slots_count=record.blocked_slots_count,
            affected_booked_appointments_count=len(record.affected_appointments),
            affected_appointments=[
                DoctorAffectedAppointmentSummary(
                    appointment_id=appt.appointment_id,
                    slot_id=appt.slot_id,
                    slot_date=appt.slot_date,
                    start_time=appt.start_time,
                    end_time=appt.end_time,
                    appointment_mode=appt.appointment_mode,
                    appointment_status=appt.appointment_status,
                )
                for appt in record.affected_appointments
            ],
        )

    def list_my_availability_requests(
        self,
        *,
        context: HospitalContext,
        request_status: AvailabilityRequestStatus | None = None,
        request_type: AvailabilityRequestType | None = None,
    ) -> DoctorAvailabilityRequestListResponse:
        """List authenticated doctor's availability requests in the active hospital."""
        doctor_id = self._require_doctor(context)
        collection = self._repository.list_availability_requests(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            request_status=request_status.value if request_status is not None else None,
            request_type=request_type.value if request_type is not None else None,
        )
        if collection is None:
            raise NotFoundError("Doctor profile was not found in the active hospital.")

        items = [self._to_request_item(row) for row in collection.items]
        summary = DoctorAvailabilityRequestSummary(
            pending_count=sum(
                1 for i in items if i.request_status == AvailabilityRequestStatus.PENDING.value
            ),
            approved_count=sum(
                1 for i in items if i.request_status == AvailabilityRequestStatus.APPROVED.value
            ),
            rejected_count=sum(
                1 for i in items if i.request_status == AvailabilityRequestStatus.REJECTED.value
            ),
            emergency_reported_count=sum(
                1
                for i in items
                if i.request_status == AvailabilityRequestStatus.EMERGENCY_REPORTED.value
            ),
            resolved_count=sum(
                1 for i in items if i.request_status == AvailabilityRequestStatus.RESOLVED.value
            ),
            withdrawn_count=sum(
                1 for i in items if i.request_status == AvailabilityRequestStatus.WITHDRAWN.value
            ),
            total_affected_booked_appointments=sum(
                i.affected_booked_appointments_count
                for i in items
                if i.request_status
                in (
                    AvailabilityRequestStatus.PENDING.value,
                    AvailabilityRequestStatus.APPROVED.value,
                    AvailabilityRequestStatus.EMERGENCY_REPORTED.value,
                )
            ),
        )
        return DoctorAvailabilityRequestListResponse(
            doctor_id=doctor_id,
            hospital_id=context.hospital_id,
            hospital_timezone=collection.hospital_timezone,
            items=items,
            summary=summary,
        )

    def create_my_availability_request(
        self,
        *,
        context: HospitalContext,
        payload: DoctorAvailabilityRequestCreate,
        correlation_id: str | None,
    ) -> DoctorAvailabilityRequestActionResponse:
        """Create a planned/temporary availability request or immediate emergency report."""
        doctor_id = self._require_doctor(context)
        result = self._repository.create_availability_request(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            request_type=payload.request_type,
            request_date=payload.request_date,
            is_full_day=payload.is_full_day,
            start_time=payload.start_time,
            end_time=payload.end_time,
            reason=payload.reason,
            correlation_id=correlation_id,
        )
        if result is None:
            raise NotFoundError("Doctor profile was not found in the active hospital.")

        item = self._to_request_item(result.record)
        if payload.request_type == AvailabilityRequestType.EMERGENCY_UNAVAILABILITY.value:
            msg = (
                f"Emergency unavailability reported. Protected {result.blocked_slots_created} "
                f"available slot(s); {item.affected_booked_appointments_count} booked "
                "appointment(s) flagged for administrator follow-up."
            )
        else:
            msg = (
                f"Availability request #{item.request_id} submitted for administrator review."
            )
        return DoctorAvailabilityRequestActionResponse(
            request=item,
            blocked_slots_created=result.blocked_slots_created,
            preserved_slots_count=result.preserved_slots_count,
            message=msg,
        )

    def withdraw_my_availability_request(
        self,
        *,
        context: HospitalContext,
        request_id: int,
        correlation_id: str | None,
    ) -> DoctorAvailabilityRequestItem:
        """Withdraw an eligible Pending availability request."""
        doctor_id = self._require_doctor(context)
        record = self._repository.withdraw_availability_request(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            request_id=request_id,
            correlation_id=correlation_id,
        )
        if record is None:
            raise NotFoundError(
                f"Availability request #{request_id} was not found in this hospital."
            )
        return self._to_request_item(record)

    def update_my_working_hours(
        self,
        *,
        context: HospitalContext,
        payload: DoctorWorkingHoursUpdateRequest,
        correlation_id: str | None,
    ) -> list[DoctorScheduleWorkingHourItem]:
        """Update recurring weekly working hours for the doctor in the active hospital."""
        doctor_id = self._require_doctor(context)
        records = self._repository.update_working_hours(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            working_hours=[
                WorkingHourInputRecord(
                    day_of_week=item.day_of_week,
                    start_time=item.start_time,
                    end_time=item.end_time,
                    is_active=item.is_active,
                )
                for item in payload.working_hours
            ],
            correlation_id=correlation_id,
        )
        if records is None:
            raise NotFoundError("Doctor roster membership was not found in the active hospital.")
        return [
            DoctorScheduleWorkingHourItem(
                working_hour_id=row.working_hour_id,
                day_of_week=row.day_of_week,
                start_time=row.start_time,
                end_time=row.end_time,
                is_active=row.is_active,
            )
            for row in records
        ]

    def create_my_slot(
        self,
        *,
        context: HospitalContext,
        payload: DoctorSlotCreateRequest,
        correlation_id: str | None,
    ) -> DoctorScheduleSlotItem:
        """Create an individual appointment slot with overlap and conflict checks."""
        doctor_id = self._require_doctor(context)
        record = self._repository.create_slot(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            slot_date=payload.slot_date,
            start_time=payload.start_time,
            end_time=payload.end_time,
            correlation_id=correlation_id,
        )
        if record is None:
            raise NotFoundError("Doctor roster membership was not found in the active hospital.")
        return DoctorScheduleSlotItem(
            slot_id=record.slot_id,
            slot_date=record.start_at.date(),
            start_time=record.start_at.time(),
            end_time=record.end_at.time(),
            start_at=record.start_at,
            end_at=record.end_at,
            slot_status=record.slot_status,
            appointment_mode=record.appointment_mode,
        )

    def update_my_slot_status(
        self,
        *,
        context: HospitalContext,
        slot_id: int,
        payload: DoctorSlotStatusUpdateRequest,
        correlation_id: str | None,
    ) -> DoctorScheduleSlotItem:
        """Toggle an unbooked slot between Available and Blocked."""
        doctor_id = self._require_doctor(context)
        record = self._repository.update_slot_status(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            slot_id=slot_id,
            slot_status=payload.slot_status,
            correlation_id=correlation_id,
        )
        if record is None:
            raise NotFoundError(f"Slot #{slot_id} was not found in this hospital.")
        return DoctorScheduleSlotItem(
            slot_id=record.slot_id,
            slot_date=record.start_at.date(),
            start_time=record.start_at.time(),
            end_time=record.end_at.time(),
            start_at=record.start_at,
            end_at=record.end_at,
            slot_status=record.slot_status,
            appointment_mode=record.appointment_mode,
        )
