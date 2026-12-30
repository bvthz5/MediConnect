"""Patient Portal local password, email verification, reset, and Google OAuth routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.dependencies import get_correlation_id
from app.database.session import get_db_session
from app.modules.identity.dependencies import get_current_principal
from app.modules.identity.patient_auth_schemas import (
    PatientChangePasswordRequest,
    PatientChangePasswordResponse,
    PatientForgotPasswordRequest,
    PatientGenericMessageResponse,
    PatientGoogleOAuthAuthorizeResponse,
    PatientGoogleOAuthCallbackRequest,
    PatientGoogleOAuthConfigResponse,
    PatientLoginResponse,
    PatientPasswordLoginRequest,
    PatientRegisterRequest,
    PatientRegisterResponse,
    PatientResendVerificationRequest,
    PatientResetPasswordRequest,
    PatientVerifyEmailRequest,
    PatientVerifyEmailResponse,
)
from app.modules.identity.patient_auth_service import PatientAuthService
from app.modules.identity.schemas import AuthenticatedPrincipal

router = APIRouter(prefix="/auth/patient", tags=["Patient Authentication"])


def get_patient_auth_service(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PatientAuthService:
    return PatientAuthService(session=session, settings=settings)


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if forwarded:
        return forwarded
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


@router.post(
    "/register",
    response_model=PatientRegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new MediConnect Patient account",
)
def register_patient(
    payload: PatientRegisterRequest,
    request: Request,
    service: Annotated[PatientAuthService, Depends(get_patient_auth_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PatientRegisterResponse:
    return service.register(
        payload,
        client_ip=_extract_client_ip(request),
        correlation_id=correlation_id,
    )


@router.post(
    "/verify-email",
    response_model=PatientVerifyEmailResponse,
    summary="Verify a Patient email address using a single-use token",
)
def verify_patient_email(
    payload: PatientVerifyEmailRequest,
    service: Annotated[PatientAuthService, Depends(get_patient_auth_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PatientVerifyEmailResponse:
    return service.verify_email(payload, correlation_id=correlation_id)


@router.post(
    "/resend-verification",
    response_model=PatientGenericMessageResponse,
    summary="Resend Patient email verification link",
)
def resend_patient_verification(
    payload: PatientResendVerificationRequest,
    request: Request,
    service: Annotated[PatientAuthService, Depends(get_patient_auth_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PatientGenericMessageResponse:
    return service.resend_verification(
        payload,
        client_ip=_extract_client_ip(request),
        correlation_id=correlation_id,
    )


@router.post(
    "/login",
    response_model=PatientLoginResponse,
    summary="Sign in to the Patient Portal with email and password",
)
def patient_password_login(
    payload: PatientPasswordLoginRequest,
    request: Request,
    service: Annotated[PatientAuthService, Depends(get_patient_auth_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PatientLoginResponse:
    return service.login_with_password(
        payload,
        client_ip=_extract_client_ip(request),
        correlation_id=correlation_id,
    )


@router.post(
    "/forgot-password",
    response_model=PatientGenericMessageResponse,
    summary="Request a single-use password reset link for a Patient account",
)
def forgot_patient_password(
    payload: PatientForgotPasswordRequest,
    request: Request,
    service: Annotated[PatientAuthService, Depends(get_patient_auth_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PatientGenericMessageResponse:
    return service.request_password_reset(
        payload,
        client_ip=_extract_client_ip(request),
        correlation_id=correlation_id,
    )


@router.post(
    "/reset-password",
    response_model=PatientGenericMessageResponse,
    summary="Complete a Patient password reset using a single-use token",
)
def reset_patient_password(
    payload: PatientResetPasswordRequest,
    service: Annotated[PatientAuthService, Depends(get_patient_auth_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PatientGenericMessageResponse:
    return service.reset_password(payload, correlation_id=correlation_id)


@router.post(
    "/change-password",
    response_model=PatientChangePasswordResponse,
    summary="Change password for an authenticated Patient",
)
def change_patient_password(
    payload: PatientChangePasswordRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[PatientAuthService, Depends(get_patient_auth_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PatientChangePasswordResponse:
    return service.change_password(principal, payload, correlation_id=correlation_id)


@router.get(
    "/google/config",
    response_model=PatientGoogleOAuthConfigResponse,
    summary="Check whether Google OAuth 2.0 is configured for the Patient Portal",
)
def get_patient_google_config(
    service: Annotated[PatientAuthService, Depends(get_patient_auth_service)],
) -> PatientGoogleOAuthConfigResponse:
    return service.get_google_config()


@router.get(
    "/google/authorize",
    response_model=PatientGoogleOAuthAuthorizeResponse,
    summary="Generate Google OAuth 2.0 authorization URL for Patient Portal sign-in",
)
def authorize_patient_google(
    service: Annotated[PatientAuthService, Depends(get_patient_auth_service)],
) -> PatientGoogleOAuthAuthorizeResponse:
    return service.create_google_authorize_url()


@router.post(
    "/google/callback",
    response_model=PatientLoginResponse,
    summary="Complete Google OAuth 2.0 sign-in for a registered Patient",
)
def callback_patient_google(
    payload: PatientGoogleOAuthCallbackRequest,
    request: Request,
    service: Annotated[PatientAuthService, Depends(get_patient_auth_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PatientLoginResponse:
    return service.handle_google_callback(
        payload,
        client_ip=_extract_client_ip(request),
        correlation_id=correlation_id,
    )
