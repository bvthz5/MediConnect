"""Doctor appointment management route group (/api/v1/appointments/*)."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.dependencies import get_correlation_id
from app.modules.appointment.dependencies import get_doctor_appointment_service
from app.modules.appointment.schemas import (
    AppointmentModeValue,
    AppointmentStatusValue,
    DoctorAppointmentItem,
    DoctorAppointmentListResponse,
    DoctorAppointmentStatusUpdateRequest,
)
from app.modules.appointment.service import DoctorAppointmentService
from app.modules.hospital.context import HospitalContext
from app.modules.hospital.dependencies import require_doctor_hospital_context
from app.modules.patient.dependencies import get_source_ip

router = APIRouter(prefix="/appointments", tags=["Appointments"])


@router.get("/me", response_model=DoctorAppointmentListResponse)
def list_my_appointments(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorAppointmentService, Depends(get_doctor_appointment_service)],
    appointment_status: Annotated[AppointmentStatusValue | None, Query()] = None,
    appointment_mode: Annotated[AppointmentModeValue | None, Query()] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> DoctorAppointmentListResponse:
    """List appointments assigned to the authenticated doctor in the active hospital."""
    return service.list_my_appointments(
        context=context,
        appointment_status=appointment_status,
        appointment_mode=appointment_mode,
        date_from=date_from,
        date_to=date_to,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get("/me/{appointment_id}", response_model=DoctorAppointmentItem)
def get_my_appointment_detail(
    appointment_id: int,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorAppointmentService, Depends(get_doctor_appointment_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
) -> DoctorAppointmentItem:
    """Fetch one doctor-owned appointment and record access audit log."""
    return service.get_my_appointment_detail(
        context=context,
        appointment_id=appointment_id,
        source_ip=source_ip,
    )


@router.patch("/me/{appointment_id}/status", response_model=DoctorAppointmentItem)
def update_my_appointment_status(
    appointment_id: int,
    payload: DoctorAppointmentStatusUpdateRequest,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorAppointmentService, Depends(get_doctor_appointment_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DoctorAppointmentItem:
    """Mark a doctor-owned Booked appointment as Completed, Cancelled, or NoShow."""
    return service.update_my_appointment_status(
        context=context,
        appointment_id=appointment_id,
        payload=payload,
        source_ip=source_ip,
        correlation_id=correlation_id,
    )
