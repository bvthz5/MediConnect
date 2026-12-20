"""Pydantic schemas for SuperAdmin Clinical Directory administration."""

from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.platform.schemas import AuditLogItem, SortDirection

DoctorStatusValue = Literal["Pending", "Active", "Inactive"]


def _clean_required(value: str, label: str) -> str:
    cleaned = " ".join(value.strip().split())
    if not cleaned:
        raise ValueError(f"{label} must not be blank.")
    return cleaned


def _clean_optional(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(value.strip().split())
    return cleaned or None


# ---------------------------------------------------------------------------
# Departments
# ---------------------------------------------------------------------------


class PlatformDepartmentItem(BaseModel):
    department_id: int
    hospital_id: int
    hospital_code: str
    hospital_name: str
    department_name: str
    description: str | None = None
    is_active: bool
    doctor_count: int = 0
    active_doctor_count: int = 0


class PlatformDepartmentListResponse(BaseModel):
    items: list[PlatformDepartmentItem]
    total: int
    page: int
    page_size: int
    total_pages: int
    active_count: int = 0
    inactive_count: int = 0


class PlatformDepartmentAssignedDoctorItem(BaseModel):
    doctor_id: int
    user_id: int
    first_name: str
    last_name: str
    display_name: str
    email: str
    professional_registration_no: str
    doctor_status: str
    hospital_doctor_status: str
    account_status: str
    is_online_enabled: bool
    specializations: list[str] = Field(default_factory=list)


class PlatformDepartmentDetailResponse(PlatformDepartmentItem):
    assigned_doctors: list[PlatformDepartmentAssignedDoctorItem] = Field(default_factory=list)
    can_delete: bool = False
    delete_block_reason: str | None = None
    department_head_supported: bool = False
    department_code_supported: bool = False
    audit_history: list[AuditLogItem] = Field(default_factory=list)


class PlatformDepartmentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hospital_id: int = Field(ge=1)
    department_name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=300)

    @field_validator("department_name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return _clean_required(value, "Department name")

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str | None) -> str | None:
        return _clean_optional(value)


class PlatformDepartmentUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    department_name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=300)

    @field_validator("department_name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        return None if value is None else _clean_required(value, "Department name")

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str | None) -> str | None:
        return _clean_optional(value)

    @model_validator(mode="after")
    def require_any_field(self) -> "PlatformDepartmentUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one department field must be provided.")
        return self


# ---------------------------------------------------------------------------
# Doctors
# ---------------------------------------------------------------------------


class PlatformDoctorAffiliationItem(BaseModel):
    hospital_doctor_id: int
    hospital_id: int
    hospital_code: str
    hospital_name: str
    doctor_status: str
    is_online_enabled: bool
    membership_active: bool
    joined_at: datetime


class PlatformDoctorDepartmentAssignmentItem(BaseModel):
    department_id: int
    department_name: str
    hospital_id: int
    hospital_code: str
    hospital_name: str
    is_active: bool


class PlatformDoctorSpecializationAssignmentItem(BaseModel):
    specialization_id: int
    specialization_name: str
    is_active: bool


class PlatformDoctorWorkingHourItem(BaseModel):
    working_hour_id: int
    hospital_id: int
    hospital_name: str
    day_of_week: int
    start_time: time
    end_time: time
    is_active: bool


class PlatformDoctorLeaveItem(BaseModel):
    leave_id: int
    hospital_id: int
    hospital_name: str
    start_date: date
    end_date: date
    leave_reason: str | None = None
    is_active: bool


class PlatformDoctorScheduleSummary(BaseModel):
    total_slots: int = 0
    available_slots: int = 0
    reserved_slots: int = 0
    blocked_slots: int = 0
    booked_appointments: int = 0
    completed_appointments: int = 0
    cancelled_appointments: int = 0


class PlatformDoctorSummary(BaseModel):
    doctor_id: int
    user_id: int
    first_name: str
    last_name: str
    display_name: str
    email: str
    identity_provider: str
    external_subject_id: str
    identity_linked: bool
    account_status: str
    professional_registration_no: str
    profile_summary: str | None = None
    is_online_enabled: bool
    doctor_status: str
    activated_at: datetime | None = None
    created_at: datetime
    affiliations: list[PlatformDoctorAffiliationItem] = Field(default_factory=list)
    departments: list[PlatformDoctorDepartmentAssignmentItem] = Field(default_factory=list)
    specializations: list[PlatformDoctorSpecializationAssignmentItem] = Field(default_factory=list)


class PlatformDoctorDetailResponse(PlatformDoctorSummary):
    working_hours: list[PlatformDoctorWorkingHourItem] = Field(default_factory=list)
    leaves: list[PlatformDoctorLeaveItem] = Field(default_factory=list)
    schedule_summary: PlatformDoctorScheduleSummary = Field(
        default_factory=PlatformDoctorScheduleSummary
    )
    audit_history: list[AuditLogItem] = Field(default_factory=list)


class PlatformDoctorListResponse(BaseModel):
    items: list[PlatformDoctorSummary]
    total: int
    page: int
    page_size: int
    total_pages: int
    active_count: int = 0
    pending_count: int = 0
    inactive_count: int = 0


class PlatformDoctorCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    professional_registration_no: str = Field(min_length=2, max_length=80)
    profile_summary: str | None = Field(default=None, max_length=1000)
    is_online_enabled: bool = False
    doctor_status: DoctorStatusValue = "Pending"
    existing_user_id: int | None = Field(default=None, ge=1)
    work_email: str | None = Field(default=None, min_length=5, max_length=254)
    external_subject_id: str | None = Field(default=None, max_length=200)
    hospital_id: int | None = Field(default=None, ge=1)
    department_ids: list[int] = Field(default_factory=list)
    specialization_ids: list[int] = Field(default_factory=list)

    @field_validator("first_name", "last_name", "professional_registration_no")
    @classmethod
    def normalize_required(cls, value: str) -> str:
        return _clean_required(value, "Field")

    @field_validator("profile_summary", "external_subject_id")
    @classmethod
    def normalize_opt(cls, value: str | None) -> str | None:
        return _clean_optional(value)

    @field_validator("work_email")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if not cleaned:
            return None
        if "@" not in cleaned or "." not in cleaned.split("@", 1)[-1]:
            raise ValueError("Enter a valid work email address.")
        return cleaned

    @model_validator(mode="after")
    def validate_identity_source(self) -> "PlatformDoctorCreateRequest":
        if self.existing_user_id is None and not self.work_email:
            raise ValueError("Either existing_user_id or work_email is required.")
        if self.department_ids and self.hospital_id is None:
            raise ValueError("hospital_id is required when assigning departments.")
        return self


class PlatformDoctorUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    professional_registration_no: str | None = Field(default=None, min_length=2, max_length=80)
    profile_summary: str | None = Field(default=None, max_length=1000)
    is_online_enabled: bool | None = None

    @field_validator("first_name", "last_name", "professional_registration_no")
    @classmethod
    def normalize_required(cls, value: str | None) -> str | None:
        return None if value is None else _clean_required(value, "Field")

    @field_validator("profile_summary")
    @classmethod
    def normalize_summary(cls, value: str | None) -> str | None:
        return _clean_optional(value)

    @model_validator(mode="after")
    def require_any_field(self) -> "PlatformDoctorUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one doctor profile field must be provided.")
        return self


class PlatformDoctorAffiliationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hospital_id: int = Field(ge=1)
    doctor_status: DoctorStatusValue = "Active"
    is_online_enabled: bool = False


class PlatformDoctorAffiliationUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doctor_status: DoctorStatusValue | None = None
    is_online_enabled: bool | None = None
    membership_active: bool | None = None

    @model_validator(mode="after")
    def require_any_field(self) -> "PlatformDoctorAffiliationUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one affiliation field must be provided.")
        return self


class PlatformDoctorDepartmentsReplaceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    department_ids: list[int] = Field(default_factory=list)


class PlatformDoctorSpecializationsReplaceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    specialization_ids: list[int] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Hospital Specialization Adoption
# ---------------------------------------------------------------------------


class PlatformHospitalSpecializationAdoptionItem(BaseModel):
    specialization_id: int
    specialization_name: str
    global_is_active: bool
    adopted: bool
    hospital_is_active: bool
    hospital_doctor_count: int = 0


class PlatformHospitalSpecializationAdoptionResponse(BaseModel):
    hospital_id: int
    hospital_code: str
    hospital_name: str
    items: list[PlatformHospitalSpecializationAdoptionItem]
    adopted_count: int
    active_count: int


class PlatformHospitalSpecializationToggleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool


DoctorSortField = Literal["last_name", "first_name", "doctor_status", "created_at", "doctor_id"]
DepartmentSortField = Literal["department_name", "is_active", "department_id", "hospital_name"]

__all__ = [
    "DepartmentSortField",
    "DoctorSortField",
    "DoctorStatusValue",
    "PlatformDepartmentAssignedDoctorItem",
    "PlatformDepartmentCreateRequest",
    "PlatformDepartmentDetailResponse",
    "PlatformDepartmentItem",
    "PlatformDepartmentListResponse",
    "PlatformDepartmentUpdateRequest",
    "PlatformDoctorAffiliationCreateRequest",
    "PlatformDoctorAffiliationItem",
    "PlatformDoctorAffiliationUpdateRequest",
    "PlatformDoctorCreateRequest",
    "PlatformDoctorDepartmentAssignmentItem",
    "PlatformDoctorDepartmentsReplaceRequest",
    "PlatformDoctorDetailResponse",
    "PlatformDoctorLeaveItem",
    "PlatformDoctorListResponse",
    "PlatformDoctorScheduleSummary",
    "PlatformDoctorSpecializationAssignmentItem",
    "PlatformDoctorSpecializationsReplaceRequest",
    "PlatformDoctorSummary",
    "PlatformDoctorUpdateRequest",
    "PlatformDoctorWorkingHourItem",
    "PlatformHospitalSpecializationAdoptionItem",
    "PlatformHospitalSpecializationAdoptionResponse",
    "PlatformHospitalSpecializationToggleRequest",
    "SortDirection",
]
