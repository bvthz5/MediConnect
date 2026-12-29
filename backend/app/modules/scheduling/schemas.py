"""Pydantic v2 response schemas for the authenticated Doctor self-service schedule API."""

from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

AvailabilityRequestTypeValue = Literal[
    "PlannedUnavailability",
    "EmergencyUnavailability",
    "TemporaryScheduleChange",
]

AvailabilityRequestStatusValue = Literal[
    "Pending",
    "Approved",
    "Rejected",
    "EmergencyReported",
    "Resolved",
    "Withdrawn",
]


class DoctorScheduleSettings(BaseModel):
    """Hospital-configured scheduling defaults governing doctor slots."""

    timezone: str = "UTC"
    slot_duration_minutes: int = 30
    buffer_minutes: int = 0


class DoctorScheduleWorkingHourItem(BaseModel):
    """Hospital-configured recurring weekday working interval for the doctor."""

    working_hour_id: int
    day_of_week: int
    start_time: time
    end_time: time
    is_active: bool


class DoctorScheduleBreakItem(BaseModel):
    """Break window derived from gaps between active working intervals on the same day."""

    day_of_week: int
    start_time: time
    end_time: time


class DoctorScheduleHolidayItem(BaseModel):
    """Active hospital closing day within the queried schedule window."""

    holiday_id: int
    holiday_date: date
    holiday_name: str
    is_active: bool


class DoctorScheduleLeaveItem(BaseModel):
    """Doctor leave record configured for the active hospital."""

    leave_id: int
    start_date: date
    end_date: date
    leave_reason: str | None = None
    is_active: bool
    approval_status: str = "Approved"


class DoctorScheduleSlotItem(BaseModel):
    """Doctor appointment slot without exposing any patient identity or clinical PHI."""

    slot_id: int
    slot_date: date
    start_time: time
    end_time: time
    start_at: datetime
    end_at: datetime
    slot_status: str
    appointment_mode: str | None = None


class DoctorScheduleSummary(BaseModel):
    """Aggregate counters for the requested schedule window."""

    available_slots: int = 0
    booked_slots: int = 0
    reserved_slots: int = 0
    blocked_slots: int = 0
    holiday_days: int = 0
    leave_periods: int = 0


class DoctorScheduleResponse(BaseModel):
    """Hospital-scoped daily/weekly/monthly schedule payload for the authenticated doctor."""

    doctor_id: int
    hospital_id: int
    hospital_name: str
    date_from: date
    date_to: date
    settings: DoctorScheduleSettings
    working_hours: list[DoctorScheduleWorkingHourItem] = Field(default_factory=list)
    breaks: list[DoctorScheduleBreakItem] = Field(default_factory=list)
    holidays: list[DoctorScheduleHolidayItem] = Field(default_factory=list)
    leaves: list[DoctorScheduleLeaveItem] = Field(default_factory=list)
    slots: list[DoctorScheduleSlotItem] = Field(default_factory=list)
    summary: DoctorScheduleSummary
    request_workflow_supported: bool = False
    request_workflow_message: str


class DoctorAvailabilityRequestCreate(BaseModel):
    """Doctor request payload for planned unavailability, emergency report, or temporary change."""

    model_config = ConfigDict(extra="forbid")

    request_type: AvailabilityRequestTypeValue
    request_date: date
    is_full_day: bool = False
    start_time: time | None = None
    end_time: time | None = None
    reason: str = Field(min_length=5, max_length=500)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 5:
            raise ValueError("Reason must be at least 5 characters.")
        return cleaned

    @model_validator(mode="after")
    def validate_time_window(self) -> "DoctorAvailabilityRequestCreate":
        if not self.is_full_day:
            if self.start_time is None or self.end_time is None:
                raise ValueError(
                    "Start time and end time are required unless reporting a full-day period."
                )
            if self.end_time <= self.start_time:
                raise ValueError("End time must be after start time.")
        return self


class DoctorAffectedAppointmentSummary(BaseModel):
    """Non-PHI summary of a Booked appointment impacted by a doctor's unavailability."""

    appointment_id: int
    slot_id: int
    slot_date: date
    start_time: time
    end_time: time
    appointment_mode: str
    appointment_status: str


class DoctorAvailabilityRequestItem(BaseModel):
    """One availability/unavailability request submitted by the authenticated doctor."""

    request_id: int
    doctor_id: int
    hospital_id: int
    request_type: AvailabilityRequestTypeValue | str
    request_date: date
    start_at: datetime
    end_at: datetime
    is_full_day: bool
    reason: str
    request_status: AvailabilityRequestStatusValue | str
    submitted_at: datetime
    reviewed_at: datetime | None = None
    reviewed_by_name: str | None = None
    admin_comment: str | None = None
    updated_at: datetime
    blocked_slots_count: int = 0
    affected_booked_appointments_count: int = 0
    affected_appointments: list[DoctorAffectedAppointmentSummary] = Field(default_factory=list)


class DoctorAvailabilityRequestSummary(BaseModel):
    """Aggregate status counters for a doctor's availability requests."""

    pending_count: int = 0
    approved_count: int = 0
    rejected_count: int = 0
    emergency_reported_count: int = 0
    resolved_count: int = 0
    withdrawn_count: int = 0
    total_affected_booked_appointments: int = 0


class DoctorAvailabilityRequestListResponse(BaseModel):
    """Hospital-scoped list of availability requests for the authenticated doctor."""

    doctor_id: int
    hospital_id: int
    hospital_timezone: str
    items: list[DoctorAvailabilityRequestItem] = Field(default_factory=list)
    summary: DoctorAvailabilityRequestSummary


class DoctorAvailabilityRequestActionResponse(BaseModel):
    """Response returned after submitting or modifying a doctor availability request."""

    request: DoctorAvailabilityRequestItem
    blocked_slots_created: int = 0
    preserved_slots_count: int = 0
    message: str


_WEEKDAY_NAMES = {
    1: "Monday",
    2: "Tuesday",
    3: "Wednesday",
    4: "Thursday",
    5: "Friday",
    6: "Saturday",
    7: "Sunday",
}


class DoctorWorkingHourInput(BaseModel):
    """Single recurring weekday working interval submitted by the doctor."""

    model_config = ConfigDict(extra="forbid")

    day_of_week: int = Field(ge=1, le=7)
    start_time: time
    end_time: time
    is_active: bool = True

    @model_validator(mode="after")
    def validate_time_range(self) -> "DoctorWorkingHourInput":
        if self.end_time <= self.start_time:
            raise ValueError("Working hour end_time must be after start_time.")
        return self


class DoctorWorkingHoursUpdateRequest(BaseModel):
    """Replace the doctor's recurring weekly working hours for the active hospital."""

    model_config = ConfigDict(extra="forbid")

    working_hours: list[DoctorWorkingHourInput] = Field(max_length=35)

    @model_validator(mode="after")
    def validate_no_overlaps(self) -> "DoctorWorkingHoursUpdateRequest":
        by_day: dict[int, list[DoctorWorkingHourInput]] = {}
        for item in self.working_hours:
            if not item.is_active:
                continue
            by_day.setdefault(item.day_of_week, []).append(item)

        for day, intervals in by_day.items():
            ordered = sorted(intervals, key=lambda x: (x.start_time, x.end_time))
            for idx in range(1, len(ordered)):
                prev = ordered[idx - 1]
                curr = ordered[idx]
                if curr.start_time < prev.end_time:
                    day_name = _WEEKDAY_NAMES.get(day, f"Day {day}")
                    prev_range = (
                        f"{prev.start_time.strftime('%H:%M')}-{prev.end_time.strftime('%H:%M')}"
                    )
                    curr_range = (
                        f"{curr.start_time.strftime('%H:%M')}-{curr.end_time.strftime('%H:%M')}"
                    )
                    raise ValueError(
                        f"Working hours on {day_name} overlap between "
                        f"{prev_range} and {curr_range}."
                    )
        return self


class DoctorSlotCreateRequest(BaseModel):
    """Create an individual bookable appointment slot for the active hospital."""

    model_config = ConfigDict(extra="forbid")

    slot_date: date
    start_time: time
    end_time: time

    @model_validator(mode="after")
    def validate_time_range(self) -> "DoctorSlotCreateRequest":
        if self.end_time <= self.start_time:
            raise ValueError("Slot end_time must be after start_time.")
        return self


class DoctorSlotStatusUpdateRequest(BaseModel):
    """Toggle an individual slot between Available and Blocked."""

    model_config = ConfigDict(extra="forbid")

    slot_status: Literal["Available", "Blocked"]
