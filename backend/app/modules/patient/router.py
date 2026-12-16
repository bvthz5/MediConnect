"""Patient Profile & Consent Management API routes (/api/v1/patients/*)."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.dependencies import get_correlation_id
from app.modules.identity.dependencies import require_principal_roles
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.patient.dependencies import get_patient_service, get_source_ip
from app.modules.patient.schemas import (
    PatientConsentsResponse,
    PatientConsentUpdateRequest,
    PatientProfileResponse,
    PatientProfileUpdateRequest,
)
from app.modules.patient.service import PatientService
from app.shared.constants.roles import RoleName

router = APIRouter(prefix="/patients", tags=["Patients"])


@router.get(
    "/me",
    response_model=PatientProfileResponse,
    summary="Retrieve authenticated patient's own profile",
)
async def read_my_patient_profile(
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_principal_roles(RoleName.PATIENT, require_mfa=False)),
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
        Depends(require_principal_roles(RoleName.PATIENT, require_mfa=False)),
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


@router.get(
    "/me/consents",
    response_model=PatientConsentsResponse,
    summary="Retrieve authenticated patient's consent preferences and history",
)
async def read_my_patient_consents(
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_principal_roles(RoleName.PATIENT, require_mfa=False)),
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
        Depends(require_principal_roles(RoleName.PATIENT, require_mfa=False)),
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
