"""Service layer enforcing Doctor appointment ownership and status transitions."""

import math
from datetime import date

from app.core.exceptions import AuthorizationError, DomainValidationError, NotFoundError
from app.modules.appointment.repository import (
    AppointmentRepositoryProtocol,
    DoctorAppointmentRecord,
)
from app.modules.appointment.schemas import (
    DoctorAppointmentItem,
    DoctorAppointmentListResponse,
    DoctorAppointmentStatusCounts,
    DoctorAppointmentStatusUpdateRequest,
)
from app.modules.hospital.context import HospitalContext
from app.shared.constants.roles import RoleName


def _to_item(record: DoctorAppointmentRecord) -> DoctorAppointmentItem:
    return DoctorAppointmentItem(
        appointment_id=record.appointment_id,
        slot_id=record.slot_id,
        slot_date=record.start_at.date(),
        start_time=record.start_at.time(),
        end_time=record.end_at.time(),
        start_at=record.start_at,
        end_at=record.end_at,
        doctor_id=record.doctor_id,
        hospital_id=record.hospital_id,
        hospital_name=record.hospital_name,
        department_name=record.department_name,
        patient_id=record.patient_id,
        patient_name=record.patient_name,
        medical_record_number=record.medical_record_number,
        appointment_mode=record.appointment_mode,
        appointment_status=record.appointment_status,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


class DoctorAppointmentService:
    """Business logic for doctor-scoped appointment listing, detail, and status transitions."""

    def __init__(self, repository: AppointmentRepositoryProtocol) -> None:
        self._repository = repository

    def _require_doctor(self, context: HospitalContext) -> int:
        if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
            raise AuthorizationError("Authenticated doctor hospital context is required.")
        return context.doctor_id

    def list_my_appointments(
        self,
        *,
        context: HospitalContext,
        appointment_status: str | None = None,
        appointment_mode: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> DoctorAppointmentListResponse:
        """List doctor-owned appointments within active hospital boundaries."""
        doctor_id = self._require_doctor(context)
        if date_from is not None and date_to is not None and date_to < date_from:
            raise DomainValidationError("End date must be on or after start date.")

        page_record = self._repository.list_doctor_appointments(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            appointment_status=appointment_status,
            appointment_mode=appointment_mode,
            date_from=date_from,
            date_to=date_to,
            search=search,
            page=page,
            page_size=page_size,
        )
        if page_record is None:
            raise NotFoundError("Doctor roster membership was not found in the active hospital.")

        total_pages = (
            max(1, math.ceil(page_record.total / page_size)) if page_record.total > 0 else 1
        )
        return DoctorAppointmentListResponse(
            items=[_to_item(item) for item in page_record.items],
            total=page_record.total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            status_counts=DoctorAppointmentStatusCounts(
                booked=page_record.status_counts.booked,
                completed=page_record.status_counts.completed,
                cancelled=page_record.status_counts.cancelled,
                no_show=page_record.status_counts.no_show,
            ),
        )

    def get_my_appointment_detail(
        self,
        *,
        context: HospitalContext,
        appointment_id: int,
        source_ip: str,
    ) -> DoctorAppointmentItem:
        """Return one doctor-owned appointment and enforce access audit logging."""
        doctor_id = self._require_doctor(context)
        record = self._repository.get_doctor_appointment_detail(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            appointment_id=appointment_id,
            source_ip=source_ip,
        )
        if record is None or record.doctor_id != doctor_id:
            raise NotFoundError(
                f"Appointment {appointment_id} was not found for your schedule in this hospital."
            )
        return _to_item(record)

    def update_my_appointment_status(
        self,
        *,
        context: HospitalContext,
        appointment_id: int,
        payload: DoctorAppointmentStatusUpdateRequest,
        source_ip: str,
        correlation_id: str | None = None,
    ) -> DoctorAppointmentItem:
        """Transition a Booked appointment owned by the doctor with audit & slot-release rules."""
        doctor_id = self._require_doctor(context)
        record = self._repository.update_doctor_appointment_status(
            user_id=context.user_id,
            hospital_id=context.hospital_id,
            expected_doctor_id=doctor_id,
            appointment_id=appointment_id,
            next_status=payload.appointment_status,
            reason=payload.reason,
            source_ip=source_ip,
            correlation_id=correlation_id,
        )
        if record is None or record.doctor_id != doctor_id:
            raise NotFoundError(
                f"Appointment {appointment_id} was not found for your schedule in this hospital."
            )
        return _to_item(record)
