"""SuperAdmin-only platform governance routes (/api/v1/platform/*)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_correlation_id
from app.database.session import get_db_session
from app.modules.identity.dependencies import require_super_admin_mfa
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.platform.schemas import (
    AuditLogListResponse,
    PlatformAssignHospitalAdminRequest,
    PlatformDashboardResponse,
    PlatformHospitalAdminInviteRequest,
    PlatformHospitalAdminInviteResponse,
    PlatformHospitalAdminListResponse,
    PlatformHospitalAdminMembershipItem,
    PlatformHospitalCreateRequest,
    PlatformHospitalDetailResponse,
    PlatformHospitalListResponse,
    PlatformHospitalSummary,
    PlatformHospitalUpdateRequest,
    PlatformLinkAdminIdentityRequest,
    PlatformSpecializationCreateRequest,
    PlatformSpecializationItem,
    PlatformSpecializationListResponse,
    PlatformSpecializationUpdateRequest,
    PlatformUserListResponse,
)
from app.modules.platform.service import PlatformRepository, PlatformService

router = APIRouter(prefix="/platform", tags=["Platform Administration"])


def get_platform_service(
    session: Annotated[Session, Depends(get_db_session)],
) -> PlatformService:
    return PlatformService(PlatformRepository(session))


@router.get("/dashboard", response_model=PlatformDashboardResponse)
def get_platform_dashboard(
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
) -> PlatformDashboardResponse:
    return service.get_dashboard(principal)


@router.get("/hospitals", response_model=PlatformHospitalListResponse)
def list_platform_hospitals(
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    search: Annotated[str | None, Query(max_length=100)] = None,
    hospital_status: Annotated[str | None, Query(max_length=20)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PlatformHospitalListResponse:
    return service.list_hospitals(
        principal, search=search, status=hospital_status, page=page, page_size=page_size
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
) -> PlatformHospitalSummary:
    return service.set_hospital_status(principal, hospital_id, "Active", correlation_id)


@router.post("/hospitals/{hospital_id}/deactivate", response_model=PlatformHospitalSummary)
def deactivate_platform_hospital(
    hospital_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformHospitalSummary:
    return service.set_hospital_status(principal, hospital_id, "Inactive", correlation_id)


@router.get("/users", response_model=PlatformUserListResponse)
def list_platform_users(
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    search: Annotated[str | None, Query(max_length=100)] = None,
    role: Annotated[str | None, Query(max_length=40)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PlatformUserListResponse:
    return service.list_users(principal, search=search, role=role, page=page, page_size=page_size)


@router.get("/hospital-admins", response_model=PlatformHospitalAdminListResponse)
def list_platform_hospital_admins(
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    hospital_id: Annotated[int | None, Query(ge=1)] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PlatformHospitalAdminListResponse:
    return service.list_hospital_admins(
        principal, hospital_id=hospital_id, search=search, page=page, page_size=page_size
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
    "/hospital-admins/memberships/{membership_id}/activate",
    response_model=PlatformHospitalAdminMembershipItem,
)
def activate_platform_hospital_admin_membership(
    membership_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PlatformHospitalAdminMembershipItem:
    return service.set_hospital_admin_membership_active(
        principal, membership_id, True, correlation_id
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
) -> PlatformHospitalAdminMembershipItem:
    return service.set_hospital_admin_membership_active(
        principal, membership_id, False, correlation_id
    )


@router.get("/specializations", response_model=PlatformSpecializationListResponse)
def list_platform_specializations(
    principal: Annotated[AuthenticatedPrincipal, Depends(require_super_admin_mfa)],
    service: Annotated[PlatformService, Depends(get_platform_service)],
    search: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PlatformSpecializationListResponse:
    return service.list_global_specializations(
        principal, search=search, page=page, page_size=page_size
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
    event_type: Annotated[str | None, Query(max_length=60)] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> AuditLogListResponse:
    return service.list_audit_logs(
        principal,
        hospital_id=hospital_id,
        event_type=event_type,
        search=search,
        page=page,
        page_size=page_size,
    )
