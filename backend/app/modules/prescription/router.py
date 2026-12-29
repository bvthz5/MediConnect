"""Electronic prescription route group (/api/v1/prescriptions/*)."""

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query, Response, status

from app.core.dependencies import get_correlation_id
from app.modules.hospital.context import HospitalContext
from app.modules.hospital.dependencies import require_doctor_hospital_context
from app.modules.patient.dependencies import get_source_ip
from app.modules.prescription.dependencies import get_doctor_prescription_service
from app.modules.prescription.pdf import build_prescription_pdf
from app.modules.prescription.schemas import (
    DoctorPrescriptionAmendRequest,
    DoctorPrescriptionCreateRequest,
    DoctorPrescriptionDetailResponse,
    DoctorPrescriptionListResponse,
    DoctorPrescriptionWithdrawRequest,
    EligiblePrescriptionConsultationItem,
)
from app.modules.prescription.service import DoctorPrescriptionService
from app.shared.constants.statuses import PrescriptionStatus

router = APIRouter(prefix="/prescriptions", tags=["Prescriptions"])


@router.get("/me", response_model=DoctorPrescriptionListResponse)
def list_my_prescriptions(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorPrescriptionService, Depends(get_doctor_prescription_service)],
    prescription_status: Annotated[PrescriptionStatus | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> DoctorPrescriptionListResponse:
    """List prescriptions owned by the authenticated doctor in the active hospital."""
    return service.list_my_prescriptions(
        context=context,
        prescription_status=prescription_status.value if prescription_status else None,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/me/eligible-consultations",
    response_model=list[EligiblePrescriptionConsultationItem],
)
def list_eligible_prescription_consultations(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorPrescriptionService, Depends(get_doctor_prescription_service)],
) -> list[EligiblePrescriptionConsultationItem]:
    """List Open and Completed consultations owned by the doctor in the active hospital."""
    return service.list_eligible_consultations(context=context)


@router.post(
    "/me",
    response_model=DoctorPrescriptionDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def issue_prescription(
    payload: DoctorPrescriptionCreateRequest,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorPrescriptionService, Depends(get_doctor_prescription_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DoctorPrescriptionDetailResponse:
    """Issue a new e-prescription for a doctor-owned Open or Completed consultation."""
    return service.issue_prescription(
        context=context,
        payload=payload,
        source_ip=source_ip,
        correlation_id=correlation_id,
    )


@router.get("/me/{prescription_id}", response_model=DoctorPrescriptionDetailResponse)
def get_my_prescription_detail(
    prescription_id: int,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorPrescriptionService, Depends(get_doctor_prescription_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
) -> DoctorPrescriptionDetailResponse:
    """Fetch read-only prescription details, items, and amendment lineage."""
    return service.get_my_prescription_detail(
        context=context,
        prescription_id=prescription_id,
        source_ip=source_ip,
    )


@router.get("/me/{prescription_id}/pdf")
def download_my_prescription_pdf(
    prescription_id: int,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorPrescriptionService, Depends(get_doctor_prescription_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
) -> Response:
    """Generate and download a printable PDF for a doctor-owned prescription."""
    detail = service.get_my_prescription_detail(
        context=context,
        prescription_id=prescription_id,
        source_ip=source_ip,
    )
    pdf_bytes = build_prescription_pdf(detail)
    safe_number = "".join(ch for ch in detail.prescription_number if ch.isalnum() or ch in "-_")
    filename = f"{safe_number or f'prescription-{prescription_id}'}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.post(
    "/me/{prescription_id}/amend",
    response_model=DoctorPrescriptionDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def amend_prescription(
    prescription_id: int,
    payload: DoctorPrescriptionAmendRequest,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorPrescriptionService, Depends(get_doctor_prescription_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DoctorPrescriptionDetailResponse:
    """Amend an Issued prescription atomically via a new superseding Issued record."""
    return service.amend_prescription(
        context=context,
        prescription_id=prescription_id,
        payload=payload,
        source_ip=source_ip,
        correlation_id=correlation_id,
    )


@router.patch(
    "/me/{prescription_id}/withdraw",
    response_model=DoctorPrescriptionDetailResponse,
)
def withdraw_prescription(
    prescription_id: int,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorPrescriptionService, Depends(get_doctor_prescription_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
    payload: Annotated[DoctorPrescriptionWithdrawRequest | None, Body()] = None,
) -> DoctorPrescriptionDetailResponse:
    """Withdraw an Issued prescription while preserving all medicine rows."""
    return service.withdraw_prescription(
        context=context,
        prescription_id=prescription_id,
        payload=payload,
        source_ip=source_ip,
        correlation_id=correlation_id,
    )
