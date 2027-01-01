"""Read-only Patient Medical Records (Completed Consultations) & Prescriptions Service."""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.modules.appointment.models import Appointment
from app.modules.audit.models import PatientRecordAccessLog
from app.modules.consultation.models import Consultation, ConsultationNote
from app.modules.doctor.models import Doctor
from app.modules.hospital.models import Hospital, HospitalPatient
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.patient.clinical_records_schemas import (
    PatientConsultationNoteSummary,
    PatientMedicalRecordDetailResponse,
    PatientMedicalRecordItem,
    PatientMedicalRecordListResponse,
    PatientPrescriptionItemDetail,
    PatientPrescriptionListResponse,
    PatientPrescriptionSummary,
)
from app.modules.patient.models import Patient
from app.modules.prescription.models import Prescription, PrescriptionItem
from app.modules.prescription.pdf import build_prescription_pdf
from app.modules.prescription.schemas import (
    DoctorPrescriptionDetailResponse,
    DoctorPrescriptionItemResponse,
)
from app.modules.scheduling.models import AppointmentSlot
from app.shared.constants.statuses import AccessAction, ConsultationStatus, PrescriptionStatus
from app.shared.utilities.pagination import PageParams, PaginatedResponse

_PATIENT_VISIBLE_NOTE_STATUSES: tuple[str, ...] = ("Finalized", "Amended")
_PATIENT_VISIBLE_RX_STATUSES: tuple[str, ...] = (
    PrescriptionStatus.ISSUED.value,
    PrescriptionStatus.AMENDED.value,
)


def _format_doctor_name(doc: Doctor) -> str:
    full = f"{doc.first_name.strip()} {doc.last_name.strip()}".strip()
    return full if full.lower().startswith("dr.") else f"Dr. {full}"


def _preview_text(raw: str | None, *, limit: int = 180) -> str | None:
    if not raw:
        return None
    cleaned = " ".join(raw.strip().split())
    if len(cleaned) <= limit:
        return cleaned
    return f"{cleaned[: limit - 1].rstrip()}…"


class PatientClinicalRecordsService:
    """Provides patient-owned read-only access to completed consultations and issued Rx."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _require_patient_id(self, principal: AuthenticatedPrincipal) -> int:
        if principal.patient_id is None or principal.patient_id <= 0:
            raise NotFoundError("Patient profile was not found.")
        return principal.patient_id

    def list_medical_records(
        self,
        principal: AuthenticatedPrincipal,
        *,
        hospital_id: int | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PatientMedicalRecordListResponse:
        """List completed consultations owned by the authenticated patient."""
        patient_id = self._require_patient_id(principal)
        params = PageParams(page=page, page_size=page_size)

        stmt = (
            select(Consultation, Doctor, Hospital)
            .join(Doctor, Doctor.doctor_id == Consultation.doctor_id)
            .join(Hospital, Hospital.hospital_id == Consultation.hospital_id)
            .where(
                Consultation.patient_id == patient_id,
                Consultation.consultation_status == ConsultationStatus.COMPLETED.value,
            )
            .order_by(Consultation.started_at.desc(), Consultation.consultation_id.desc())
        )
        if hospital_id is not None:
            stmt = stmt.where(Consultation.hospital_id == hospital_id)

        rows = self._session.execute(stmt).all()
        total_items = len(rows)
        page_rows = rows[params.offset : params.offset + params.page_size]

        consult_ids = [c.consultation_id for c, _, _ in page_rows]
        notes_by_consult: dict[int, list[ConsultationNote]] = defaultdict(list)
        if consult_ids:
            note_rows = self._session.execute(
                select(ConsultationNote)
                .where(
                    ConsultationNote.consultation_id.in_(consult_ids),
                    ConsultationNote.note_status.in_(_PATIENT_VISIBLE_NOTE_STATUSES),
                )
                .order_by(ConsultationNote.version_no.desc())
            ).scalars()
            for n in note_rows:
                notes_by_consult[n.consultation_id].append(n)

        items = []
        for consult, doc, hosp in page_rows:
            notes = notes_by_consult.get(consult.consultation_id, [])
            items.append(
                PatientMedicalRecordItem(
                    consultation_id=consult.consultation_id,
                    appointment_id=consult.appointment_id,
                    hospital_id=hosp.hospital_id,
                    hospital_name=hosp.hospital_name,
                    doctor_id=doc.doctor_id,
                    doctor_name=_format_doctor_name(doc),
                    doctor_qualifications=doc.qualifications,
                    started_at=consult.started_at,
                    completed_at=consult.completed_at,
                    notes_count=len(notes),
                    latest_note_preview=_preview_text(notes[0].note_text) if notes else None,
                )
            )

        return PatientMedicalRecordListResponse(
            items=items,
            meta=PaginatedResponse.create(items=items, total_items=total_items, params=params).meta,
        )

    def get_medical_record_detail(
        self,
        principal: AuthenticatedPrincipal,
        consultation_id: int,
        *,
        source_ip: str = "unknown",
    ) -> PatientMedicalRecordDetailResponse:
        """Return full patient-visible details for one completed consultation."""
        patient_id = self._require_patient_id(principal)
        if consultation_id <= 0:
            raise NotFoundError("Medical record was not found.")

        row = self._session.execute(
            select(Consultation, Doctor, Hospital)
            .join(Doctor, Doctor.doctor_id == Consultation.doctor_id)
            .join(Hospital, Hospital.hospital_id == Consultation.hospital_id)
            .where(
                Consultation.consultation_id == consultation_id,
                Consultation.patient_id == patient_id,
                Consultation.consultation_status == ConsultationStatus.COMPLETED.value,
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError("Medical record was not found.")

        consult, doc, hosp = row
        note_rows = self._session.execute(
            select(ConsultationNote)
            .where(
                ConsultationNote.consultation_id == consult.consultation_id,
                ConsultationNote.note_status.in_(_PATIENT_VISIBLE_NOTE_STATUSES),
            )
            .order_by(ConsultationNote.version_no.asc())
        ).scalars()
        notes = [
            PatientConsultationNoteSummary(
                note_id=n.note_id,
                version_no=n.version_no,
                note_status=n.note_status,
                note_text=n.note_text,
                created_at=n.created_at,
            )
            for n in note_rows
        ]

        self._session.add(
            PatientRecordAccessLog(
                patient_id=patient_id,
                actor_user_id=principal.user_id,
                actor_role="Patient",
                resource_type="Consultation",
                resource_id=str(consult.consultation_id),
                access_action=AccessAction.VIEW.value,
                source_ip_address=source_ip,
                hospital_id=consult.hospital_id,
            )
        )
        self._session.commit()

        return PatientMedicalRecordDetailResponse(
            consultation_id=consult.consultation_id,
            appointment_id=consult.appointment_id,
            hospital_id=hosp.hospital_id,
            hospital_name=hosp.hospital_name,
            doctor_id=doc.doctor_id,
            doctor_name=_format_doctor_name(doc),
            doctor_qualifications=doc.qualifications,
            started_at=consult.started_at,
            completed_at=consult.completed_at,
            notes=notes,
        )

    def list_prescriptions(
        self,
        principal: AuthenticatedPrincipal,
        *,
        hospital_id: int | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PatientPrescriptionListResponse:
        """List issued or amended prescriptions owned by the authenticated patient."""
        patient_id = self._require_patient_id(principal)
        params = PageParams(page=page, page_size=page_size)

        stmt = (
            select(Prescription, Doctor, Hospital)
            .join(Doctor, Doctor.doctor_id == Prescription.doctor_id)
            .join(Hospital, Hospital.hospital_id == Prescription.hospital_id)
            .where(
                Prescription.patient_id == patient_id,
                Prescription.prescription_status.in_(_PATIENT_VISIBLE_RX_STATUSES),
            )
            .order_by(Prescription.prescribed_at.desc(), Prescription.prescription_id.desc())
        )
        if hospital_id is not None:
            stmt = stmt.where(Prescription.hospital_id == hospital_id)

        rows = self._session.execute(stmt).all()
        total_items = len(rows)
        page_rows = rows[params.offset : params.offset + params.page_size]

        rx_ids = [rx.prescription_id for rx, _, _ in page_rows]
        items_by_rx: dict[int, list[PatientPrescriptionItemDetail]] = defaultdict(list)
        if rx_ids:
            item_rows = self._session.execute(
                select(PrescriptionItem)
                .where(PrescriptionItem.prescription_id.in_(rx_ids))
                .order_by(PrescriptionItem.display_order.asc())
            ).scalars()
            for it in item_rows:
                items_by_rx[it.prescription_id].append(
                    PatientPrescriptionItemDetail(
                        prescription_item_id=it.prescription_item_id,
                        medication_name=it.medication_name,
                        dosage=it.dosage,
                        frequency=it.frequency,
                        duration=it.duration,
                        instructions=it.instructions,
                        display_order=it.display_order,
                    )
                )

        items = [
            PatientPrescriptionSummary(
                prescription_id=rx.prescription_id,
                prescription_number=rx.prescription_number,
                consultation_id=rx.consultation_id,
                hospital_id=hosp.hospital_id,
                hospital_name=hosp.hospital_name,
                doctor_id=doc.doctor_id,
                doctor_name=_format_doctor_name(doc),
                prescribed_at=rx.prescribed_at,
                prescription_status=rx.prescription_status,
                items_count=len(items_by_rx.get(rx.prescription_id, [])),
                items=items_by_rx.get(rx.prescription_id, []),
            )
            for rx, doc, hosp in page_rows
        ]

        return PatientPrescriptionListResponse(
            items=items,
            meta=PaginatedResponse.create(items=items, total_items=total_items, params=params).meta,
        )

    def get_prescription_detail(
        self,
        principal: AuthenticatedPrincipal,
        prescription_id: int,
        *,
        source_ip: str = "unknown",
    ) -> PatientPrescriptionSummary:
        """Return one issued or amended prescription owned by the authenticated patient."""
        patient_id = self._require_patient_id(principal)
        if prescription_id <= 0:
            raise NotFoundError("Prescription was not found.")

        row = self._session.execute(
            select(Prescription, Doctor, Hospital)
            .join(Doctor, Doctor.doctor_id == Prescription.doctor_id)
            .join(Hospital, Hospital.hospital_id == Prescription.hospital_id)
            .where(
                Prescription.prescription_id == prescription_id,
                Prescription.patient_id == patient_id,
                Prescription.prescription_status.in_(_PATIENT_VISIBLE_RX_STATUSES),
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError("Prescription was not found.")

        rx, doc, hosp = row
        item_rows = self._session.execute(
            select(PrescriptionItem)
            .where(PrescriptionItem.prescription_id == rx.prescription_id)
            .order_by(PrescriptionItem.display_order.asc())
        ).scalars()
        items = [
            PatientPrescriptionItemDetail(
                prescription_item_id=it.prescription_item_id,
                medication_name=it.medication_name,
                dosage=it.dosage,
                frequency=it.frequency,
                duration=it.duration,
                instructions=it.instructions,
                display_order=it.display_order,
            )
            for it in item_rows
        ]

        self._session.add(
            PatientRecordAccessLog(
                patient_id=patient_id,
                actor_user_id=principal.user_id,
                actor_role="Patient",
                resource_type="Prescription",
                resource_id=str(rx.prescription_id),
                access_action=AccessAction.VIEW.value,
                source_ip_address=source_ip,
                hospital_id=rx.hospital_id,
            )
        )
        self._session.commit()

        return PatientPrescriptionSummary(
            prescription_id=rx.prescription_id,
            prescription_number=rx.prescription_number,
            consultation_id=rx.consultation_id,
            hospital_id=hosp.hospital_id,
            hospital_name=hosp.hospital_name,
            doctor_id=doc.doctor_id,
            doctor_name=_format_doctor_name(doc),
            prescribed_at=rx.prescribed_at,
            prescription_status=rx.prescription_status,
            items_count=len(items),
            items=items,
        )

    def build_prescription_pdf_bytes(
        self,
        principal: AuthenticatedPrincipal,
        prescription_id: int,
        *,
        source_ip: str = "unknown",
    ) -> tuple[str, bytes]:
        """Generate a PDF 1.4 document for an issued/amended patient prescription."""
        patient_id = self._require_patient_id(principal)
        if prescription_id <= 0:
            raise NotFoundError("Prescription was not found.")

        row = self._session.execute(
            select(
                Prescription,
                Doctor,
                Hospital,
                Patient,
                Consultation,
                Appointment,
                AppointmentSlot,
            )
            .join(Doctor, Doctor.doctor_id == Prescription.doctor_id)
            .join(Hospital, Hospital.hospital_id == Prescription.hospital_id)
            .join(Patient, Patient.patient_id == Prescription.patient_id)
            .join(Consultation, Consultation.consultation_id == Prescription.consultation_id)
            .join(Appointment, Appointment.appointment_id == Consultation.appointment_id)
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .where(
                Prescription.prescription_id == prescription_id,
                Prescription.patient_id == patient_id,
                Prescription.prescription_status.in_(_PATIENT_VISIBLE_RX_STATUSES),
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError("Prescription was not found.")

        rx, doc, hosp, pat, _consult, appt, slot = row
        hp = self._session.execute(
            select(HospitalPatient).where(
                HospitalPatient.hospital_id == hosp.hospital_id,
                HospitalPatient.patient_id == pat.patient_id,
            )
        ).scalar_one_or_none()

        item_rows = list(
            self._session.execute(
                select(PrescriptionItem)
                .where(PrescriptionItem.prescription_id == rx.prescription_id)
                .order_by(PrescriptionItem.display_order.asc())
            ).scalars()
        )

        detail_dto = DoctorPrescriptionDetailResponse(
            prescription_id=rx.prescription_id,
            prescription_number=rx.prescription_number,
            consultation_id=rx.consultation_id,
            consultation_status=_consult.consultation_status,
            consultation_started_at=_consult.started_at,
            appointment_id=appt.appointment_id,
            patient_id=pat.patient_id,
            patient_name=f"{pat.first_name} {pat.last_name}".strip(),
            medical_record_number=hp.medical_record_number if hp else None,
            date_of_birth=pat.date_of_birth,
            doctor_id=doc.doctor_id,
            doctor_name=_format_doctor_name(doc),
            hospital_id=hosp.hospital_id,
            hospital_name=hosp.hospital_name,
            slot_date=slot.start_at.date(),
            start_time=slot.start_at.time(),
            end_time=slot.end_at.time(),
            appointment_mode=appt.appointment_mode,
            prescription_status=rx.prescription_status,
            prescribed_at=rx.prescribed_at,
            supersedes_prescription_id=rx.supersedes_prescription_id,
            item_count=len(item_rows),
            items=[
                DoctorPrescriptionItemResponse(
                    prescription_item_id=it.prescription_item_id,
                    medication_name=it.medication_name,
                    dosage=it.dosage,
                    frequency=it.frequency,
                    duration=it.duration,
                    instructions=it.instructions,
                    display_order=it.display_order,
                )
                for it in item_rows
            ],
        )

        self._session.add(
            PatientRecordAccessLog(
                patient_id=patient_id,
                actor_user_id=principal.user_id,
                actor_role="Patient",
                resource_type="Prescription",
                resource_id=str(rx.prescription_id),
                access_action=AccessAction.VIEW.value,
                source_ip_address=source_ip,
                hospital_id=rx.hospital_id,
            )
        )
        self._session.commit()

        return rx.prescription_number, build_prescription_pdf(detail_dto)
