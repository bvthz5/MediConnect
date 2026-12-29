"""Repository port and SQLAlchemy 2.x implementation for Doctor Appointments."""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Protocol

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

import app.database.models  # noqa: F401
from app.core.exceptions import ConflictError, DomainValidationError
from app.modules.appointment.models import Appointment
from app.modules.audit.models import AuditEvent, PatientRecordAccessLog
from app.modules.doctor.models import Doctor, DoctorDepartment
from app.modules.hospital.models import (
    Department,
    Hospital,
    HospitalDoctor,
    HospitalPatient,
)
from app.modules.patient.models import Patient
from app.modules.scheduling.availability_helpers import (
    release_or_block_slot_after_appointment_release,
)
from app.modules.scheduling.models import AppointmentSlot
from app.shared.constants.roles import RoleName


@dataclass(frozen=True, slots=True)
class DoctorAppointmentRecord:
    """Doctor-owned appointment projection without patient Phone or NationalID."""

    appointment_id: int
    slot_id: int
    start_at: datetime
    end_at: datetime
    doctor_id: int
    hospital_id: int
    hospital_name: str
    department_name: str | None
    patient_id: int
    patient_name: str
    medical_record_number: str | None
    appointment_mode: str
    appointment_status: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class DoctorAppointmentStatusCountsRecord:
    """Aggregate status totals for the doctor in the active hospital."""

    booked: int
    completed: int
    cancelled: int
    no_show: int


@dataclass(frozen=True, slots=True)
class DoctorAppointmentPageRecord:
    """Paginated query result."""

    items: list[DoctorAppointmentRecord]
    total: int
    status_counts: DoctorAppointmentStatusCountsRecord


class AppointmentRepositoryProtocol(Protocol):
    """Port for Doctor appointment queries and status transitions."""

    def list_doctor_appointments(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        appointment_status: str | None,
        appointment_mode: str | None,
        date_from: date | None,
        date_to: date | None,
        search: str | None,
        page: int,
        page_size: int,
    ) -> DoctorAppointmentPageRecord | None: ...

    def get_doctor_appointment_detail(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        appointment_id: int,
        source_ip: str,
    ) -> DoctorAppointmentRecord | None: ...

    def update_doctor_appointment_status(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        appointment_id: int,
        next_status: str,
        reason: str | None,
        source_ip: str,
        correlation_id: str | None,
    ) -> DoctorAppointmentRecord | None: ...


def _parse_correlation_uuid(correlation_id: str | None) -> uuid.UUID | None:
    if not correlation_id:
        return None
    try:
        return uuid.UUID(correlation_id)
    except ValueError:
        return None


def _to_record(
    *,
    appt: Appointment,
    slot: AppointmentSlot,
    hospital: Hospital,
    patient: Patient,
    hp: HospitalPatient | None,
    department_name: str | None,
) -> DoctorAppointmentRecord:
    return DoctorAppointmentRecord(
        appointment_id=appt.appointment_id,
        slot_id=slot.slot_id,
        start_at=slot.start_at,
        end_at=slot.end_at,
        doctor_id=appt.doctor_id,
        hospital_id=appt.hospital_id,
        hospital_name=hospital.hospital_name,
        department_name=department_name,
        patient_id=patient.patient_id,
        patient_name=f"{patient.first_name} {patient.last_name}".strip(),
        medical_record_number=hp.medical_record_number if hp else None,
        appointment_mode=appt.appointment_mode,
        appointment_status=appt.appointment_status,
        created_at=appt.created_at,
        updated_at=appt.updated_at,
    )


class SqlAppointmentRepository:
    """SQLAlchemy 2.x repository strictly isolating appointments per doctor and hospital."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _has_scoped_doctor(
        self, *, user_id: int, hospital_id: int, expected_doctor_id: int
    ) -> bool:
        doc_id = self._session.execute(
            select(Doctor.doctor_id)
            .join(HospitalDoctor, HospitalDoctor.doctor_id == Doctor.doctor_id)
            .where(
                Doctor.user_id == user_id,
                Doctor.doctor_id == expected_doctor_id,
                HospitalDoctor.hospital_id == hospital_id,
            )
        ).scalar_one_or_none()
        return doc_id is not None

    def _get_department_name(self, *, hospital_id: int, doctor_id: int) -> str | None:
        dept = self._session.execute(
            select(Department.department_name)
            .join(DoctorDepartment, DoctorDepartment.department_id == Department.department_id)
            .where(
                DoctorDepartment.hospital_id == hospital_id,
                DoctorDepartment.doctor_id == doctor_id,
                Department.hospital_id == hospital_id,
            )
            .order_by(Department.department_name.asc())
            .limit(1)
        ).scalar_one_or_none()
        return str(dept) if dept is not None else None

    def _fetch_detail_record(
        self, *, hospital_id: int, doctor_id: int, appointment_id: int
    ) -> DoctorAppointmentRecord | None:
        row = self._session.execute(
            select(Appointment, AppointmentSlot, Hospital, Patient, HospitalPatient)
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .join(Hospital, Hospital.hospital_id == Appointment.hospital_id)
            .join(Patient, Patient.patient_id == Appointment.patient_id)
            .outerjoin(
                HospitalPatient,
                (HospitalPatient.patient_id == Patient.patient_id)
                & (HospitalPatient.hospital_id == hospital_id),
            )
            .where(
                Appointment.hospital_id == hospital_id,
                Appointment.doctor_id == doctor_id,
                Appointment.appointment_id == appointment_id,
            )
        ).one_or_none()
        if row is None:
            return None

        appt, slot, hospital, patient, hp = row
        dept_name = self._get_department_name(hospital_id=hospital_id, doctor_id=doctor_id)
        return _to_record(
            appt=appt,
            slot=slot,
            hospital=hospital,
            patient=patient,
            hp=hp,
            department_name=dept_name,
        )

    def list_doctor_appointments(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        appointment_status: str | None,
        appointment_mode: str | None,
        date_from: date | None,
        date_to: date | None,
        search: str | None,
        page: int,
        page_size: int,
    ) -> DoctorAppointmentPageRecord | None:
        """List appointments belonging strictly to the authenticated doctor in active hospital."""
        if not self._has_scoped_doctor(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
        ):
            return None

        filters: list[ColumnElement[bool]] = [
            Appointment.hospital_id == hospital_id,
            Appointment.doctor_id == expected_doctor_id,
        ]
        if appointment_status:
            filters.append(Appointment.appointment_status == appointment_status)
        if appointment_mode:
            filters.append(Appointment.appointment_mode == appointment_mode)
        if date_from is not None:
            filters.append(AppointmentSlot.start_at >= datetime.combine(date_from, time.min))
        if date_to is not None:
            filters.append(
                AppointmentSlot.start_at < datetime.combine(date_to + timedelta(days=1), time.min)
            )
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
                select(func.count(Appointment.appointment_id))
                .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
                .join(Patient, Patient.patient_id == Appointment.patient_id)
                .outerjoin(
                    HospitalPatient,
                    (HospitalPatient.patient_id == Patient.patient_id)
                    & (HospitalPatient.hospital_id == hospital_id),
                )
                .where(*filters)
            ).scalar_one()
        )

        rows = self._session.execute(
            select(Appointment, AppointmentSlot, Hospital, Patient, HospitalPatient)
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .join(Hospital, Hospital.hospital_id == Appointment.hospital_id)
            .join(Patient, Patient.patient_id == Appointment.patient_id)
            .outerjoin(
                HospitalPatient,
                (HospitalPatient.patient_id == Patient.patient_id)
                & (HospitalPatient.hospital_id == hospital_id),
            )
            .where(*filters)
            .order_by(AppointmentSlot.start_at.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()

        count_rows = self._session.execute(
            select(Appointment.appointment_status, func.count(Appointment.appointment_id))
            .where(
                Appointment.hospital_id == hospital_id,
                Appointment.doctor_id == expected_doctor_id,
            )
            .group_by(Appointment.appointment_status)
        ).all()
        counts_map = {str(status_val): int(cnt) for status_val, cnt in count_rows}

        dept_name = self._get_department_name(
            hospital_id=hospital_id, doctor_id=expected_doctor_id
        )
        items = [
            _to_record(
                appt=appt,
                slot=slot,
                hospital=hospital,
                patient=patient,
                hp=hp,
                department_name=dept_name,
            )
            for appt, slot, hospital, patient, hp in rows
        ]

        return DoctorAppointmentPageRecord(
            items=items,
            total=total,
            status_counts=DoctorAppointmentStatusCountsRecord(
                booked=counts_map.get("Booked", 0),
                completed=counts_map.get("Completed", 0),
                cancelled=counts_map.get("Cancelled", 0),
                no_show=counts_map.get("NoShow", 0),
            ),
        )

    def get_doctor_appointment_detail(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        appointment_id: int,
        source_ip: str,
    ) -> DoctorAppointmentRecord | None:
        """Fetch one doctor-owned appointment and record a PatientRecordAccessLog entry."""
        if not self._has_scoped_doctor(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
        ):
            return None

        record = self._fetch_detail_record(
            hospital_id=hospital_id,
            doctor_id=expected_doctor_id,
            appointment_id=appointment_id,
        )
        if record is None:
            return None

        self._session.add(
            PatientRecordAccessLog(
                patient_id=record.patient_id,
                actor_user_id=user_id,
                actor_role=RoleName.DOCTOR.value,
                resource_type="Appointment",
                resource_id=str(record.appointment_id),
                access_action="View",
                source_ip_address=(source_ip or "unknown")[:45],
                hospital_id=hospital_id,
            )
        )
        self._session.commit()
        return record

    def update_doctor_appointment_status(
        self,
        *,
        user_id: int,
        hospital_id: int,
        expected_doctor_id: int,
        appointment_id: int,
        next_status: str,
        reason: str | None,
        source_ip: str,
        correlation_id: str | None,
    ) -> DoctorAppointmentRecord | None:
        """Transition a Booked appointment owned by the doctor and release slot if Cancelled."""
        if not self._has_scoped_doctor(
            user_id=user_id,
            hospital_id=hospital_id,
            expected_doctor_id=expected_doctor_id,
        ):
            return None

        row = self._session.execute(
            select(Appointment, AppointmentSlot)
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .where(
                Appointment.hospital_id == hospital_id,
                Appointment.doctor_id == expected_doctor_id,
                Appointment.appointment_id == appointment_id,
            )
            .with_for_update()
        ).one_or_none()
        if row is None:
            return None

        appt, slot = row
        prev_status = appt.appointment_status
        if prev_status != "Booked":
            raise DomainValidationError(
                f"Cannot change appointment status from '{prev_status}' to '{next_status}'. "
                "Only Booked appointments can be updated."
            )

        appt.appointment_status = next_status
        appt.updated_at = datetime.now(UTC)
        if next_status == "Cancelled":
            release_or_block_slot_after_appointment_release(
                self._session,
                hospital_id=hospital_id,
                slot=slot,
            )

        self._session.add(
            AuditEvent(
                actor_user_id=user_id,
                event_type="DoctorAppointmentStatusUpdated",
                entity_name="Appointment",
                entity_id=str(appointment_id),
                event_summary=(
                    f"Doctor updated appointment #{appointment_id} from '{prev_status}' to "
                    f"'{next_status}'" + (f" ({reason})" if reason else ".")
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
                resource_type="Appointment",
                resource_id=str(appointment_id),
                access_action="Update",
                source_ip_address=(source_ip or "unknown")[:45],
                hospital_id=hospital_id,
            )
        )

        try:
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            raise ConflictError("Appointment slot state conflict.") from exc

        return self._fetch_detail_record(
            hospital_id=hospital_id,
            doctor_id=expected_doctor_id,
            appointment_id=appointment_id,
        )
