"""Pydantic schemas for SuperAdmin platform administration and audit-log endpoints."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

HospitalStatusValue = Literal["Pending", "Active", "Suspended", "Inactive"]


def _clean_text(value: str, label: str) -> str:
    cleaned = " ".join(value.strip().split())
    if not cleaned:
        raise ValueError(f"{label} must not be blank.")
    return cleaned


class PlatformDashboardResponse(BaseModel):
    total_hospitals: int
    active_hospitals: int
    pending_hospitals: int
    inactive_hospitals: int
    total_users: int
    active_users: int
    hospital_admin_count: int
    active_hospital_memberships: int
    global_specializations_count: int
    recent_audit_events_count: int


class PlatformHospitalSummary(BaseModel):
    hospital_id: int
    hospital_code: str
    hospital_name: str
    registration_number: str
    hospital_status: str
    created_at: datetime
    updated_at: datetime


class PlatformHospitalDetailResponse(PlatformHospitalSummary):
    active_admin_count: int
    department_count: int
    specialization_count: int


class PlatformHospitalListResponse(BaseModel):
    items: list[PlatformHospitalSummary]
    total: int
    page: int
    page_size: int
    total_pages: int


class PlatformHospitalCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hospital_code: str = Field(min_length=2, max_length=40)
    hospital_name: str = Field(min_length=2, max_length=150)
    registration_number: str = Field(min_length=2, max_length=80)
    hospital_status: HospitalStatusValue = "Active"

    @field_validator("hospital_code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        cleaned = _clean_text(value, "Hospital code").upper().replace(" ", "_")
        return cleaned

    @field_validator("hospital_name", "registration_number")
    @classmethod
    def normalize_fields(cls, value: str) -> str:
        return _clean_text(value, "Field")


class PlatformHospitalUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hospital_name: str | None = Field(default=None, min_length=2, max_length=150)
    registration_number: str | None = Field(default=None, min_length=2, max_length=80)
    hospital_status: HospitalStatusValue | None = None

    @field_validator("hospital_name", "registration_number")
    @classmethod
    def normalize_fields(cls, value: str | None) -> str | None:
        return None if value is None else _clean_text(value, "Field")

    @model_validator(mode="after")
    def require_any_field(self) -> "PlatformHospitalUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one hospital field must be provided.")
        return self


class PlatformUserSummary(BaseModel):
    user_id: int
    email: str
    display_name: str
    identity_provider: str
    account_status: str
    is_active: bool
    roles: list[str]
    created_at: datetime


class PlatformUserListResponse(BaseModel):
    items: list[PlatformUserSummary]
    total: int
    page: int
    page_size: int
    total_pages: int


class PlatformHospitalAdminMembershipItem(BaseModel):
    membership_id: int
    hospital_id: int
    hospital_code: str
    hospital_name: str
    user_id: int
    email: str
    display_name: str
    account_status: str
    invitation_status: Literal["PendingInvitation", "Active", "Suspended"]
    identity_linked: bool
    is_active: bool
    created_at: datetime


class PlatformHospitalAdminInviteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hospital_id: int = Field(ge=1)
    full_name: str = Field(min_length=2, max_length=150)
    work_email: str = Field(min_length=5, max_length=254)
    external_subject_id: str | None = Field(default=None, max_length=200)

    @field_validator("full_name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return _clean_text(value, "Full name")

    @field_validator("work_email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@", 1)[-1]:
            raise ValueError("Enter a valid work email address.")
        return cleaned


class PlatformHospitalAdminInviteResponse(BaseModel):
    membership: PlatformHospitalAdminMembershipItem
    invitation_status: Literal["PendingInvitation", "Active"]
    email_delivery_status: Literal["not_configured"]
    email_delivery_note: str


class PlatformLinkAdminIdentityRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    external_subject_id: str = Field(min_length=6, max_length=200)

    @field_validator("external_subject_id")
    @classmethod
    def normalize_oid(cls, value: str) -> str:
        return _clean_text(value, "Entra Object ID")


class PlatformHospitalAdminListResponse(BaseModel):
    items: list[PlatformHospitalAdminMembershipItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class PlatformAssignHospitalAdminRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hospital_id: int = Field(ge=1)
    user_id: int = Field(ge=1)


class PlatformSpecializationItem(BaseModel):
    specialization_id: int
    specialization_name: str
    is_active: bool


class PlatformSpecializationListResponse(BaseModel):
    items: list[PlatformSpecializationItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class PlatformSpecializationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    specialization_name: str = Field(min_length=2, max_length=100)

    @field_validator("specialization_name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return _clean_text(value, "Specialization name")


class PlatformSpecializationUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    specialization_name: str | None = Field(default=None, min_length=2, max_length=100)
    is_active: bool | None = None

    @field_validator("specialization_name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        return None if value is None else _clean_text(value, "Specialization name")

    @model_validator(mode="after")
    def require_any_field(self) -> "PlatformSpecializationUpdateRequest":
        if not self.model_fields_set:
            raise ValueError("At least one specialization field must be provided.")
        return self


class AuditLogItem(BaseModel):
    audit_event_id: int
    actor_user_id: int | None
    event_type: str
    entity_name: str
    entity_id: str | None
    event_summary: str
    occurred_at: datetime
    hospital_id: int | None


class AuditLogListResponse(BaseModel):
    items: list[AuditLogItem]
    total: int
    page: int
    page_size: int
    total_pages: int
