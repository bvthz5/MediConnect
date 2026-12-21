"""Hospital master data and configuration API routes (/api/v1/hospital/*)."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.dependencies import get_correlation_id
from app.modules.hospital.context import HospitalContext
from app.modules.hospital.dependencies import (
    get_hospital_configuration_service,
    require_hospital_admin_context,
)
from app.modules.hospital.master_data_router import router as master_data_router
from app.modules.hospital.operations_router import router as operations_router
from app.modules.hospital.schemas import (
    HospitalConfigurationDraftRequest,
    HospitalConfigurationResponse,
    HospitalConfigurationUpsertRequest,
    HospitalConfigurationValidationResponse,
)
from app.modules.hospital.service import HospitalConfigurationService

router = APIRouter(prefix="/hospital", tags=["Hospital Master Data"])


@router.get(
    "/configuration",
    response_model=HospitalConfigurationResponse,
    summary="Retrieve current structured Hospital Configuration",
)
def get_hospital_configuration(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalConfigurationService, Depends(get_hospital_configuration_service)],
) -> HospitalConfigurationResponse:
    """Return current Hospital Configuration for MFA-verified Hospital Administrators."""
    return service.get_configuration(context)


@router.put(
    "/configuration",
    response_model=HospitalConfigurationResponse,
    summary="Create or atomically update Hospital Configuration",
)
def upsert_hospital_configuration(
    payload: HospitalConfigurationUpsertRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalConfigurationService, Depends(get_hospital_configuration_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalConfigurationResponse:
    """Create or update all Hospital Configuration fields atomically with AuditEvent logging."""
    return service.upsert_configuration(context, payload, correlation_id=correlation_id)


@router.put(
    "/configuration/draft",
    response_model=HospitalConfigurationResponse,
    summary="Save partial Hospital Configuration draft",
)
def save_hospital_configuration_draft(
    payload: HospitalConfigurationDraftRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalConfigurationService, Depends(get_hospital_configuration_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalConfigurationResponse:
    """Save partial permitted Hospital Configuration fields without altering hospital name."""
    return service.save_draft(context, payload, correlation_id=correlation_id)


@router.post(
    "/configuration/validate",
    response_model=HospitalConfigurationValidationResponse,
    summary="Validate proposed Hospital Configuration without persisting",
)
def validate_hospital_configuration(
    payload: HospitalConfigurationUpsertRequest,
    _context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalConfigurationService, Depends(get_hospital_configuration_service)],
) -> HospitalConfigurationValidationResponse:
    """Validate proposed Hospital Configuration payload without database writes."""
    return service.validate_configuration(payload)


@router.post(
    "/configuration/activate",
    response_model=HospitalConfigurationResponse,
    summary="Activate Hospital Configuration",
)
def activate_hospital_configuration(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalConfigurationService, Depends(get_hospital_configuration_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalConfigurationResponse:
    """Activate Hospital Configuration when all mandatory fields pass validation."""
    return service.activate_configuration(context, correlation_id=correlation_id)


@router.post(
    "/configuration/deactivate",
    response_model=HospitalConfigurationResponse,
    summary="Deactivate Hospital Configuration",
)
def deactivate_hospital_configuration(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalConfigurationService, Depends(get_hospital_configuration_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalConfigurationResponse:
    """Deactivate Hospital Configuration using the controlled Boolean configuration key."""
    return service.deactivate_configuration(context, correlation_id=correlation_id)


router.include_router(master_data_router)
router.include_router(operations_router)
