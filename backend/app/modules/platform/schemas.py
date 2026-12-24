"""Pydantic schemas for SuperAdmin platform governance endpoints."""

from datetime import datetime
from typing import Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator, model_validator

HospitalStatusValue = Literal["Pending", "Active", "Suspended", "Inactive"]
AccountStatusValue = Literal["Active", "Disabled", "Pending"]
RoleNameValue = Literal["SuperAdmin", "HospitalAdmin", "Doctor", "Patient"]
AuditOutcomeValue = Literal["Success", "Denied", "Failure"]
HealthStateValue = Literal["healthy", "degraded", "unavailable", "not_configured"]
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
    actor_display_name: str | None = None
    actor_email: str | None = None
    event_type: str
    entity_name: str
    entity_id: str | None
    event_summary: str
    occurred_at: datetime
    hospital_id: int | None
    hospital_code: str | None = None
    hospital_name: str | None = None
    correlation_id: str | None = None
    outcome: AuditOutcomeValue = "Success"


class AuditLogListResponse(BaseModel):
    items: list[AuditLogItem]
    total: int
    page: int
    page_size: int
    total_pages: int
    available_event_types: list[str] = Field(default_factory=list)
    available_entity_names: list[str] = Field(default_factory=list)


class PlatformHospitalSummary(BaseModel):
    hospital_id: int
    hospital_code: str
    hospital_name: str
    registration_number: str
    hospital_status: str
    created_at: datetime
    updated_at: datetime
    active_admin_count: int = 0
    department_count: int = 0
    doctor_count: int = 0
    specialization_count: int = 0


class PlatformHealthSnapshot(BaseModel):
    overall_status: Literal["healthy", "degraded", "unavailable"]
    api_status: Literal["healthy", "degraded"]
    database_status: Literal["healthy", "unavailable"]
    database_latency_ms: float | None = None
    auth_mode: str
    mfa_enforced: bool = True
    db_rls_enabled: bool = False
    email_delivery_status: Literal["configured", "not_configured"] = "not_configured"
    checked_at_utc: datetime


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
    pending_admin_invitations: int = 0
    total_doctors: int
    active_doctors: int = 0
    total_departments: int = 0
    active_departments: int = 0
    total_patients: int
    global_specializations_count: int
    recent_audit_events_count: int
    hospital_status_distribution: list[StatusBreakdownItem]
    hospital_growth: list[TimeSeriesPoint]
    user_registrations: list[TimeSeriesPoint]
    recent_hospitals: list[PlatformHospitalSummary]
    recent_audit_events: list[AuditLogItem]
    recent_security_events: list[AuditLogItem]
    operational_health: PlatformHealthSnapshot | None = None


class PlatformHospitalDepartmentItem(BaseModel):
    department_id: int
    department_name: str
    description: str | None
    is_active: bool
    doctor_count: int = 0


class PlatformHospitalSpecializationItem(BaseModel):
    specialization_id: int
    specialization_name: str
    is_active: bool
    global_is_active: bool = True


class PlatformHospitalDoctorItem(BaseModel):
    doctor_id: int
    user_id: int
    first_name: str
    last_name: str
    display_name: str
    email: str
    professional_registration_no: str
    doctor_status: str
    global_doctor_status: str
    account_status: str
    is_online_enabled: bool
    membership_active: bool
    joined_at: datetime
    departments: list[str] = Field(default_factory=list)
    specializations: list[str] = Field(default_factory=list)


class PlatformHospitalConfigurationItem(BaseModel):
    config_key: str
    config_value: str
    description: str | None = None
    updated_at: datetime | None = None


class PlatformHospitalOperationalStats(BaseModel):
    active_admins: int = 0
    pending_admins: int = 0
    active_departments: int = 0
    inactive_departments: int = 0
    active_doctors: int = 0
    pending_doctors: int = 0
    inactive_doctors: int = 0
    active_specializations: int = 0
    enrolled_patients: int = 0
    total_appointments: int = 0
    upcoming_appointments: int = 0
    available_slots: int = 0
    reserved_slots: int = 0


class PlatformHospitalDependencySummary(BaseModel):
    can_delete: bool = False
    departments: int = 0
    doctors: int = 0
    memberships: int = 0
    patients: int = 0
    appointments: int = 0
    pending_invitations: int = 0
    audit_events: int = 0
    reason: str | None = None


InvitationRecordStatusValue = Literal[
    "Pending", "Accepted", "Expired", "Revoked", "Failed"
]
InvitationStatusValue = Literal[
    "PendingInvitation",
    "Active",
    "Suspended",
    "Deprovisioned",
    "Expired",
    "Revoked",
    "Failed",
]
InvitationDeliveryStatusValue = Literal[
    "not_configured",
    "graph_request_accepted",
    "invitation_created",
    "invitation_redeemed",
    "account_provisioned",
    "membership_active",
    "delivery_failed",
    "local_activation_sent",
    "local_activation_pending",
]
InvitationLifecycleStageValue = Literal[
    "Created",
    "Delivery Pending",
    "Invitation Sent",
    "Delivery Failed",
    "Invitation Redeemed",
    "Identity Verified",
    "Membership Active",
    "Suspended",
    "Deprovisioned",
    "Expired",
    "Revoked",
]


EntraInvitationStateValue = Literal[
    "NotSubmitted",
    "SubmissionFailed",
    "Submitted",
    "Redeemed",
    "Revoked",
    "Expired",
]
EmailDeliveryStateValue = Literal[
    "NotSent",
    "NotConfigured",
    "Pending",
    "Sent",
    "Failed",
    "GraphNative",
]
RedemptionStateValue = Literal[
    "NotApplicable",
    "Pending",
    "Redeemed",
    "Expired",
    "Revoked",
]


class PlatformHospitalAdminMembershipItem(BaseModel):
    membership_id: int
    invitation_id: int | None = None
    hospital_id: int
    hospital_code: str
    hospital_name: str
    role_name: str = "HospitalAdmin"
    user_id: int
    email: str
    display_name: str
    account_status: str
    invitation_status: InvitationStatusValue
    invitation_record_status: InvitationRecordStatusValue | None = None
    membership_status: Literal["Active", "Inactive"] = "Inactive"
    entra_identity_status: Literal["Verified", "PendingVerification"] = "PendingVerification"
    entra_invitation_status: EntraInvitationStateValue = "NotSubmitted"
    email_delivery_state: EmailDeliveryStateValue = "NotSent"
    redemption_status: RedemptionStateValue = "NotApplicable"
    lifecycle_stage: InvitationLifecycleStageValue = "Created"
    delivery_status: InvitationDeliveryStatusValue = "not_configured"
    delivery_detail: str | None = None
    failure_guidance: str | None = None
    graph_invitation_id: str | None = None
    graph_request_id: str | None = None
    graph_correlation_id: str | None = None
    graph_error_code: str | None = None
    tenant_invitations_blocked: bool = False
    email_provider: str | None = None
    email_provider_message_id: str | None = None
    email_delivery_detail: str | None = None
    can_resubmit_entra: bool = False
    can_resend_branded_email: bool = False
    invited_user_entra_oid_masked: str | None = None
    graph_redemption_status: str | None = None
    redirect_url: str | None = None
    expires_at: datetime | None = None
    send_count: int = 0
    last_sent_at: datetime | None = None
    redeemed_at: datetime | None = None
    revoked_at: datetime | None = None
    identity_linked: bool
    is_active: bool
    created_at: datetime


class PlatformHospitalDetailResponse(PlatformHospitalSummary):
    configuration_summary: dict[str, str]
    configuration_items: list[PlatformHospitalConfigurationItem] = Field(default_factory=list)
    administrators: list[PlatformHospitalAdminMembershipItem]
    departments: list[PlatformHospitalDepartmentItem]
    doctors: list[PlatformHospitalDoctorItem] = Field(default_factory=list)
    specializations: list[PlatformHospitalSpecializationItem]
    operational_stats: PlatformHospitalOperationalStats = Field(
        default_factory=PlatformHospitalOperationalStats
    )
    dependencies: PlatformHospitalDependencySummary = Field(
        default_factory=PlatformHospitalDependencySummary
    )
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


class PlatformUserHospitalMembershipItem(BaseModel):
    membership_id: int
    hospital_id: int
    hospital_code: str
    hospital_name: str
    hospital_status: str
    role_name: str
    is_active: bool
    created_at: datetime


class PlatformUserSummary(BaseModel):
    user_id: int
    email: str
    display_name: str
    identity_provider: str
    external_subject_id: str = ""
    account_status: str
    identity_linked: bool
    is_active: bool
    roles: list[str]
    hospital_count: int = 0
    primary_membership_id: int | None = None
    primary_membership_role: str | None = None
    has_doctor_profile: bool = False
    has_patient_profile: bool = False
    last_activity_at: datetime | None = None
    created_at: datetime
    entra_cleanup_status: str | None = None
    entra_cleanup_detail: str | None = None


class PlatformUserDetailResponse(PlatformUserSummary):
    doctor_id: int | None = None
    patient_id: int | None = None
    last_sign_in_supported: bool = False
    memberships: list[PlatformHospitalAdminMembershipItem]
    all_memberships: list[PlatformUserHospitalMembershipItem] = Field(default_factory=list)
    audit_history: list[AuditLogItem]


class PlatformUserListResponse(BaseModel):
    items: list[PlatformUserSummary]
    total: int
    page: int
    page_size: int
    total_pages: int


class PlatformUserActionReasonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=250)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.strip().split())
        return cleaned or None


class PlatformUserDeprovisionRequest(BaseModel):
    """Explicit controlled soft-deprovisioning payload (requires confirmation and reason)."""

    model_config = ConfigDict(extra="forbid")

    confirm: bool = Field(
        description="Must be explicitly true to confirm controlled soft-deprovisioning."
    )
    reason: str = Field(min_length=3, max_length=250)
    delete_from_entra: bool = False

    @field_validator("confirm")
    @classmethod
    def require_confirmation(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Explicit confirmation (confirm=true) is required to deprovision.")
        return value

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        return _clean_text(value, "Deprovisioning reason")


class PlatformPendingInvitationDeleteRequest(BaseModel):
    """Permanent removal of a never-redeemed pending invitation and membership."""

    model_config = ConfigDict(extra="forbid")

    confirm: bool = Field(
        description="Must be explicitly true to confirm deleting the pending invitation."
    )
    reason: str = Field(min_length=3, max_length=250)
    delete_from_entra: bool = False

    @field_validator("confirm")
    @classmethod
    def require_confirmation(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Explicit confirmation (confirm=true) is required.")
        return value

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        return _clean_text(value, "Deletion reason")


class PlatformPendingInvitationDeleteResponse(BaseModel):
    deleted: bool
    membership_id: int
    hospital_id: int
    user_id: int
    user_deleted: bool
    invitations_deleted: int
    entra_cleanup_status: str
    entra_cleanup_detail: str | None = None
    entra_http_status: int | None = None


class PlatformPendingAccountDeleteResponse(BaseModel):
    deleted: bool
    user_id: int
    user_deleted: bool
    doctor_deleted: bool
    invitations_deleted: int
    memberships_deleted: int
    entra_cleanup_status: str
    entra_cleanup_detail: str | None = None
    entra_http_status: int | None = None


class PlatformEntraUserStatusResponse(BaseModel):
    user_id: int
    entra_oid_masked: str | None = None
    status: str
    account_enabled: bool | None = None
    http_status: int | None = None
    required_permission: str | None = None
    detail: str | None = None


class PlatformHospitalStatusActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=250)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.strip().split())
        return cleaned or None


class PlatformUserRestoreRequest(BaseModel):
    """Explicit restoration payload for a deprovisioned or suspended user."""

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=250)
    membership_ids: list[int] = Field(
        default_factory=list,
        description=(
            "Explicit list of eligible HospitalMembership IDs to restore. "
            "No memberships are automatically restored unless explicitly listed."
        ),
    )

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        return _clean_text(value, "Restoration reason")

    @field_validator("membership_ids")
    @classmethod
    def deduplicate_membership_ids(cls, value: list[int]) -> list[int]:
        deduped: list[int] = []
        seen: set[int] = set()
        for mid in value:
            if mid < 1:
                raise ValueError("Each membership_id must be a positive integer.")
            if mid not in seen:
                seen.add(mid)
                deduped.append(mid)
        return deduped


class PlatformUserRoleAssignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role_name: RoleNameValue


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
    work_email: str = Field(
        min_length=5,
        max_length=254,
        validation_alias=AliasChoices("email", "work_email"),
    )
    phone_number: str | None = Field(default=None, max_length=32)
    auth_method: Literal["local_password_google", "microsoft_graph_b2b"] = (
        "local_password_google"
    )

    @field_validator("full_name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return _clean_text(value, "Full name")

    @field_validator("work_email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        from app.core.email_validation import validate_email_address

        return validate_email_address(value, block_non_routable=False)


class PlatformHospitalAdminInviteResponse(BaseModel):
    membership: PlatformHospitalAdminMembershipItem
    invitation_status: InvitationStatusValue
    lifecycle_stage: InvitationLifecycleStageValue = "Created"
    email_delivery_status: InvitationDeliveryStatusValue
    email_delivery_note: str
    graph_http_status: int | None = None


class PlatformLinkAdminIdentityRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    external_subject_id: str = Field(min_length=6, max_length=200)

    @field_validator("external_subject_id")
    @classmethod
    def normalize_oid(cls, value: str) -> str:
        return _clean_text(value, "Entra Object ID")


class PlatformSpecializationHospitalUsage(BaseModel):
    hospital_id: int
    hospital_code: str
    hospital_name: str
    is_active: bool


class PlatformSpecializationItem(BaseModel):
    specialization_id: int
    specialization_name: str
    description: str | None = None
    source_type: Literal["Global", "HospitalLocal"] = "Global"
    hospital_id: int | None = None
    hospital_code: str | None = None
    hospital_name: str | None = None
    is_active: bool
    hospital_count: int = 0
    active_hospital_count: int = 0
    doctor_count: int = 0
    hospitals: list[PlatformSpecializationHospitalUsage] = Field(default_factory=list)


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
    scope: Literal["Platform", "Hospital", "Self-Service"] = "Hospital"
    identity_provider: str = "Microsoft Entra ID (Workforce)"
    mfa_required: bool = True
    portal: str = "Admin Portal"
    restrictions: str = ""


class PlatformRoleAssignmentItem(BaseModel):
    user_id: int
    display_name: str
    email: str
    identity_provider: str
    account_status: str
    roles: list[str]
    hospital_scopes: list[str] = Field(default_factory=list)
    is_current_user: bool = False


class PlatformRolesResponse(BaseModel):
    roles: list[RoleCatalogItem]
    role_assignments: list[PlatformRoleAssignmentItem] = Field(default_factory=list)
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


class SchemaVerificationStatus(BaseModel):
    status: HealthStateValue
    schemas_verified: bool
    tables_verified: bool
    procedures_verified: bool
    roles_verified: bool
    detail: str | None = None


class AuthProviderHealth(BaseModel):
    status: HealthStateValue
    auth_mode: str
    staff_entra_configured: bool
    patient_entra_configured: bool
    mfa_required_for_workforce: bool = True
    self_assign_superadmin_allowed: bool = False
    detail: str | None = None


class ServiceHealthItem(BaseModel):
    name: str
    category: Literal["core", "messaging", "integration", "background"]
    status: HealthStateValue
    detail: str


class SafeEnvironmentInfo(BaseModel):
    app_name: str
    app_version: str
    environment: str
    db_auth_mode: str
    db_rls_enabled: bool
    default_hospital_timezone: str
    registered_modules_count: int
    registered_modules: list[str] = Field(default_factory=list)


class PlatformSystemHealthResponse(BaseModel):
    overall_status: Literal["healthy", "degraded", "unavailable"] = "healthy"
    api_status: Literal["ok", "degraded"]
    database_status: Literal["connected", "unavailable"]
    database_latency_ms: float | None
    alembic_revision: str | None = None
    alembic_head: str | None = None
    migration_status: HealthStateValue = "not_configured"
    schema_verification: SchemaVerificationStatus | None = None
    auth_provider: AuthProviderHealth | None = None
    email_delivery_status: Literal["not_configured", "configured"]
    services: list[ServiceHealthItem] = Field(default_factory=list)
    safe_environment: SafeEnvironmentInfo | None = None
    app_version: str
    environment: str
    auth_mode: str
    db_rls_enabled: bool
    checked_at_utc: datetime


# ---------------------------------------------------------------------------
# Hospital Name Change Request Governance (SuperAdmin)
# ---------------------------------------------------------------------------


class PlatformNameChangeRequestItem(BaseModel):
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
    request_status: str
    reviewed_by_user_id: int | None = None
    reviewed_by_name: str | None = None
    decision_reason: str | None = None
    reviewed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class PlatformNameChangeRequestListResponse(BaseModel):
    items: list[PlatformNameChangeRequestItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class NameChangeDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision_reason: str = Field(min_length=5, max_length=500)

    @field_validator("decision_reason")
    @classmethod
    def normalize_decision_reason(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if len(cleaned) < 5:
            raise ValueError("Decision reason must be at least 5 characters.")
        return cleaned


# ---------------------------------------------------------------------------
# Branded Email Delivery, Separate Email Retry & Template Preview (SuperAdmin)
# ---------------------------------------------------------------------------

EmailTemplateKeyValue = Literal[
    "hospital_admin_invitation",
    "doctor_invitation",
    "doctor_local_activation",
    "password_reset",
    "password_changed",
    "welcome",
    "invitation_reminder",
    "account_suspended",
    "account_activated",
    "invitation_revoked",
]


class PlatformInvitationEmailResendResponse(BaseModel):
    membership: PlatformHospitalAdminMembershipItem
    email_sent: bool
    email_provider: str
    email_delivery_state: EmailDeliveryStateValue
    provider_message_id: str | None = None
    detail: str


class PlatformInvitationRedemptionCheckResponse(BaseModel):
    membership: PlatformHospitalAdminMembershipItem
    directory_status: str
    redemption_status: RedemptionStateValue
    entra_oid_masked: str | None = None
    detail: str


class PlatformEmailTemplateCatalogItem(BaseModel):
    template_key: EmailTemplateKeyValue
    label: str
    eyebrow: str


class PlatformEmailProviderStatusResponse(BaseModel):
    provider: str
    configured: bool
    branded_html_enabled: bool
    sender_name: str
    sender_address: str | None = None
    connection_status: Literal["connected", "configured", "not_configured", "error"]
    detail: str
    available_templates: list[PlatformEmailTemplateCatalogItem] = Field(default_factory=list)


class PlatformEmailTemplatePreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    template_key: EmailTemplateKeyValue = "hospital_admin_invitation"
    recipient_name: str | None = Field(default=None, max_length=120)
    hospital_name: str | None = Field(default=None, max_length=150)
    hospital_code: str | None = Field(default=None, max_length=40)
    role_name: str | None = Field(default=None, max_length=40)
    inviter_name: str | None = Field(default=None, max_length=120)


class PlatformEmailTemplatePreviewResponse(BaseModel):
    template_key: EmailTemplateKeyValue
    subject: str
    html_body: str
    plain_body: str
    is_sample_preview: bool = True
    rendering_status: Literal["rendered"] = "rendered"


class PlatformEmailTestSendRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    template_key: EmailTemplateKeyValue = "hospital_admin_invitation"
    recipient_email: str = Field(min_length=5, max_length=254)
    confirm_send: bool = False


class PlatformEmailTestSendResponse(BaseModel):
    template_key: EmailTemplateKeyValue
    provider: str
    provider_configured: bool
    sender_address: str | None = None
    connection_status: str
    rendering_status: Literal["rendered", "not_rendered"]
    submission_status: Literal["accepted", "sent", "not_configured", "failed"]
    provider_message_id: str | None = None
    detail: str


class PlatformGraphCircuitBreakerStatusResponse(BaseModel):
    enabled: bool
    state: Literal["CLOSED", "OPEN", "HALF_OPEN"]
    tenant_configured: bool
    opened_at: datetime | None = None
    next_probe_at: datetime | None = None
    last_failure_category: str | None = None
    last_http_status: int | None = None
    last_graph_request_id: str | None = None
    consecutive_failures: int = 0
    probe_in_flight: bool = False
    reset_at: datetime | None = None
    updated_at: datetime | None = None
    note: str | None = None
