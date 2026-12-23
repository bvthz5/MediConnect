"""Doctor Portal dual authentication, activation, password reset, and identity linking routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.dependencies import get_correlation_id
from app.database.session import get_db_session
from app.modules.identity.dependencies import get_current_principal
from app.modules.identity.doctor_auth_schemas import (
    DoctorActivateAccountRequest,
    DoctorActivateAccountResponse,
    DoctorActivationStatusResponse,
    DoctorChangePasswordRequest,
    DoctorChangePasswordResponse,
    DoctorForgotPasswordRequest,
    DoctorGenericMessageResponse,
    DoctorLinkLocalPasswordRequest,
    DoctorLinkLocalPasswordResponse,
    DoctorPasswordLoginRequest,
    DoctorPasswordLoginResponse,
    DoctorResetPasswordRequest,
)
from app.modules.identity.doctor_auth_service import DoctorAuthService
from app.modules.identity.schemas import AuthenticatedPrincipal

router = APIRouter(prefix="/auth/doctor", tags=["Doctor Authentication"])


def get_doctor_auth_service(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> DoctorAuthService:
    return DoctorAuthService(session=session, settings=settings)


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if forwarded:
        return forwarded
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


@router.post(
    "/login",
    response_model=DoctorPasswordLoginResponse,
    summary="Sign in to the Doctor Portal with MediConnect email and password",
)
def doctor_password_login(
    payload: DoctorPasswordLoginRequest,
    request: Request,
    service: Annotated[DoctorAuthService, Depends(get_doctor_auth_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DoctorPasswordLoginResponse:
    return service.login_with_password(
        payload,
        client_ip=_extract_client_ip(request),
        correlation_id=correlation_id,
    )


@router.get(
    "/activation-status",
    response_model=DoctorActivationStatusResponse,
    summary="Validate a doctor invitation activation token without consuming it",
)
def check_doctor_activation_status(
    token: Annotated[str, Query(min_length=1, max_length=512)],
    service: Annotated[DoctorAuthService, Depends(get_doctor_auth_service)],
) -> DoctorActivationStatusResponse:
    return service.get_activation_status(token)


@router.post(
    "/activate",
    response_model=DoctorActivateAccountResponse,
    status_code=status.HTTP_200_OK,
    summary="Activate a Doctor Portal account using a single-use invitation token",
)
def activate_doctor_account(
    payload: DoctorActivateAccountRequest,
    service: Annotated[DoctorAuthService, Depends(get_doctor_auth_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DoctorActivateAccountResponse:
    return service.activate_doctor_account(payload, correlation_id=correlation_id)


@router.post(
    "/change-password",
    response_model=DoctorChangePasswordResponse,
    summary="Change MediConnect Doctor password (enforces first-login mandatory change)",
)
def change_doctor_password(
    payload: DoctorChangePasswordRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[DoctorAuthService, Depends(get_doctor_auth_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DoctorChangePasswordResponse:
    return service.change_password(principal, payload, correlation_id=correlation_id)


@router.post(
    "/forgot-password",
    response_model=DoctorGenericMessageResponse,
    summary="Request a single-use password reset link for a Doctor Portal account",
)
def forgot_doctor_password(
    payload: DoctorForgotPasswordRequest,
    request: Request,
    service: Annotated[DoctorAuthService, Depends(get_doctor_auth_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DoctorGenericMessageResponse:
    return service.request_password_reset(
        payload,
        client_ip=_extract_client_ip(request),
        correlation_id=correlation_id,
    )


@router.post(
    "/reset-password",
    response_model=DoctorGenericMessageResponse,
    summary="Complete a Doctor Portal password reset using a single-use token",
)
def reset_doctor_password(
    payload: DoctorResetPasswordRequest,
    service: Annotated[DoctorAuthService, Depends(get_doctor_auth_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DoctorGenericMessageResponse:
    return service.reset_password(payload, correlation_id=correlation_id)


@router.post(
    "/link-local-password",
    response_model=DoctorLinkLocalPasswordResponse,
    summary="Explicitly enroll local password auth for an MFA-verified Entra ID Doctor",
)
def link_local_password(
    payload: DoctorLinkLocalPasswordRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[DoctorAuthService, Depends(get_doctor_auth_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DoctorLinkLocalPasswordResponse:
    return service.link_local_password_for_entra_doctor(
        principal,
        payload,
        correlation_id=correlation_id,
    )
