"""Patient Profile, Onboarding, Dashboard, Notifications & Consent routes (/api/v1/patients/*)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.dependencies import get_correlation_id
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.patient.dependencies import (
    get_patient_service,
    get_source_ip,
    require_patient_self_principal,
)
from app.modules.patient.schemas import (
    PatientConsentsResponse,
    PatientConsentUpdateRequest,
    PatientDashboardResponse,
    PatientNotificationItem,
    PatientNotificationsResponse,
    PatientOnboardingRequest,
    PatientProfileCompletionResponse,
    PatientProfileResponse,
    PatientProfileUpdateRequest,
)
from app.modules.patient.service import PatientService

router = APIRouter(prefix="/patients", tags=["Patients"])


@router.get(
    "/me",
    response_model=PatientProfileResponse,
    summary="Retrieve authenticated patient's own profile",
)
async def read_my_patient_profile(
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[PatientService, Depends(get_patient_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
) -> PatientProfileResponse:
    """Return the authenticated patient's profile and record a View access log."""
    return service.get_my_profile(principal, source_ip=source_ip)


@router.patch(
    "/me",
    response_model=PatientProfileResponse,
    summary="Update authenticated patient's own profile",
)
async def update_my_patient_profile(
    payload: PatientProfileUpdateRequest,
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[PatientService, Depends(get_patient_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PatientProfileResponse:
    """Update permitted patient demographic fields and record Update + AuditEvent logs."""
    return service.update_my_profile(
        principal,
        payload,
        source_ip=source_ip,
        correlation_id=correlation_id,
    )


@router.post(
    "/me/onboarding",
    response_model=PatientProfileResponse,
    summary="Complete multi-step patient profile onboarding",
)
async def complete_my_patient_onboarding(
    payload: PatientOnboardingRequest,
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[PatientService, Depends(get_patient_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PatientProfileResponse:
    """Save onboarding profile fields, record consents, and mark onboarding complete."""
    return service.complete_onboarding(
        principal,
        payload,
        source_ip=source_ip,
        correlation_id=correlation_id,
    )


@router.get(
    "/me/profile-completion",
    response_model=PatientProfileCompletionResponse,
    summary="Retrieve patient profile completion progress",
)
async def read_my_profile_completion(
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[PatientService, Depends(get_patient_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
) -> PatientProfileCompletionResponse:
    return service.get_profile_completion(principal, source_ip=source_ip)


@router.get(
    "/me/dashboard",
    response_model=PatientDashboardResponse,
    summary="Retrieve authenticated patient's dashboard summary",
)
async def read_my_patient_dashboard(
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[PatientService, Depends(get_patient_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
) -> PatientDashboardResponse:
    return service.get_dashboard(principal, source_ip=source_ip)


@router.get(
    "/me/notifications",
    response_model=PatientNotificationsResponse,
    summary="List authenticated patient's notifications",
)
async def read_my_patient_notifications(
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[PatientService, Depends(get_patient_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> PatientNotificationsResponse:
    return service.list_notifications(principal, limit=limit)


@router.patch(
    "/me/notifications/{notification_id}/read",
    response_model=PatientNotificationItem,
    summary="Mark a patient notification as read",
)
async def mark_my_notification_read(
    notification_id: int,
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[PatientService, Depends(get_patient_service)],
) -> PatientNotificationItem:
    return service.mark_notification_read(principal, notification_id)


@router.post(
    "/me/notifications/read-all",
    response_model=PatientNotificationsResponse,
    summary="Mark all patient notifications as read",
)
async def mark_all_my_notifications_read(
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[PatientService, Depends(get_patient_service)],
) -> PatientNotificationsResponse:
    return service.mark_all_notifications_read(principal)


@router.get(
    "/me/consents",
    response_model=PatientConsentsResponse,
    summary="Retrieve authenticated patient's consent preferences and history",
)
async def read_my_patient_consents(
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[PatientService, Depends(get_patient_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
) -> PatientConsentsResponse:
    """Return current consent preferences and full append-only consent history."""
    return service.get_my_consents(principal, source_ip=source_ip)


@router.put(
    "/me/consents",
    response_model=PatientConsentsResponse,
    summary="Append SMS/Email reminder consent decisions for authenticated patient",
)
async def update_my_patient_consents(
    payload: PatientConsentUpdateRequest,
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[PatientService, Depends(get_patient_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PatientConsentsResponse:
    """Append new consent decisions without overwriting historical consent records."""
    return service.update_my_consents(
        principal,
        payload,
        source_ip=source_ip,
        correlation_id=correlation_id,
    )
