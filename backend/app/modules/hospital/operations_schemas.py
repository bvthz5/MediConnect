"""Pydantic v2 schemas for HospitalAdmin-scoped operational APIs (/api/v1/hospital/*)."""

from __future__ import annotations

import re
from datetime import date, datetime, time
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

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
    completed_appointments: int = 0
    cancelled_appointments: int = 0
    pending_appointments: int = 0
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
    membership_id: int | None = None
    invitation_status: InvitationStatusValue | None = None
    delivery_status: InvitationDeliveryStatusValue | None = None
    delivery_detail: str | None = None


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
    send_invitation: bool = False
    auth_method: Literal["entra_b2b", "local_password"] = "entra_b2b"
    auth_methods: list[Literal["local_password", "google_oauth", "entra_b2b"]] | None = None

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
    auth_method: Literal["entra_b2b", "local_password"] = "entra_b2b"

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


class HospitalAvailabilityRequestAffectedAppointmentItem(BaseModel):
    appointment_id: int
    patient_id: int
    patient_name: str
    medical_record_number: str | None = None
    slot_id: int
    slot_date: date
    start_time: time
    end_time: time
    appointment_mode: str
    appointment_status: str


class HospitalAvailabilityRequestWaitingListItem(BaseModel):
    waiting_list_id: int
    patient_id: int
    patient_name: str
    medical_record_number: str | None = None
    preferred_date: date
    entry_status: str
    queue_position: int
    created_at: datetime


class HospitalAvailabilityRequestItem(BaseModel):
    request_id: int
    doctor_id: int
    doctor_name: str
    registration_no: str
    hospital_id: int
    request_type: str
    request_date: date
    start_at: datetime
    end_at: datetime
    is_full_day: bool
    reason: str
    request_status: str
    submitted_at: datetime
    reviewed_by_user_id: int | None = None
    reviewed_by_name: str | None = None
    reviewed_at: datetime | None = None
    admin_comment: str | None = None
    updated_at: datetime
    blocked_slots_count: int = 0
    affected_booked_appointments_count: int = 0
    affected_waiting_list_count: int = 0


class HospitalAvailabilityRequestSummary(BaseModel):
    pending_count: int = 0
    emergency_reported_count: int = 0
    approved_count: int = 0
    rejected_count: int = 0
    resolved_count: int = 0
    withdrawn_count: int = 0


class HospitalAvailabilityRequestListResponse(BaseModel):
    hospital_timezone: str
    items: list[HospitalAvailabilityRequestItem] = Field(default_factory=list)
    summary: HospitalAvailabilityRequestSummary


class HospitalAvailabilityRequestImpactResponse(BaseModel):
    request: HospitalAvailabilityRequestItem
    affected_appointments: list[HospitalAvailabilityRequestAffectedAppointmentItem] = Field(
        default_factory=list
    )
    affected_waiting_list: list[HospitalAvailabilityRequestWaitingListItem] = Field(
        default_factory=list
    )
    alternative_slots: list[HospitalRescheduleSlotItem] = Field(default_factory=list)


class HospitalAvailabilityRequestReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject", "resolve"]
    admin_comment: str | None = Field(default=None, max_length=500)
    block_overlapping_slots: bool | None = None

    @field_validator("admin_comment")
    @classmethod
    def normalize_comment(cls, value: str | None) -> str | None:
        return _clean_optional(value)

    @model_validator(mode="after")
    def validate_reject_reason(self) -> HospitalAvailabilityRequestReviewRequest:
        if self.decision == "reject" and not self.admin_comment:
            raise ValueError("Administrator comment is required when rejecting a request.")
        return self


class HospitalAvailabilityRequestReviewResponse(BaseModel):
    request: HospitalAvailabilityRequestItem
    blocked_slots_created: int = 0
    preserved_slots_count: int = 0
    affected_booked_appointments_count: int = 0
    affected_waiting_list_count: int = 0
    message: str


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


# ---------------------------------------------------------------------------
# Hospital Profile & Location (HospitalAdmin-scoped)
# ---------------------------------------------------------------------------

_EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")
_PHONE_RE = re.compile(r"^\+?[0-9][0-9\-\s()]{5,18}[0-9]$")
_HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
_TIME_HHMM_RE = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")
_AVAILABLE_TIMEZONES = available_timezones()

WaitingListStatusValue = Literal["Waiting", "Notified", "Fulfilled", "Cancelled"]


class HospitalProfileResponse(BaseModel):
    hospital_id: int
    hospital_code: str
    hospital_name: str
    registration_number: str
    hospital_status: str
    hospital_type: str | None = None
    description: str | None = None
    logo_url: str | None = None
    email: str | None = None
    phone: str | None = None
    website: str | None = None
    emergency_phone: str | None = None
    emergency_email: str | None = None
    line1: str | None = None
    line2: str | None = None
    city: str | None = None
    district: str | None = None
    state: str | None = None
    country: str | None = None
    postal_code: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    timezone: str | None = None
    last_updated_at: datetime | None = None


class HospitalProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hospital_name: str = Field(min_length=2, max_length=150)
    registration_number: str = Field(min_length=2, max_length=80)
    hospital_type: str | None = Field(default=None, max_length=60)
    description: str | None = Field(default=None, max_length=500)
    logo_url: str | None = Field(default=None, max_length=500)
    email: str = Field(min_length=5, max_length=254)
    phone: str = Field(min_length=7, max_length=20)
    website: str | None = Field(default=None, max_length=250)
    emergency_phone: str | None = Field(default=None, max_length=20)
    emergency_email: str | None = Field(default=None, max_length=254)
    line1: str = Field(min_length=2, max_length=250)
    line2: str | None = Field(default=None, max_length=250)
    city: str = Field(min_length=2, max_length=100)
    district: str | None = Field(default=None, max_length=100)
    state: str = Field(min_length=2, max_length=100)
    country: str = Field(min_length=2, max_length=100)
    postal_code: str = Field(min_length=2, max_length=20)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    timezone: str = Field(default="UTC", min_length=2, max_length=64)

    @field_validator(
        "hospital_name", "registration_number", "line1", "city", "state", "country", "postal_code"
    )
    @classmethod
    def norm_required_str(cls, value: str) -> str:
        return _clean_required(value, "Field")

    @field_validator("hospital_type", "description", "line2", "district")
    @classmethod
    def norm_optional_str(cls, value: str | None) -> str | None:
        return _clean_optional(value)

    @field_validator("email")
    @classmethod
    def norm_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Enter a valid official email address.")
        return cleaned

    @field_validator("emergency_email")
    @classmethod
    def norm_emergency_email(cls, value: str | None) -> str | None:
        cleaned = _clean_optional(value)
        if cleaned is None:
            return None
        lowered = cleaned.lower()
        if not _EMAIL_RE.match(lowered):
            raise ValueError("Enter a valid emergency email address.")
        return lowered

    @field_validator("phone")
    @classmethod
    def norm_phone(cls, value: str) -> str:
        cleaned = _clean_required(value, "Phone")
        if not _PHONE_RE.match(cleaned):
            raise ValueError("Enter a valid primary contact phone number.")
        return cleaned

    @field_validator("emergency_phone")
    @classmethod
    def norm_emergency_phone(cls, value: str | None) -> str | None:
        cleaned = _clean_optional(value)
        if cleaned is None:
            return None
        if not _PHONE_RE.match(cleaned):
            raise ValueError("Enter a valid emergency phone number.")
        return cleaned

    @field_validator("website", "logo_url")
    @classmethod
    def norm_url(cls, value: str | None) -> str | None:
        cleaned = _clean_optional(value)
        if cleaned is None:
            return None
        if cleaned.startswith("/api/v1/hospital/public/"):
            return cleaned
        if not (cleaned.startswith("https://") or cleaned.startswith("http://")):
            raise ValueError("URL must start with https:// or http://.")
        return cleaned

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        cleaned = value.strip()
        if cleaned == "UTC":
            return cleaned
        if _AVAILABLE_TIMEZONES:
            if cleaned not in _AVAILABLE_TIMEZONES:
                raise ValueError("Select a valid IANA timezone (e.g. UTC, Asia/Kolkata).")
            return cleaned
        try:
            ZoneInfo(cleaned)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            if "/" not in cleaned:
                raise ValueError("Select a valid IANA timezone (e.g. UTC, Asia/Kolkata).") from exc
        return cleaned

    @model_validator(mode="after")
    def validate_coordinates_pair(self) -> HospitalProfileUpdateRequest:
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Provide both latitude and longitude together, or leave both empty.")
        return self


# ---------------------------------------------------------------------------
# Extended Hospital Configuration Preferences
# ---------------------------------------------------------------------------


class HospitalPreferencesResponse(BaseModel):
    timezone: str = "UTC"
    locale: str = "en-US"
    date_format: str = "YYYY-MM-DD"
    opening_time: str = "08:00"
    closing_time: str = "20:00"
    working_days: list[str] = Field(default_factory=lambda: ["Mon", "Tue", "Wed", "Thu", "Fri"])
    default_slot_minutes: int = 30
    max_advance_days: int = 30
    cancellation_window_hours: int = 24
    allow_online_booking: bool = True
    allow_waiting_list: bool = True
    buffer_minutes: int = 0
    reminder_24h_enabled: bool = True
    reminder_1h_enabled: bool = True
    waiting_list_alerts_enabled: bool = True
    session_idle_minutes: int = 30
    primary_color: str = "#06272E"
    accent_color: str = "#0D9488"
    last_updated_at: datetime | None = None


class HospitalPreferencesUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timezone: str = Field(default="UTC", min_length=2, max_length=64)
    locale: str = Field(default="en-US", min_length=2, max_length=20)
    date_format: Literal["YYYY-MM-DD", "DD/MM/YYYY", "MM/DD/YYYY"] = "YYYY-MM-DD"
    opening_time: str = Field(default="08:00", max_length=10)
    closing_time: str = Field(default="20:00", max_length=10)
    working_days: list[Literal["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]] = Field(
        min_length=1, max_length=7
    )
    default_slot_minutes: int = Field(default=30, ge=10, le=120)
    max_advance_days: int = Field(default=30, ge=1, le=365)
    cancellation_window_hours: int = Field(default=24, ge=0, le=168)
    allow_online_booking: bool = True
    allow_waiting_list: bool = True
    buffer_minutes: int = Field(default=0, ge=0, le=60)
    reminder_24h_enabled: bool = True
    reminder_1h_enabled: bool = True
    waiting_list_alerts_enabled: bool = True
    session_idle_minutes: int = Field(default=30, ge=5, le=240)
    primary_color: str = Field(default="#06272E", max_length=20)
    accent_color: str = Field(default="#0D9488", max_length=20)

    @field_validator("timezone")
    @classmethod
    def check_tz(cls, value: str) -> str:
        cleaned = value.strip()
        if cleaned == "UTC":
            return cleaned
        if _AVAILABLE_TIMEZONES:
            if cleaned not in _AVAILABLE_TIMEZONES:
                raise ValueError("Select a valid IANA timezone.")
            return cleaned
        try:
            ZoneInfo(cleaned)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            if "/" not in cleaned:
                raise ValueError("Select a valid IANA timezone.") from exc
        return cleaned

    @field_validator("opening_time", "closing_time")
    @classmethod
    def check_hhmm(cls, value: str) -> str:
        cleaned = value.strip()
        if not _TIME_HHMM_RE.match(cleaned):
            raise ValueError("Time must be in 24-hour HH:MM format.")
        return cleaned

    @field_validator("primary_color", "accent_color")
    @classmethod
    def check_hex(cls, value: str) -> str:
        cleaned = value.strip()
        if not _HEX_COLOR_RE.match(cleaned):
            raise ValueError("Color must be a 6-digit hex code (e.g. #0D9488).")
        return cleaned

    @model_validator(mode="after")
    def check_hours(self) -> HospitalPreferencesUpdateRequest:
        if self.closing_time <= self.opening_time:
            raise ValueError("Closing time must be after opening time.")
        return self


# ---------------------------------------------------------------------------
# Waiting List Management
# ---------------------------------------------------------------------------


class HospitalWaitingListItem(BaseModel):
    waiting_list_id: int
    patient_id: int
    patient_name: str
    medical_record_number: str | None = None
    doctor_id: int
    doctor_name: str
    preferred_date: date
    entry_status: str
    created_at: datetime


class HospitalWaitingListResponse(BaseModel):
    items: list[HospitalWaitingListItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class HospitalWaitingListCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    patient_id: int = Field(ge=1)
    doctor_id: int = Field(ge=1)
    preferred_date: date


class HospitalWaitingListUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entry_status: WaitingListStatusValue


class HospitalWaitingListPromoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slot_id: int = Field(ge=1)
    appointment_mode: Literal["InPerson", "Online"] = "InPerson"
    reason: str | None = Field(default=None, max_length=250)


# ---------------------------------------------------------------------------
# Appointment Rescheduling
# ---------------------------------------------------------------------------


class HospitalAppointmentRescheduleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    new_slot_id: int = Field(ge=1)
    reason: str | None = Field(default=None, max_length=250)


class HospitalRescheduleSlotItem(BaseModel):
    slot_id: int
    doctor_id: int
    doctor_name: str
    slot_date: date
    start_time: time
    end_time: time
    slot_status: str


class HospitalRescheduleSlotListResponse(BaseModel):
    items: list[HospitalRescheduleSlotItem]


# ---------------------------------------------------------------------------
# Hospital Name Change Request Governance
# ---------------------------------------------------------------------------

NameChangeRequestStatusValue = Literal[
    "Draft", "Pending", "UnderReview", "Approved", "Rejected", "Cancelled"
]


class HospitalNameChangeRequestItem(BaseModel):
    request_id: int
    hospital_id: int
    hospital_code: str
    requested_by_user_id: int
    requested_by_name: str
    requested_by_email: str
    current_hospital_name: str
    proposed_hospital_name: str
    reason: str
    supporting_document_ref: str | None = None
    request_status: NameChangeRequestStatusValue | str
    reviewed_by_user_id: int | None = None
    reviewed_by_name: str | None = None
    decision_reason: str | None = None
    reviewed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class HospitalNameChangeRequestListResponse(BaseModel):
    items: list[HospitalNameChangeRequestItem]
    total: int


class HospitalNameChangeRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    proposed_hospital_name: str = Field(min_length=2, max_length=150)
    reason: str = Field(min_length=10, max_length=500)
    supporting_document_ref: str | None = Field(default=None, max_length=500)
    save_as_draft: bool = False

    @field_validator("proposed_hospital_name")
    @classmethod
    def norm_name(cls, value: str) -> str:
        return _clean_required(value, "Proposed hospital name")

    @field_validator("reason")
    @classmethod
    def norm_reason(cls, value: str) -> str:
        return _clean_required(value, "Reason for change")

    @field_validator("supporting_document_ref")
    @classmethod
    def norm_doc(cls, value: str | None) -> str | None:
        return _clean_optional(value)
