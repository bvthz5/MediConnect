"""SQLAlchemy repository for Doctor Medical Investigations & Documents."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import exists, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AuthorizationError, DomainValidationError, NotFoundError
from app.modules.appointment.models import Appointment
from app.modules.audit.models import AuditEvent, PatientRecordAccessLog
from app.modules.consultation.models import Consultation
from app.modules.doctor.models import Doctor
from app.modules.documents.models import InvestigationRequest, MedicalDocument
from app.modules.hospital.models import HospitalPatient
from app.modules.patient.models import Patient
from app.shared.constants.roles import RoleName

_CARE_ELIGIBLE_APPOINTMENT_STATUSES: tuple[str, ...] = ("Booked", "Completed", "NoShow")


@dataclass(frozen=True, slots=True)
class DocumentRow:
    """Plain data projection of MedicalDocument."""

    medical_document_id: int
    hospital_id: int
    patient_id: int
    consultation_id: int | None
    uploaded_by_user_id: int
    document_type: str
    original_file_name: str
    blob_object_key: str
    content_type: str
    uploaded_at: datetime
    is_released: bool


@dataclass(frozen=True, slots=True)
class InvestigationRow:
    """Plain data projection of InvestigationRequest with patient & document context."""

    investigation_request_id: int
    hospital_id: int
    patient_id: int
    patient_name: str
    medical_record_number: str | None
    doctor_id: int
    consultation_id: int | None
    medical_document_id: int | None
    document: DocumentRow | None
    investigation_category: str
    test_name: str
    clinical_indication: str | None
    priority: str
    investigation_status: str
    findings_summary: str | None
    clinical_interpretation: str | None
    requested_at: datetime
    completed_at: datetime | None
    updated_at: datetime


def _utc_naive_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _to_document_row(doc: MedicalDocument) -> DocumentRow:
    return DocumentRow(
        medical_document_id=doc.medical_document_id,
        hospital_id=doc.hospital_id,
        patient_id=doc.patient_id,
        consultation_id=doc.consultation_id,
        uploaded_by_user_id=doc.uploaded_by_user_id,
        document_type=doc.document_type,
        original_file_name=doc.original_file_name,
        blob_object_key=doc.blob_object_key,
        content_type=doc.content_type,
        uploaded_at=doc.uploaded_at,
        is_released=bool(doc.is_released),
    )


class SqlDocumentsRepository:
    """Hospital-scoped repository for doctor investigations and medical documents."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _require_doctor_id(self, user_id: int) -> int:
        doctor = self._session.execute(
            select(Doctor).where(Doctor.user_id == user_id)
        ).scalar_one_or_none()
        if doctor is None:
            raise AuthorizationError("Authenticated user does not have a Doctor profile.")
        return doctor.doctor_id

    def _ensure_patient_entitled(
        self,
        *,
        hospital_id: int,
        doctor_id: int,
        patient_id: int,
    ) -> tuple[Patient, str | None]:
        patient = self._session.execute(
            select(Patient).where(Patient.patient_id == patient_id)
        ).scalar_one_or_none()
        if patient is None:
            raise NotFoundError(f"Patient {patient_id} not found.")

        enrollment = self._session.execute(
            select(HospitalPatient).where(
                HospitalPatient.hospital_id == hospital_id,
                HospitalPatient.patient_id == patient_id,
                HospitalPatient.is_active.is_(True),
            )
        ).scalar_one_or_none()
        if enrollment is None:
            raise AuthorizationError("Patient is not enrolled in the active hospital.")

        has_appt = self._session.execute(
            select(
                exists().where(
                    Appointment.hospital_id == hospital_id,
                    Appointment.doctor_id == doctor_id,
                    Appointment.patient_id == patient_id,
                    Appointment.appointment_status.in_(_CARE_ELIGIBLE_APPOINTMENT_STATUSES),
                )
            )
        ).scalar_one()
        has_consult = self._session.execute(
            select(
                exists().where(
                    Consultation.hospital_id == hospital_id,
                    Consultation.doctor_id == doctor_id,
                    Consultation.patient_id == patient_id,
                )
            )
        ).scalar_one()
        if not (has_appt or has_consult):
            raise AuthorizationError(
                "You do not have an active care relationship with this patient in this hospital."
            )
        return patient, enrollment.medical_record_number

    def _validate_consultation_link(
        self,
        *,
        hospital_id: int,
        doctor_id: int,
        patient_id: int,
        consultation_id: int,
    ) -> None:
        consult = self._session.execute(
            select(Consultation).where(
                Consultation.consultation_id == consultation_id,
                Consultation.hospital_id == hospital_id,
                Consultation.doctor_id == doctor_id,
                Consultation.patient_id == patient_id,
            )
        ).scalar_one_or_none()
        if consult is None:
            raise DomainValidationError(
                "Consultation does not exist for this doctor, patient, and hospital."
            )

    def _validate_document_link(
        self,
        *,
        hospital_id: int,
        patient_id: int,
        medical_document_id: int,
    ) -> MedicalDocument:
        doc = self._session.execute(
            select(MedicalDocument).where(
                MedicalDocument.medical_document_id == medical_document_id,
                MedicalDocument.hospital_id == hospital_id,
                MedicalDocument.patient_id == patient_id,
            )
        ).scalar_one_or_none()
        if doc is None:
            raise DomainValidationError(
                "Medical document does not exist for this patient in the active hospital."
            )
        return doc

    def _record_access_log(
        self,
        *,
        hospital_id: int,
        patient_id: int,
        user_id: int,
        resource_type: str,
        resource_id: str,
        access_action: str,
        source_ip: str,
    ) -> None:
        self._session.add(
            PatientRecordAccessLog(
                hospital_id=hospital_id,
                patient_id=patient_id,
                actor_user_id=user_id,
                actor_role=RoleName.DOCTOR.value,
                resource_type=resource_type,
                resource_id=resource_id,
                access_action=access_action,
                source_ip_address=source_ip[:45],
            )
        )

    def _record_audit(
        self,
        *,
        hospital_id: int,
        user_id: int,
        event_type: str,
        entity_name: str,
        entity_id: str,
        summary: str,
        correlation_id: str | None,
    ) -> None:
        parsed_corr: uuid.UUID | None = None
        if correlation_id:
            try:
                parsed_corr = uuid.UUID(correlation_id)
            except ValueError:
                parsed_corr = None
        self._session.add(
            AuditEvent(
                hospital_id=hospital_id,
                actor_user_id=user_id,
                event_type=event_type,
                entity_name=entity_name,
                entity_id=entity_id,
                event_summary=summary[:500],
                correlation_id=parsed_corr,
            )
        )

    def _hydrate_investigation(self, req: InvestigationRequest) -> InvestigationRow:
        patient = self._session.execute(
            select(Patient).where(Patient.patient_id == req.patient_id)
        ).scalar_one()
        mrn = self._session.execute(
            select(HospitalPatient.medical_record_number).where(
                HospitalPatient.hospital_id == req.hospital_id,
                HospitalPatient.patient_id == req.patient_id,
            )
        ).scalar_one_or_none()
        doc_row: DocumentRow | None = None
        if req.medical_document_id is not None:
            doc = self._session.execute(
                select(MedicalDocument).where(
                    MedicalDocument.medical_document_id == req.medical_document_id
                )
            ).scalar_one_or_none()
            if doc is not None:
                doc_row = _to_document_row(doc)
        return InvestigationRow(
            investigation_request_id=req.investigation_request_id,
            hospital_id=req.hospital_id,
            patient_id=req.patient_id,
            patient_name=f"{patient.first_name} {patient.last_name}".strip(),
            medical_record_number=mrn,
            doctor_id=req.doctor_id,
            consultation_id=req.consultation_id,
            medical_document_id=req.medical_document_id,
            document=doc_row,
            investigation_category=req.investigation_category,
            test_name=req.test_name,
            clinical_indication=req.clinical_indication,
            priority=req.priority,
            investigation_status=req.investigation_status,
            findings_summary=req.findings_summary,
            clinical_interpretation=req.clinical_interpretation,
            requested_at=req.requested_at,
            completed_at=req.completed_at,
            updated_at=req.updated_at,
        )

    def list_investigations(
        self,
        *,
        hospital_id: int,
        user_id: int,
        patient_id: int | None = None,
        status_filter: str | None = None,
        category_filter: str | None = None,
        consultation_id: int | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[InvestigationRow], int]:
        doctor_id = self._require_doctor_id(user_id)
        stmt = (
            select(InvestigationRequest)
            .join(Patient, Patient.patient_id == InvestigationRequest.patient_id)
            .where(
                InvestigationRequest.hospital_id == hospital_id,
                InvestigationRequest.doctor_id == doctor_id,
            )
        )
        if patient_id is not None:
            stmt = stmt.where(InvestigationRequest.patient_id == patient_id)
        if status_filter:
            stmt = stmt.where(InvestigationRequest.investigation_status == status_filter)
        if category_filter:
            stmt = stmt.where(InvestigationRequest.investigation_category == category_filter)
        if consultation_id is not None:
            stmt = stmt.where(InvestigationRequest.consultation_id == consultation_id)
        if search and search.strip():
            term = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    InvestigationRequest.test_name.ilike(term),
                    Patient.first_name.ilike(term),
                    Patient.last_name.ilike(term),
                )
            )
        all_rows = (
            self._session.execute(stmt.order_by(InvestigationRequest.requested_at.desc()))
            .scalars()
            .all()
        )
        total = len(all_rows)
        offset = (page - 1) * page_size
        paged = all_rows[offset : offset + page_size]
        return [self._hydrate_investigation(r) for r in paged], total

    def create_investigation(
        self,
        *,
        hospital_id: int,
        user_id: int,
        patient_id: int,
        consultation_id: int | None,
        investigation_category: str,
        test_name: str,
        clinical_indication: str | None,
        priority: str,
        correlation_id: str | None,
    ) -> InvestigationRow:
        doctor_id = self._require_doctor_id(user_id)
        self._ensure_patient_entitled(
            hospital_id=hospital_id, doctor_id=doctor_id, patient_id=patient_id
        )
        if consultation_id is not None:
            self._validate_consultation_link(
                hospital_id=hospital_id,
                doctor_id=doctor_id,
                patient_id=patient_id,
                consultation_id=consultation_id,
            )
        now = _utc_naive_now()
        req = InvestigationRequest(
            hospital_id=hospital_id,
            patient_id=patient_id,
            doctor_id=doctor_id,
            consultation_id=consultation_id,
            investigation_category=investigation_category,
            test_name=test_name.strip(),
            clinical_indication=clinical_indication.strip() if clinical_indication else None,
            priority=priority,
            investigation_status="Requested",
            requested_at=now,
            updated_at=now,
        )
        self._session.add(req)
        self._session.flush()
        self._record_audit(
            hospital_id=hospital_id,
            user_id=user_id,
            event_type="InvestigationRequested",
            entity_name="InvestigationRequest",
            entity_id=str(req.investigation_request_id),
            summary=(
                f"Ordered {investigation_category} investigation '{req.test_name}' "
                f"for patient {patient_id}."
            ),
            correlation_id=correlation_id,
        )
        self._session.commit()
        self._session.refresh(req)
        return self._hydrate_investigation(req)

    def get_investigation_detail(
        self,
        *,
        hospital_id: int,
        user_id: int,
        investigation_id: int,
        source_ip: str,
    ) -> InvestigationRow:
        doctor_id = self._require_doctor_id(user_id)
        req = self._session.execute(
            select(InvestigationRequest).where(
                InvestigationRequest.investigation_request_id == investigation_id,
                InvestigationRequest.hospital_id == hospital_id,
                InvestigationRequest.doctor_id == doctor_id,
            )
        ).scalar_one_or_none()
        if req is None:
            raise NotFoundError("Investigation request not found.")
        self._ensure_patient_entitled(
            hospital_id=hospital_id, doctor_id=doctor_id, patient_id=req.patient_id
        )
        self._record_access_log(
            hospital_id=hospital_id,
            patient_id=req.patient_id,
            user_id=user_id,
            resource_type="InvestigationRequest",
            resource_id=str(req.investigation_request_id),
            access_action="View",
            source_ip=source_ip,
        )
        self._session.commit()
        return self._hydrate_investigation(req)

    def update_investigation(
        self,
        *,
        hospital_id: int,
        user_id: int,
        investigation_id: int,
        investigation_status: str | None,
        findings_summary: str | None,
        clinical_interpretation: str | None,
        consultation_id: int | None,
        medical_document_id: int | None,
        correlation_id: str | None,
    ) -> InvestigationRow:
        doctor_id = self._require_doctor_id(user_id)
        req = self._session.execute(
            select(InvestigationRequest).where(
                InvestigationRequest.investigation_request_id == investigation_id,
                InvestigationRequest.hospital_id == hospital_id,
                InvestigationRequest.doctor_id == doctor_id,
            )
        ).scalar_one_or_none()
        if req is None:
            raise NotFoundError("Investigation request not found.")
        self._ensure_patient_entitled(
            hospital_id=hospital_id, doctor_id=doctor_id, patient_id=req.patient_id
        )

        if consultation_id is not None:
            self._validate_consultation_link(
                hospital_id=hospital_id,
                doctor_id=doctor_id,
                patient_id=req.patient_id,
                consultation_id=consultation_id,
            )
            req.consultation_id = consultation_id

        if medical_document_id is not None:
            self._validate_document_link(
                hospital_id=hospital_id,
                patient_id=req.patient_id,
                medical_document_id=medical_document_id,
            )
            req.medical_document_id = medical_document_id

        now = _utc_naive_now()
        if investigation_status is not None:
            if req.investigation_status == "Cancelled" and investigation_status != "Cancelled":
                raise DomainValidationError("Cancelled investigation cannot be reopened.")
            req.investigation_status = investigation_status
            if investigation_status == "Completed" and req.completed_at is None:
                req.completed_at = now

        if findings_summary is not None:
            req.findings_summary = findings_summary.strip() or None
        if clinical_interpretation is not None:
            req.clinical_interpretation = clinical_interpretation.strip() or None
        req.updated_at = now

        self._record_audit(
            hospital_id=hospital_id,
            user_id=user_id,
            event_type="InvestigationUpdated",
            entity_name="InvestigationRequest",
            entity_id=str(req.investigation_request_id),
            summary=(
                f"Updated investigation #{req.investigation_request_id} "
                f"(status={req.investigation_status})."
            ),
            correlation_id=correlation_id,
        )
        self._session.commit()
        self._session.refresh(req)
        return self._hydrate_investigation(req)

    def list_patient_history(
        self,
        *,
        hospital_id: int,
        user_id: int,
        patient_id: int,
        source_ip: str,
    ) -> tuple[str, str | None, list[InvestigationRow], list[DocumentRow]]:
        doctor_id = self._require_doctor_id(user_id)
        patient, mrn = self._ensure_patient_entitled(
            hospital_id=hospital_id, doctor_id=doctor_id, patient_id=patient_id
        )
        reqs = (
            self._session.execute(
                select(InvestigationRequest)
                .where(
                    InvestigationRequest.hospital_id == hospital_id,
                    InvestigationRequest.patient_id == patient_id,
                )
                .order_by(InvestigationRequest.requested_at.desc())
            )
            .scalars()
            .all()
        )
        docs = (
            self._session.execute(
                select(MedicalDocument)
                .where(
                    MedicalDocument.hospital_id == hospital_id,
                    MedicalDocument.patient_id == patient_id,
                )
                .order_by(MedicalDocument.uploaded_at.desc())
            )
            .scalars()
            .all()
        )
        self._record_access_log(
            hospital_id=hospital_id,
            patient_id=patient_id,
            user_id=user_id,
            resource_type="PatientInvestigations",
            resource_id=str(patient_id),
            access_action="View",
            source_ip=source_ip,
        )
        self._session.commit()
        return (
            f"{patient.first_name} {patient.last_name}".strip(),
            mrn,
            [self._hydrate_investigation(r) for r in reqs],
            [_to_document_row(d) for d in docs],
        )

    def create_medical_document(
        self,
        *,
        hospital_id: int,
        user_id: int,
        patient_id: int,
        consultation_id: int | None,
        investigation_id: int | None,
        document_type: str,
        original_file_name: str,
        blob_object_key: str,
        content_type: str,
        correlation_id: str | None,
    ) -> DocumentRow:
        doctor_id = self._require_doctor_id(user_id)
        self._ensure_patient_entitled(
            hospital_id=hospital_id, doctor_id=doctor_id, patient_id=patient_id
        )
        if consultation_id is not None:
            self._validate_consultation_link(
                hospital_id=hospital_id,
                doctor_id=doctor_id,
                patient_id=patient_id,
                consultation_id=consultation_id,
            )
        inv: InvestigationRequest | None = None
        if investigation_id is not None:
            inv = self._session.execute(
                select(InvestigationRequest).where(
                    InvestigationRequest.investigation_request_id == investigation_id,
                    InvestigationRequest.hospital_id == hospital_id,
                    InvestigationRequest.doctor_id == doctor_id,
                    InvestigationRequest.patient_id == patient_id,
                )
            ).scalar_one_or_none()
            if inv is None:
                raise DomainValidationError(
                    "Investigation request does not exist for this doctor, patient, and hospital."
                )

        now = _utc_naive_now()
        doc = MedicalDocument(
            hospital_id=hospital_id,
            patient_id=patient_id,
            consultation_id=consultation_id,
            uploaded_by_user_id=user_id,
            document_type=document_type,
            original_file_name=original_file_name,
            blob_object_key=blob_object_key,
            content_type=content_type,
            uploaded_at=now,
            is_released=True,
        )
        self._session.add(doc)
        self._session.flush()

        if inv is not None:
            inv.medical_document_id = doc.medical_document_id
            if inv.investigation_status in ("Requested", "InProgress"):
                inv.investigation_status = "Completed"
                inv.completed_at = now
            inv.updated_at = now

        self._record_audit(
            hospital_id=hospital_id,
            user_id=user_id,
            event_type="MedicalDocumentUploaded",
            entity_name="MedicalDocument",
            entity_id=str(doc.medical_document_id),
            summary=f"Uploaded medical document '{original_file_name}' for patient {patient_id}.",
            correlation_id=correlation_id,
        )
        self._session.commit()
        self._session.refresh(doc)
        return _to_document_row(doc)

    def get_authorized_document(
        self,
        *,
        hospital_id: int,
        user_id: int,
        document_id: int,
        source_ip: str,
    ) -> DocumentRow:
        doctor_id = self._require_doctor_id(user_id)
        doc = self._session.execute(
            select(MedicalDocument).where(
                MedicalDocument.medical_document_id == document_id,
                MedicalDocument.hospital_id == hospital_id,
            )
        ).scalar_one_or_none()
        if doc is None:
            raise NotFoundError("Medical document not found.")
        self._ensure_patient_entitled(
            hospital_id=hospital_id, doctor_id=doctor_id, patient_id=doc.patient_id
        )
        self._record_access_log(
            hospital_id=hospital_id,
            patient_id=doc.patient_id,
            user_id=user_id,
            resource_type="MedicalDocument",
            resource_id=str(doc.medical_document_id),
            access_action="Download",
            source_ip=source_ip,
        )
        self._session.commit()
        return _to_document_row(doc)
