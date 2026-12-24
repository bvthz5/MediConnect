"""SuperAdmin-only platform governance routes (/api/v1/platform/*)."""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Body, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.dependencies import get_correlation_id
from app.database.session import get_db_session
from app.integrations.email import (
    DisabledEntraDirectoryProvider,
    DisabledEntraInvitationProvider,
    EntraB2BInvitationProvider,
    EntraDirectoryUserProvider,
    MicrosoftGraphDirectoryProvider,
    MicrosoftGraphInvitationProvider,
)
from app.modules.identity.dependencies import require_super_admin_mfa
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.notifications.email_service import MediConnectEmailService
from app.modules.platform.clinical_router import router as clinical_router
from app.modules.platform.schemas import (
    AuditLogListResponse,
    AuditOutcomeValue,
    NameChangeDecisionRequest,
    PlatformAssignHospitalAdminRequest,
    PlatformDashboardResponse,
    PlatformEmailProviderStatusResponse,
    PlatformEmailTemplatePreviewRequest,
    PlatformEmailTemplatePreviewResponse,
    PlatformEmailTestSendRequest,
    PlatformEmailTestSendResponse,
    PlatformEntraUserStatusResponse,
    PlatformGraphCircuitBreakerStatusResponse,
    PlatformHospitalAdminInviteRequest,
    PlatformHospitalAdminInviteResponse,
    PlatformHospitalAdminListResponse,
    PlatformHospitalAdminMembershipItem,
    PlatformHospitalCreateRequest,
    PlatformHospitalDetailResponse,
    PlatformHospitalListResponse,
    PlatformHospitalStatusActionRequest,
    PlatformHospitalSummary,
    PlatformHospitalUpdateRequest,
    PlatformInvitationEmailResendResponse,
    PlatformInvitationRedemptionCheckResponse,
    PlatformLinkAdminIdentityRequest,
    PlatformNameChangeRequestItem,
    PlatformNameChangeRequestListResponse,
    PlatformNotificationsResponse,
    PlatformPendingAccountDeleteResponse,
    PlatformPendingInvitationDeleteRequest,
    PlatformPendingInvitationDeleteResponse,
    PlatformReportsResponse,
    PlatformRolesResponse,
    PlatformSettingsResponse,
    PlatformSpecializationCreateRequest,
    PlatformSpecializationItem,
    PlatformSpecializationListResponse,
    PlatformSpecializationUpdateRequest,
    PlatformSystemHealthResponse,
    PlatformUserActionReasonRequest,
    PlatformUserDeprovisionRequest,
    PlatformUserDetailResponse,
    PlatformUserListResponse,
    PlatformUserRestoreRequest,
    PlatformUserRoleAssignRequest,
    PlatformUserSummary,
    RoleNameValue,
    SortDirection,
)
from app.modules.platform.service import PlatformRepository, PlatformService

router = APIRouter(prefix="/platform", tags=["Platform Administration"])


def get_invitation_provider(
    settings: Annotated[Settings, Depends(get_settings)],
) -> EntraB2BInvitationProvider:
    if not settings.is_graph_invitation_configured:
        return DisabledEntraInvitationProvider()
    return MicrosoftGraphInvitationProvider(settings)


def get_directory_provider(
    settings: Annotated[Settings, Depends(get_settings)],
) -> EntraDirectoryUserProvider:
    if not settings.is_graph_invitation_configured:
        return DisabledEntraDirectoryProvider()
    return MicrosoftGraphDirectoryProvider(settings)


def get_email_service(
    settings: Annotated[Settings, Depends(get_settings)],
) -> MediConnectEmailService:
    return MediConnectEmailService(settings)


def get_platform_service(
    session: Annotated[Session, Depends(get_db_session)],
    invitation_provider: Annotated[
        EntraB2BInvitationProvider, Depends(get_invitation_provider)
    ],
    directory_provider: Annotated[
        EntraDirectoryUserProvider, Depends(get_directory_provider)
    ],
    email_service: Annotated[MediConnectEmailService, Depends(get_email_service)],
) -> PlatformService:
    return PlatformService(
        PlatformRepository(session),
        invitation_provider=invitation_provider,
        directory_provider=directory_provider,
        email_service=email_service,
    )


@router.get("/dashboard", response_model=PlatformDashboardResponse)
def get_platform_dashboard(
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    days: Annotated[int, Query(ge=7, le=365)] = 30,
) -> PlatformDashboardResponse:
    return service.get_dashboard(principal, days=days)


@router.get("/hospitals", response_model=PlatformHospitalListResponse)
def list_platform_hospitals(
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    search: Annotated[str | None, Query(max_length=100)] = None,
    hospital_status: Annotated[str | None, Query(max_length=20)] = None,
    sort_by: Annotated[str, Query(max_length=40)] = "hospital_name",
    sort_dir: Annotated[SortDirection, Query()] = "asc",
    date_from: Annotated[datetime | None, Query()] = None,
    date_to: Annotated[datetime | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PlatformHospitalListResponse:
    return service.list_hospitals(
        principal,
        search=search,
        status=hospital_status,
        sort_by=sort_by,
        sort_dir=sort_dir,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )


@router.get("/hospitals/{hospital_id}", response_model=PlatformHospitalDetailResponse)
def get_platform_hospital_detail(
    hospital_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
) -> PlatformHospitalDetailResponse:
    return service.get_hospital_detail(principal, hospital_id)


@router.post(
    "/hospitals",
    response_model=PlatformHospitalSummary,
    status_code=status.HTTP_201_CREATED,
)
def create_platform_hospital(
    payload: PlatformHospitalCreateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformHospitalSummary:
    return service.create_hospital(principal, payload, correlation_id)


@router.patch("/hospitals/{hospital_id}", response_model=PlatformHospitalSummary)
def update_platform_hospital(
    hospital_id: int,
    payload: PlatformHospitalUpdateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformHospitalSummary:
    return service.update_hospital(principal, hospital_id, payload, correlation_id)


@router.post("/hospitals/{hospital_id}/activate", response_model=PlatformHospitalSummary)
def activate_platform_hospital(
    hospital_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
    payload: Annotated[PlatformHospitalStatusActionRequest | None, Body()] = None,
) -> PlatformHospitalSummary:
    return service.set_hospital_status(
        principal,
        hospital_id,
        "Active",
        correlation_id,
        reason=payload.reason if payload else None,
    )


@router.post("/hospitals/{hospital_id}/reactivate", response_model=PlatformHospitalSummary)
def reactivate_platform_hospital(
    hospital_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
    payload: Annotated[PlatformHospitalStatusActionRequest | None, Body()] = None,
) -> PlatformHospitalSummary:
    return service.set_hospital_status(
        principal,
        hospital_id,
        "Active",
        correlation_id,
        is_reactivation=True,
        reason=payload.reason if payload else None,
    )


@router.post("/hospitals/{hospital_id}/deactivate", response_model=PlatformHospitalSummary)
def deactivate_platform_hospital(
    hospital_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
    payload: Annotated[PlatformHospitalStatusActionRequest | None, Body()] = None,
) -> PlatformHospitalSummary:
    return service.set_hospital_status(
        principal,
        hospital_id,
        "Inactive",
        correlation_id,
        reason=payload.reason if payload else None,
    )


@router.post("/hospitals/{hospital_id}/suspend", response_model=PlatformHospitalSummary)
def suspend_platform_hospital(
    hospital_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
    payload: Annotated[PlatformHospitalStatusActionRequest | None, Body()] = None,
) -> PlatformHospitalSummary:
    return service.set_hospital_status(
        principal,
        hospital_id,
        "Suspended",
        correlation_id,
        reason=payload.reason if payload else None,
    )


@router.delete("/hospitals/{hospital_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_platform_hospital(
    hospital_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
    reason: Annotated[str | None, Query(max_length=250)] = None,
) -> Response:
    service.delete_hospital(principal, hospital_id, correlation_id, reason=reason)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/users", response_model=PlatformUserListResponse)
def list_platform_users(
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    search: Annotated[str | None, Query(max_length=100)] = None,
    role: Annotated[str | None, Query(max_length=40)] = None,
    account_status: Annotated[str | None, Query(max_length=20)] = None,
    identity_provider: Annotated[str | None, Query(max_length=40)] = None,
    hospital_id: Annotated[int | None, Query(ge=1)] = None,
    identity_linked: Annotated[bool | None, Query()] = None,
    sort_by: Annotated[str, Query(max_length=40)] = "user_id",
    sort_dir: Annotated[SortDirection, Query()] = "asc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PlatformUserListResponse:
    return service.list_users(
        principal,
        search=search,
        role=role,
        account_status=account_status,
        identity_provider=identity_provider,
        hospital_id=hospital_id,
        identity_linked=identity_linked,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
    )


@router.get("/users/{user_id}", response_model=PlatformUserDetailResponse)
def get_platform_user_detail(
    user_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
) -> PlatformUserDetailResponse:
    return service.get_user_detail(principal, user_id)


@router.get("/users/{user_id}/entra-status", response_model=PlatformEntraUserStatusResponse)
def get_platform_user_entra_status(
    user_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
) -> PlatformEntraUserStatusResponse:
    return service.get_user_entra_status(principal, user_id)


@router.delete(
    "/users/{user_id}/pending-account",
    response_model=PlatformPendingAccountDeleteResponse,
)
def delete_pending_platform_user_account(
    user_id: int,
    payload: PlatformPendingInvitationDeleteRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformPendingAccountDeleteResponse:
    return service.delete_pending_user_account(principal, user_id, payload, correlation_id)


@router.post("/users/{user_id}/activate", response_model=PlatformUserSummary)
def activate_platform_user(
    user_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
    payload: Annotated[PlatformUserActionReasonRequest | None, Body()] = None,
) -> PlatformUserSummary:
    return service.set_user_account_status(
        principal,
        user_id,
        "Active",
        correlation_id,
        reason=payload.reason if payload else None,
    )


@router.post("/users/{user_id}/reactivate", response_model=PlatformUserSummary)
def reactivate_platform_user(
    user_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
    payload: Annotated[PlatformUserActionReasonRequest | None, Body()] = None,
) -> PlatformUserSummary:
    return service.set_user_account_status(
        principal,
        user_id,
        "Active",
        correlation_id,
        event_override="PlatformUserReactivated",
        reason=payload.reason if payload else None,
    )


@router.post("/users/{user_id}/deactivate", response_model=PlatformUserSummary)
def deactivate_platform_user(
    user_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformUserSummary:
    return service.set_user_account_status(principal, user_id, "Disabled", correlation_id)


@router.post("/users/{user_id}/suspend", response_model=PlatformUserSummary)
def suspend_platform_user(
    user_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
    payload: Annotated[PlatformUserActionReasonRequest | None, Body()] = None,
) -> PlatformUserSummary:
    return service.set_user_account_status(
        principal,
        user_id,
        "Suspended",
        correlation_id,
        event_override="PlatformUserSuspended",
        reason=payload.reason if payload else None,
    )


@router.post("/users/{user_id}/deprovision", response_model=PlatformUserSummary)
def deprovision_platform_user(
    user_id: int,
    payload: PlatformUserDeprovisionRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformUserSummary:
    return service.deprovision_user(principal, user_id, payload, correlation_id)


@router.post("/users/{user_id}/restore", response_model=PlatformUserSummary)
def restore_platform_user(
    user_id: int,
    payload: PlatformUserRestoreRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformUserSummary:
    return service.restore_user(principal, user_id, payload, correlation_id)


@router.post("/users/{user_id}/block", response_model=PlatformUserSummary)
def block_platform_user(
    user_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
    payload: Annotated[PlatformUserActionReasonRequest | None, Body()] = None,
) -> PlatformUserSummary:
    return service.set_user_account_status(
        principal,
        user_id,
        "Suspended",
        correlation_id,
        event_override="PlatformUserBlocked",
        deactivate_memberships=True,
        reason=payload.reason if payload else None,
    )


@router.post("/users/{user_id}/link-identity", response_model=PlatformUserSummary)
def link_platform_user_identity(
    user_id: int,
    payload: PlatformLinkAdminIdentityRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformUserSummary:
    return service.link_user_identity(principal, user_id, payload, correlation_id)


@router.post("/users/{user_id}/roles", response_model=PlatformUserSummary)
def assign_platform_user_role(
    user_id: int,
    payload: PlatformUserRoleAssignRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformUserSummary:
    return service.assign_user_role(principal, user_id, payload.role_name, correlation_id)


@router.delete("/users/{user_id}/roles/{role_name}", response_model=PlatformUserSummary)
def revoke_platform_user_role(
    user_id: int,
    role_name: RoleNameValue,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformUserSummary:
    return service.revoke_user_role(principal, user_id, role_name, correlation_id)


@router.get("/hospital-admins", response_model=PlatformHospitalAdminListResponse)
def list_platform_hospital_admins(
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    hospital_id: Annotated[int | None, Query(ge=1)] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    account_status: Annotated[str | None, Query(max_length=20)] = None,
    invitation_status: Annotated[str | None, Query(max_length=30)] = None,
    sort_by: Annotated[str, Query(max_length=40)] = "hospital_name",
    sort_dir: Annotated[SortDirection, Query()] = "asc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PlatformHospitalAdminListResponse:
    return service.list_hospital_admins(
        principal,
        hospital_id=hospital_id,
        search=search,
        account_status=account_status,
        invitation_status=invitation_status,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/hospital-admins/memberships",
    response_model=PlatformHospitalAdminMembershipItem,
    status_code=status.HTTP_201_CREATED,
)
def assign_platform_hospital_admin(
    payload: PlatformAssignHospitalAdminRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformHospitalAdminMembershipItem:
    return service.assign_hospital_admin(principal, payload, correlation_id)


@router.post(
    "/hospital-admins/invitations",
    response_model=PlatformHospitalAdminInviteResponse,
    status_code=status.HTTP_201_CREATED,
)
def invite_platform_hospital_admin(
    payload: PlatformHospitalAdminInviteRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformHospitalAdminInviteResponse:
    return service.invite_hospital_admin(principal, payload, correlation_id)


@router.post(
    "/hospital-admins/memberships/{membership_id}/link-identity",
    response_model=PlatformHospitalAdminMembershipItem,
)
def link_platform_hospital_admin_identity(
    membership_id: int,
    payload: PlatformLinkAdminIdentityRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformHospitalAdminMembershipItem:
    return service.link_hospital_admin_identity(principal, membership_id, payload, correlation_id)


@router.post(
    "/hospital-admins/memberships/{membership_id}/resend-invitation",
    response_model=PlatformHospitalAdminInviteResponse,
)
def resend_platform_hospital_admin_invitation(
    membership_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformHospitalAdminInviteResponse:
    return service.resend_hospital_admin_invitation(principal, membership_id, correlation_id)


@router.post(
    "/hospital-admins/memberships/{membership_id}/resend-email",
    response_model=PlatformInvitationEmailResendResponse,
)
def resend_platform_hospital_admin_branded_email(
    membership_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformInvitationEmailResendResponse:
    return service.resend_hospital_admin_branded_email(principal, membership_id, correlation_id)


@router.post(
    "/hospital-admins/memberships/{membership_id}/check-redemption",
    response_model=PlatformInvitationRedemptionCheckResponse,
)
def check_platform_hospital_admin_redemption(
    membership_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformInvitationRedemptionCheckResponse:
    return service.check_hospital_admin_redemption_status(principal, membership_id, correlation_id)


@router.get("/email/status", response_model=PlatformEmailProviderStatusResponse)
def get_platform_email_provider_status(
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
) -> PlatformEmailProviderStatusResponse:
    return service.get_email_provider_status(principal)


@router.get(
    "/invitations/circuit-breaker",
    response_model=PlatformGraphCircuitBreakerStatusResponse,
)
def get_platform_invitation_circuit_breaker(
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
) -> PlatformGraphCircuitBreakerStatusResponse:
    return service.get_invitation_circuit_breaker_status(principal)


@router.post(
    "/invitations/circuit-breaker/reset",
    response_model=PlatformGraphCircuitBreakerStatusResponse,
)
def reset_platform_invitation_circuit_breaker(
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformGraphCircuitBreakerStatusResponse:
    return service.reset_invitation_circuit_breaker(principal, correlation_id)


@router.post("/email/preview", response_model=PlatformEmailTemplatePreviewResponse)
def preview_platform_email_template(
    payload: PlatformEmailTemplatePreviewRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
) -> PlatformEmailTemplatePreviewResponse:
    return service.preview_email_template(principal, payload)


@router.post("/email/test-send", response_model=PlatformEmailTestSendResponse)
def send_platform_test_email(
    payload: PlatformEmailTestSendRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformEmailTestSendResponse:
    return service.send_test_email(principal, payload, correlation_id)


@router.post(
    "/hospital-admins/memberships/{membership_id}/new-invitation",
    response_model=PlatformHospitalAdminInviteResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_new_platform_hospital_admin_invitation(
    membership_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformHospitalAdminInviteResponse:
    return service.create_new_hospital_admin_invitation(principal, membership_id, correlation_id)


@router.delete(
    "/hospital-admins/memberships/{membership_id}/pending-invitation",
    response_model=PlatformPendingInvitationDeleteResponse,
)
def delete_pending_platform_hospital_admin_invitation(
    membership_id: int,
    payload: PlatformPendingInvitationDeleteRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformPendingInvitationDeleteResponse:
    return service.delete_pending_hospital_admin_invitation(
        principal, membership_id, payload, correlation_id
    )


@router.post(
    "/hospital-admins/memberships/{membership_id}/activate",
    response_model=PlatformHospitalAdminMembershipItem,
)
def activate_platform_hospital_admin_membership(
    membership_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
    payload: Annotated[PlatformUserActionReasonRequest | None, Body()] = None,
) -> PlatformHospitalAdminMembershipItem:
    return service.set_hospital_admin_membership_active(
        principal,
        membership_id,
        True,
        correlation_id,
        reason=payload.reason if payload else None,
    )


@router.post(
    "/hospital-admins/memberships/{membership_id}/deactivate",
    response_model=PlatformHospitalAdminMembershipItem,
)
def deactivate_platform_hospital_admin_membership(
    membership_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
    payload: Annotated[PlatformUserActionReasonRequest | None, Body()] = None,
) -> PlatformHospitalAdminMembershipItem:
    return service.set_hospital_admin_membership_active(
        principal,
        membership_id,
        False,
        correlation_id,
        reason=payload.reason if payload else None,
    )


@router.post(
    "/hospital-admins/memberships/{membership_id}/revoke",
    response_model=PlatformHospitalAdminMembershipItem,
)
def revoke_platform_hospital_admin_membership(
    membership_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformHospitalAdminMembershipItem:
    return service.revoke_hospital_admin_membership(principal, membership_id, correlation_id)


@router.get("/specializations", response_model=PlatformSpecializationListResponse)
def list_platform_specializations(
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    search: Annotated[str | None, Query(max_length=100)] = None,
    is_active: Annotated[bool | None, Query()] = None,
    source_type: Annotated[Literal["Global", "HospitalLocal"] | None, Query()] = "Global",
    sort_by: Annotated[str, Query(max_length=40)] = "specialization_name",
    sort_dir: Annotated[SortDirection, Query()] = "asc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PlatformSpecializationListResponse:
    return service.list_global_specializations(
        principal,
        search=search,
        is_active=is_active,
        source_type=source_type,
        sort_by=sort_by,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/specializations",
    response_model=PlatformSpecializationItem,
    status_code=status.HTTP_201_CREATED,
)
def create_platform_specialization(
    payload: PlatformSpecializationCreateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformSpecializationItem:
    return service.create_global_specialization(principal, payload, correlation_id)


@router.patch("/specializations/{specialization_id}", response_model=PlatformSpecializationItem)
def update_platform_specialization(
    specialization_id: int,
    payload: PlatformSpecializationUpdateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformSpecializationItem:
    return service.update_global_specialization(
        principal, specialization_id, payload, correlation_id
    )


@router.get("/audit-logs", response_model=AuditLogListResponse)
def list_platform_audit_logs(
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    hospital_id: Annotated[int | None, Query(ge=1)] = None,
    actor_user_id: Annotated[int | None, Query(ge=1)] = None,
    event_type: Annotated[str | None, Query(max_length=60)] = None,
    entity_name: Annotated[str | None, Query(max_length=60)] = None,
    outcome: Annotated[AuditOutcomeValue | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    date_from: Annotated[datetime | None, Query()] = None,
    date_to: Annotated[datetime | None, Query()] = None,
    sort_dir: Annotated[SortDirection, Query()] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> AuditLogListResponse:
    return service.list_audit_logs(
        principal,
        hospital_id=hospital_id,
        actor_user_id=actor_user_id,
        event_type=event_type,
        entity_name=entity_name,
        outcome=outcome,
        search=search,
        date_from=date_from,
        date_to=date_to,
        sort_dir=sort_dir,
        page=page,
        page_size=page_size,
    )


@router.get("/roles", response_model=PlatformRolesResponse)
def get_platform_roles(
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
) -> PlatformRolesResponse:
    return service.get_roles_catalog(principal)


@router.get("/reports", response_model=PlatformReportsResponse)
def get_platform_reports(
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    days: Annotated[int, Query(ge=7, le=365)] = 30,
) -> PlatformReportsResponse:
    return service.get_reports(principal, days=days)


@router.get("/settings", response_model=PlatformSettingsResponse)
def get_platform_settings(
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
) -> PlatformSettingsResponse:
    return service.get_settings(principal)


@router.get("/notifications", response_model=PlatformNotificationsResponse)
def get_platform_notifications(
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
) -> PlatformNotificationsResponse:
    return service.get_notifications(principal)


@router.get("/system-health", response_model=PlatformSystemHealthResponse)
def get_platform_system_health(
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
) -> PlatformSystemHealthResponse:
    return service.get_system_health(principal)


@router.get("/name-change-requests", response_model=PlatformNameChangeRequestListResponse)
def list_platform_name_change_requests(
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    request_status: Annotated[str | None, Query(max_length=30)] = None,
    hospital_id: Annotated[int | None, Query(ge=1)] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PlatformNameChangeRequestListResponse:
    return service.list_name_change_requests(
        principal,
        request_status=request_status,
        hospital_id=hospital_id,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/name-change-requests/{request_id}/review",
    response_model=PlatformNameChangeRequestItem,
)
def review_platform_name_change_request(
    request_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformNameChangeRequestItem:
    return service.mark_name_change_under_review(
        principal, request_id, correlation_id=correlation_id
    )


@router.post(
    "/name-change-requests/{request_id}/approve",
    response_model=PlatformNameChangeRequestItem,
)
def approve_platform_name_change_request(
    request_id: int,
    payload: NameChangeDecisionRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformNameChangeRequestItem:
    return service.approve_name_change_request(
        principal, request_id, payload.decision_reason, correlation_id=correlation_id
    )


@router.post(
    "/name-change-requests/{request_id}/reject",
    response_model=PlatformNameChangeRequestItem,
)
def reject_platform_name_change_request(
    request_id: int,
    payload: NameChangeDecisionRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformNameChangeRequestItem:
    return service.reject_name_change_request(
        principal, request_id, payload.decision_reason, correlation_id=correlation_id
    )


router.include_router(clinical_router)
