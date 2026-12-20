"""Identity API routes — DB-resolved principal inspection and SDR-21 patient onboarding."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.core.dependencies import get_correlation_id, get_current_user
from app.core.security import AuthenticatedUser
from app.modules.identity.dependencies import get_current_principal, get_identity_service
from app.modules.identity.schemas import (
    AuthenticatedPrincipal,
    CurrentPrincipalResponse,
    HospitalAdminInvitationAcceptRequest,
    HospitalAdminInvitationAcceptResponse,
    HospitalMembershipSummary,
    PatientRegistrationRequest,
    PatientRegistrationResponse,
)
from app.modules.identity.service import IdentityService

router = APIRouter(prefix="/identity", tags=["Identity & Access"])


@router.get(
    "/me",
    response_model=CurrentPrincipalResponse,
    summary="Inspect authenticated caller identity",
)
async def read_current_principal(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[IdentityService, Depends(get_identity_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> CurrentPrincipalResponse:
    """Return the verified, database-resolved caller principal and enforce SDR-20 MFA."""
    service.enforce_principal_roles(
        principal,
        principal.roles,
        require_mfa=True,
        correlation_id=correlation_id,
    )
    return CurrentPrincipalResponse(
        user_id=principal.user_id,
        subject_id=principal.subject_id,
        identity_provider=principal.identity_provider,
        email=principal.email,
        display_name=principal.display_name,
        account_status=principal.account_status,
        roles=sorted(principal.roles, key=lambda r: r.value),
        mfa_verified=principal.mfa_verified,
        patient_id=principal.patient_id,
        doctor_id=principal.doctor_id,
        hospital_memberships=[
            HospitalMembershipSummary(
                hospital_id=m.hospital_id,
                hospital_code=m.hospital_code,
                hospital_name=m.hospital_name,
                hospital_status=m.hospital_status,
                role=m.role,
                is_active=m.is_active,
            )
            for m in principal.hospital_memberships
        ],
    )


@router.post(
    "/register/patient",
    response_model=PatientRegistrationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Idempotent self-service onboarding for Entra External ID patients (SDR-21)",
)
async def register_patient_account(
    payload: PatientRegistrationRequest,
    response: Response,
    token_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[IdentityService, Depends(get_identity_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PatientRegistrationResponse:
    """Provision or return an existing Patient UserAccount, UserRole, Patient, and Consent."""
    result = service.register_patient(
        token_user,
        payload,
        correlation_id=correlation_id,
    )
    if result.already_registered:
        response.status_code = status.HTTP_200_OK

    principal = result.principal
    if principal.patient_id is None:
        raise ValueError("Provisioned patient account is missing a PatientID.")

    return PatientRegistrationResponse(
        user_id=principal.user_id,
        patient_id=principal.patient_id,
        subject_id=principal.subject_id,
        identity_provider=principal.identity_provider,
        email=principal.email,
        display_name=principal.display_name,
        account_status=principal.account_status,
        roles=sorted(principal.roles, key=lambda r: r.value),
        already_registered=result.already_registered,
    )


@router.post(
    "/invitations/accept",
    response_model=HospitalAdminInvitationAcceptResponse,
    summary="Verify Microsoft Entra ID identity and activate a pending HospitalAdmin invitation",
)
async def accept_hospital_admin_invitation(
    token_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[IdentityService, Depends(get_identity_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
    payload: HospitalAdminInvitationAcceptRequest | None = None,
) -> HospitalAdminInvitationAcceptResponse:
    """Validate Entra identity against a pending invitation and activate HospitalAdmin access."""
    return service.accept_hospital_admin_invitation(
        token_user,
        payload or HospitalAdminInvitationAcceptRequest(),
        correlation_id=correlation_id,
    )
