"""Pydantic v2 schemas for HospitalAdmin-scoped operational APIs (/api/v1/hospital/*)."""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.platform.schemas import (
    AuditLogItem,
    InvitationDeliveryStatusValue,
    InvitationStatusValue,
)

HospitalStaffRoleValue = Literal["HospitalAdmin", "Doctor"]
HospitalDoctorStatusValue = Literal["Pending", "Active", "Inactive"]
AppointmentOperationalStatusValue = Literal["Booked", "Completed", "Cancelled", "NoShow"]
AppointmentModeValue = Literal["InPerson", "Online"]
SortDirection = Literal["asc", "desc"]


def _clean_required(value: str, field_label: str) -> str:
    cleaned = " ".join(value.strip().split())
    if not cleaned:
        raise ValueError(f"{field_label} is required.")
    return cleaned


def _clean_optional(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(value.strip().split())
    return cleaned or None


# ---------------------------------------------------------------------------
# Hospital Operations Overview & Notifications
# ---------------------------------------------------------------------------


class HospitalUpcomingAppointmentItem(BaseModel):
    appointment_id: int
    slot_id: int
    slot_date: date
    start_time: time
    end_time: time
    doctor_id: int
    doctor_name: str
    department_name: str | None = None
    patient_id: int
    patient_name: str
    medical_record_number: str | None = None
    appointment_mode: str
    appointment_status: str
    created_at: datetime


class HospitalDoctorAvailabilityItem(BaseModel):
    doctor_id: int
    full_name: str
    doctor_status: str
    is_online_enabled: bool
    department_names: list[str] = Field(default_factory=list)
    working_days_count: int = 0
    on_leave_today: bool = False
    available_slots_7d: int = 0


class HospitalPendingTaskItem(BaseModel):
    task_id: str
    category: Literal["configuration", "staff", "doctors", "schedules"]
    severity: Literal["info", "warning", "critical"]
    title: str
    description: str
    target_path: str
    count: int = 1


class HospitalOperationsOverviewResponse(BaseModel):
    hospital_id: int
    hospital_code: str
    hospital_name: str
    registered_patients: int = 0
    pending_staff_invitations: int = 0
    available_doctors_today: int = 0
    doctors_with_schedules: int = 0
    upcoming_holidays_count: int = 0
    active_leaves_count: int = 0
    configuration_complete: bool = False
    upcoming_appointments: list[HospitalUpcomingAppointmentItem] = Field(default_factory=list)
    doctor_availability: list[HospitalDoctorAvailabilityItem] = Field(default_factory=list)
    recent_activity: list[AuditLogItem] = Field(default_factory=list)
    pending_tasks: list[HospitalPendingTaskItem] = Field(default_factory=list)
    generated_at_utc: datetime


class HospitalNotificationItem(BaseModel):
    notification_id: str
    category: Literal["staff", "doctors", "schedules", "configuration", "audit"]
    severity: Literal["info", "warning", "critical"]
    title: str
    description: str
    occurred_at: datetime
    target_path: str


class HospitalNotificationsResponse(BaseModel):
    items: list[HospitalNotificationItem]
    total: int


# ---------------------------------------------------------------------------
# Hospital Doctors
# ---------------------------------------------------------------------------


class HospitalDoctorDepartmentRef(BaseModel):
    department_id: int
    department_name: str
    is_active: bool


class HospitalDoctorSpecializationRef(BaseModel):
    specialization_id: int
    specialization_name: str
    is_active: bool


class HospitalDoctorSummary(BaseModel):
    doctor_id: int
    user_id: int
    hospital_doctor_id: int
    first_name: str
    last_name: str
    full_name: str
    professional_registration_no: str
    profile_summary: str | None = None
    email: str | None = None
    account_status: str
    identity_linked: bool
    doctor_status: str
    is_online_enabled: bool
    joined_at: datetime
    departments: list[HospitalDoctorDepartmentRef] = Field(default_factory=list)
    specializations: list[HospitalDoctorSpecializationRef] = Field(default_factory=list)
    working_hours_count: int = 0
    upcoming_appointments_count: int = 0


class HospitalDoctorWorkingHourItem(BaseModel):
    working_hour_id: int
    doctor_id: int
    doctor_name: str
    day_of_week: int
    start_time: time
    end_time: time
    is_active: bool


class HospitalDoctorLeaveItem(BaseModel):
    leave_id: int
    doctor_id: int
    doctor_name: str
    start_date: date
    end_date: date
    leave_reason: str | None = None
    is_active: bool


class HospitalDoctorDetailResponse(HospitalDoctorSummary):
    working_hours: list[HospitalDoctorWorkingHourItem] = Field(default_factory=list)
    leaves: list[HospitalDoctorLeaveItem] = Field(default_factory=list)
    total_slots: int = 0
    available_slots: int = 0
    reserved_slots: int = 0
    booked_appointments: int = 0
    completed_appointments: int = 0


class HospitalDoctorListResponse(BaseModel):
    items: list[HospitalDoctorSummary]
    total: int
    page: int
    page_size: int
    total_pages: int


class HospitalDoctorCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    professional_registration_no: str = Field(min_length=2, max_length=80)
    email: str = Field(
        min_length=5,
        max_length=254,
        validation_alias=AliasChoices("email", "work_email"),
    )
    profile_summary: str | None = Field(default=None, max_length=1000)
    is_online_enabled: bool = False
    doctor_status: HospitalDoctorStatusValue = "Pending"
    department_ids: list[int] = Field(default_factory=list)
    specialization_ids: list[int] = Field(default_factory=list)

    @field_validator("first_name", "last_name", "professional_registration_no")
    @classmethod
    def normalize_required(cls, value: str) -> str:
        return _clean_required(value, "Field")

    @field_validator("profile_summary")
    @classmethod
    def normalize_summary(cls, value: str | None) -> str | None:
        return _clean_optional(value)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@", 1)[-1]:
            raise ValueError("Enter a valid email address.")
        return cleaned


class HospitalDoctorUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    professional_registration_no: str | None = Field(default=None, min_length=2, max_length=80)
    profile_summary: str | None = Field(default=None, max_length=1000)
    is_online_enabled: bool | None = None
    doctor_status: HospitalDoctorStatusValue | None = None

    @field_validator("first_name", "last_name", "professional_registration_no")
    @classmethod
    def normalize_opt_req(cls, value: str | None) -> str | None:
        return None if value is None else _clean_required(value, "Field")

    @field_validator("profile_summary")
    @classmethod
    def normalize_opt_summary(cls, value: str | None) -> str | None:
        return _clean_optional(value)

    @model_validator(mode="after")
    def require_any_field(self) -> HospitalDoctorUpdateRequest:
        if not self.model_fields_set:
            raise ValueError("At least one doctor field must be provided.")
        return self


class HospitalDoctorStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doctor_status: HospitalDoctorStatusValue


class HospitalDoctorDepartmentsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    department_ids: list[int] = Field(default_factory=list)


class HospitalDoctorSpecializationsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    specialization_ids: list[int] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Hospital Staff & Access (HospitalAdmin + Doctor scoped to this hospital)
# ---------------------------------------------------------------------------


class HospitalStaffMemberItem(BaseModel):
    membership_id: int
    user_id: int
    email: str
    display_name: str
    role_name: str
    account_status: str
    invitation_status: InvitationStatusValue
    delivery_status: InvitationDeliveryStatusValue = "not_configured"
    delivery_detail: str | None = None
    graph_invitation_id: str | None = None
    expires_at: datetime | None = None
    send_count: int = 0
    last_sent_at: datetime | None = None
    identity_linked: bool
    is_active: bool
    created_at: datetime


class HospitalStaffListResponse(BaseModel):
    items: list[HospitalStaffMemberItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class HospitalStaffInviteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=2, max_length=150)
    email: str = Field(
        min_length=5,
        max_length=254,
        validation_alias=AliasChoices("email", "work_email"),
    )
    role_name: HospitalStaffRoleValue = "HospitalAdmin"

    @field_validator("full_name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return _clean_required(value, "Full name")

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@", 1)[-1]:
            raise ValueError("Enter a valid email address.")
        return cleaned


class HospitalStaffInviteResponse(BaseModel):
    member: HospitalStaffMemberItem
    invitation_status: InvitationStatusValue
    email_delivery_status: InvitationDeliveryStatusValue
    email_delivery_note: str


# ---------------------------------------------------------------------------
# Doctor Schedules (Working Hours, Leaves, Holidays, Slots)
# ---------------------------------------------------------------------------


class WorkingHourCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doctor_id: int = Field(ge=1)
    day_of_week: int = Field(ge=1, le=7)
    start_time: time
    end_time: time
    is_active: bool = True

    @model_validator(mode="after")
    def validate_time_range(self) -> WorkingHourCreateRequest:
        if self.end_time <= self.start_time:
            raise ValueError("End time must be after start time.")
        return self


class WorkingHourUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    day_of_week: int | None = Field(default=None, ge=1, le=7)
    start_time: time | None = None
    end_time: time | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def validate_fields(self) -> WorkingHourUpdateRequest:
        if not self.model_fields_set:
            raise ValueError("At least one working-hour field must be provided.")
        if (
            self.start_time is not None
            and self.end_time is not None
            and self.end_time <= self.start_time
        ):
            raise ValueError("End time must be after start time.")
        return self


class DoctorLeaveCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doctor_id: int = Field(ge=1)
    start_date: date
    end_date: date
    leave_reason: str | None = Field(default=None, max_length=200)

    @field_validator("leave_reason")
    @classmethod
    def normalize_reason(cls, value: str | None) -> str | None:
        return _clean_optional(value)

    @model_validator(mode="after")
    def validate_date_range(self) -> DoctorLeaveCreateRequest:
        if self.end_date < self.start_date:
            raise ValueError("End date must be on or after start date.")
        return self


class HospitalHolidayItem(BaseModel):
    holiday_id: int
    holiday_date: date
    holiday_name: str
    is_active: bool


class HospitalHolidayCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    holiday_date: date
    holiday_name: str = Field(min_length=2, max_length=120)

    @field_validator("holiday_name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return _clean_required(value, "Holiday name")


class AppointmentSlotItem(BaseModel):
    slot_id: int
    doctor_id: int
    doctor_name: str
    slot_date: date
    start_time: time
    end_time: time
    slot_status: str


class SlotGenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doctor_id: int = Field(ge=1)
    start_date: date
    end_date: date
    slot_duration_minutes: int = Field(default=30, ge=10, le=120)

    @model_validator(mode="after")
    def validate_span(self) -> SlotGenerateRequest:
        if self.end_date < self.start_date:
            raise ValueError("End date must be on or after start date.")
        if (self.end_date - self.start_date).days > 60:
            raise ValueError("Slot generation window cannot exceed 60 days per request.")
        return self


class SlotGenerateResponse(BaseModel):
    doctor_id: int
    created_count: int
    skipped_count: int


class HospitalScheduleBundleResponse(BaseModel):
    working_hours: list[HospitalDoctorWorkingHourItem]
    leaves: list[HospitalDoctorLeaveItem]
    holidays: list[HospitalHolidayItem]
    slots: list[AppointmentSlotItem]


# ---------------------------------------------------------------------------
# Appointments (Hospital-scoped operational view; zero clinical PHI)
# ---------------------------------------------------------------------------


class HospitalAppointmentListResponse(BaseModel):
    items: list[HospitalUpcomingAppointmentItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class HospitalAppointmentDetailResponse(HospitalUpcomingAppointmentItem):
    doctor_registration_no: str
    patient_email: str | None = None
    updated_at: datetime


class HospitalAppointmentStatusUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    appointment_status: Literal["Completed", "Cancelled", "NoShow"]
    reason: str | None = Field(default=None, max_length=250)


# ---------------------------------------------------------------------------
# Patients (Hospital-scoped directory — strictly protecting restricted PII/PHI)
# ---------------------------------------------------------------------------


class HospitalPatientSummary(BaseModel):
    """Non-PHI operational summary (excludes national_id, phone, clinical notes, prescriptions)."""

    patient_id: int
    hospital_patient_id: int
    medical_record_number: str | None = None
    first_name: str
    last_name: str
    full_name: str
    email: str | None = None
    date_of_birth: date | None = None
    is_active: bool
    enrolled_at: datetime
    appointment_count: int = 0
    upcoming_appointments_count: int = 0


class HospitalPatientConsentFlag(BaseModel):
    consent_type: str
    is_granted: bool
    policy_version: str
    updated_at: datetime


class HospitalPatientDetailResponse(HospitalPatientSummary):
    """Hospital-scoped operational profile; restricted PHI/PII is intentionally omitted."""

    restricted_clinical_phi_redacted: bool = True
    consents: list[HospitalPatientConsentFlag] = Field(default_factory=list)
    recent_appointments: list[HospitalUpcomingAppointmentItem] = Field(default_factory=list)


class HospitalPatientListResponse(BaseModel):
    items: list[HospitalPatientSummary]
    total: int
    page: int
    page_size: int
    total_pages: int


class HospitalPatientUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    medical_record_number: str | None = Field(default=None, max_length=60)
    is_active: bool | None = None

    @field_validator("medical_record_number")
    @classmethod
    def normalize_mrn(cls, value: str | None) -> str | None:
        return _clean_optional(value)

    @model_validator(mode="after")
    def require_any_field(self) -> HospitalPatientUpdateRequest:
        if not self.model_fields_set:
            raise ValueError("Provide medical_record_number or is_active.")
        return self


# ---------------------------------------------------------------------------
# Hospital Operational Reports & Analytics
# ---------------------------------------------------------------------------


class StatusCountBucket(BaseModel):
    label: str
    count: int = 0


class DailyVolumePoint(BaseModel):
    date_label: str
    booked: int = 0
    completed: int = 0
    cancelled: int = 0
    no_show: int = 0


class DepartmentPerformanceRow(BaseModel):
    department_id: int
    department_name: str
    is_active: bool
    doctor_count: int = 0
    booked_appointments: int = 0
    completed_appointments: int = 0
    cancelled_appointments: int = 0


class DoctorUtilizationRow(BaseModel):
    doctor_id: int
    doctor_name: str
    doctor_status: str
    total_slots: int = 0
    reserved_slots: int = 0
    available_slots: int = 0
    utilization_pct: float = 0.0
    completed_appointments: int = 0
    no_show_appointments: int = 0


class HospitalReportsResponse(BaseModel):
    hospital_id: int
    hospital_code: str
    hospital_name: str
    days: int
    total_appointments: int = 0
    completed_appointments: int = 0
    cancelled_appointments: int = 0
    no_show_appointments: int = 0
    completion_rate_pct: float = 0.0
    no_show_rate_pct: float = 0.0
    slot_utilization_pct: float = 0.0
    registered_patients: int = 0
    active_doctors: int = 0
    status_distribution: list[StatusCountBucket] = Field(default_factory=list)
    mode_distribution: list[StatusCountBucket] = Field(default_factory=list)
    daily_volume: list[DailyVolumePoint] = Field(default_factory=list)
    department_performance: list[DepartmentPerformanceRow] = Field(default_factory=list)
    doctor_utilization: list[DoctorUtilizationRow] = Field(default_factory=list)
    generated_at_utc: datetime
