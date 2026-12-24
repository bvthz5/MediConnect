"""HospitalAdmin local password & Google OAuth 2.0 authentication routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.dependencies import get_correlation_id
from app.database.session import get_db_session
from app.modules.identity.dependencies import get_current_principal
from app.modules.identity.hospital_admin_auth_schemas import (
    GoogleOAuthAuthorizeResponse,
    GoogleOAuthCallbackRequest,
    GoogleOAuthConfigResponse,
    HospitalAdminActivateAccountRequest,
    HospitalAdminActivateAccountResponse,
    HospitalAdminActivationStatusResponse,
    HospitalAdminAuthLoginResponse,
    HospitalAdminChangePasswordRequest,
    HospitalAdminChangePasswordResponse,
    HospitalAdminForgotPasswordRequest,
    HospitalAdminGenericMessageResponse,
    HospitalAdminPasswordLoginRequest,
    HospitalAdminResetPasswordRequest,
)
from app.modules.identity.hospital_admin_auth_service import HospitalAdminAuthService
from app.modules.identity.schemas import AuthenticatedPrincipal

router = APIRouter(prefix="/auth/hospital-admin", tags=["HospitalAdmin Authentication"])


def get_hospital_admin_auth_service(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> HospitalAdminAuthService:
    return HospitalAdminAuthService(session=session, settings=settings)


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if forwarded:
        return forwarded
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


@router.post(
    "/login",
    response_model=HospitalAdminAuthLoginResponse,
    summary="Sign in as HospitalAdmin using email and password",
)
def hospital_admin_password_login(
    payload: HospitalAdminPasswordLoginRequest,
    request: Request,
    service: Annotated[HospitalAdminAuthService, Depends(get_hospital_admin_auth_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalAdminAuthLoginResponse:
    return service.login_with_password(
        payload,
        client_ip=_extract_client_ip(request),
        correlation_id=correlation_id,
    )


@router.get(
    "/activation-status",
    response_model=HospitalAdminActivationStatusResponse,
    summary="Validate a HospitalAdmin activation token without consuming it",
)
def check_hospital_admin_activation_status(
    token: Annotated[str, Query(min_length=1, max_length=512)],
    service: Annotated[HospitalAdminAuthService, Depends(get_hospital_admin_auth_service)],
) -> HospitalAdminActivationStatusResponse:
    return service.get_activation_status(token)


@router.post(
    "/activate",
    response_model=HospitalAdminActivateAccountResponse,
    status_code=status.HTTP_200_OK,
    summary="Activate a HospitalAdmin account using a single-use token",
)
def activate_hospital_admin_account(
    payload: HospitalAdminActivateAccountRequest,
    service: Annotated[HospitalAdminAuthService, Depends(get_hospital_admin_auth_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalAdminActivateAccountResponse:
    return service.activate_hospital_admin_account(payload, correlation_id=correlation_id)


@router.post(
    "/forgot-password",
    response_model=HospitalAdminGenericMessageResponse,
    summary="Request a single-use password reset link for a HospitalAdmin account",
)
def forgot_hospital_admin_password(
    payload: HospitalAdminForgotPasswordRequest,
    request: Request,
    service: Annotated[HospitalAdminAuthService, Depends(get_hospital_admin_auth_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalAdminGenericMessageResponse:
    return service.request_password_reset(
        payload,
        client_ip=_extract_client_ip(request),
        correlation_id=correlation_id,
    )


@router.post(
    "/reset-password",
    response_model=HospitalAdminGenericMessageResponse,
    summary="Complete a HospitalAdmin password reset using a single-use token",
)
def reset_hospital_admin_password(
    payload: HospitalAdminResetPasswordRequest,
    service: Annotated[HospitalAdminAuthService, Depends(get_hospital_admin_auth_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalAdminGenericMessageResponse:
    return service.reset_password(payload, correlation_id=correlation_id)


@router.post(
    "/change-password",
    response_model=HospitalAdminChangePasswordResponse,
    summary="Change HospitalAdmin local password",
)
def change_hospital_admin_password(
    payload: HospitalAdminChangePasswordRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[HospitalAdminAuthService, Depends(get_hospital_admin_auth_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalAdminChangePasswordResponse:
    return service.change_password(principal, payload, correlation_id=correlation_id)


@router.get(
    "/google/config",
    response_model=GoogleOAuthConfigResponse,
    summary="Check whether Google OAuth is configured for HospitalAdmin sign-in",
)
def get_hospital_admin_google_config(
    service: Annotated[HospitalAdminAuthService, Depends(get_hospital_admin_auth_service)],
) -> GoogleOAuthConfigResponse:
    return service.get_google_config()


@router.get(
    "/google/authorize",
    response_model=GoogleOAuthAuthorizeResponse,
    summary="Generate Google OAuth 2.0 authorization URL with signed state & nonce",
)
def authorize_hospital_admin_google(
    service: Annotated[HospitalAdminAuthService, Depends(get_hospital_admin_auth_service)],
) -> GoogleOAuthAuthorizeResponse:
    return service.create_google_authorize_url()


@router.post(
    "/google/callback",
    response_model=HospitalAdminAuthLoginResponse,
    summary="Complete Google OAuth 2.0 login/linking for an activated HospitalAdmin",
)
def callback_hospital_admin_google(
    payload: GoogleOAuthCallbackRequest,
    request: Request,
    service: Annotated[HospitalAdminAuthService, Depends(get_hospital_admin_auth_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalAdminAuthLoginResponse:
    return service.handle_google_callback(
        payload,
        client_ip=_extract_client_ip(request),
        correlation_id=correlation_id,
    )
