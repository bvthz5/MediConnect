"""Clinical consultation and versioned notes route group (/api/v1/consultations/*)."""

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query, status

from app.core.dependencies import get_correlation_id
from app.modules.consultation.dependencies import get_doctor_consultation_service
from app.modules.consultation.schemas import (
    ConsultationNoteItem,
    DoctorConsultationCompleteRequest,
    DoctorConsultationDetailResponse,
    DoctorConsultationListResponse,
    DoctorConsultationNoteAmendRequest,
    DoctorConsultationNoteCreateRequest,
    DoctorConsultationNoteDraftUpdateRequest,
    DoctorConsultationStartRequest,
    EligibleConsultationAppointmentItem,
)
from app.modules.consultation.service import DoctorConsultationService
from app.modules.hospital.context import HospitalContext
from app.modules.hospital.dependencies import require_doctor_hospital_context
from app.modules.patient.dependencies import get_source_ip
from app.shared.constants.statuses import ConsultationStatus

router = APIRouter(prefix="/consultations", tags=["Consultations"])


@router.get("/me", response_model=DoctorConsultationListResponse)
def list_my_consultations(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorConsultationService, Depends(get_doctor_consultation_service)],
    consultation_status: Annotated[ConsultationStatus | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> DoctorConsultationListResponse:
    """List consultations owned by the authenticated doctor in the active hospital."""
    return service.list_my_consultations(
        context=context,
        consultation_status=consultation_status.value if consultation_status else None,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/me/eligible-appointments",
    response_model=list[EligibleConsultationAppointmentItem],
)
def list_eligible_consultation_appointments(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorConsultationService, Depends(get_doctor_consultation_service)],
) -> list[EligibleConsultationAppointmentItem]:
    """Return Booked doctor-owned appointments that do not yet have a Consultation."""
    return service.list_eligible_appointments(context=context)


@router.post(
    "/me",
    response_model=DoctorConsultationDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def start_consultation(
    payload: DoctorConsultationStartRequest,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorConsultationService, Depends(get_doctor_consultation_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DoctorConsultationDetailResponse:
    """Start an Open consultation for an eligible Booked appointment."""
    return service.start_consultation(
        context=context,
        payload=payload,
        source_ip=source_ip,
        correlation_id=correlation_id,
    )


@router.get("/me/{consultation_id}", response_model=DoctorConsultationDetailResponse)
def get_my_consultation_detail(
    consultation_id: int,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorConsultationService, Depends(get_doctor_consultation_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
) -> DoctorConsultationDetailResponse:
    """Fetch a doctor-owned consultation, all versioned notes, and record View audit."""
    return service.get_my_consultation_detail(
        context=context,
        consultation_id=consultation_id,
        source_ip=source_ip,
    )


@router.post(
    "/me/{consultation_id}/notes",
    response_model=ConsultationNoteItem,
    status_code=status.HTTP_201_CREATED,
)
def add_consultation_note(
    consultation_id: int,
    payload: DoctorConsultationNoteCreateRequest,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorConsultationService, Depends(get_doctor_consultation_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> ConsultationNoteItem:
    """Append a new versioned clinical note (Draft or Finalized) to an Open consultation."""
    return service.add_consultation_note(
        context=context,
        consultation_id=consultation_id,
        payload=payload,
        source_ip=source_ip,
        correlation_id=correlation_id,
    )


@router.patch(
    "/me/{consultation_id}/notes/{note_id}",
    response_model=ConsultationNoteItem,
)
def update_consultation_draft_note(
    consultation_id: int,
    note_id: int,
    payload: DoctorConsultationNoteDraftUpdateRequest,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorConsultationService, Depends(get_doctor_consultation_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> ConsultationNoteItem:
    """Edit an existing Draft clinical note before finalization."""
    return service.update_draft_note(
        context=context,
        consultation_id=consultation_id,
        note_id=note_id,
        payload=payload,
        source_ip=source_ip,
        correlation_id=correlation_id,
    )


@router.post(
    "/me/{consultation_id}/notes/{note_id}/finalize",
    response_model=ConsultationNoteItem,
)
def finalize_consultation_draft_note(
    consultation_id: int,
    note_id: int,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorConsultationService, Depends(get_doctor_consultation_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> ConsultationNoteItem:
    """Finalize a Draft clinical note so it becomes immutable."""
    return service.finalize_draft_note(
        context=context,
        consultation_id=consultation_id,
        note_id=note_id,
        source_ip=source_ip,
        correlation_id=correlation_id,
    )


@router.post(
    "/me/{consultation_id}/notes/{note_id}/amend",
    response_model=ConsultationNoteItem,
    status_code=status.HTTP_201_CREATED,
)
def amend_consultation_note(
    consultation_id: int,
    note_id: int,
    payload: DoctorConsultationNoteAmendRequest,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorConsultationService, Depends(get_doctor_consultation_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> ConsultationNoteItem:
    """Create a controlled post-finalization amendment linked to an original note."""
    return service.amend_consultation_note(
        context=context,
        consultation_id=consultation_id,
        note_id=note_id,
        payload=payload,
        source_ip=source_ip,
        correlation_id=correlation_id,
    )


@router.patch("/me/{consultation_id}/complete", response_model=DoctorConsultationDetailResponse)
def complete_consultation(
    consultation_id: int,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorConsultationService, Depends(get_doctor_consultation_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
    payload: Annotated[DoctorConsultationCompleteRequest | None, Body()] = None,
) -> DoctorConsultationDetailResponse:
    """Mark an Open consultation Completed and transition its linked Booked appointment."""
    return service.complete_consultation(
        context=context,
        consultation_id=consultation_id,
        payload=payload,
        source_ip=source_ip,
        correlation_id=correlation_id,
    )
