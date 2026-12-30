"""Repository port and SQLAlchemy 2.x implementation for Doctor Consultations."""

import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Protocol

from sqlalchemy import exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import app.database.models  # noqa: F401
from app.core.exceptions import ConflictError, DomainValidationError
from app.modules.appointment.models import Appointment
from app.modules.audit.models import AuditEvent, PatientRecordAccessLog
from app.modules.consultation.models import Consultation, ConsultationNote
from app.modules.doctor.models import Doctor
from app.modules.hospital.models import (
    Hospital,
    HospitalDoctor,
    HospitalMembership,
    HospitalPatient,
)
from app.modules.identity.models import Role
from app.modules.patient.models import Patient
from app.modules.scheduling.models import AppointmentSlot
from app.shared.constants.roles import RoleName


def _parse_correlation_uuid(raw: str | None) -> uuid.UUID | None:
    if not raw:
        return None
    try:
        return uuid.UUID(raw)
    except ValueError:
        return None


def _to_naive_utc(dt: datetime) -> datetime:
    if dt.tzinfo is not None:
        return dt.astimezone(UTC).replace(tzinfo=None)
    return dt


@dataclass(frozen=True, slots=True)
class ConsultationNoteRecord:
    """Projection of a versioned ConsultationNote row."""

    note_id: int
    consultation_id: int
    version_no: int
    author_doctor_id: int
    author_doctor_name: str
    note_text: str
    created_at: datetime
    note_status: str = "Finalized"
    amended_from_note_id: int | None = None
    amendment_reason: str | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class EligibleAppointmentRecord:
    """Projection of a Booked appointment eligible to start a consultation."""

    appointment_id: int
    slot_id: int
    start_at: datetime
    end_at: datetime
    patient_id: int
    patient_name: str
    medical_record_number: str | None
    date_of_birth: date | None
    appointment_mode: str
    appointment_status: str


@dataclass(frozen=True, slots=True)
class DoctorConsultationSummaryRecord:
    """Projection of a doctor-owned consultation summary."""

    consultation_id: int
    appointment_id: int
    patient_id: int
    patient_name: str
    medical_record_number: str | None
    date_of_birth: date | None
    doctor_id: int
    doctor_name: str
    hospital_id: int
    hospital_name: str
    appointment_mode: str
    appointment_status: str
    start_at: datetime
    end_at: datetime
    consultation_status: str
    started_at: datetime
    completed_at: datetime | None
    note_count: int
    latest_note_version: int | None
    latest_note_preview: str | None


@dataclass(frozen=True, slots=True)
class ConsultationStatusCountsRecord:
    """Hospital-scoped consultation status totals."""

    open: int
    completed: int


@dataclass(frozen=True, slots=True)
class DoctorConsultationPageRecord:
    """Paginated consultation summary list with totals."""

    items: list[DoctorConsultationSummaryRecord]
    total: int
    status_counts: ConsultationStatusCountsRecord


@dataclass(frozen=True, slots=True)
class DoctorConsultationDetailRecord:
    """Detailed consultation projection including versioned notes and prior history."""

    summary: DoctorConsultationSummaryRecord
    notes: list[ConsultationNoteRecord]
    previous_consultations: list[DoctorConsultationSummaryRecord]


class ConsultationRepositoryProtocol(Protocol):
    """Persistence contract for Doctor Consultations & Clinical Notes."""

    def list_consultations(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        consultation_status: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> DoctorConsultationPageRecord | None: ...

    def list_eligible_appointments(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
    ) -> list[EligibleAppointmentRecord] | None: ...

    def start_consultation(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        appointment_id: int,
        initial_note_text: str | None,
        source_ip: str,
        correlation_id: str | None,
    ) -> DoctorConsultationDetailRecord | None: ...

    def get_consultation_detail(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        consultation_id: int,
        source_ip: str,
    ) -> DoctorConsultationDetailRecord | None: ...

    def add_consultation_note(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        consultation_id: int,
        note_text: str,
        note_status: str,
        source_ip: str,
        correlation_id: str | None,
    ) -> ConsultationNoteRecord | None: ...

    def update_draft_note(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        consultation_id: int,
        note_id: int,
        note_text: str,
        expected_updated_at: datetime | None,
        source_ip: str,
        correlation_id: str | None,
    ) -> ConsultationNoteRecord | None: ...

    def finalize_draft_note(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        consultation_id: int,
        note_id: int,
        source_ip: str,
        correlation_id: str | None,
    ) -> ConsultationNoteRecord | None: ...

    def amend_consultation_note(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        consultation_id: int,
        original_note_id: int,
        note_text: str,
        amendment_reason: str,
        source_ip: str,
        correlation_id: str | None,
    ) -> ConsultationNoteRecord | None: ...

    def complete_consultation(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        consultation_id: int,
        completion_summary: str | None,
        source_ip: str,
        correlation_id: str | None,
    ) -> DoctorConsultationDetailRecord | None: ...


class SqlConsultationRepository:
    """SQLAlchemy 2.x implementation strictly scoping consultations to (hospital_id, doctor_id)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _has_scoped_doctor(
        self, *, user_id: int, hospital_id: int, expected_doctor_id: int
    ) -> bool:
        stmt = (
            select(Doctor.doctor_id)
            .join(HospitalDoctor, HospitalDoctor.doctor_id == Doctor.doctor_id)
            .join(HospitalMembership, HospitalMembership.user_id == Doctor.user_id)
            .join(Role, Role.role_id == HospitalMembership.role_id)
            .where(
                Doctor.user_id == user_id,
                Doctor.doctor_id == expected_doctor_id,
                HospitalDoctor.hospital_id == hospital_id,
                HospitalDoctor.doctor_status == "Active",
                HospitalMembership.hospital_id == hospital_id,
                HospitalMembership.is_active == True,  # noqa: E712
                Role.role_name == RoleName.DOCTOR.value,
            )
        )
        return self._session.execute(stmt).scalar_one_or_none() is not None

    def _build_note_summaries(
        self, *, hospital_id: int, consultation_ids: list[int]
    ) -> tuple[dict[int, int], dict[int, int], dict[int, str]]:
        counts: dict[int, int] = defaultdict(int)
        latest_versions: dict[int, int] = {}
        latest_previews: dict[int, str] = {}
        if not consultation_ids:
            return counts, latest_versions, latest_previews

        rows = self._session.execute(
            select(
                ConsultationNote.consultation_id,
                ConsultationNote.version_no,
                ConsultationNote.note_text,
            )
            .where(
                ConsultationNote.hospital_id == hospital_id,
                ConsultationNote.consultation_id.in_(consultation_ids),
            )
            .order_by(
                ConsultationNote.consultation_id.asc(),
                ConsultationNote.version_no.desc(),
            )
        ).all()

        for cid, version_no, note_text in rows:
            counts[int(cid)] += 1
            if int(cid) not in latest_versions:
                latest_versions[int(cid)] = int(version_no)
                preview = " ".join(note_text.split())
                latest_previews[int(cid)] = (
                    f"{preview[:157]}..." if len(preview) > 160 else preview
                )

        return counts, latest_versions, latest_previews

    def _to_summary_record(
        self,
        *,
        consult: Consultation,
        appt: Appointment,
        slot: AppointmentSlot,
        patient: Patient,
        hp: HospitalPatient | None,
        doctor: Doctor,
        hospital: Hospital,
        note_counts: dict[int, int],
        latest_versions: dict[int, int],
        latest_previews: dict[int, str],
    ) -> DoctorConsultationSummaryRecord:
        cid = int(consult.consultation_id)
        return DoctorConsultationSummaryRecord(
            consultation_id=cid,
            appointment_id=int(appt.appointment_id),
            patient_id=int(patient.patient_id),
            patient_name=f"{patient.first_name} {patient.last_name}".strip(),
            medical_record_number=hp.medical_record_number if hp is not None else None,
            date_of_birth=patient.date_of_birth,
            doctor_id=int(doctor.doctor_id),
            doctor_name=f"{doctor.first_name} {doctor.last_name}".strip(),
            hospital_id=int(hospital.hospital_id),
            hospital_name=hospital.hospital_name,
            appointment_mode=appt.appointment_mode,
            appointment_status=appt.appointment_status,
            start_at=slot.start_at,
            end_at=slot.end_at,
            consultation_status=consult.consultation_status,
            started_at=consult.started_at,
            completed_at=consult.completed_at,
            note_count=note_counts.get(cid, 0),
            latest_note_version=latest_versions.get(cid),
            latest_note_preview=latest_previews.get(cid),
        )

    def _fetch_detail_record(
        self,
        *,
        hospital_id: int,
        expected_doctor_id: int,
        consultation_id: int,
    ) -> DoctorConsultationDetailRecord | None:
        row = self._session.execute(
            select(
                Consultation,
                Appointment,
                AppointmentSlot,
                Patient,
                HospitalPatient,
                Doctor,
                Hospital,
            )
            .join(Appointment, Appointment.appointment_id == Consultation.appointment_id)
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .join(Patient, Patient.patient_id == Consultation.patient_id)
            .join(Doctor, Doctor.doctor_id == Consultation.doctor_id)
            .join(Hospital, Hospital.hospital_id == Consultation.hospital_id)
            .outerjoin(
                HospitalPatient,
                (HospitalPatient.patient_id == Patient.patient_id)
                & (HospitalPatient.hospital_id == hospital_id),
            )
            .where(
                Consultation.hospital_id == hospital_id,
                Consultation.doctor_id == expected_doctor_id,
                Consultation.consultation_id == consultation_id,
            )
        ).one_or_none()
        if row is None:
            return None

        consult, appt, slot, patient, hp, doctor, hospital = row
        note_rows = self._session.execute(
            select(ConsultationNote, Doctor)
            .join(Doctor, Doctor.doctor_id == ConsultationNote.author_doctor_id)
            .where(
                ConsultationNote.hospital_id == hospital_id,
                ConsultationNote.consultation_id == consultation_id,
            )
            .order_by(ConsultationNote.version_no.asc())
        ).all()

        notes = [
            ConsultationNoteRecord(
                note_id=int(note.note_id),
                consultation_id=int(note.consultation_id),
                version_no=int(note.version_no),
                author_doctor_id=int(author.doctor_id),
                author_doctor_name=f"{author.first_name} {author.last_name}".strip(),
                note_text=note.note_text,
                created_at=note.created_at,
                note_status=note.note_status or "Finalized",
                amended_from_note_id=(
                    int(note.amended_from_note_id)
                    if note.amended_from_note_id is not None
                    else None
                ),
                amendment_reason=note.amendment_reason,
                updated_at=note.updated_at,
            )
            for note, author in note_rows
        ]

        # Previous consultations for this same patient with the doctor in this hospital
        prev_rows = self._session.execute(
            select(
                Consultation,
                Appointment,
                AppointmentSlot,
                Patient,
                HospitalPatient,
                Doctor,
                Hospital,
            )
            .join(Appointment, Appointment.appointment_id == Consultation.appointment_id)
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .join(Patient, Patient.patient_id == Consultation.patient_id)
            .join(Doctor, Doctor.doctor_id == Consultation.doctor_id)
            .join(Hospital, Hospital.hospital_id == Consultation.hospital_id)
            .outerjoin(
                HospitalPatient,
                (HospitalPatient.patient_id == Patient.patient_id)
                & (HospitalPatient.hospital_id == hospital_id),
            )
            .where(
                Consultation.hospital_id == hospital_id,
                Consultation.doctor_id == expected_doctor_id,
                Consultation.patient_id == patient.patient_id,
                Consultation.consultation_id != consultation_id,
            )
            .order_by(Consultation.started_at.desc())
            .limit(10)
        ).all()

        all_cids = [consultation_id] + [int(r[0].consultation_id) for r in prev_rows]
        counts, versions, previews = self._build_note_summaries(
            hospital_id=hospital_id, consultation_ids=all_cids
        )

        summary = self._to_summary_record(
            consult=consult,
            appt=appt,
            slot=slot,
            patient=patient,
            hp=hp,
            doctor=doctor,
            hospital=hospital,
            note_counts=counts,
            latest_versions=versions,
            latest_previews=previews,
        )
        previous_consultations = [
            self._to_summary_record(
                consult=p_c,
                appt=p_appt,
                slot=p_slot,
                patient=p_pat,
                hp=p_hp,
                doctor=p_doc,
                hospital=p_hosp,
                note_counts=counts,
                latest_versions=versions,
                latest_previews=previews,
            )
            for p_c, p_appt, p_slot, p_pat, p_hp, p_doc, p_hosp in prev_rows
        ]
        return DoctorConsultationDetailRecord(
            summary=summary,
            notes=notes,
            previous_consultations=previous_consultations,
        )

    def list_consultations(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        consultation_status: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> DoctorConsultationPageRecord | None:
        """List doctor-owned consultations filtered by hospital, status, and patient search."""
        if not self._has_scoped_doctor(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
        ):
            return None

        filters = [
            Consultation.hospital_id == hospital_id,
            Consultation.doctor_id == expected_doctor_id,
        ]
        if consultation_status:
            filters.append(Consultation.consultation_status == consultation_status)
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
                select(func.count(Consultation.consultation_id))
                .join(Patient, Patient.patient_id == Consultation.patient_id)
                .outerjoin(
                    HospitalPatient,
                    (HospitalPatient.patient_id == Patient.patient_id)
                    & (HospitalPatient.hospital_id == hospital_id),
                )
                .where(*filters)
            ).scalar_one()
        )

        rows = self._session.execute(
            select(
                Consultation,
                Appointment,
                AppointmentSlot,
                Patient,
                HospitalPatient,
                Doctor,
                Hospital,
            )
            .join(Appointment, Appointment.appointment_id == Consultation.appointment_id)
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .join(Patient, Patient.patient_id == Consultation.patient_id)
            .join(Doctor, Doctor.doctor_id == Consultation.doctor_id)
            .join(Hospital, Hospital.hospital_id == Consultation.hospital_id)
            .outerjoin(
                HospitalPatient,
                (HospitalPatient.patient_id == Patient.patient_id)
                & (HospitalPatient.hospital_id == hospital_id),
            )
            .where(*filters)
            .order_by(Consultation.started_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()

        cids = [int(r[0].consultation_id) for r in rows]
        counts, versions, previews = self._build_note_summaries(
            hospital_id=hospital_id, consultation_ids=cids
        )

        status_rows = self._session.execute(
            select(Consultation.consultation_status, func.count(Consultation.consultation_id))
            .where(
                Consultation.hospital_id == hospital_id,
                Consultation.doctor_id == expected_doctor_id,
            )
            .group_by(Consultation.consultation_status)
        ).all()
        status_map = {str(s): int(c) for s, c in status_rows}

        items = [
            self._to_summary_record(
                consult=c,
                appt=appt,
                slot=slot,
                patient=pat,
                hp=hp,
                doctor=doc,
                hospital=hosp,
                note_counts=counts,
                latest_versions=versions,
                latest_previews=previews,
            )
            for c, appt, slot, pat, hp, doc, hosp in rows
        ]
        return DoctorConsultationPageRecord(
            items=items,
            total=total,
            status_counts=ConsultationStatusCountsRecord(
                open=status_map.get("Open", 0),
                completed=status_map.get("Completed", 0),
            ),
        )

    def list_eligible_appointments(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
    ) -> list[EligibleAppointmentRecord] | None:
        """Return Booked doctor-owned appointments without an existing Consultation."""
        if not self._has_scoped_doctor(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
        ):
            return None

        has_consult = exists(
            select(Consultation.consultation_id).where(
                Consultation.appointment_id == Appointment.appointment_id
            )
        )
        rows = self._session.execute(
            select(Appointment, AppointmentSlot, Patient, HospitalPatient)
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .join(Patient, Patient.patient_id == Appointment.patient_id)
            .outerjoin(
                HospitalPatient,
                (HospitalPatient.patient_id == Patient.patient_id)
                & (HospitalPatient.hospital_id == hospital_id),
            )
            .where(
                Appointment.hospital_id == hospital_id,
                Appointment.doctor_id == expected_doctor_id,
                Appointment.appointment_status == "Booked",
                ~has_consult,
            )
            .order_by(AppointmentSlot.start_at.asc())
        ).all()

        return [
            EligibleAppointmentRecord(
                appointment_id=int(appt.appointment_id),
                slot_id=int(slot.slot_id),
                start_at=slot.start_at,
                end_at=slot.end_at,
                patient_id=int(pat.patient_id),
                patient_name=f"{pat.first_name} {pat.last_name}".strip(),
                medical_record_number=hp.medical_record_number if hp is not None else None,
                date_of_birth=pat.date_of_birth,
                appointment_mode=appt.appointment_mode,
                appointment_status=appt.appointment_status,
            )
            for appt, slot, pat, hp in rows
        ]

    def start_consultation(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        appointment_id: int,
        initial_note_text: str | None,
        source_ip: str,
        correlation_id: str | None,
    ) -> DoctorConsultationDetailRecord | None:
        """Start an Open consultation for an eligible Booked appointment atomically."""
        if not self._has_scoped_doctor(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
        ):
            return None

        appt = self._session.execute(
            select(Appointment)
            .where(
                Appointment.hospital_id == hospital_id,
                Appointment.doctor_id == expected_doctor_id,
                Appointment.appointment_id == appointment_id,
            )
            .with_for_update()
        ).scalar_one_or_none()
        if appt is None:
            return None

        if appt.appointment_status != "Booked":
            raise DomainValidationError(
                f"Cannot start a consultation for an appointment with status "
                f"'{appt.appointment_status}'. Only Booked appointments are eligible."
            )

        existing = self._session.execute(
            select(Consultation.consultation_id).where(
                Consultation.appointment_id == appointment_id
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise ConflictError("A consultation has already been started for this appointment.")

        now_utc = _to_naive_utc(datetime.now(UTC))
        consult = Consultation(
            appointment_id=appt.appointment_id,
            patient_id=appt.patient_id,
            doctor_id=expected_doctor_id,
            started_at=now_utc,
            completed_at=None,
            consultation_status="Open",
            created_at=now_utc,
            hospital_id=hospital_id,
        )
        self._session.add(consult)
        try:
            self._session.flush()
        except IntegrityError as exc:
            self._session.rollback()
            raise ConflictError(
                "A consultation has already been started for this appointment."
            ) from exc

        if initial_note_text:
            self._session.add(
                ConsultationNote(
                    consultation_id=consult.consultation_id,
                    author_doctor_id=expected_doctor_id,
                    note_text=initial_note_text,
                    version_no=1,
                    created_at=now_utc,
                    hospital_id=hospital_id,
                )
            )

        self._session.add(
            AuditEvent(
                actor_user_id=user_id,
                event_type="ConsultationStarted",
                entity_name="Consultation",
                entity_id=str(consult.consultation_id),
                event_summary=(
                    f"Doctor started consultation #{consult.consultation_id} for "
                    f"appointment #{appt.appointment_id}"
                    + (" with initial clinical note v1." if initial_note_text else ".")
                ),
                correlation_id=_parse_correlation_uuid(correlation_id),
                hospital_id=hospital_id,
            )
        )
        self._session.add(
            PatientRecordAccessLog(
                patient_id=appt.patient_id,
                actor_user_id=user_id,
                actor_role=RoleName.DOCTOR.value,
                resource_type="Consultation",
                resource_id=str(consult.consultation_id),
                access_action="Create",
                source_ip_address=(source_ip or "unknown")[:45],
                hospital_id=hospital_id,
            )
        )

        try:
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            raise ConflictError(
                "A consultation already exists for this appointment."
            ) from exc

        return self._fetch_detail_record(
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
            consultation_id=int(consult.consultation_id),
        )

    def get_consultation_detail(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        consultation_id: int,
        source_ip: str,
    ) -> DoctorConsultationDetailRecord | None:
        """Fetch one consultation with full immutable note history and log View access."""
        if not self._has_scoped_doctor(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
        ):
            return None

        detail = self._fetch_detail_record(
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
            consultation_id=consultation_id,
        )
        if detail is None:
            return None

        self._session.add(
            PatientRecordAccessLog(
                patient_id=detail.summary.patient_id,
                actor_user_id=user_id,
                actor_role=RoleName.DOCTOR.value,
                resource_type="Consultation",
                resource_id=str(consultation_id),
                access_action="View",
                source_ip_address=(source_ip or "unknown")[:45],
                hospital_id=hospital_id,
            )
        )
        self._session.commit()
        return detail

    def add_consultation_note(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        consultation_id: int,
        note_text: str,
        note_status: str = "Finalized",
        source_ip: str,
        correlation_id: str | None,
    ) -> ConsultationNoteRecord | None:
        """Append a new versioned clinical note (Draft or Finalized) to an Open consultation."""
        if not self._has_scoped_doctor(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
        ):
            return None

        row = self._session.execute(
            select(Consultation, Doctor)
            .join(Doctor, Doctor.doctor_id == Consultation.doctor_id)
            .where(
                Consultation.hospital_id == hospital_id,
                Consultation.doctor_id == expected_doctor_id,
                Consultation.consultation_id == consultation_id,
            )
            .with_for_update()
        ).one_or_none()
        if row is None:
            return None

        consult, doctor = row
        if consult.consultation_status != "Open":
            raise DomainValidationError(
                "Cannot add or edit clinical notes after a consultation is Completed."
            )

        max_version = int(
            self._session.execute(
                select(func.coalesce(func.max(ConsultationNote.version_no), 0)).where(
                    ConsultationNote.hospital_id == hospital_id,
                    ConsultationNote.consultation_id == consultation_id,
                )
            ).scalar_one()
        )
        next_version = max_version + 1
        now_utc = _to_naive_utc(datetime.now(UTC))

        note = ConsultationNote(
            consultation_id=consult.consultation_id,
            author_doctor_id=expected_doctor_id,
            note_text=note_text,
            version_no=next_version,
            note_status=note_status,
            updated_at=now_utc,
            created_at=now_utc,
            hospital_id=hospital_id,
        )
        self._session.add(note)
        try:
            self._session.flush()
        except IntegrityError as exc:
            self._session.rollback()
            raise ConflictError(
                "Concurrent clinical note version conflict. Reload and retry."
            ) from exc

        self._session.add(
            AuditEvent(
                actor_user_id=user_id,
                event_type=(
                    "ConsultationNoteDraftSaved"
                    if note_status == "Draft"
                    else "ConsultationNoteVersionAdded"
                ),
                entity_name="ConsultationNote",
                entity_id=str(note.note_id),
                event_summary=(
                    f"Doctor saved consultation #{consultation_id} clinical note "
                    f"version v{next_version} ({note_status})."
                ),
                correlation_id=_parse_correlation_uuid(correlation_id),
                hospital_id=hospital_id,
            )
        )
        self._session.add(
            PatientRecordAccessLog(
                patient_id=consult.patient_id,
                actor_user_id=user_id,
                actor_role=RoleName.DOCTOR.value,
                resource_type="ConsultationNote",
                resource_id=f"{consultation_id}:v{next_version}",
                access_action="Create" if next_version == 1 else "Update",
                source_ip_address=(source_ip or "unknown")[:45],
                hospital_id=hospital_id,
            )
        )

        try:
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            raise ConflictError(
                "Concurrent clinical note version conflict. Reload and retry."
            ) from exc

        return ConsultationNoteRecord(
            note_id=int(note.note_id),
            consultation_id=int(consult.consultation_id),
            version_no=next_version,
            author_doctor_id=int(doctor.doctor_id),
            author_doctor_name=f"{doctor.first_name} {doctor.last_name}".strip(),
            note_text=note.note_text,
            created_at=note.created_at,
            note_status=note.note_status,
            amended_from_note_id=None,
            amendment_reason=None,
            updated_at=note.updated_at,
        )

    def update_draft_note(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        consultation_id: int,
        note_id: int,
        note_text: str,
        expected_updated_at: datetime | None,
        source_ip: str,
        correlation_id: str | None,
    ) -> ConsultationNoteRecord | None:
        """Update an editable Draft note with optimistic concurrency protection."""
        if not self._has_scoped_doctor(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
        ):
            return None

        row = self._session.execute(
            select(ConsultationNote, Consultation, Doctor)
            .join(Consultation, Consultation.consultation_id == ConsultationNote.consultation_id)
            .join(Doctor, Doctor.doctor_id == ConsultationNote.author_doctor_id)
            .where(
                Consultation.hospital_id == hospital_id,
                Consultation.doctor_id == expected_doctor_id,
                Consultation.consultation_id == consultation_id,
                ConsultationNote.note_id == note_id,
            )
            .with_for_update()
        ).one_or_none()
        if row is None:
            return None

        note, consult, doctor = row
        if consult.consultation_status != "Open":
            raise ConflictError(
                "Completed consultations cannot have drafts modified; "
                "submit a controlled amendment."
            )
        if note.note_status != "Draft":
            raise ConflictError(
                "Finalized clinical notes are immutable and cannot be overwritten; "
                "submit a controlled amendment."
            )

        if expected_updated_at is not None:
            expected_naive = _to_naive_utc(expected_updated_at)
            current_ref = _to_naive_utc(note.updated_at or note.created_at)
            if abs((current_ref - expected_naive).total_seconds()) > 1.0:
                raise ConflictError(
                    "This draft note was updated in another session. Reload before saving."
                )

        now_utc = _to_naive_utc(datetime.now(UTC))
        note.note_text = note_text
        note.updated_at = now_utc

        self._session.add(
            AuditEvent(
                actor_user_id=user_id,
                event_type="ConsultationNoteDraftUpdated",
                entity_name="ConsultationNote",
                entity_id=str(note.note_id),
                event_summary=(
                    f"Doctor updated draft clinical note v{note.version_no} "
                    f"for consultation #{consultation_id}."
                ),
                correlation_id=_parse_correlation_uuid(correlation_id),
                hospital_id=hospital_id,
            )
        )
        self._session.add(
            PatientRecordAccessLog(
                patient_id=consult.patient_id,
                actor_user_id=user_id,
                actor_role=RoleName.DOCTOR.value,
                resource_type="ConsultationNote",
                resource_id=f"{consultation_id}:v{note.version_no}",
                access_action="Update",
                source_ip_address=(source_ip or "unknown")[:45],
                hospital_id=hospital_id,
            )
        )
        self._session.commit()

        return ConsultationNoteRecord(
            note_id=int(note.note_id),
            consultation_id=int(note.consultation_id),
            version_no=int(note.version_no),
            author_doctor_id=int(doctor.doctor_id),
            author_doctor_name=f"{doctor.first_name} {doctor.last_name}".strip(),
            note_text=note.note_text,
            created_at=note.created_at,
            note_status=note.note_status,
            amended_from_note_id=None,
            amendment_reason=None,
            updated_at=note.updated_at,
        )

    def finalize_draft_note(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        consultation_id: int,
        note_id: int,
        source_ip: str,
        correlation_id: str | None,
    ) -> ConsultationNoteRecord | None:
        """Transition a Draft clinical note to immutable Finalized status."""
        if not self._has_scoped_doctor(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
        ):
            return None

        row = self._session.execute(
            select(ConsultationNote, Consultation, Doctor)
            .join(Consultation, Consultation.consultation_id == ConsultationNote.consultation_id)
            .join(Doctor, Doctor.doctor_id == ConsultationNote.author_doctor_id)
            .where(
                Consultation.hospital_id == hospital_id,
                Consultation.doctor_id == expected_doctor_id,
                Consultation.consultation_id == consultation_id,
                ConsultationNote.note_id == note_id,
            )
            .with_for_update()
        ).one_or_none()
        if row is None:
            return None

        note, consult, doctor = row
        if note.note_status != "Draft":
            raise ConflictError("Only Draft clinical notes can be finalized.")

        now_utc = _to_naive_utc(datetime.now(UTC))
        note.note_status = "Finalized"
        note.updated_at = now_utc

        self._session.add(
            AuditEvent(
                actor_user_id=user_id,
                event_type="ConsultationNoteFinalized",
                entity_name="ConsultationNote",
                entity_id=str(note.note_id),
                event_summary=(
                    f"Doctor finalized clinical note v{note.version_no} "
                    f"for consultation #{consultation_id}."
                ),
                correlation_id=_parse_correlation_uuid(correlation_id),
                hospital_id=hospital_id,
            )
        )
        self._session.add(
            PatientRecordAccessLog(
                patient_id=consult.patient_id,
                actor_user_id=user_id,
                actor_role=RoleName.DOCTOR.value,
                resource_type="ConsultationNote",
                resource_id=f"{consultation_id}:v{note.version_no}",
                access_action="Update",
                source_ip_address=(source_ip or "unknown")[:45],
                hospital_id=hospital_id,
            )
        )
        self._session.commit()

        return ConsultationNoteRecord(
            note_id=int(note.note_id),
            consultation_id=int(note.consultation_id),
            version_no=int(note.version_no),
            author_doctor_id=int(doctor.doctor_id),
            author_doctor_name=f"{doctor.first_name} {doctor.last_name}".strip(),
            note_text=note.note_text,
            created_at=note.created_at,
            note_status=note.note_status,
            amended_from_note_id=None,
            amendment_reason=None,
            updated_at=note.updated_at,
        )

    def amend_consultation_note(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        consultation_id: int,
        original_note_id: int,
        note_text: str,
        amendment_reason: str,
        source_ip: str,
        correlation_id: str | None,
    ) -> ConsultationNoteRecord | None:
        """Append a controlled amendment linked to an immutable Finalized or Amended note."""
        if not self._has_scoped_doctor(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
        ):
            return None

        row = self._session.execute(
            select(ConsultationNote, Consultation, Doctor)
            .join(Consultation, Consultation.consultation_id == ConsultationNote.consultation_id)
            .join(Doctor, Doctor.doctor_id == Consultation.doctor_id)
            .where(
                Consultation.hospital_id == hospital_id,
                Consultation.doctor_id == expected_doctor_id,
                Consultation.consultation_id == consultation_id,
                ConsultationNote.note_id == original_note_id,
            )
            .with_for_update()
        ).one_or_none()
        if row is None:
            return None

        original_note, consult, doctor = row
        if original_note.note_status == "Draft":
            raise DomainValidationError(
                "Draft notes should be edited directly before finalization rather than amended."
            )

        max_version = int(
            self._session.execute(
                select(func.coalesce(func.max(ConsultationNote.version_no), 0)).where(
                    ConsultationNote.hospital_id == hospital_id,
                    ConsultationNote.consultation_id == consultation_id,
                )
            ).scalar_one()
        )
        next_version = max_version + 1
        now_utc = _to_naive_utc(datetime.now(UTC))

        amended = ConsultationNote(
            consultation_id=consult.consultation_id,
            author_doctor_id=expected_doctor_id,
            note_text=note_text,
            version_no=next_version,
            note_status="Amended",
            amended_from_note_id=original_note.note_id,
            amendment_reason=amendment_reason.strip(),
            updated_at=now_utc,
            created_at=now_utc,
            hospital_id=hospital_id,
        )
        self._session.add(amended)
        try:
            self._session.flush()
        except IntegrityError as exc:
            self._session.rollback()
            raise ConflictError(
                "Concurrent clinical note amendment conflict. Reload and retry."
            ) from exc

        self._session.add(
            AuditEvent(
                actor_user_id=user_id,
                event_type="ConsultationNoteAmended",
                entity_name="ConsultationNote",
                entity_id=str(amended.note_id),
                event_summary=(
                    f"Doctor amended consultation #{consultation_id} "
                    f"note v{original_note.version_no} with v{next_version} "
                    f"(reason: {amendment_reason.strip()[:200]})."
                )[:500],
                correlation_id=_parse_correlation_uuid(correlation_id),
                hospital_id=hospital_id,
            )
        )
        self._session.add(
            PatientRecordAccessLog(
                patient_id=consult.patient_id,
                actor_user_id=user_id,
                actor_role=RoleName.DOCTOR.value,
                resource_type="ConsultationNote",
                resource_id=f"{consultation_id}:v{next_version}",
                access_action="Update",
                source_ip_address=(source_ip or "unknown")[:45],
                hospital_id=hospital_id,
            )
        )
        self._session.commit()

        return ConsultationNoteRecord(
            note_id=int(amended.note_id),
            consultation_id=int(amended.consultation_id),
            version_no=next_version,
            author_doctor_id=int(doctor.doctor_id),
            author_doctor_name=f"{doctor.first_name} {doctor.last_name}".strip(),
            note_text=amended.note_text,
            created_at=amended.created_at,
            note_status=amended.note_status,
            amended_from_note_id=int(original_note.note_id),
            amendment_reason=amended.amendment_reason,
            updated_at=amended.updated_at,
        )

    def complete_consultation(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        consultation_id: int,
        completion_summary: str | None,
        source_ip: str,
        correlation_id: str | None,
    ) -> DoctorConsultationDetailRecord | None:
        """Complete an Open consultation and its linked Booked appointment atomically."""
        if not self._has_scoped_doctor(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
        ):
            return None

        row = self._session.execute(
            select(Consultation, Appointment)
            .join(Appointment, Appointment.appointment_id == Consultation.appointment_id)
            .where(
                Consultation.hospital_id == hospital_id,
                Consultation.doctor_id == expected_doctor_id,
                Consultation.consultation_id == consultation_id,
            )
            .with_for_update()
        ).one_or_none()
        if row is None:
            return None

        consult, appt = row
        if consult.consultation_status == "Completed":
            raise DomainValidationError("This consultation is already Completed.")

        draft_count = int(
            self._session.execute(
                select(func.count(ConsultationNote.note_id)).where(
                    ConsultationNote.hospital_id == hospital_id,
                    ConsultationNote.consultation_id == consultation_id,
                    ConsultationNote.note_status == "Draft",
                )
            ).scalar_one()
        )
        if draft_count > 0:
            raise DomainValidationError(
                "Finalize all draft clinical notes before completing this consultation."
            )

        now_utc = _to_naive_utc(datetime.now(UTC))
        started_naive = _to_naive_utc(consult.started_at)
        completed_at = now_utc if now_utc >= started_naive else started_naive

        consult.consultation_status = "Completed"
        consult.completed_at = completed_at

        appt_transitioned = False
        if appt.appointment_status == "Booked":
            appt.appointment_status = "Completed"
            appt.updated_at = now_utc
            appt_transitioned = True

        summary_suffix = f" ({completion_summary})" if completion_summary else ""
        appt_note = (
            f" and marked linked appointment #{appt.appointment_id} Completed"
            if appt_transitioned
            else ""
        )
        self._session.add(
            AuditEvent(
                actor_user_id=user_id,
                event_type="ConsultationCompleted",
                entity_name="Consultation",
                entity_id=str(consultation_id),
                event_summary=(
                    f"Doctor completed consultation #{consultation_id}{appt_note}{summary_suffix}."
                )[:500],
                correlation_id=_parse_correlation_uuid(correlation_id),
                hospital_id=hospital_id,
            )
        )
        self._session.add(
            PatientRecordAccessLog(
                patient_id=consult.patient_id,
                actor_user_id=user_id,
                actor_role=RoleName.DOCTOR.value,
                resource_type="Consultation",
                resource_id=str(consultation_id),
                access_action="Update",
                source_ip_address=(source_ip or "unknown")[:45],
                hospital_id=hospital_id,
            )
        )
        if appt_transitioned:
            self._session.add(
                PatientRecordAccessLog(
                    patient_id=appt.patient_id,
                    actor_user_id=user_id,
                    actor_role=RoleName.DOCTOR.value,
                    resource_type="Appointment",
                    resource_id=str(appt.appointment_id),
                    access_action="Update",
                    source_ip_address=(source_ip or "unknown")[:45],
                    hospital_id=hospital_id,
                )
            )

        self._session.commit()
        return self._fetch_detail_record(
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
            consultation_id=consultation_id,
        )
