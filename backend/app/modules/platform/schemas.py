"""Pydantic schemas for SuperAdmin platform administration endpoints (Stages 1-10)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

HospitalStatusValue = Literal["Pending", "Active", "Suspended", "Inactive"]
AccountStatusValue = Literal["Active", "Disabled", "Pending"]
SortDirection = Literal["asc", "desc"]


def _clean_text(value: str, label: str) -> str:
    cleaned = " ".join(value.strip().split())
    if not cleaned:
        raise ValueError(f"{label} must not be blank.")
    return cleaned


class TimeSeriesPoint(BaseModel):
    label: str
    count: int


class StatusBreakdownItem(BaseModel):
    status: str
    count: int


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


class PlatformHospitalSummary(BaseModel):
    hospital_id: int
    hospital_code: str
    hospital_name: str
    registration_number: str
    hospital_status: str
    created_at: datetime
    updated_at: datetime


class PlatformDashboardResponse(BaseModel):
    total_hospitals: int
    active_hospitals: int
    pending_hospitals: int
    inactive_hospitals: int
    suspended_hospitals: int
    total_users: int
    active_users: int
    super_admin_count: int
    hospital_admin_count: int
    active_hospital_memberships: int
    total_doctors: int
    total_patients: int
    global_specializations_count: int
    recent_audit_events_count: int
    hospital_status_distribution: list[StatusBreakdownItem]
    hospital_growth: list[TimeSeriesPoint]
    user_registrations: list[TimeSeriesPoint]
    recent_hospitals: list[PlatformHospitalSummary]
    recent_audit_events: list[AuditLogItem]
    recent_security_events: list[AuditLogItem]


class PlatformHospitalDepartmentItem(BaseModel):
    department_id: int
    department_name: str
    description: str | None
    is_active: bool


class PlatformHospitalSpecializationItem(BaseModel):
    specialization_id: int
    specialization_name: str
    is_active: bool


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


class PlatformHospitalDetailResponse(PlatformHospitalSummary):
    active_admin_count: int
    department_count: int
    specialization_count: int
    doctor_count: int
    configuration_summary: dict[str, str]
    administrators: list[PlatformHospitalAdminMembershipItem]
    departments: list[PlatformHospitalDepartmentItem]
    specializations: list[PlatformHospitalSpecializationItem]
    audit_history: list[AuditLogItem]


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
        return _clean_text(value, "Hospital code").upper().replace(" ", "_")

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
    identity_linked: bool
    is_active: bool
    roles: list[str]
    created_at: datetime


class PlatformUserDetailResponse(PlatformUserSummary):
    memberships: list[PlatformHospitalAdminMembershipItem]
    audit_history: list[AuditLogItem]


class PlatformUserListResponse(BaseModel):
    items: list[PlatformUserSummary]
    total: int
    page: int
    page_size: int
    total_pages: int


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


class PlatformSpecializationItem(BaseModel):
    specialization_id: int
    specialization_name: str
    is_active: bool
    hospital_count: int = 0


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


class RoleCatalogItem(BaseModel):
    role_id: int
    role_name: str
    description: str
    user_count: int
    permissions: list[str]


class PlatformRolesResponse(BaseModel):
    roles: list[RoleCatalogItem]
    recent_role_events: list[AuditLogItem]


class PlatformReportsResponse(BaseModel):
    generated_at_utc: datetime
    hospital_status_breakdown: list[StatusBreakdownItem]
    role_distribution: list[StatusBreakdownItem]
    onboarding_funnel: list[StatusBreakdownItem]
    hospital_registrations: list[TimeSeriesPoint]
    user_registrations: list[TimeSeriesPoint]
    recent_hospitals: list[PlatformHospitalSummary]
    recent_memberships: list[PlatformHospitalAdminMembershipItem]


class PlatformSettingsResponse(BaseModel):
    app_name: str
    app_version: str
    environment: str
    auth_mode: str
    db_auth_mode: str
    db_rls_enabled: bool
    mfa_required_for_admin_and_doctor: bool
    email_delivery_configured: bool
    self_assign_superadmin_allowed: bool


class PlatformNotificationItem(BaseModel):
    notification_id: str
    category: Literal["hospital", "onboarding", "security", "audit"]
    severity: Literal["info", "warning", "critical"]
    title: str
    description: str
    occurred_at: datetime
    target_path: str


class PlatformNotificationsResponse(BaseModel):
    items: list[PlatformNotificationItem]
    total: int


class PlatformSystemHealthResponse(BaseModel):
    api_status: Literal["ok", "degraded"]
    database_status: Literal["connected", "unavailable"]
    database_latency_ms: float | None
    app_version: str
    environment: str
    auth_mode: str
    db_rls_enabled: bool
    email_delivery_status: Literal["not_configured", "configured"]
    checked_at_utc: datetime
