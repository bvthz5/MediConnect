"""HospitalAdmin-scoped operational FastAPI routes mounted under /api/v1/hospital/*."""

from __future__ import annotations

import time
import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import get_correlation_id
from app.core.exceptions import DomainValidationError, NotFoundError
from app.database.session import get_db_session
from app.integrations.email import EntraB2BInvitationProvider
from app.modules.audit.models import AuditEvent
from app.modules.documents.storage import DocumentStorageService, ValidatedUpload, sanitize_filename
from app.modules.hospital.context import HospitalContext
from app.modules.hospital.dependencies import require_hospital_admin_context
from app.modules.hospital.models import Hospital, HospitalConfiguration
from app.modules.hospital.operations_schemas import (
    DoctorLeaveCreateRequest,
    HospitalAppointmentDetailResponse,
    HospitalAppointmentListResponse,
    HospitalAppointmentRescheduleRequest,
    HospitalAppointmentStatusUpdateRequest,
    HospitalAvailabilityRequestImpactResponse,
    HospitalAvailabilityRequestListResponse,
    HospitalAvailabilityRequestReviewRequest,
    HospitalAvailabilityRequestReviewResponse,
    HospitalDoctorCreateRequest,
    HospitalDoctorDepartmentsRequest,
    HospitalDoctorDetailResponse,
    HospitalDoctorLeaveItem,
    HospitalDoctorListResponse,
    HospitalDoctorSpecializationsRequest,
    HospitalDoctorStatusRequest,
    HospitalDoctorSummary,
    HospitalDoctorUpdateRequest,
    HospitalDoctorWorkingHourItem,
    HospitalHolidayCreateRequest,
    HospitalHolidayItem,
    HospitalNameChangeRequestCreate,
    HospitalNameChangeRequestItem,
    HospitalNameChangeRequestListResponse,
    HospitalNotificationsResponse,
    HospitalOperationsOverviewResponse,
    HospitalPatientDetailResponse,
    HospitalPatientListResponse,
    HospitalPatientUpdateRequest,
    HospitalPreferencesResponse,
    HospitalPreferencesUpdateRequest,
    HospitalProfileResponse,
    HospitalProfileUpdateRequest,
    HospitalReportsResponse,
    HospitalRescheduleSlotListResponse,
    HospitalScheduleBundleResponse,
    HospitalStaffInviteRequest,
    HospitalStaffInviteResponse,
    HospitalStaffListResponse,
    HospitalStaffMemberItem,
    HospitalWaitingListCreateRequest,
    HospitalWaitingListItem,
    HospitalWaitingListPromoteRequest,
    HospitalWaitingListResponse,
    HospitalWaitingListUpdateRequest,
    SlotGenerateRequest,
    SlotGenerateResponse,
    WorkingHourCreateRequest,
    WorkingHourUpdateRequest,
)
from app.modules.hospital.operations_service import HospitalOperationsService
from app.modules.hospital.registry import (
    KEY_PROFILE_IMAGE_BLOB_KEY,
    KEY_PROFILE_IMAGE_CONTENT_TYPE,
    KEY_PROFILE_LOGO_URL,
)
from app.modules.platform.router import get_invitation_provider

router = APIRouter(tags=["Hospital Operations"])


def get_hospital_operations_service(
    session: Annotated[Session, Depends(get_db_session)],
    invitation_provider: Annotated[
        EntraB2BInvitationProvider, Depends(get_invitation_provider)
    ],
) -> HospitalOperationsService:
    return HospitalOperationsService(session, invitation_provider=invitation_provider)


# ---------------------------------------------------------------------------
# Overview & Notifications
# ---------------------------------------------------------------------------


@router.get("/overview", response_model=HospitalOperationsOverviewResponse)
def get_hospital_operations_overview(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
) -> HospitalOperationsOverviewResponse:
    return service.get_operations_overview(context)


@router.get("/notifications", response_model=HospitalNotificationsResponse)
def get_hospital_notifications(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
) -> HospitalNotificationsResponse:
    return service.get_notifications(context)


# ---------------------------------------------------------------------------
# Doctors
# ---------------------------------------------------------------------------


@router.get("/doctors", response_model=HospitalDoctorListResponse)
def list_hospital_doctors(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    search: Annotated[str | None, Query(max_length=100)] = None,
    doctor_status: Annotated[str | None, Query(max_length=20)] = None,
    department_id: Annotated[int | None, Query(ge=1)] = None,
    specialization_id: Annotated[int | None, Query(ge=1)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> HospitalDoctorListResponse:
    return service.list_doctors(
        context,
        search=search,
        doctor_status=doctor_status,
        department_id=department_id,
        specialization_id=specialization_id,
        page=page,
        page_size=page_size,
    )


@router.get("/doctors/{doctor_id}", response_model=HospitalDoctorDetailResponse)
def get_hospital_doctor_detail(
    doctor_id: int,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
) -> HospitalDoctorDetailResponse:
    return service.get_doctor_detail(context, doctor_id)


@router.post(
    "/doctors",
    response_model=HospitalDoctorSummary,
    status_code=status.HTTP_201_CREATED,
)
def create_hospital_doctor(
    payload: HospitalDoctorCreateRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalDoctorSummary:
    return service.create_doctor(context, payload, correlation_id)


@router.patch("/doctors/{doctor_id}", response_model=HospitalDoctorSummary)
def update_hospital_doctor(
    doctor_id: int,
    payload: HospitalDoctorUpdateRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalDoctorSummary:
    return service.update_doctor(context, doctor_id, payload, correlation_id)


@router.post("/doctors/{doctor_id}/status", response_model=HospitalDoctorSummary)
def set_hospital_doctor_status(
    doctor_id: int,
    payload: HospitalDoctorStatusRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalDoctorSummary:
    return service.set_doctor_status(context, doctor_id, payload.doctor_status, correlation_id)


@router.post("/doctors/{doctor_id}/invitation/revoke", response_model=HospitalDoctorSummary)
def revoke_hospital_doctor_invitation(
    doctor_id: int,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalDoctorSummary:
    return service.revoke_doctor_invitation(context, doctor_id, correlation_id)


@router.put("/doctors/{doctor_id}/departments", response_model=HospitalDoctorSummary)
def replace_hospital_doctor_departments(
    doctor_id: int,
    payload: HospitalDoctorDepartmentsRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalDoctorSummary:
    return service.replace_doctor_departments(
        context, doctor_id, payload.department_ids, correlation_id
    )


@router.put("/doctors/{doctor_id}/specializations", response_model=HospitalDoctorSummary)
def replace_hospital_doctor_specializations(
    doctor_id: int,
    payload: HospitalDoctorSpecializationsRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalDoctorSummary:
    return service.replace_doctor_specializations(
        context, doctor_id, payload.specialization_ids, correlation_id
    )


# ---------------------------------------------------------------------------
# Staff & Access
# ---------------------------------------------------------------------------


@router.get("/staff", response_model=HospitalStaffListResponse)
def list_hospital_staff(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    search: Annotated[str | None, Query(max_length=100)] = None,
    role_name: Annotated[str | None, Query(max_length=40)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> HospitalStaffListResponse:
    return service.list_staff(
        context,
        search=search,
        role_name=role_name,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/staff/invitations",
    response_model=HospitalStaffInviteResponse,
    status_code=status.HTTP_201_CREATED,
)
def invite_hospital_staff(
    payload: HospitalStaffInviteRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalStaffInviteResponse:
    return service.invite_staff(context, payload, correlation_id)


@router.post(
    "/staff/{membership_id}/resend-invitation",
    response_model=HospitalStaffInviteResponse,
)
def resend_hospital_staff_invitation(
    membership_id: int,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalStaffInviteResponse:
    return service.resend_staff_invitation(context, membership_id, correlation_id)


@router.post("/staff/{membership_id}/activate", response_model=HospitalStaffMemberItem)
def activate_hospital_staff(
    membership_id: int,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalStaffMemberItem:
    return service.set_staff_membership_action(context, membership_id, "activate", correlation_id)


@router.post("/staff/{membership_id}/suspend", response_model=HospitalStaffMemberItem)
def suspend_hospital_staff(
    membership_id: int,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalStaffMemberItem:
    return service.set_staff_membership_action(context, membership_id, "suspend", correlation_id)


@router.post("/staff/{membership_id}/revoke", response_model=HospitalStaffMemberItem)
def revoke_hospital_staff(
    membership_id: int,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalStaffMemberItem:
    return service.set_staff_membership_action(context, membership_id, "revoke", correlation_id)


# ---------------------------------------------------------------------------
# Doctor Schedules
# ---------------------------------------------------------------------------


@router.get("/schedules", response_model=HospitalScheduleBundleResponse)
def get_hospital_schedules(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    doctor_id: Annotated[int | None, Query(ge=1)] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
) -> HospitalScheduleBundleResponse:
    return service.get_schedule_bundle(
        context, doctor_id=doctor_id, date_from=date_from, date_to=date_to
    )


@router.post(
    "/schedules/working-hours",
    response_model=HospitalDoctorWorkingHourItem,
    status_code=status.HTTP_201_CREATED,
)
def create_hospital_working_hour(
    payload: WorkingHourCreateRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalDoctorWorkingHourItem:
    return service.create_working_hour(context, payload, correlation_id)


@router.patch(
    "/schedules/working-hours/{working_hour_id}",
    response_model=HospitalDoctorWorkingHourItem,
)
def update_hospital_working_hour(
    working_hour_id: int,
    payload: WorkingHourUpdateRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalDoctorWorkingHourItem:
    return service.update_working_hour(context, working_hour_id, payload, correlation_id)


@router.delete(
    "/schedules/working-hours/{working_hour_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_hospital_working_hour(
    working_hour_id: int,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> Response:
    service.delete_working_hour(context, working_hour_id, correlation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/schedules/leaves",
    response_model=HospitalDoctorLeaveItem,
    status_code=status.HTTP_201_CREATED,
)
def create_hospital_doctor_leave(
    payload: DoctorLeaveCreateRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalDoctorLeaveItem:
    return service.create_leave(context, payload, correlation_id)


@router.delete("/schedules/leaves/{leave_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_hospital_doctor_leave(
    leave_id: int,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> Response:
    service.delete_leave(context, leave_id, correlation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/schedules/holidays",
    response_model=HospitalHolidayItem,
    status_code=status.HTTP_201_CREATED,
)
def create_hospital_holiday(
    payload: HospitalHolidayCreateRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalHolidayItem:
    return service.create_holiday(context, payload, correlation_id)


@router.delete("/schedules/holidays/{holiday_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_hospital_holiday(
    holiday_id: int,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> Response:
    service.delete_holiday(context, holiday_id, correlation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/schedules/slots/generate",
    response_model=SlotGenerateResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_hospital_slots(
    payload: SlotGenerateRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> SlotGenerateResponse:
    return service.generate_slots(context, payload, correlation_id)


@router.get(
    "/schedules/availability-requests",
    response_model=HospitalAvailabilityRequestListResponse,
)
def list_hospital_availability_requests(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    request_status: Annotated[str | None, Query(max_length=30)] = None,
    request_type: Annotated[str | None, Query(max_length=30)] = None,
    doctor_id: Annotated[int | None, Query(ge=1)] = None,
) -> HospitalAvailabilityRequestListResponse:
    return service.list_availability_requests(
        context,
        request_status=request_status,
        request_type=request_type,
        doctor_id=doctor_id,
    )


@router.get(
    "/schedules/availability-requests/{request_id}/impact",
    response_model=HospitalAvailabilityRequestImpactResponse,
)
def get_hospital_availability_request_impact(
    request_id: int,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
) -> HospitalAvailabilityRequestImpactResponse:
    return service.get_availability_request_impact(context, request_id)


@router.patch(
    "/schedules/availability-requests/{request_id}/review",
    response_model=HospitalAvailabilityRequestReviewResponse,
)
def review_hospital_availability_request(
    request_id: int,
    payload: HospitalAvailabilityRequestReviewRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalAvailabilityRequestReviewResponse:
    return service.review_availability_request(context, request_id, payload, correlation_id)


# ---------------------------------------------------------------------------
# Appointments
# ---------------------------------------------------------------------------


@router.get("/appointments", response_model=HospitalAppointmentListResponse)
def list_hospital_appointments(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    search: Annotated[str | None, Query(max_length=100)] = None,
    appointment_status: Annotated[str | None, Query(max_length=20)] = None,
    appointment_mode: Annotated[str | None, Query(max_length=20)] = None,
    doctor_id: Annotated[int | None, Query(ge=1)] = None,
    department_id: Annotated[int | None, Query(ge=1)] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> HospitalAppointmentListResponse:
    return service.list_appointments(
        context,
        search=search,
        appointment_status=appointment_status,
        appointment_mode=appointment_mode,
        doctor_id=doctor_id,
        department_id=department_id,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )


@router.get("/appointments/available-slots", response_model=HospitalRescheduleSlotListResponse)
def list_available_reschedule_slots(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    doctor_id: Annotated[int | None, Query(ge=1)] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
) -> HospitalRescheduleSlotListResponse:
    return service.list_available_slots_for_reschedule(
        context, doctor_id=doctor_id, date_from=date_from, date_to=date_to
    )


@router.get("/appointments/{appointment_id}", response_model=HospitalAppointmentDetailResponse)
def get_hospital_appointment_detail(
    appointment_id: int,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
) -> HospitalAppointmentDetailResponse:
    return service.get_appointment_detail(context, appointment_id)


@router.post(
    "/appointments/{appointment_id}/reschedule",
    response_model=HospitalAppointmentDetailResponse,
)
def reschedule_hospital_appointment(
    appointment_id: int,
    payload: HospitalAppointmentRescheduleRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalAppointmentDetailResponse:
    return service.reschedule_appointment(context, appointment_id, payload, correlation_id)


@router.patch(
    "/appointments/{appointment_id}/status",
    response_model=HospitalAppointmentDetailResponse,
)
def update_hospital_appointment_status(
    appointment_id: int,
    payload: HospitalAppointmentStatusUpdateRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalAppointmentDetailResponse:
    return service.update_appointment_status(context, appointment_id, payload, correlation_id)


# ---------------------------------------------------------------------------
# Patients (Hospital-scoped enrollment directory; PHI redacted)
# ---------------------------------------------------------------------------


@router.get("/patients", response_model=HospitalPatientListResponse)
def list_hospital_patients(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    search: Annotated[str | None, Query(max_length=100)] = None,
    is_active: Annotated[bool | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> HospitalPatientListResponse:
    return service.list_patients(
        context,
        search=search,
        is_active=is_active,
        page=page,
        page_size=page_size,
    )


@router.get("/patients/{patient_id}", response_model=HospitalPatientDetailResponse)
def get_hospital_patient_detail(
    patient_id: int,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
) -> HospitalPatientDetailResponse:
    return service.get_patient_detail(context, patient_id)


@router.patch("/patients/{patient_id}", response_model=HospitalPatientDetailResponse)
def update_hospital_patient_enrollment(
    patient_id: int,
    payload: HospitalPatientUpdateRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalPatientDetailResponse:
    return service.update_patient_enrollment(context, patient_id, payload, correlation_id)


# ---------------------------------------------------------------------------
# Reports & Analytics
# ---------------------------------------------------------------------------


@router.get("/reports", response_model=HospitalReportsResponse)
def get_hospital_reports(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    days: Annotated[int, Query(ge=7, le=365)] = 30,
) -> HospitalReportsResponse:
    return service.get_reports(context, days=days)


# ---------------------------------------------------------------------------
# Waiting List
# ---------------------------------------------------------------------------


@router.get("/waiting-list", response_model=HospitalWaitingListResponse)
def list_hospital_waiting_list(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    entry_status: Annotated[str | None, Query(max_length=20)] = None,
    doctor_id: Annotated[int | None, Query(ge=1)] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> HospitalWaitingListResponse:
    return service.list_waiting_list(
        context,
        entry_status=entry_status,
        doctor_id=doctor_id,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/waiting-list",
    response_model=HospitalWaitingListItem,
    status_code=status.HTTP_201_CREATED,
)
def create_hospital_waiting_list_entry(
    payload: HospitalWaitingListCreateRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalWaitingListItem:
    return service.create_waiting_list_entry(context, payload, correlation_id)


@router.patch("/waiting-list/{waiting_list_id}", response_model=HospitalWaitingListItem)
def update_hospital_waiting_list_entry(
    waiting_list_id: int,
    payload: HospitalWaitingListUpdateRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalWaitingListItem:
    return service.update_waiting_list_entry(context, waiting_list_id, payload, correlation_id)


@router.post(
    "/waiting-list/{waiting_list_id}/promote",
    response_model=HospitalAppointmentDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def promote_hospital_waiting_list_entry(
    waiting_list_id: int,
    payload: HospitalWaitingListPromoteRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalAppointmentDetailResponse:
    return service.promote_waiting_list_entry(context, waiting_list_id, payload, correlation_id)


# ---------------------------------------------------------------------------
# Hospital Profile & Location + Extended Preferences
# ---------------------------------------------------------------------------


@router.get("/profile", response_model=HospitalProfileResponse)
def get_hospital_profile(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
) -> HospitalProfileResponse:
    return service.get_hospital_profile(context)


@router.put("/profile", response_model=HospitalProfileResponse)
def update_hospital_profile(
    payload: HospitalProfileUpdateRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalProfileResponse:
    return service.update_hospital_profile(context, payload, correlation_id)


_MAX_HOSPITAL_IMAGE_BYTES = 2 * 1024 * 1024
_ALLOWED_HOSPITAL_IMAGE_TYPES = frozenset({"image/png", "image/jpeg", "image/webp"})


def _upsert_hospital_cfg(db: Session, *, hospital_id: int, key: str, value: str | None) -> None:
    row = db.execute(
        select(HospitalConfiguration).where(
            HospitalConfiguration.hospital_id == hospital_id,
            HospitalConfiguration.config_key == key,
        )
    ).scalar_one_or_none()
    if value is None:
        if row is not None:
            db.delete(row)
        return
    if row is None:
        db.add(
            HospitalConfiguration(
                hospital_id=hospital_id,
                config_key=key,
                config_value=value,
            )
        )
    else:
        row.config_value = value


@router.post("/profile/image", response_model=HospitalProfileResponse)
async def upload_hospital_profile_image(
    file: Annotated[UploadFile, File(...)],
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    db: Annotated[Session, Depends(get_db_session)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalProfileResponse:
    """Upload and persist a hospital image/logo (PNG, JPEG, WebP up to 2 MB) by HospitalAdmin."""
    data = await file.read()
    if not data:
        raise DomainValidationError("Uploaded hospital image cannot be empty.")
    if len(data) > _MAX_HOSPITAL_IMAGE_BYTES:
        raise DomainValidationError("Hospital image must be 2 MB or smaller.")

    ct = (file.content_type or "").split(";")[0].strip().lower()
    if ct not in _ALLOWED_HOSPITAL_IMAGE_TYPES:
        raise DomainValidationError("Hospital image must be a PNG, JPEG, or WebP image.")

    safe_name = sanitize_filename(file.filename or "hospital.png")
    blob_key = DocumentStorageService().save_document(
        hospital_id=context.hospital_id,
        patient_id=0,
        upload=ValidatedUpload(
            safe_filename=f"hospital_image_{safe_name}",
            content_type=ct,
            data=data,
        ),
    )
    public_url = f"/api/v1/hospital/public/{context.hospital_id}/image?v={int(time.time())}"
    _upsert_hospital_cfg(
        db,
        hospital_id=context.hospital_id,
        key=KEY_PROFILE_IMAGE_BLOB_KEY,
        value=blob_key,
    )
    _upsert_hospital_cfg(
        db,
        hospital_id=context.hospital_id,
        key=KEY_PROFILE_IMAGE_CONTENT_TYPE,
        value=ct,
    )
    _upsert_hospital_cfg(
        db,
        hospital_id=context.hospital_id,
        key=KEY_PROFILE_LOGO_URL,
        value=public_url,
    )
    try:
        corr_uuid = uuid.UUID(correlation_id) if correlation_id else None
    except ValueError:
        corr_uuid = None
    db.add(
        AuditEvent(
            actor_user_id=context.user_id,
            hospital_id=context.hospital_id,
            event_type="HospitalProfileImageUpdated",
            entity_name="Hospital",
            entity_id=str(context.hospital_id),
            event_summary="HospitalAdmin uploaded hospital facility image.",
            correlation_id=corr_uuid,
        )
    )
    db.commit()
    return service.get_hospital_profile(context)


@router.delete("/profile/image", response_model=HospitalProfileResponse)
def delete_hospital_profile_image(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    db: Annotated[Session, Depends(get_db_session)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalProfileResponse:
    """Remove the uploaded hospital facility image."""
    _upsert_hospital_cfg(
        db,
        hospital_id=context.hospital_id,
        key=KEY_PROFILE_IMAGE_BLOB_KEY,
        value=None,
    )
    _upsert_hospital_cfg(
        db,
        hospital_id=context.hospital_id,
        key=KEY_PROFILE_IMAGE_CONTENT_TYPE,
        value=None,
    )
    logo_row = db.execute(
        select(HospitalConfiguration).where(
            HospitalConfiguration.hospital_id == context.hospital_id,
            HospitalConfiguration.config_key == KEY_PROFILE_LOGO_URL,
        )
    ).scalar_one_or_none()
    if logo_row is not None and logo_row.config_value.startswith("/api/v1/hospital/public/"):
        db.delete(logo_row)
    try:
        corr_uuid = uuid.UUID(correlation_id) if correlation_id else None
    except ValueError:
        corr_uuid = None
    db.add(
        AuditEvent(
            actor_user_id=context.user_id,
            hospital_id=context.hospital_id,
            event_type="HospitalProfileImageDeleted",
            entity_name="Hospital",
            entity_id=str(context.hospital_id),
            event_summary="HospitalAdmin removed hospital facility image.",
            correlation_id=corr_uuid,
        )
    )
    db.commit()
    return service.get_hospital_profile(context)


@router.get("/public/{hospital_id}/image")
def get_public_hospital_image(
    hospital_id: int,
    db: Annotated[Session, Depends(get_db_session)],
) -> Response:
    """Serve an active participating hospital's uploaded facility image."""
    hosp = db.execute(
        select(Hospital).where(
            Hospital.hospital_id == hospital_id,
            Hospital.hospital_status == "Active",
        )
    ).scalar_one_or_none()
    if hosp is None:
        raise NotFoundError("Hospital image was not found.")

    rows = db.execute(
        select(HospitalConfiguration).where(
            HospitalConfiguration.hospital_id == hospital_id,
            HospitalConfiguration.config_key.in_(
                (KEY_PROFILE_IMAGE_BLOB_KEY, KEY_PROFILE_IMAGE_CONTENT_TYPE)
            ),
        )
    ).scalars()
    cfg_map = {r.config_key: r.config_value for r in rows}
    blob_key = cfg_map.get(KEY_PROFILE_IMAGE_BLOB_KEY)
    if not blob_key:
        raise NotFoundError("Hospital image has not been uploaded.")

    data = DocumentStorageService().load_document(blob_object_key=blob_key)
    return Response(
        content=data,
        media_type=cfg_map.get(KEY_PROFILE_IMAGE_CONTENT_TYPE) or "image/png",
        headers={"Cache-Control": "public, max-age=300"},
    )


@router.get("/configuration/preferences", response_model=HospitalPreferencesResponse)
def get_hospital_preferences(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
) -> HospitalPreferencesResponse:
    return service.get_hospital_preferences(context)


@router.put("/configuration/preferences", response_model=HospitalPreferencesResponse)
def update_hospital_preferences(
    payload: HospitalPreferencesUpdateRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalPreferencesResponse:
    return service.update_hospital_preferences(context, payload, correlation_id)


# ---------------------------------------------------------------------------
# Hospital Name Change Requests (HospitalAdmin submission & cancellation)
# ---------------------------------------------------------------------------


@router.get("/name-change-requests", response_model=HospitalNameChangeRequestListResponse)
def list_hospital_name_change_requests(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
) -> HospitalNameChangeRequestListResponse:
    return service.list_name_change_requests(context)


@router.post(
    "/name-change-requests",
    response_model=HospitalNameChangeRequestItem,
    status_code=status.HTTP_201_CREATED,
)
def create_hospital_name_change_request(
    payload: HospitalNameChangeRequestCreate,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalNameChangeRequestItem:
    return service.create_name_change_request(context, payload, correlation_id)


@router.post(
    "/name-change-requests/{request_id}/cancel",
    response_model=HospitalNameChangeRequestItem,
)
def cancel_hospital_name_change_request(
    request_id: int,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[HospitalOperationsService, Depends(get_hospital_operations_service)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> HospitalNameChangeRequestItem:
    return service.cancel_name_change_request(context, request_id, correlation_id)
