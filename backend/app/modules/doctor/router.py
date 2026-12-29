"""Doctor directory and self-service profile route group."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.dependencies import get_correlation_id
from app.modules.doctor.allergy_router import allergy_router
from app.modules.doctor.dependencies import get_doctor_service
from app.modules.doctor.schemas import (
    DoctorEntitledPatientDetailResponse,
    DoctorEntitledPatientListResponse,
    DoctorProfileResponse,
    DoctorProfileUpdateRequest,
)
from app.modules.doctor.service import DoctorService
from app.modules.hospital.context import HospitalContext
from app.modules.hospital.dependencies import require_doctor_hospital_context
from app.modules.patient.dependencies import get_source_ip

router = APIRouter(prefix="/doctors", tags=["Doctors"])


@router.get("/me", response_model=DoctorProfileResponse)
def get_my_doctor_profile(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorService, Depends(get_doctor_service)],
) -> DoctorProfileResponse:
    """Return the authenticated doctor's profile within the active hospital context."""
    return service.get_my_profile(context=context)


@router.patch("/me", response_model=DoctorProfileResponse)
def update_my_doctor_profile(
    payload: DoctorProfileUpdateRequest,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorService, Depends(get_doctor_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DoctorProfileResponse:
    """Update permitted profile fields for the authenticated doctor only."""
    return service.update_my_profile(
        context=context,
        payload=payload,
        correlation_id=correlation_id,
    )


@router.get("/me/patients", response_model=DoctorEntitledPatientListResponse)
def list_my_entitled_patients(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorService, Depends(get_doctor_service)],
    search: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> DoctorEntitledPatientListResponse:
    """List patients with an authorized care relationship with the authenticated doctor."""
    return service.list_entitled_patients(
        context=context,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get("/me/patients/{patient_id}", response_model=DoctorEntitledPatientDetailResponse)
def get_my_entitled_patient_detail(
    patient_id: int,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorService, Depends(get_doctor_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
) -> DoctorEntitledPatientDetailResponse:
    """Return audited clinical history for one entitled patient in the active hospital."""
    return service.get_entitled_patient_detail(
        context=context,
        patient_id=patient_id,
        source_ip=source_ip,
    )


router.include_router(allergy_router)
