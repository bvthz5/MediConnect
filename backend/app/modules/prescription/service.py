"""Service layer for hospital-scoped Doctor Electronic Prescriptions."""

import math

from app.core.exceptions import AuthorizationError, NotFoundError
from app.modules.hospital.context import HospitalContext
from app.modules.prescription.repository import (
    DoctorPrescriptionDetailRecord,
    DoctorPrescriptionSummaryRecord,
    PrescriptionAmendmentLinkRecord,
    PrescriptionRepositoryProtocol,
)
from app.modules.prescription.schemas import (
    DoctorPrescriptionAmendmentLink,
    DoctorPrescriptionAmendRequest,
    DoctorPrescriptionCreateRequest,
    DoctorPrescriptionDetailResponse,
    DoctorPrescriptionItemResponse,
    DoctorPrescriptionListResponse,
    DoctorPrescriptionStatusCounts,
    DoctorPrescriptionSummary,
    DoctorPrescriptionWithdrawRequest,
    EligiblePrescriptionConsultationItem,
)
from app.shared.constants.roles import RoleName


def _format_doctor_name(raw_name: str) -> str:
    cleaned = " ".join(raw_name.strip().split())
    if not cleaned:
        return ""
    lowered = cleaned.lower()
    if lowered.startswith("dr. dr. ") or lowered.startswith("dr dr "):
        return f"Dr. {cleaned[7:].lstrip()}".strip()
    if lowered.startswith("dr.") or lowered.startswith("dr "):
        return cleaned
    return f"Dr. {cleaned}"


def _to_link(record: PrescriptionAmendmentLinkRecord) -> DoctorPrescriptionAmendmentLink:
    return DoctorPrescriptionAmendmentLink(
        prescription_id=record.prescription_id,
        prescription_number=record.prescription_number,
        prescription_status=record.prescription_status,
        prescribed_at=record.prescribed_at,
        supersedes_prescription_id=record.supersedes_prescription_id,
    )


def _to_summary(record: DoctorPrescriptionSummaryRecord) -> DoctorPrescriptionSummary:
    return DoctorPrescriptionSummary(
        prescription_id=record.prescription_id,
        prescription_number=record.prescription_number,
        consultation_id=record.consultation_id,
        consultation_status=record.consultation_status,
        consultation_started_at=record.consultation_started_at,
        appointment_id=record.appointment_id,
        slot_date=record.start_at.date(),
        start_time=record.start_at.time(),
        end_time=record.end_at.time(),
        appointment_mode=record.appointment_mode,
        patient_id=record.patient_id,
        patient_name=record.patient_name,
        medical_record_number=record.medical_record_number,
        date_of_birth=record.date_of_birth,
        doctor_id=record.doctor_id,
        doctor_name=_format_doctor_name(record.doctor_name),
        hospital_id=record.hospital_id,
        hospital_name=record.hospital_name,
        prescribed_at=record.prescribed_at,
        prescription_status=record.prescription_status,
        supersedes_prescription_id=record.supersedes_prescription_id,
        item_count=len(record.items),
        items=[
            DoctorPrescriptionItemResponse(
                prescription_item_id=item.prescription_item_id,
                medication_name=item.medication_name,
                dosage=item.dosage,
                frequency=item.frequency,
                duration=item.duration,
                instructions=item.instructions,
                display_order=item.display_order,
            )
            for item in record.items
        ],
    )


def _to_detail(record: DoctorPrescriptionDetailRecord) -> DoctorPrescriptionDetailResponse:
    summary = _to_summary(record.summary)
    return DoctorPrescriptionDetailResponse(
        **summary.model_dump(),
        supersedes=_to_link(record.supersedes) if record.supersedes is not None else None,
        superseded_by=(
            _to_link(record.superseded_by) if record.superseded_by is not None else None
        ),
        amendment_history=[_to_link(link) for link in record.amendment_history],
    )


class DoctorPrescriptionService:
    """Enforces doctor ownership and lifecycle rules for Electronic Prescriptions."""

    def __init__(self, repository: PrescriptionRepositoryProtocol) -> None:
        self._repository = repository

    def _require_doctor(self, context: HospitalContext) -> int:
        if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
            raise AuthorizationError("Authenticated doctor hospital context is required.")
        return context.doctor_id

    def list_my_prescriptions(
        self,
        *,
        context: HospitalContext,
        prescription_status: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> DoctorPrescriptionListResponse:
        """List prescriptions issued by the authenticated doctor in the active hospital."""
        doctor_id = self._require_doctor(context)
        page_record = self._repository.list_prescriptions(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            prescription_status=prescription_status,
            search=search,
            page=page,
            page_size=page_size,
        )
        if page_record is None:
            raise NotFoundError("Doctor roster membership was not found in the active hospital.")

        total_pages = (
            max(1, math.ceil(page_record.total / page_size)) if page_record.total > 0 else 1
        )
        return DoctorPrescriptionListResponse(
            items=[_to_summary(item) for item in page_record.items],
            total=page_record.total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            status_counts=DoctorPrescriptionStatusCounts(
                issued=page_record.status_counts.issued,
                amended=page_record.status_counts.amended,
                withdrawn=page_record.status_counts.withdrawn,
            ),
        )

    def list_eligible_consultations(
        self,
        *,
        context: HospitalContext,
    ) -> list[EligiblePrescriptionConsultationItem]:
        """List Open and Completed consultations owned by the doctor for prescribing."""
        doctor_id = self._require_doctor(context)
        rows = self._repository.list_eligible_consultations(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
        )
        if rows is None:
            raise NotFoundError("Doctor roster membership was not found in the active hospital.")

        return [
            EligiblePrescriptionConsultationItem(
                consultation_id=row.consultation_id,
                appointment_id=row.appointment_id,
                patient_id=row.patient_id,
                patient_name=row.patient_name,
                medical_record_number=row.medical_record_number,
                date_of_birth=row.date_of_birth,
                slot_date=row.start_at.date(),
                start_time=row.start_at.time(),
                end_time=row.end_at.time(),
                appointment_mode=row.appointment_mode,
                consultation_status=row.consultation_status,
                started_at=row.started_at,
                completed_at=row.completed_at,
                existing_prescription_count=row.existing_prescription_count,
            )
            for row in rows
        ]

    def issue_prescription(
        self,
        *,
        context: HospitalContext,
        payload: DoctorPrescriptionCreateRequest,
        source_ip: str,
        correlation_id: str | None = None,
    ) -> DoctorPrescriptionDetailResponse:
        """Issue a new prescription with ordered medicine items."""
        doctor_id = self._require_doctor(context)
        detail = self._repository.issue_prescription(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            consultation_id=payload.consultation_id,
            items=payload.items,
            source_ip=source_ip,
            correlation_id=correlation_id,
        )
        if detail is None:
            raise NotFoundError(
                f"Consultation {payload.consultation_id} was not found for your roster."
            )
        return _to_detail(detail)

    def get_my_prescription_detail(
        self,
        *,
        context: HospitalContext,
        prescription_id: int,
        source_ip: str,
    ) -> DoctorPrescriptionDetailResponse:
        """Return read-only prescription details with amendment history and audit View."""
        doctor_id = self._require_doctor(context)
        detail = self._repository.get_prescription_detail(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            prescription_id=prescription_id,
            source_ip=source_ip,
        )
        if detail is None:
            raise NotFoundError(
                f"Prescription {prescription_id} was not found in your active hospital."
            )
        return _to_detail(detail)

    def amend_prescription(
        self,
        *,
        context: HospitalContext,
        prescription_id: int,
        payload: DoctorPrescriptionAmendRequest,
        source_ip: str,
        correlation_id: str | None = None,
    ) -> DoctorPrescriptionDetailResponse:
        """Amend an Issued prescription atomically by creating a superseding Issued record."""
        doctor_id = self._require_doctor(context)
        detail = self._repository.amend_prescription(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            prescription_id=prescription_id,
            items=payload.items,
            amendment_reason=payload.amendment_reason,
            source_ip=source_ip,
            correlation_id=correlation_id,
        )
        if detail is None:
            raise NotFoundError(
                f"Prescription {prescription_id} was not found in your active hospital."
            )
        return _to_detail(detail)

    def withdraw_prescription(
        self,
        *,
        context: HospitalContext,
        prescription_id: int,
        payload: DoctorPrescriptionWithdrawRequest | None,
        source_ip: str,
        correlation_id: str | None = None,
    ) -> DoctorPrescriptionDetailResponse:
        """Withdraw an Issued prescription while preserving all medicine rows."""
        doctor_id = self._require_doctor(context)
        detail = self._repository.withdraw_prescription(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            prescription_id=prescription_id,
            withdrawal_reason=payload.withdrawal_reason if payload else None,
            source_ip=source_ip,
            correlation_id=correlation_id,
        )
        if detail is None:
            raise NotFoundError(
                f"Prescription {prescription_id} was not found in your active hospital."
            )
        return _to_detail(detail)
