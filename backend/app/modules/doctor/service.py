"""Service layer for authenticated Doctor self-service operations."""

import math

from app.core.exceptions import AuthorizationError, NotFoundError
from app.modules.doctor.repository import (
    DoctorProfileRecord,
    DoctorRepositoryProtocol,
    EntitledPatientSummaryRecord,
)
from app.modules.doctor.schemas import (
    DoctorDepartmentRef,
    DoctorEntitledPatientDetailResponse,
    DoctorEntitledPatientListResponse,
    DoctorEntitledPatientSummary,
    DoctorPatientAppointmentItem,
    DoctorPatientConsultationItem,
    DoctorPatientConsultationNoteItem,
    DoctorPatientDocumentItem,
    DoctorPatientPrescriptionItem,
    DoctorPatientPrescriptionItemDetail,
    DoctorProfileResponse,
    DoctorProfileUpdateRequest,
    DoctorSpecializationRef,
)
from app.modules.hospital.context import HospitalContext
from app.shared.constants.roles import RoleName

_CLINICAL_SCHEMA_NOTES = (
    "Dedicated allergy, diagnosis, and problem-list tables are not present in the current "
    "database schema; patient clinical context is displayed from consultations, notes, "
    "prescriptions, and released medical documents."
)


def _format_doctor_full_name(first_name: str, last_name: str) -> str:
    combined = f"{first_name.strip()} {last_name.strip()}".strip()
    if not combined:
        return ""
    lowered = combined.lower()
    if lowered.startswith("dr.") or lowered.startswith("dr "):
        return combined
    return f"Dr. {combined}"


def _format_doctor_display_name(raw_name: str) -> str:
    cleaned = " ".join(raw_name.strip().split())
    if not cleaned:
        return ""
    lowered = cleaned.lower()
    if lowered.startswith("dr. dr. ") or lowered.startswith("dr dr "):
        return f"Dr. {cleaned[7:].lstrip()}".strip()
    if lowered.startswith("dr.") or lowered.startswith("dr "):
        return cleaned
    return f"Dr. {cleaned}"


def _to_profile_response(record: DoctorProfileRecord) -> DoctorProfileResponse:
    return DoctorProfileResponse(
        doctor_id=record.doctor_id,
        user_id=record.user_id,
        first_name=record.first_name,
        last_name=record.last_name,
        full_name=_format_doctor_full_name(record.first_name, record.last_name),
        email=record.email,
        professional_registration_no=record.professional_registration_no,
        profile_summary=record.profile_summary,
        qualifications=record.qualifications,
        experience_years=record.experience_years,
        languages_spoken=record.languages_spoken,
        has_profile_photo=record.has_profile_photo,
        account_status=record.account_status,
        doctor_status=record.doctor_status,
        hospital_doctor_status=record.hospital_doctor_status,
        is_online_enabled=record.is_online_enabled,
        hospital_id=record.hospital_id,
        hospital_code=record.hospital_code,
        hospital_name=record.hospital_name,
        joined_at=record.joined_at,
        activated_at=record.activated_at,
        departments=[
            DoctorDepartmentRef(
                department_id=dept.department_id,
                department_name=dept.department_name,
                is_active=dept.is_active,
            )
            for dept in record.departments
        ],
        specializations=[
            DoctorSpecializationRef(
                specialization_id=spec.specialization_id,
                specialization_name=spec.specialization_name,
                source_type=spec.source_type,
                is_active=spec.is_active,
            )
            for spec in record.specializations
        ],
    )


class DoctorService:
    """Enforces authenticated doctor ownership and hospital-scoped profile operations."""

    def __init__(self, repository: DoctorRepositoryProtocol) -> None:
        self._repository = repository

    def _require_doctor(self, context: HospitalContext) -> int:
        if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
            raise AuthorizationError("Authenticated doctor hospital context is required.")
        return context.doctor_id

    def get_my_profile(self, *, context: HospitalContext) -> DoctorProfileResponse:
        """Return the authenticated doctor's profile in the active hospital context."""
        doctor_id = self._require_doctor(context)
        record = self._repository.get_doctor_profile(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
        )
        if record is None or record.doctor_id != doctor_id:
            raise NotFoundError("Doctor profile was not found in the active hospital.")

        return _to_profile_response(record)

    def update_my_profile(
        self,
        *,
        context: HospitalContext,
        payload: DoctorProfileUpdateRequest,
        correlation_id: str | None = None,
    ) -> DoctorProfileResponse:
        """Update permitted profile fields for the authenticated doctor only."""
        doctor_id = self._require_doctor(context)
        updates: dict[str, object] = {}
        if "profile_summary" in payload.model_fields_set:
            updates["profile_summary"] = payload.profile_summary
        if "qualifications" in payload.model_fields_set:
            updates["qualifications"] = payload.qualifications
        if "experience_years" in payload.model_fields_set:
            updates["experience_years"] = payload.experience_years
        if "languages_spoken" in payload.model_fields_set:
            updates["languages_spoken"] = payload.languages_spoken

        record = self._repository.update_doctor_profile(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            updates=updates,
            correlation_id=correlation_id,
        )
        if record is None or record.doctor_id != doctor_id:
            raise NotFoundError("Doctor profile was not found in the active hospital.")

        return _to_profile_response(record)

    def _to_patient_summary(
        self, record: EntitledPatientSummaryRecord
    ) -> DoctorEntitledPatientSummary:
        return DoctorEntitledPatientSummary(
            patient_id=record.patient_id,
            first_name=record.first_name,
            last_name=record.last_name,
            full_name=f"{record.first_name} {record.last_name}".strip(),
            medical_record_number=record.medical_record_number,
            date_of_birth=record.date_of_birth,
            is_active=record.is_active,
            enrolled_at=record.enrolled_at,
            appointment_count=record.appointment_count,
            upcoming_appointments_count=record.upcoming_appointments_count,
            last_visit_at=record.last_visit_at,
        )

    def list_entitled_patients(
        self,
        *,
        context: HospitalContext,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> DoctorEntitledPatientListResponse:
        """List entitled patients scoped strictly to the doctor and active hospital."""
        doctor_id = self._require_doctor(context)
        page_record = self._repository.list_entitled_patients(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            search=search,
            page=page,
            page_size=page_size,
        )
        if page_record is None:
            raise NotFoundError("Doctor roster membership was not found in the active hospital.")

        total_pages = (
            max(1, math.ceil(page_record.total / page_size)) if page_record.total > 0 else 1
        )
        return DoctorEntitledPatientListResponse(
            items=[self._to_patient_summary(item) for item in page_record.items],
            total=page_record.total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    def get_entitled_patient_detail(
        self,
        *,
        context: HospitalContext,
        patient_id: int,
        source_ip: str,
    ) -> DoctorEntitledPatientDetailResponse:
        """Return audited clinical history for one entitled patient in the active hospital."""
        doctor_id = self._require_doctor(context)
        detail = self._repository.get_entitled_patient_detail(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            patient_id=patient_id,
            source_ip=source_ip,
        )
        summary = detail.summary
        return DoctorEntitledPatientDetailResponse(
            patient_id=summary.patient_id,
            first_name=summary.first_name,
            last_name=summary.last_name,
            full_name=f"{summary.first_name} {summary.last_name}".strip(),
            medical_record_number=summary.medical_record_number,
            date_of_birth=summary.date_of_birth,
            is_active=summary.is_active,
            enrolled_at=summary.enrolled_at,
            appointment_count=summary.appointment_count,
            upcoming_appointments_count=summary.upcoming_appointments_count,
            last_visit_at=summary.last_visit_at,
            hospital_id=detail.hospital_id,
            hospital_name=detail.hospital_name,
            appointments=[
                DoctorPatientAppointmentItem(
                    appointment_id=a.appointment_id,
                    slot_id=a.slot_id,
                    slot_date=a.start_at.date(),
                    start_time=a.start_at.time(),
                    end_time=a.end_at.time(),
                    start_at=a.start_at,
                    end_at=a.end_at,
                    appointment_mode=a.appointment_mode,
                    appointment_status=a.appointment_status,
                    is_upcoming=a.is_upcoming,
                )
                for a in detail.appointments
            ],
            consultations=[
                DoctorPatientConsultationItem(
                    consultation_id=c.consultation_id,
                    appointment_id=c.appointment_id,
                    doctor_id=c.doctor_id,
                    doctor_name=_format_doctor_display_name(c.doctor_name),
                    consultation_status=c.consultation_status,
                    started_at=c.started_at,
                    completed_at=c.completed_at,
                    notes=[
                        DoctorPatientConsultationNoteItem(
                            note_id=n.note_id,
                            version_no=n.version_no,
                            author_doctor_id=n.author_doctor_id,
                            author_doctor_name=_format_doctor_display_name(n.author_doctor_name),
                            note_text=n.note_text,
                            created_at=n.created_at,
                        )
                        for n in c.notes
                    ],
                )
                for c in detail.consultations
            ],
            prescriptions=[
                DoctorPatientPrescriptionItem(
                    prescription_id=rx.prescription_id,
                    prescription_number=rx.prescription_number,
                    consultation_id=rx.consultation_id,
                    doctor_id=rx.doctor_id,
                    doctor_name=_format_doctor_display_name(rx.doctor_name),
                    prescription_status=rx.prescription_status,
                    prescribed_at=rx.prescribed_at,
                    supersedes_prescription_id=rx.supersedes_prescription_id,
                    items=[
                        DoctorPatientPrescriptionItemDetail(
                            prescription_item_id=item.prescription_item_id,
                            medication_name=item.medication_name,
                            dosage=item.dosage,
                            frequency=item.frequency,
                            duration=item.duration,
                            instructions=item.instructions,
                            display_order=item.display_order,
                        )
                        for item in rx.items
                    ],
                )
                for rx in detail.prescriptions
            ],
            released_documents=[
                DoctorPatientDocumentItem(
                    medical_document_id=doc.medical_document_id,
                    consultation_id=doc.consultation_id,
                    document_type=doc.document_type,
                    original_file_name=doc.original_file_name,
                    content_type=doc.content_type,
                    uploaded_at=doc.uploaded_at,
                    is_released=doc.is_released,
                )
                for doc in detail.released_documents
            ],
            clinical_schema_notes=_CLINICAL_SCHEMA_NOTES,
        )
