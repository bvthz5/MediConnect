"""Repository port and SQLAlchemy 2.x implementation for Doctor Electronic Prescriptions."""

import secrets
import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Protocol

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import app.database.models  # noqa: F401
from app.core.exceptions import ConflictError, DomainValidationError
from app.modules.appointment.models import Appointment
from app.modules.audit.models import AuditEvent, PatientRecordAccessLog
from app.modules.consultation.models import Consultation
from app.modules.doctor.models import Doctor
from app.modules.hospital.models import (
    Hospital,
    HospitalDoctor,
    HospitalMembership,
    HospitalPatient,
)
from app.modules.identity.models import Role
from app.modules.patient.models import Patient
from app.modules.prescription.models import Prescription, PrescriptionItem
from app.modules.prescription.schemas import PrescriptionItemInput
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


def _generate_prescription_number(now_utc: datetime) -> str:
    # 21 characters: RX-YYYYMMDD-XXXXXXXX (strictly within NVARCHAR(30))
    return f"RX-{now_utc:%Y%m%d}-{secrets.token_hex(4).upper()}"


@dataclass(frozen=True, slots=True)
class PrescriptionItemRecord:
    """Projection of a PrescriptionItem row."""

    prescription_item_id: int
    medication_name: str
    dosage: str
    frequency: str
    duration: str | None
    instructions: str | None
    display_order: int


@dataclass(frozen=True, slots=True)
class EligibleConsultationRecord:
    """Projection of an Open or Completed doctor consultation eligible for prescribing."""

    consultation_id: int
    appointment_id: int
    patient_id: int
    patient_name: str
    medical_record_number: str | None
    date_of_birth: date | None
    start_at: datetime
    end_at: datetime
    appointment_mode: str
    consultation_status: str
    started_at: datetime
    completed_at: datetime | None
    existing_prescription_count: int


@dataclass(frozen=True, slots=True)
class PrescriptionAmendmentLinkRecord:
    """Summary reference for prescription superseding history."""

    prescription_id: int
    prescription_number: str
    prescription_status: str
    prescribed_at: datetime
    supersedes_prescription_id: int | None


@dataclass(frozen=True, slots=True)
class DoctorPrescriptionSummaryRecord:
    """Projection of a Prescription header and its ordered medication items."""

    prescription_id: int
    prescription_number: str
    consultation_id: int
    consultation_status: str
    consultation_started_at: datetime
    appointment_id: int
    start_at: datetime
    end_at: datetime
    appointment_mode: str
    patient_id: int
    patient_name: str
    medical_record_number: str | None
    date_of_birth: date | None
    doctor_id: int
    doctor_name: str
    hospital_id: int
    hospital_name: str
    prescribed_at: datetime
    prescription_status: str
    supersedes_prescription_id: int | None
    items: list[PrescriptionItemRecord]


@dataclass(frozen=True, slots=True)
class PrescriptionStatusCountsRecord:
    """Hospital-scoped prescription status counts."""

    issued: int
    amended: int
    withdrawn: int


@dataclass(frozen=True, slots=True)
class DoctorPrescriptionPageRecord:
    """Paginated prescription listing with status counts."""

    items: list[DoctorPrescriptionSummaryRecord]
    total: int
    status_counts: PrescriptionStatusCountsRecord


@dataclass(frozen=True, slots=True)
class DoctorPrescriptionDetailRecord:
    """Detailed prescription projection including amendment history chain."""

    summary: DoctorPrescriptionSummaryRecord
    supersedes: PrescriptionAmendmentLinkRecord | None
    superseded_by: PrescriptionAmendmentLinkRecord | None
    amendment_history: list[PrescriptionAmendmentLinkRecord]


class PrescriptionRepositoryProtocol(Protocol):
    """Persistence contract for Doctor Electronic Prescriptions."""

    def list_prescriptions(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        prescription_status: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> DoctorPrescriptionPageRecord | None: ...

    def list_eligible_consultations(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
    ) -> list[EligibleConsultationRecord] | None: ...

    def issue_prescription(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        consultation_id: int,
        items: Sequence[PrescriptionItemInput],
        source_ip: str,
        correlation_id: str | None,
    ) -> DoctorPrescriptionDetailRecord | None: ...

    def get_prescription_detail(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        prescription_id: int,
        source_ip: str,
    ) -> DoctorPrescriptionDetailRecord | None: ...

    def amend_prescription(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        prescription_id: int,
        items: Sequence[PrescriptionItemInput],
        amendment_reason: str | None,
        source_ip: str,
        correlation_id: str | None,
    ) -> DoctorPrescriptionDetailRecord | None: ...

    def withdraw_prescription(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        prescription_id: int,
        withdrawal_reason: str | None,
        source_ip: str,
        correlation_id: str | None,
    ) -> DoctorPrescriptionDetailRecord | None: ...


class SqlPrescriptionRepository:
    """SQLAlchemy 2.x implementation enforcing strict doctor + hospital isolation."""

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

    def _load_items_map(
        self, *, hospital_id: int, prescription_ids: list[int]
    ) -> dict[int, list[PrescriptionItemRecord]]:
        items_by_rx: dict[int, list[PrescriptionItemRecord]] = defaultdict(list)
        if not prescription_ids:
            return items_by_rx

        rows = self._session.execute(
            select(PrescriptionItem)
            .where(
                PrescriptionItem.hospital_id == hospital_id,
                PrescriptionItem.prescription_id.in_(prescription_ids),
            )
            .order_by(
                PrescriptionItem.prescription_id.asc(),
                PrescriptionItem.display_order.asc(),
            )
        ).scalars()

        for item in rows:
            items_by_rx[int(item.prescription_id)].append(
                PrescriptionItemRecord(
                    prescription_item_id=int(item.prescription_item_id),
                    medication_name=item.medication_name,
                    dosage=item.dosage,
                    frequency=item.frequency,
                    duration=item.duration,
                    instructions=item.instructions,
                    display_order=int(item.display_order),
                )
            )
        return items_by_rx

    def _to_summary_record(
        self,
        *,
        rx: Prescription,
        consult: Consultation,
        appt: Appointment,
        slot: AppointmentSlot,
        patient: Patient,
        hp: HospitalPatient | None,
        doctor: Doctor,
        hospital: Hospital,
        items_map: dict[int, list[PrescriptionItemRecord]],
    ) -> DoctorPrescriptionSummaryRecord:
        rx_id = int(rx.prescription_id)
        return DoctorPrescriptionSummaryRecord(
            prescription_id=rx_id,
            prescription_number=rx.prescription_number,
            consultation_id=int(consult.consultation_id),
            consultation_status=consult.consultation_status,
            consultation_started_at=consult.started_at,
            appointment_id=int(appt.appointment_id),
            start_at=slot.start_at,
            end_at=slot.end_at,
            appointment_mode=appt.appointment_mode,
            patient_id=int(patient.patient_id),
            patient_name=f"{patient.first_name} {patient.last_name}".strip(),
            medical_record_number=hp.medical_record_number if hp is not None else None,
            date_of_birth=patient.date_of_birth,
            doctor_id=int(doctor.doctor_id),
            doctor_name=f"{doctor.first_name} {doctor.last_name}".strip(),
            hospital_id=int(hospital.hospital_id),
            hospital_name=hospital.hospital_name,
            prescribed_at=rx.prescribed_at,
            prescription_status=rx.prescription_status,
            supersedes_prescription_id=(
                int(rx.supersedes_prescription_id)
                if rx.supersedes_prescription_id is not None
                else None
            ),
            items=items_map.get(rx_id, []),
        )

    def _fetch_detail_record(
        self,
        *,
        hospital_id: int,
        expected_doctor_id: int,
        prescription_id: int,
    ) -> DoctorPrescriptionDetailRecord | None:
        row = self._session.execute(
            select(
                Prescription,
                Consultation,
                Appointment,
                AppointmentSlot,
                Patient,
                HospitalPatient,
                Doctor,
                Hospital,
            )
            .join(Consultation, Consultation.consultation_id == Prescription.consultation_id)
            .join(Appointment, Appointment.appointment_id == Consultation.appointment_id)
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .join(Patient, Patient.patient_id == Prescription.patient_id)
            .join(Doctor, Doctor.doctor_id == Prescription.doctor_id)
            .join(Hospital, Hospital.hospital_id == Prescription.hospital_id)
            .outerjoin(
                HospitalPatient,
                (HospitalPatient.patient_id == Patient.patient_id)
                & (HospitalPatient.hospital_id == hospital_id),
            )
            .where(
                Prescription.hospital_id == hospital_id,
                Prescription.doctor_id == expected_doctor_id,
                Prescription.prescription_id == prescription_id,
            )
        ).one_or_none()
        if row is None:
            return None

        rx, consult, appt, slot, patient, hp, doctor, hospital = row
        items_map = self._load_items_map(
            hospital_id=hospital_id, prescription_ids=[prescription_id]
        )
        summary = self._to_summary_record(
            rx=rx,
            consult=consult,
            appt=appt,
            slot=slot,
            patient=patient,
            hp=hp,
            doctor=doctor,
            hospital=hospital,
            items_map=items_map,
        )

        # Build the full amendment lineage safely within (hospital_id, doctor_id)
        all_patient_rx = self._session.execute(
            select(Prescription)
            .where(
                Prescription.hospital_id == hospital_id,
                Prescription.doctor_id == expected_doctor_id,
                Prescription.patient_id == patient.patient_id,
            )
            .order_by(Prescription.prescribed_at.asc(), Prescription.prescription_id.asc())
        ).scalars().all()

        by_id: dict[int, Prescription] = {int(r.prescription_id): r for r in all_patient_rx}
        child_by_parent: dict[int, Prescription] = {}
        for r in all_patient_rx:
            if r.supersedes_prescription_id is not None:
                child_by_parent[int(r.supersedes_prescription_id)] = r

        def _to_link(node: Prescription) -> PrescriptionAmendmentLinkRecord:
            return PrescriptionAmendmentLinkRecord(
                prescription_id=int(node.prescription_id),
                prescription_number=node.prescription_number,
                prescription_status=node.prescription_status,
                prescribed_at=node.prescribed_at,
                supersedes_prescription_id=(
                    int(node.supersedes_prescription_id)
                    if node.supersedes_prescription_id is not None
                    else None
                ),
            )

        supersedes_node = (
            by_id.get(int(rx.supersedes_prescription_id))
            if rx.supersedes_prescription_id is not None
            else None
        )
        superseded_by_node = child_by_parent.get(int(rx.prescription_id))

        # Walk back to root, then forward through children
        root: Prescription = rx
        seen: set[int] = {int(root.prescription_id)}
        while (
            root.supersedes_prescription_id is not None
            and int(root.supersedes_prescription_id) in by_id
            and int(root.supersedes_prescription_id) not in seen
        ):
            root = by_id[int(root.supersedes_prescription_id)]
            seen.add(int(root.prescription_id))

        history: list[PrescriptionAmendmentLinkRecord] = [_to_link(root)]
        walk_seen: set[int] = {int(root.prescription_id)}
        curr = child_by_parent.get(int(root.prescription_id))
        while curr is not None and int(curr.prescription_id) not in walk_seen:
            history.append(_to_link(curr))
            walk_seen.add(int(curr.prescription_id))
            curr = child_by_parent.get(int(curr.prescription_id))

        return DoctorPrescriptionDetailRecord(
            summary=summary,
            supersedes=_to_link(supersedes_node) if supersedes_node is not None else None,
            superseded_by=_to_link(superseded_by_node) if superseded_by_node is not None else None,
            amendment_history=history,
        )

    def _insert_prescription_with_unique_number(
        self,
        *,
        consultation_id: int,
        patient_id: int,
        doctor_id: int,
        hospital_id: int,
        supersedes_prescription_id: int | None,
        now_utc: datetime,
    ) -> Prescription:
        for _ in range(5):
            number = _generate_prescription_number(now_utc)
            existing = self._session.execute(
                select(Prescription.prescription_id).where(
                    Prescription.prescription_number == number
                )
            ).scalar_one_or_none()
            if existing is not None:
                continue
            rx = Prescription(
                prescription_number=number,
                consultation_id=consultation_id,
                patient_id=patient_id,
                doctor_id=doctor_id,
                prescribed_at=now_utc,
                prescription_status="Issued",
                supersedes_prescription_id=supersedes_prescription_id,
                pdf_blob_key=None,
                hospital_id=hospital_id,
            )
            self._session.add(rx)
            return rx
        raise ConflictError("Unable to allocate a unique prescription number. Please retry.")

    def list_prescriptions(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        prescription_status: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> DoctorPrescriptionPageRecord | None:
        """List prescriptions owned by the doctor in the active hospital."""
        if not self._has_scoped_doctor(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
        ):
            return None

        filters = [
            Prescription.hospital_id == hospital_id,
            Prescription.doctor_id == expected_doctor_id,
        ]
        if prescription_status:
            filters.append(Prescription.prescription_status == prescription_status)
        if search:
            term = search.strip().lower()
            if term:
                filters.append(
                    func.lower(Prescription.prescription_number).contains(term, autoescape=True)
                    | func.lower(Patient.first_name).contains(term, autoescape=True)
                    | func.lower(Patient.last_name).contains(term, autoescape=True)
                    | func.lower(func.coalesce(HospitalPatient.medical_record_number, "")).contains(
                        term, autoescape=True
                    )
                )

        total = int(
            self._session.execute(
                select(func.count(Prescription.prescription_id))
                .join(Patient, Patient.patient_id == Prescription.patient_id)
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
                Prescription,
                Consultation,
                Appointment,
                AppointmentSlot,
                Patient,
                HospitalPatient,
                Doctor,
                Hospital,
            )
            .join(Consultation, Consultation.consultation_id == Prescription.consultation_id)
            .join(Appointment, Appointment.appointment_id == Consultation.appointment_id)
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .join(Patient, Patient.patient_id == Prescription.patient_id)
            .join(Doctor, Doctor.doctor_id == Prescription.doctor_id)
            .join(Hospital, Hospital.hospital_id == Prescription.hospital_id)
            .outerjoin(
                HospitalPatient,
                (HospitalPatient.patient_id == Patient.patient_id)
                & (HospitalPatient.hospital_id == hospital_id),
            )
            .where(*filters)
            .order_by(Prescription.prescribed_at.desc(), Prescription.prescription_id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()

        rx_ids = [int(r[0].prescription_id) for r in rows]
        items_map = self._load_items_map(hospital_id=hospital_id, prescription_ids=rx_ids)

        status_rows = self._session.execute(
            select(Prescription.prescription_status, func.count(Prescription.prescription_id))
            .where(
                Prescription.hospital_id == hospital_id,
                Prescription.doctor_id == expected_doctor_id,
            )
            .group_by(Prescription.prescription_status)
        ).all()
        counts_map = {str(s): int(c) for s, c in status_rows}

        items = [
            self._to_summary_record(
                rx=rx,
                consult=consult,
                appt=appt,
                slot=slot,
                patient=pat,
                hp=hp,
                doctor=doc,
                hospital=hosp,
                items_map=items_map,
            )
            for rx, consult, appt, slot, pat, hp, doc, hosp in rows
        ]
        return DoctorPrescriptionPageRecord(
            items=items,
            total=total,
            status_counts=PrescriptionStatusCountsRecord(
                issued=counts_map.get("Issued", 0),
                amended=counts_map.get("Amended", 0),
                withdrawn=counts_map.get("Withdrawn", 0),
            ),
        )

    def list_eligible_consultations(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
    ) -> list[EligibleConsultationRecord] | None:
        """Return Open and Completed consultations owned by the doctor in the active hospital."""
        if not self._has_scoped_doctor(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
        ):
            return None

        rows = self._session.execute(
            select(Consultation, Appointment, AppointmentSlot, Patient, HospitalPatient)
            .join(Appointment, Appointment.appointment_id == Consultation.appointment_id)
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .join(Patient, Patient.patient_id == Consultation.patient_id)
            .outerjoin(
                HospitalPatient,
                (HospitalPatient.patient_id == Patient.patient_id)
                & (HospitalPatient.hospital_id == hospital_id),
            )
            .where(
                Consultation.hospital_id == hospital_id,
                Consultation.doctor_id == expected_doctor_id,
                Consultation.consultation_status.in_(["Open", "Completed"]),
            )
            .order_by(Consultation.started_at.desc(), Consultation.consultation_id.desc())
        ).all()

        cids = [int(r[0].consultation_id) for r in rows]
        rx_counts: dict[int, int] = {}
        if cids:
            for cid, cnt in self._session.execute(
                select(Prescription.consultation_id, func.count(Prescription.prescription_id))
                .where(
                    Prescription.hospital_id == hospital_id,
                    Prescription.doctor_id == expected_doctor_id,
                    Prescription.consultation_id.in_(cids),
                )
                .group_by(Prescription.consultation_id)
            ).all():
                rx_counts[int(cid)] = int(cnt)

        return [
            EligibleConsultationRecord(
                consultation_id=int(consult.consultation_id),
                appointment_id=int(appt.appointment_id),
                patient_id=int(pat.patient_id),
                patient_name=f"{pat.first_name} {pat.last_name}".strip(),
                medical_record_number=hp.medical_record_number if hp is not None else None,
                date_of_birth=pat.date_of_birth,
                start_at=slot.start_at,
                end_at=slot.end_at,
                appointment_mode=appt.appointment_mode,
                consultation_status=consult.consultation_status,
                started_at=consult.started_at,
                completed_at=consult.completed_at,
                existing_prescription_count=rx_counts.get(int(consult.consultation_id), 0),
            )
            for consult, appt, slot, pat, hp in rows
        ]

    def issue_prescription(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        consultation_id: int,
        items: Sequence[PrescriptionItemInput],
        source_ip: str,
        correlation_id: str | None,
    ) -> DoctorPrescriptionDetailRecord | None:
        """Issue a new prescription with ordered medicine items for an eligible consultation."""
        if not self._has_scoped_doctor(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
        ):
            return None

        consult = self._session.execute(
            select(Consultation)
            .where(
                Consultation.hospital_id == hospital_id,
                Consultation.doctor_id == expected_doctor_id,
                Consultation.consultation_id == consultation_id,
            )
            .with_for_update()
        ).scalar_one_or_none()
        if consult is None:
            return None

        if consult.consultation_status not in ("Open", "Completed"):
            raise DomainValidationError(
                f"Consultation status '{consult.consultation_status}' is not eligible "
                "for prescribing."
            )

        now_utc = _to_naive_utc(datetime.now(UTC))
        rx = self._insert_prescription_with_unique_number(
            consultation_id=int(consult.consultation_id),
            patient_id=int(consult.patient_id),
            doctor_id=expected_doctor_id,
            hospital_id=hospital_id,
            supersedes_prescription_id=None,
            now_utc=now_utc,
        )
        try:
            self._session.flush()
        except IntegrityError as exc:
            self._session.rollback()
            raise ConflictError("Prescription number conflict. Please retry.") from exc

        for order_idx, item in enumerate(items, start=1):
            self._session.add(
                PrescriptionItem(
                    prescription_id=rx.prescription_id,
                    medication_name=item.medication_name,
                    dosage=item.dosage,
                    frequency=item.frequency,
                    duration=item.duration,
                    instructions=item.instructions,
                    display_order=order_idx,
                    hospital_id=hospital_id,
                )
            )

        self._session.add(
            AuditEvent(
                actor_user_id=user_id,
                event_type="PrescriptionIssued",
                entity_name="Prescription",
                entity_id=str(rx.prescription_id),
                event_summary=(
                    f"Doctor issued prescription {rx.prescription_number} with "
                    f"{len(items)} medicine item(s) for consultation #{consult.consultation_id}."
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
                resource_type="Prescription",
                resource_id=str(rx.prescription_id),
                access_action="Create",
                source_ip_address=(source_ip or "unknown")[:45],
                hospital_id=hospital_id,
            )
        )

        try:
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            raise ConflictError("Could not persist prescription due to conflict.") from exc

        return self._fetch_detail_record(
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
            prescription_id=int(rx.prescription_id),
        )

    def get_prescription_detail(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        prescription_id: int,
        source_ip: str,
    ) -> DoctorPrescriptionDetailRecord | None:
        """Fetch read-only prescription detail with amendment history and log View access."""
        if not self._has_scoped_doctor(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
        ):
            return None

        detail = self._fetch_detail_record(
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
            prescription_id=prescription_id,
        )
        if detail is None:
            return None

        self._session.add(
            PatientRecordAccessLog(
                patient_id=detail.summary.patient_id,
                actor_user_id=user_id,
                actor_role=RoleName.DOCTOR.value,
                resource_type="Prescription",
                resource_id=str(prescription_id),
                access_action="View",
                source_ip_address=(source_ip or "unknown")[:45],
                hospital_id=hospital_id,
            )
        )
        self._session.commit()
        return detail

    def amend_prescription(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        prescription_id: int,
        items: Sequence[PrescriptionItemInput],
        amendment_reason: str | None,
        source_ip: str,
        correlation_id: str | None,
    ) -> DoctorPrescriptionDetailRecord | None:
        """Atomically supersede an Issued prescription with a new Issued amendment."""
        if not self._has_scoped_doctor(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
        ):
            return None

        orig = self._session.execute(
            select(Prescription)
            .where(
                Prescription.hospital_id == hospital_id,
                Prescription.doctor_id == expected_doctor_id,
                Prescription.prescription_id == prescription_id,
            )
            .with_for_update()
        ).scalar_one_or_none()
        if orig is None:
            return None

        if orig.prescription_status != "Issued":
            raise DomainValidationError(
                f"Cannot amend a prescription with status '{orig.prescription_status}'. "
                "Only Issued prescriptions can be amended."
            )

        existing_child = self._session.execute(
            select(Prescription.prescription_id).where(
                Prescription.hospital_id == hospital_id,
                Prescription.supersedes_prescription_id == orig.prescription_id,
            )
        ).scalar_one_or_none()
        if existing_child is not None:
            raise ConflictError("This prescription has already been amended.")

        now_utc = _to_naive_utc(datetime.now(UTC))
        orig.prescription_status = "Amended"

        new_rx = self._insert_prescription_with_unique_number(
            consultation_id=int(orig.consultation_id),
            patient_id=int(orig.patient_id),
            doctor_id=expected_doctor_id,
            hospital_id=hospital_id,
            supersedes_prescription_id=int(orig.prescription_id),
            now_utc=now_utc,
        )
        try:
            self._session.flush()
        except IntegrityError as exc:
            self._session.rollback()
            raise ConflictError("Concurrent prescription amendment conflict.") from exc

        for order_idx, item in enumerate(items, start=1):
            self._session.add(
                PrescriptionItem(
                    prescription_id=new_rx.prescription_id,
                    medication_name=item.medication_name,
                    dosage=item.dosage,
                    frequency=item.frequency,
                    duration=item.duration,
                    instructions=item.instructions,
                    display_order=order_idx,
                    hospital_id=hospital_id,
                )
            )

        reason_suffix = f" ({amendment_reason})" if amendment_reason else "."
        self._session.add(
            AuditEvent(
                actor_user_id=user_id,
                event_type="PrescriptionAmended",
                entity_name="Prescription",
                entity_id=str(new_rx.prescription_id),
                event_summary=(
                    f"Doctor amended {orig.prescription_number} with superseding "
                    f"prescription {new_rx.prescription_number}{reason_suffix}"
                )[:500],
                correlation_id=_parse_correlation_uuid(correlation_id),
                hospital_id=hospital_id,
            )
        )
        self._session.add(
            PatientRecordAccessLog(
                patient_id=orig.patient_id,
                actor_user_id=user_id,
                actor_role=RoleName.DOCTOR.value,
                resource_type="Prescription",
                resource_id=str(orig.prescription_id),
                access_action="Update",
                source_ip_address=(source_ip or "unknown")[:45],
                hospital_id=hospital_id,
            )
        )
        self._session.add(
            PatientRecordAccessLog(
                patient_id=orig.patient_id,
                actor_user_id=user_id,
                actor_role=RoleName.DOCTOR.value,
                resource_type="Prescription",
                resource_id=str(new_rx.prescription_id),
                access_action="Create",
                source_ip_address=(source_ip or "unknown")[:45],
                hospital_id=hospital_id,
            )
        )

        try:
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            raise ConflictError("Concurrent prescription amendment conflict.") from exc

        return self._fetch_detail_record(
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
            prescription_id=int(new_rx.prescription_id),
        )

    def withdraw_prescription(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        prescription_id: int,
        withdrawal_reason: str | None,
        source_ip: str,
        correlation_id: str | None,
    ) -> DoctorPrescriptionDetailRecord | None:
        """Mark an Issued prescription Withdrawn while preserving all medicine rows."""
        if not self._has_scoped_doctor(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
        ):
            return None

        rx = self._session.execute(
            select(Prescription)
            .where(
                Prescription.hospital_id == hospital_id,
                Prescription.doctor_id == expected_doctor_id,
                Prescription.prescription_id == prescription_id,
            )
            .with_for_update()
        ).scalar_one_or_none()
        if rx is None:
            return None

        if rx.prescription_status != "Issued":
            raise DomainValidationError(
                f"Cannot withdraw a prescription with status '{rx.prescription_status}'. "
                "Only Issued prescriptions can be withdrawn."
            )

        rx.prescription_status = "Withdrawn"
        reason_suffix = f" ({withdrawal_reason})" if withdrawal_reason else "."

        self._session.add(
            AuditEvent(
                actor_user_id=user_id,
                event_type="PrescriptionWithdrawn",
                entity_name="Prescription",
                entity_id=str(rx.prescription_id),
                event_summary=(
                    f"Doctor withdrew prescription {rx.prescription_number}{reason_suffix}"
                )[:500],
                correlation_id=_parse_correlation_uuid(correlation_id),
                hospital_id=hospital_id,
            )
        )
        self._session.add(
            PatientRecordAccessLog(
                patient_id=rx.patient_id,
                actor_user_id=user_id,
                actor_role=RoleName.DOCTOR.value,
                resource_type="Prescription",
                resource_id=str(rx.prescription_id),
                access_action="Update",
                source_ip_address=(source_ip or "unknown")[:45],
                hospital_id=hospital_id,
            )
        )

        self._session.commit()
        return self._fetch_detail_record(
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
            prescription_id=int(rx.prescription_id),
        )
