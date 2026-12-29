"""Electronic prescription route group (/api/v1/prescriptions/*)."""

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import get_correlation_id
from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from app.database.session import get_db_session
from app.modules.audit.models import AuditEvent
from app.modules.consultation.models import Consultation
from app.modules.hospital.context import HospitalContext
from app.modules.hospital.dependencies import require_doctor_hospital_context
from app.modules.patient.dependencies import get_source_ip
from app.modules.prescription.dependencies import get_doctor_prescription_service
from app.modules.prescription.models import Prescription
from app.modules.prescription.pdf import build_prescription_pdf
from app.modules.prescription.safety import (
    MedicationKnowledgeProviderProtocol,
    PrescriptionSafetyService,
    get_medication_knowledge_provider,
)
from app.modules.prescription.schemas import (
    DoctorPrescriptionAmendRequest,
    DoctorPrescriptionCreateRequest,
    DoctorPrescriptionDetailResponse,
    DoctorPrescriptionListResponse,
    DoctorPrescriptionWithdrawRequest,
    EligiblePrescriptionConsultationItem,
    PrescriptionSafetyScreenResponse,
)
from app.modules.prescription.service import DoctorPrescriptionService
from app.shared.constants.roles import RoleName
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


@router.post("/me/safety-screen", response_model=PrescriptionSafetyScreenResponse)
def screen_prescription_safety(
    payload: DoctorPrescriptionCreateRequest,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
    provider: Annotated[
        MedicationKnowledgeProviderProtocol, Depends(get_medication_knowledge_provider)
    ],
) -> PrescriptionSafetyScreenResponse:
    """Run backend medication safety screening before issuing a prescription."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")
    consult = db.execute(
        select(Consultation).where(
            Consultation.hospital_id == context.hospital_id,
            Consultation.doctor_id == context.doctor_id,
            Consultation.consultation_id == payload.consultation_id,
        )
    ).scalar_one_or_none()
    if consult is None:
        raise NotFoundError(
            f"Consultation {payload.consultation_id} was not found for your roster."
        )
    return PrescriptionSafetyService(db=db, provider=provider).screen(
        hospital_id=context.hospital_id,
        patient_id=int(consult.patient_id),
        items=payload.items,
    )


def _enforce_safety_acknowledgement(
    *,
    db: Session,
    context: HospitalContext,
    patient_id: int,
    items: list,
    safety_acknowledgement: str | None,
    provider: MedicationKnowledgeProviderProtocol,
    exclude_prescription_id: int | None = None,
) -> None:
    screen_res = PrescriptionSafetyService(db=db, provider=provider).screen(
        hospital_id=context.hospital_id,
        patient_id=patient_id,
        items=items,
        exclude_prescription_id=exclude_prescription_id,
    )
    severe_warnings = [w for w in screen_res.warnings if w.requires_acknowledgement]
    ack = (safety_acknowledgement or "").strip()
    if severe_warnings and not ack:
        summary = "; ".join(w.explanation for w in severe_warnings[:2])
        raise ConflictError(
            "Severe medication safety warnings require explicit clinical acknowledgement "
            f"before issuing: {summary}"
        )
    if ack and screen_res.warnings:
        db.add(
            AuditEvent(
                actor_user_id=context.user_id,
                event_type="PrescriptionSafetyAcknowledged",
                entity_name="Patient",
                entity_id=str(patient_id),
                event_summary=(
                    f"Doctor acknowledged {len(screen_res.warnings)} safety warning(s): {ack}"
                )[:500],
                hospital_id=context.hospital_id,
            )
        )


@router.post(
    "/me",
    response_model=DoctorPrescriptionDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def issue_prescription(
    payload: DoctorPrescriptionCreateRequest,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorPrescriptionService, Depends(get_doctor_prescription_service)],
    db: Annotated[Session, Depends(get_db_session)],
    provider: Annotated[
        MedicationKnowledgeProviderProtocol, Depends(get_medication_knowledge_provider)
    ],
    source_ip: Annotated[str, Depends(get_source_ip)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DoctorPrescriptionDetailResponse:
    """Issue a new e-prescription for a doctor-owned Open or Completed consultation."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")
    consult = db.execute(
        select(Consultation).where(
            Consultation.hospital_id == context.hospital_id,
            Consultation.doctor_id == context.doctor_id,
            Consultation.consultation_id == payload.consultation_id,
        )
    ).scalar_one_or_none()
    if consult is not None:
        _enforce_safety_acknowledgement(
            db=db,
            context=context,
            patient_id=int(consult.patient_id),
            items=payload.items,
            safety_acknowledgement=payload.safety_acknowledgement,
            provider=provider,
        )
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
    db: Annotated[Session, Depends(get_db_session)],
    provider: Annotated[
        MedicationKnowledgeProviderProtocol, Depends(get_medication_knowledge_provider)
    ],
    source_ip: Annotated[str, Depends(get_source_ip)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DoctorPrescriptionDetailResponse:
    """Amend an Issued prescription atomically via a new superseding Issued record."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")
    rx = db.execute(
        select(Prescription).where(
            Prescription.hospital_id == context.hospital_id,
            Prescription.doctor_id == context.doctor_id,
            Prescription.prescription_id == prescription_id,
        )
    ).scalar_one_or_none()
    if rx is not None:
        _enforce_safety_acknowledgement(
            db=db,
            context=context,
            patient_id=int(rx.patient_id),
            items=payload.items,
            safety_acknowledgement=payload.safety_acknowledgement,
            provider=provider,
            exclude_prescription_id=prescription_id,
        )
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
