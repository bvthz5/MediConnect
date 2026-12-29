"""Doctor availability, working hours, leave, holidays, and slot route group."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.core.dependencies import get_correlation_id
from app.modules.hospital.context import HospitalContext
from app.modules.hospital.dependencies import require_doctor_hospital_context
from app.modules.scheduling.dependencies import get_doctor_scheduling_service
from app.modules.scheduling.schemas import (
    DoctorAvailabilityRequestActionResponse,
    DoctorAvailabilityRequestCreate,
    DoctorAvailabilityRequestItem,
    DoctorAvailabilityRequestListResponse,
    DoctorScheduleResponse,
    DoctorScheduleSlotItem,
    DoctorScheduleWorkingHourItem,
    DoctorSlotCreateRequest,
    DoctorSlotStatusUpdateRequest,
    DoctorWorkingHoursUpdateRequest,
)
from app.modules.scheduling.service import DoctorSchedulingService
from app.shared.constants.statuses import AvailabilityRequestStatus, AvailabilityRequestType

router = APIRouter(prefix="/scheduling", tags=["Scheduling & Slots"])


@router.get("/me", response_model=DoctorScheduleResponse)
def get_my_doctor_schedule(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorSchedulingService, Depends(get_doctor_scheduling_service)],
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
) -> DoctorScheduleResponse:
    """Return working hours, breaks, holidays, leaves, and non-PHI slots for the doctor."""
    return service.get_my_schedule(
        context=context,
        date_from=date_from,
        date_to=date_to,
    )


@router.get("/me/availability-requests", response_model=DoctorAvailabilityRequestListResponse)
def list_my_availability_requests(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorSchedulingService, Depends(get_doctor_scheduling_service)],
    request_status: Annotated[AvailabilityRequestStatus | None, Query()] = None,
    request_type: Annotated[AvailabilityRequestType | None, Query()] = None,
) -> DoctorAvailabilityRequestListResponse:
    """List the authenticated doctor's planned, temporary, and emergency availability requests."""
    return service.list_my_availability_requests(
        context=context,
        request_status=request_status,
        request_type=request_type,
    )


@router.post(
    "/me/availability-requests",
    response_model=DoctorAvailabilityRequestActionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_my_availability_request(
    payload: DoctorAvailabilityRequestCreate,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorSchedulingService, Depends(get_doctor_scheduling_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DoctorAvailabilityRequestActionResponse:
    """Submit a planned unavailability/schedule request or report emergency unavailability."""
    return service.create_my_availability_request(
        context=context,
        payload=payload,
        correlation_id=correlation_id,
    )


@router.patch(
    "/me/availability-requests/{request_id}/withdraw",
    response_model=DoctorAvailabilityRequestItem,
)
def withdraw_my_availability_request(
    request_id: int,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorSchedulingService, Depends(get_doctor_scheduling_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DoctorAvailabilityRequestItem:
    """Withdraw a Pending availability request owned by the authenticated doctor."""
    return service.withdraw_my_availability_request(
        context=context,
        request_id=request_id,
        correlation_id=correlation_id,
    )


@router.put("/me/working-hours", response_model=list[DoctorScheduleWorkingHourItem])
def update_my_working_hours(
    payload: DoctorWorkingHoursUpdateRequest,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorSchedulingService, Depends(get_doctor_scheduling_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> list[DoctorScheduleWorkingHourItem]:
    """Update recurring weekly working hours for the authenticated doctor."""
    return service.update_my_working_hours(
        context=context,
        payload=payload,
        correlation_id=correlation_id,
    )


@router.post(
    "/me/slots",
    response_model=DoctorScheduleSlotItem,
    status_code=status.HTTP_201_CREATED,
)
def create_my_slot(
    payload: DoctorSlotCreateRequest,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorSchedulingService, Depends(get_doctor_scheduling_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DoctorScheduleSlotItem:
    """Create an individual appointment slot with overlap and conflict checks."""
    return service.create_my_slot(
        context=context,
        payload=payload,
        correlation_id=correlation_id,
    )


@router.patch("/me/slots/{slot_id}", response_model=DoctorScheduleSlotItem)
def update_my_slot_status(
    slot_id: int,
    payload: DoctorSlotStatusUpdateRequest,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    service: Annotated[DoctorSchedulingService, Depends(get_doctor_scheduling_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DoctorScheduleSlotItem:
    """Toggle an individual unbooked slot between Available and Blocked."""
    return service.update_my_slot_status(
        context=context,
        slot_id=slot_id,
        payload=payload,
        correlation_id=correlation_id,
    )
