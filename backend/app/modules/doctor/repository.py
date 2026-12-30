"""Repository port and SQLAlchemy 2.x implementation for Doctor self-service queries."""

import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Protocol

from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

import app.database.models  # noqa: F401
from app.core.exceptions import AuthorizationError, NotFoundError
from app.modules.appointment.models import Appointment
from app.modules.audit.models import AuditEvent, PatientRecordAccessLog
from app.modules.consultation.models import Consultation, ConsultationNote
from app.modules.doctor.models import Doctor, DoctorDepartment, DoctorSpecialization
from app.modules.documents.models import MedicalDocument
from app.modules.hospital.models import (
    Department,
    Hospital,
    HospitalDoctor,
    HospitalPatient,
    HospitalSpecialization,
    Specialization,
)
from app.modules.identity.models import UserAccount
from app.modules.patient.models import Patient
from app.modules.prescription.models import Prescription, PrescriptionItem
from app.modules.scheduling.models import AppointmentSlot
from app.shared.constants.roles import RoleName

_CARE_ELIGIBLE_APPOINTMENT_STATUSES: tuple[str, ...] = ("Booked", "Completed", "NoShow")


@dataclass(frozen=True, slots=True)
class DoctorDepartmentRecord:
    """Projection of an assigned Department row in the active hospital."""

    department_id: int
    department_name: str
    is_active: bool


@dataclass(frozen=True, slots=True)
class DoctorSpecializationRecord:
    """Projection of an assigned Specialization row visible in the active hospital."""

    specialization_id: int
    specialization_name: str
    source_type: str
    is_active: bool


@dataclass(frozen=True, slots=True)
class DoctorProfileRecord:
    """Projection of the authenticated doctor's hospital-scoped profile."""

    doctor_id: int
    user_id: int
    first_name: str
    last_name: str
    email: str | None
    professional_registration_no: str
    profile_summary: str | None
    qualifications: str | None
    experience_years: int | None
    languages_spoken: str | None
    has_profile_photo: bool
    account_status: str
    doctor_status: str
    hospital_doctor_status: str
    is_online_enabled: bool
    hospital_id: int
    hospital_code: str
    hospital_name: str
    joined_at: datetime
    activated_at: datetime | None
    departments: list[DoctorDepartmentRecord]
    specializations: list[DoctorSpecializationRecord]


@dataclass(frozen=True, slots=True)
class EntitledPatientSummaryRecord:
    """Projection of an entitled patient summary without restricted contact PII."""

    patient_id: int
    first_name: str
    last_name: str
    medical_record_number: str | None
    date_of_birth: date | None
    is_active: bool
    enrolled_at: datetime
    appointment_count: int
    upcoming_appointments_count: int
    last_visit_at: datetime | None


@dataclass(frozen=True, slots=True)
class EntitledPatientPageRecord:
    """Paginated list of entitled patients."""

    items: list[EntitledPatientSummaryRecord]
    total: int


@dataclass(frozen=True, slots=True)
class PatientAppointmentRecord:
    appointment_id: int
    slot_id: int
    start_at: datetime
    end_at: datetime
    appointment_mode: str
    appointment_status: str
    is_upcoming: bool


@dataclass(frozen=True, slots=True)
class PatientConsultationNoteRecord:
    note_id: int
    version_no: int
    author_doctor_id: int
    author_doctor_name: str
    note_text: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class PatientConsultationRecord:
    consultation_id: int
    appointment_id: int
    doctor_id: int
    doctor_name: str
    consultation_status: str
    started_at: datetime
    completed_at: datetime | None
    notes: list[PatientConsultationNoteRecord]


@dataclass(frozen=True, slots=True)
class PatientPrescriptionItemRecord:
    prescription_item_id: int
    medication_name: str
    dosage: str
    frequency: str
    duration: str | None
    instructions: str | None
    display_order: int


@dataclass(frozen=True, slots=True)
class PatientPrescriptionRecord:
    prescription_id: int
    prescription_number: str
    consultation_id: int
    doctor_id: int
    doctor_name: str
    prescription_status: str
    prescribed_at: datetime
    supersedes_prescription_id: int | None
    items: list[PatientPrescriptionItemRecord]


@dataclass(frozen=True, slots=True)
class PatientDocumentRecord:
    medical_document_id: int
    consultation_id: int | None
    document_type: str
    original_file_name: str
    content_type: str
    uploaded_at: datetime
    is_released: bool


@dataclass(frozen=True, slots=True)
class EntitledPatientDetailRecord:
    """Full hospital-scoped clinical chart for one entitled patient."""

    summary: EntitledPatientSummaryRecord
    hospital_id: int
    hospital_name: str
    appointments: list[PatientAppointmentRecord]
    consultations: list[PatientConsultationRecord]
    prescriptions: list[PatientPrescriptionRecord]
    released_documents: list[PatientDocumentRecord]


class DoctorRepositoryProtocol(Protocol):
    """Port for Doctor self-service profile persistence."""

    def get_doctor_profile(
        self,
        *,
        user_id: int,
        hospital_id: int,
    ) -> DoctorProfileRecord | None: ...

    def update_doctor_profile(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        updates: dict[str, object],
        correlation_id: str | None,
    ) -> DoctorProfileRecord | None: ...

    def list_entitled_patients(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        search: str | None,
        page: int,
        page_size: int,
    ) -> EntitledPatientPageRecord | None: ...

    def get_entitled_patient_detail(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        patient_id: int,
        source_ip: str,
    ) -> EntitledPatientDetailRecord: ...


def _parse_correlation_uuid(correlation_id: str | None) -> uuid.UUID | None:
    if not correlation_id:
        return None
    try:
        return uuid.UUID(correlation_id)
    except ValueError:
        return None


class SqlDoctorRepository:
    """SQLAlchemy implementation of Doctor self-service queries and permitted edits."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _get_scoped_doctor(
        self, *, user_id: int, hospital_id: int, expected_doctor_id: int
    ) -> Doctor | None:
        row = self._session.execute(
            select(Doctor)
            .join(HospitalDoctor, HospitalDoctor.doctor_id == Doctor.doctor_id)
            .where(
                Doctor.user_id == user_id,
                HospitalDoctor.hospital_id == hospital_id,
            )
        ).scalar_one_or_none()
        if row is None or row.doctor_id != expected_doctor_id:
            return None
        return row

    def get_doctor_profile(
        self,
        *,
        user_id: int,
        hospital_id: int,
    ) -> DoctorProfileRecord | None:
        """Load the authenticated doctor's profile within a single hospital context."""
        row = self._session.execute(
            select(Doctor, UserAccount, HospitalDoctor, Hospital)
            .join(UserAccount, UserAccount.user_id == Doctor.user_id)
            .join(HospitalDoctor, HospitalDoctor.doctor_id == Doctor.doctor_id)
            .join(Hospital, Hospital.hospital_id == HospitalDoctor.hospital_id)
            .where(
                Doctor.user_id == user_id,
                HospitalDoctor.hospital_id == hospital_id,
            )
        ).first()

        if row is None:
            return None

        doctor, user, hospital_doctor, hospital = row

        dept_rows = self._session.execute(
            select(Department)
            .join(
                DoctorDepartment,
                DoctorDepartment.department_id == Department.department_id,
            )
            .where(
                DoctorDepartment.doctor_id == doctor.doctor_id,
                DoctorDepartment.hospital_id == hospital_id,
                Department.hospital_id == hospital_id,
            )
            .order_by(Department.department_name.asc())
        ).scalars().all()

        spec_rows = self._session.execute(
            select(Specialization, HospitalSpecialization)
            .join(
                DoctorSpecialization,
                DoctorSpecialization.specialization_id == Specialization.specialization_id,
            )
            .outerjoin(
                HospitalSpecialization,
                (HospitalSpecialization.specialization_id == Specialization.specialization_id)
                & (HospitalSpecialization.hospital_id == hospital_id),
            )
            .where(
                DoctorSpecialization.doctor_id == doctor.doctor_id,
                or_(
                    Specialization.hospital_id.is_(None),
                    Specialization.hospital_id == hospital_id,
                ),
            )
            .order_by(Specialization.specialization_name.asc())
        ).all()

        departments = [
            DoctorDepartmentRecord(
                department_id=dept.department_id,
                department_name=dept.department_name,
                is_active=bool(dept.is_active),
            )
            for dept in dept_rows
        ]
        specializations = [
            DoctorSpecializationRecord(
                specialization_id=spec.specialization_id,
                specialization_name=spec.specialization_name,
                source_type=spec.source_type,
                is_active=bool(spec.is_active)
                and (True if hosp_spec is None else bool(hosp_spec.is_active)),
            )
            for spec, hosp_spec in spec_rows
        ]

        return DoctorProfileRecord(
            doctor_id=doctor.doctor_id,
            user_id=user.user_id,
            first_name=doctor.first_name,
            last_name=doctor.last_name,
            email=user.email,
            professional_registration_no=doctor.professional_registration_no,
            profile_summary=doctor.profile_summary,
            qualifications=doctor.qualifications,
            experience_years=doctor.experience_years,
            languages_spoken=doctor.languages_spoken,
            has_profile_photo=bool(doctor.profile_photo_blob_key),
            account_status=user.account_status,
            doctor_status=doctor.doctor_status,
            hospital_doctor_status=hospital_doctor.doctor_status,
            is_online_enabled=bool(hospital_doctor.is_online_enabled),
            hospital_id=hospital.hospital_id,
            hospital_code=hospital.hospital_code,
            hospital_name=hospital.hospital_name,
            joined_at=hospital_doctor.joined_at,
            activated_at=doctor.activated_at,
            departments=departments,
            specializations=specializations,
        )

    def update_doctor_profile(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        updates: dict[str, object],
        correlation_id: str | None,
    ) -> DoctorProfileRecord | None:
        """Update permitted profile fields for the authenticated doctor and record audit log."""
        row = self._get_scoped_doctor(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
        )
        if row is None:
            return None

        changed_fields: list[str] = []
        if "profile_summary" in updates:
            row.profile_summary = updates["profile_summary"]  # type: ignore[assignment]
            changed_fields.append("profile_summary")
        if "qualifications" in updates:
            row.qualifications = updates["qualifications"]  # type: ignore[assignment]
            changed_fields.append("qualifications")
        if "experience_years" in updates:
            row.experience_years = updates["experience_years"]  # type: ignore[assignment]
            changed_fields.append("experience_years")
        if "languages_spoken" in updates:
            row.languages_spoken = updates["languages_spoken"]  # type: ignore[assignment]
            changed_fields.append("languages_spoken")

        self._session.add(
            AuditEvent(
                actor_user_id=user_id,
                event_type="DoctorProfileUpdated",
                entity_name="Doctor",
                entity_id=str(row.doctor_id),
                event_summary=(
                    f"Doctor updated profile fields ({', '.join(changed_fields) or 'profile'})."
                ),
                correlation_id=_parse_correlation_uuid(correlation_id),
                hospital_id=hospital_id,
            )
        )

        try:
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise

        return self.get_doctor_profile(user_id=user_id, hospital_id=hospital_id)

    def _care_relationship_clause(
        self, *, hospital_id: int, doctor_id: int
    ) -> ColumnElement[bool]:
        has_appt = exists(
            select(Appointment.appointment_id).where(
                Appointment.hospital_id == hospital_id,
                Appointment.doctor_id == doctor_id,
                Appointment.patient_id == Patient.patient_id,
                Appointment.appointment_status.in_(_CARE_ELIGIBLE_APPOINTMENT_STATUSES),
            )
        )
        has_consult = exists(
            select(Consultation.consultation_id).where(
                Consultation.hospital_id == hospital_id,
                Consultation.doctor_id == doctor_id,
                Consultation.patient_id == Patient.patient_id,
            )
        )
        return or_(has_appt, has_consult)

    def _build_patient_stats(
        self, *, hospital_id: int, doctor_id: int, patient_ids: list[int]
    ) -> tuple[dict[int, int], dict[int, int], dict[int, datetime]]:
        total_appts: dict[int, int] = defaultdict(int)
        upcoming_appts: dict[int, int] = defaultdict(int)
        last_visits: dict[int, datetime] = {}
        if not patient_ids:
            return total_appts, upcoming_appts, last_visits

        now_naive = datetime.now(UTC).replace(tzinfo=None)
        for pid, cnt in self._session.execute(
            select(Appointment.patient_id, func.count(Appointment.appointment_id))
            .where(
                Appointment.hospital_id == hospital_id,
                Appointment.doctor_id == doctor_id,
                Appointment.patient_id.in_(patient_ids),
                Appointment.appointment_status.in_(_CARE_ELIGIBLE_APPOINTMENT_STATUSES),
            )
            .group_by(Appointment.patient_id)
        ).all():
            total_appts[int(pid)] = int(cnt)

        for pid, cnt in self._session.execute(
            select(Appointment.patient_id, func.count(Appointment.appointment_id))
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .where(
                Appointment.hospital_id == hospital_id,
                Appointment.doctor_id == doctor_id,
                Appointment.patient_id.in_(patient_ids),
                Appointment.appointment_status == "Booked",
                AppointmentSlot.start_at >= now_naive,
            )
            .group_by(Appointment.patient_id)
        ).all():
            upcoming_appts[int(pid)] = int(cnt)

        for pid, max_dt in self._session.execute(
            select(Appointment.patient_id, func.max(AppointmentSlot.start_at))
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .where(
                Appointment.hospital_id == hospital_id,
                Appointment.doctor_id == doctor_id,
                Appointment.patient_id.in_(patient_ids),
                Appointment.appointment_status.in_(("Booked", "Completed")),
            )
            .group_by(Appointment.patient_id)
        ).all():
            if max_dt is not None:
                last_visits[int(pid)] = max_dt

        return total_appts, upcoming_appts, last_visits

    def list_entitled_patients(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        search: str | None,
        page: int,
        page_size: int,
    ) -> EntitledPatientPageRecord | None:
        """List patients with an authorized care relationship with this doctor."""
        doctor = self._get_scoped_doctor(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
        )
        if doctor is None:
            return None

        filters: list[ColumnElement[bool]] = [
            HospitalPatient.hospital_id == hospital_id,
            self._care_relationship_clause(hospital_id=hospital_id, doctor_id=doctor.doctor_id),
        ]
        if search:
            term = search.strip().lower()
            if term:
                filters.append(
                    func.lower(Patient.first_name).contains(term, autoescape=True)
                    | func.lower(Patient.last_name).contains(term, autoescape=True)
                    | func.lower(func.coalesce(HospitalPatient.medical_record_number, "")).contains(
                        term, autoescape=True
                    )
                )

        total = int(
            self._session.execute(
                select(func.count(Patient.patient_id))
                .join(HospitalPatient, HospitalPatient.patient_id == Patient.patient_id)
                .where(*filters)
            ).scalar_one()
        )

        rows = self._session.execute(
            select(HospitalPatient, Patient)
            .join(Patient, Patient.patient_id == HospitalPatient.patient_id)
            .where(*filters)
            .order_by(Patient.last_name.asc(), Patient.first_name.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()

        p_ids = [int(p.patient_id) for _hp, p in rows]
        total_appts, upcoming_appts, last_visits = self._build_patient_stats(
            hospital_id=hospital_id,
            doctor_id=doctor.doctor_id,
            patient_ids=p_ids,
        )

        items = [
            EntitledPatientSummaryRecord(
                patient_id=p.patient_id,
                first_name=p.first_name,
                last_name=p.last_name,
                medical_record_number=hp.medical_record_number,
                date_of_birth=p.date_of_birth,
                is_active=bool(hp.is_active) and bool(p.is_active),
                enrolled_at=hp.enrolled_at,
                appointment_count=total_appts.get(p.patient_id, 0),
                upcoming_appointments_count=upcoming_appts.get(p.patient_id, 0),
                last_visit_at=last_visits.get(p.patient_id),
            )
            for hp, p in rows
        ]
        return EntitledPatientPageRecord(items=items, total=total)

    def get_entitled_patient_detail(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        patient_id: int,
        source_ip: str,
    ) -> EntitledPatientDetailRecord:
        """Verify care-relationship entitlement, log view access, and return chart data."""
        doctor = self._get_scoped_doctor(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
        )
        if doctor is None:
            raise NotFoundError("Doctor roster membership was not found in the active hospital.")

        enrolled = self._session.execute(
            select(HospitalPatient, Patient, Hospital)
            .join(Patient, Patient.patient_id == HospitalPatient.patient_id)
            .join(Hospital, Hospital.hospital_id == HospitalPatient.hospital_id)
            .where(
                HospitalPatient.hospital_id == hospital_id,
                HospitalPatient.patient_id == patient_id,
            )
        ).one_or_none()
        if enrolled is None:
            raise NotFoundError(f"Patient {patient_id} was not found in the active hospital.")

        hp, patient, hospital = enrolled

        has_care = self._session.execute(
            select(Patient.patient_id).where(
                Patient.patient_id == patient_id,
                self._care_relationship_clause(
                    hospital_id=hospital_id, doctor_id=doctor.doctor_id
                ),
            )
        ).scalar_one_or_none()
        if has_care is None:
            raise AuthorizationError(
                "Doctor lacks an authorized care relationship for this patient."
            )

        # Record mandatory PatientRecordAccessLog before returning clinical details
        self._session.add(
            PatientRecordAccessLog(
                patient_id=patient.patient_id,
                actor_user_id=user_id,
                actor_role=RoleName.DOCTOR.value,
                resource_type="PatientRecord",
                resource_id=str(patient.patient_id),
                access_action="View",
                source_ip_address=(source_ip or "unknown")[:45],
                hospital_id=hospital_id,
            )
        )
        self._session.commit()

        total_appts, upcoming_appts, last_visits = self._build_patient_stats(
            hospital_id=hospital_id,
            doctor_id=doctor.doctor_id,
            patient_ids=[patient.patient_id],
        )

        now_naive = datetime.now(UTC).replace(tzinfo=None)
        appt_rows = self._session.execute(
            select(Appointment, AppointmentSlot)
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .where(
                Appointment.hospital_id == hospital_id,
                Appointment.doctor_id == doctor.doctor_id,
                Appointment.patient_id == patient.patient_id,
            )
            .order_by(AppointmentSlot.start_at.desc())
        ).all()
        appointments = [
            PatientAppointmentRecord(
                appointment_id=a.appointment_id,
                slot_id=s.slot_id,
                start_at=s.start_at,
                end_at=s.end_at,
                appointment_mode=a.appointment_mode,
                appointment_status=a.appointment_status,
                is_upcoming=a.appointment_status == "Booked" and s.start_at >= now_naive,
            )
            for a, s in appt_rows
        ]

        # Hospital-scoped consultations & immutable versioned notes
        consult_rows = self._session.execute(
            select(Consultation, Doctor)
            .join(Doctor, Doctor.doctor_id == Consultation.doctor_id)
            .where(
                Consultation.hospital_id == hospital_id,
                Consultation.patient_id == patient.patient_id,
            )
            .order_by(Consultation.started_at.desc())
        ).all()
        consult_ids = [c.consultation_id for c, _d in consult_rows]
        notes_by_consult: dict[int, list[PatientConsultationNoteRecord]] = defaultdict(list)
        if consult_ids:
            for note, author in self._session.execute(
                select(ConsultationNote, Doctor)
                .join(Doctor, Doctor.doctor_id == ConsultationNote.author_doctor_id)
                .where(
                    ConsultationNote.hospital_id == hospital_id,
                    ConsultationNote.consultation_id.in_(consult_ids),
                )
                .order_by(ConsultationNote.version_no.asc())
            ).all():
                notes_by_consult[note.consultation_id].append(
                    PatientConsultationNoteRecord(
                        note_id=note.note_id,
                        version_no=note.version_no,
                        author_doctor_id=author.doctor_id,
                        author_doctor_name=f"Dr. {author.first_name} {author.last_name}".strip(),
                        note_text=note.note_text,
                        created_at=note.created_at,
                    )
                )

        consultations = [
            PatientConsultationRecord(
                consultation_id=c.consultation_id,
                appointment_id=c.appointment_id,
                doctor_id=d.doctor_id,
                doctor_name=f"Dr. {d.first_name} {d.last_name}".strip(),
                consultation_status=c.consultation_status,
                started_at=c.started_at,
                completed_at=c.completed_at,
                notes=notes_by_consult.get(c.consultation_id, []),
            )
            for c, d in consult_rows
        ]

        # Hospital-scoped prescriptions & medication items (no Blob keys)
        rx_rows = self._session.execute(
            select(Prescription, Doctor)
            .join(Doctor, Doctor.doctor_id == Prescription.doctor_id)
            .where(
                Prescription.hospital_id == hospital_id,
                Prescription.patient_id == patient.patient_id,
            )
            .order_by(Prescription.prescribed_at.desc())
        ).all()
        rx_ids = [rx.prescription_id for rx, _d in rx_rows]
        items_by_rx: dict[int, list[PatientPrescriptionItemRecord]] = defaultdict(list)
        if rx_ids:
            for item in self._session.execute(
                select(PrescriptionItem)
                .where(
                    PrescriptionItem.hospital_id == hospital_id,
                    PrescriptionItem.prescription_id.in_(rx_ids),
                )
                .order_by(PrescriptionItem.display_order.asc())
            ).scalars():
                items_by_rx[item.prescription_id].append(
                    PatientPrescriptionItemRecord(
                        prescription_item_id=item.prescription_item_id,
                        medication_name=item.medication_name,
                        dosage=item.dosage,
                        frequency=item.frequency,
                        duration=item.duration,
                        instructions=item.instructions,
                        display_order=item.display_order,
                    )
                )

        prescriptions = [
            PatientPrescriptionRecord(
                prescription_id=rx.prescription_id,
                prescription_number=rx.prescription_number,
                consultation_id=rx.consultation_id,
                doctor_id=d.doctor_id,
                doctor_name=f"Dr. {d.first_name} {d.last_name}".strip(),
                prescription_status=rx.prescription_status,
                prescribed_at=rx.prescribed_at,
                supersedes_prescription_id=rx.supersedes_prescription_id,
                items=items_by_rx.get(rx.prescription_id, []),
            )
            for rx, d in rx_rows
        ]

        # Only released documents in this hospital (never select/expose BlobObjectKey)
        doc_rows = self._session.execute(
            select(MedicalDocument)
            .where(
                MedicalDocument.hospital_id == hospital_id,
                MedicalDocument.patient_id == patient.patient_id,
                MedicalDocument.is_released == True,  # noqa: E712
            )
            .order_by(MedicalDocument.uploaded_at.desc())
        ).scalars()
        released_documents = [
            PatientDocumentRecord(
                medical_document_id=doc.medical_document_id,
                consultation_id=doc.consultation_id,
                document_type=doc.document_type,
                original_file_name=doc.original_file_name,
                content_type=doc.content_type,
                uploaded_at=doc.uploaded_at,
                is_released=bool(doc.is_released),
            )
            for doc in doc_rows
        ]

        summary = EntitledPatientSummaryRecord(
            patient_id=patient.patient_id,
            first_name=patient.first_name,
            last_name=patient.last_name,
            medical_record_number=hp.medical_record_number,
            date_of_birth=patient.date_of_birth,
            is_active=bool(hp.is_active) and bool(patient.is_active),
            enrolled_at=hp.enrolled_at,
            appointment_count=total_appts.get(patient.patient_id, 0),
            upcoming_appointments_count=upcoming_appts.get(patient.patient_id, 0),
            last_visit_at=last_visits.get(patient.patient_id),
        )

        return EntitledPatientDetailRecord(
            summary=summary,
            hospital_id=hospital.hospital_id,
            hospital_name=hospital.hospital_name,
            appointments=appointments,
            consultations=consultations,
            prescriptions=prescriptions,
            released_documents=released_documents,
        )
