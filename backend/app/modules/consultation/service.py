"""Service layer enforcing doctor ownership, note versioning, and consultation lifecycle."""

import math

from app.core.exceptions import AuthorizationError, NotFoundError
from app.modules.consultation.repository import (
    ConsultationNoteRecord,
    ConsultationRepositoryProtocol,
    DoctorConsultationDetailRecord,
    DoctorConsultationSummaryRecord,
)
from app.modules.consultation.schemas import (
    ConsultationNoteItem,
    DoctorConsultationCompleteRequest,
    DoctorConsultationDetailResponse,
    DoctorConsultationListResponse,
    DoctorConsultationNoteAmendRequest,
    DoctorConsultationNoteCreateRequest,
    DoctorConsultationNoteDraftUpdateRequest,
    DoctorConsultationStartRequest,
    DoctorConsultationStatusCounts,
    DoctorConsultationSummary,
    EligibleConsultationAppointmentItem,
    format_consultation_note_text,
    parse_soap_note_sections,
)
from app.modules.hospital.context import HospitalContext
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


def _to_summary(record: DoctorConsultationSummaryRecord) -> DoctorConsultationSummary:
    return DoctorConsultationSummary(
        consultation_id=record.consultation_id,
        appointment_id=record.appointment_id,
        patient_id=record.patient_id,
        patient_name=record.patient_name,
        medical_record_number=record.medical_record_number,
        date_of_birth=record.date_of_birth,
        doctor_id=record.doctor_id,
        doctor_name=_format_doctor_name(record.doctor_name),
        hospital_id=record.hospital_id,
        hospital_name=record.hospital_name,
        appointment_mode=record.appointment_mode,
        appointment_status=record.appointment_status,
        slot_date=record.start_at.date(),
        start_time=record.start_at.time(),
        end_time=record.end_at.time(),
        consultation_status=record.consultation_status,
        started_at=record.started_at,
        completed_at=record.completed_at,
        note_count=record.note_count,
        latest_note_version=record.latest_note_version,
        latest_note_preview=record.latest_note_preview,
    )


def _to_note_item(record: ConsultationNoteRecord) -> ConsultationNoteItem:
    subjective, objective, assessment, plan = parse_soap_note_sections(record.note_text)
    return ConsultationNoteItem(
        note_id=record.note_id,
        consultation_id=record.consultation_id,
        version_no=record.version_no,
        note_status=record.note_status,
        amended_from_note_id=record.amended_from_note_id,
        amendment_reason=record.amendment_reason,
        author_doctor_id=record.author_doctor_id,
        author_doctor_name=_format_doctor_name(record.author_doctor_name),
        note_text=record.note_text,
        symptoms=subjective,
        clinical_observations=objective,
        assessment_notes=assessment,
        subjective=subjective,
        objective=objective,
        assessment=assessment,
        plan=plan,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _to_detail(record: DoctorConsultationDetailRecord) -> DoctorConsultationDetailResponse:
    summary = _to_summary(record.summary)
    return DoctorConsultationDetailResponse(
        **summary.model_dump(),
        notes=[_to_note_item(n) for n in record.notes],
        previous_consultations=[_to_summary(prev) for prev in record.previous_consultations],
    )


class DoctorConsultationService:
    """Business logic for hospital-scoped doctor consultations and versioned clinical notes."""

    def __init__(self, repository: ConsultationRepositoryProtocol) -> None:
        self._repository = repository

    def _require_doctor(self, context: HospitalContext) -> int:
        if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
            raise AuthorizationError("Authenticated doctor hospital context is required.")
        return context.doctor_id

    def list_my_consultations(
        self,
        *,
        context: HospitalContext,
        consultation_status: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> DoctorConsultationListResponse:
        """List consultations owned by the authenticated doctor in the active hospital."""
        doctor_id = self._require_doctor(context)
        page_record = self._repository.list_consultations(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            consultation_status=consultation_status,
            search=search,
            page=page,
            page_size=page_size,
        )
        if page_record is None:
            raise NotFoundError("Doctor roster membership was not found in the active hospital.")

        total_pages = (
            max(1, math.ceil(page_record.total / page_size)) if page_record.total > 0 else 1
        )
        return DoctorConsultationListResponse(
            items=[_to_summary(item) for item in page_record.items],
            total=page_record.total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            status_counts=DoctorConsultationStatusCounts(
                open=page_record.status_counts.open,
                completed=page_record.status_counts.completed,
            ),
        )

    def list_eligible_appointments(
        self,
        *,
        context: HospitalContext,
    ) -> list[EligibleConsultationAppointmentItem]:
        """Return Booked doctor-owned appointments without an active consultation."""
        doctor_id = self._require_doctor(context)
        rows = self._repository.list_eligible_appointments(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
        )
        if rows is None:
            raise NotFoundError("Doctor roster membership was not found in the active hospital.")

        return [
            EligibleConsultationAppointmentItem(
                appointment_id=row.appointment_id,
                slot_id=row.slot_id,
                slot_date=row.start_at.date(),
                start_time=row.start_at.time(),
                end_time=row.end_at.time(),
                start_at=row.start_at,
                end_at=row.end_at,
                patient_id=row.patient_id,
                patient_name=row.patient_name,
                medical_record_number=row.medical_record_number,
                date_of_birth=row.date_of_birth,
                appointment_mode=row.appointment_mode,
                appointment_status=row.appointment_status,
            )
            for row in rows
        ]

    def start_consultation(
        self,
        *,
        context: HospitalContext,
        payload: DoctorConsultationStartRequest,
        source_ip: str,
        correlation_id: str | None = None,
    ) -> DoctorConsultationDetailResponse:
        """Start an Open consultation for an eligible Booked appointment."""
        doctor_id = self._require_doctor(context)
        formatted_note = format_consultation_note_text(
            symptoms=payload.symptoms,
            clinical_observations=payload.clinical_observations,
            assessment_notes=payload.assessment_notes,
            subjective=payload.subjective,
            objective=payload.objective,
            assessment=payload.assessment,
            plan=payload.plan,
            note_text=payload.note_text,
        )
        detail = self._repository.start_consultation(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            appointment_id=payload.appointment_id,
            initial_note_text=formatted_note or None,
            source_ip=source_ip,
            correlation_id=correlation_id,
        )
        if detail is None:
            raise NotFoundError(
                f"Appointment {payload.appointment_id} was not found for your roster."
            )
        return _to_detail(detail)

    def get_my_consultation_detail(
        self,
        *,
        context: HospitalContext,
        consultation_id: int,
        source_ip: str,
    ) -> DoctorConsultationDetailResponse:
        """Return full consultation record and note versions with audited View access."""
        doctor_id = self._require_doctor(context)
        detail = self._repository.get_consultation_detail(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            consultation_id=consultation_id,
            source_ip=source_ip,
        )
        if detail is None:
            raise NotFoundError(
                f"Consultation {consultation_id} was not found in your active hospital."
            )
        return _to_detail(detail)

    def add_consultation_note(
        self,
        *,
        context: HospitalContext,
        consultation_id: int,
        payload: DoctorConsultationNoteCreateRequest,
        source_ip: str,
        correlation_id: str | None = None,
    ) -> ConsultationNoteItem:
        """Append an immutable versioned note to an Open consultation."""
        doctor_id = self._require_doctor(context)
        formatted_note = format_consultation_note_text(
            symptoms=payload.symptoms,
            clinical_observations=payload.clinical_observations,
            assessment_notes=payload.assessment_notes,
            subjective=payload.subjective,
            objective=payload.objective,
            assessment=payload.assessment,
            plan=payload.plan,
            note_text=payload.note_text,
        )
        record = self._repository.add_consultation_note(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            consultation_id=consultation_id,
            note_text=formatted_note,
            note_status=payload.note_status,
            source_ip=source_ip,
            correlation_id=correlation_id,
        )
        if record is None:
            raise NotFoundError(
                f"Consultation {consultation_id} was not found in your active hospital."
            )
        return _to_note_item(record)

    def update_draft_note(
        self,
        *,
        context: HospitalContext,
        consultation_id: int,
        note_id: int,
        payload: DoctorConsultationNoteDraftUpdateRequest,
        source_ip: str,
        correlation_id: str | None = None,
    ) -> ConsultationNoteItem:
        """Update an editable Draft note before finalization."""
        doctor_id = self._require_doctor(context)
        formatted_note = format_consultation_note_text(
            symptoms=payload.symptoms,
            clinical_observations=payload.clinical_observations,
            assessment_notes=payload.assessment_notes,
            subjective=payload.subjective,
            objective=payload.objective,
            assessment=payload.assessment,
            plan=payload.plan,
            note_text=payload.note_text,
        )
        record = self._repository.update_draft_note(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            consultation_id=consultation_id,
            note_id=note_id,
            note_text=formatted_note,
            expected_updated_at=payload.expected_updated_at,
            source_ip=source_ip,
            correlation_id=correlation_id,
        )
        if record is None:
            raise NotFoundError(
                f"Consultation note {note_id} was not found in your active hospital."
            )
        return _to_note_item(record)

    def finalize_draft_note(
        self,
        *,
        context: HospitalContext,
        consultation_id: int,
        note_id: int,
        source_ip: str,
        correlation_id: str | None = None,
    ) -> ConsultationNoteItem:
        """Finalize a Draft clinical note so it becomes immutable."""
        doctor_id = self._require_doctor(context)
        record = self._repository.finalize_draft_note(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            consultation_id=consultation_id,
            note_id=note_id,
            source_ip=source_ip,
            correlation_id=correlation_id,
        )
        if record is None:
            raise NotFoundError(
                f"Consultation note {note_id} was not found in your active hospital."
            )
        return _to_note_item(record)

    def amend_consultation_note(
        self,
        *,
        context: HospitalContext,
        consultation_id: int,
        note_id: int,
        payload: DoctorConsultationNoteAmendRequest,
        source_ip: str,
        correlation_id: str | None = None,
    ) -> ConsultationNoteItem:
        """Create a controlled post-finalization amendment linked to an immutable note."""
        doctor_id = self._require_doctor(context)
        formatted_note = format_consultation_note_text(
            symptoms=payload.symptoms,
            clinical_observations=payload.clinical_observations,
            assessment_notes=payload.assessment_notes,
            subjective=payload.subjective,
            objective=payload.objective,
            assessment=payload.assessment,
            plan=payload.plan,
            note_text=payload.note_text,
        )
        record = self._repository.amend_consultation_note(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            consultation_id=consultation_id,
            original_note_id=note_id,
            note_text=formatted_note,
            amendment_reason=payload.amendment_reason,
            source_ip=source_ip,
            correlation_id=correlation_id,
        )
        if record is None:
            raise NotFoundError(
                f"Consultation note {note_id} was not found in your active hospital."
            )
        return _to_note_item(record)

    def complete_consultation(
        self,
        *,
        context: HospitalContext,
        consultation_id: int,
        payload: DoctorConsultationCompleteRequest | None,
        source_ip: str,
        correlation_id: str | None = None,
    ) -> DoctorConsultationDetailResponse:
        """Complete an Open consultation and its linked Booked appointment."""
        doctor_id = self._require_doctor(context)
        base_summary = (
            payload.completion_summary.strip()
            if payload and payload.completion_summary and payload.completion_summary.strip()
            else None
        )
        summary_text: str | None
        if payload and payload.digital_attestation:
            att_text = (
                payload.attestation_statement.strip()
                if payload.attestation_statement and payload.attestation_statement.strip()
                else "Digitally attested by attending physician"
            )
            summary_text = f"{base_summary} [{att_text}]" if base_summary else att_text
        else:
            summary_text = base_summary
        detail = self._repository.complete_consultation(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            consultation_id=consultation_id,
            completion_summary=summary_text,
            source_ip=source_ip,
            correlation_id=correlation_id,
        )
        if detail is None:
            raise NotFoundError(
                f"Consultation {consultation_id} was not found in your active hospital."
            )
        return _to_detail(detail)
