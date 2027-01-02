"""Patient Profile, Onboarding, Dashboard, Notifications & Consent routes (/api/v1/patients/*)."""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response, status

from app.core.dependencies import get_correlation_id
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.patient.ai_schemas import (
    PatientAiChatRequest,
    PatientAiChatResponse,
    PatientAiHealthBriefResponse,
)
from app.modules.patient.ai_service import PatientAiService
from app.modules.patient.appointments_schemas import (
    PatientAppointmentItem,
    PatientAppointmentListResponse,
    PatientAvailableSlotsResponse,
    PatientBookAppointmentRequest,
    PatientCancelAppointmentRequest,
)
from app.modules.patient.appointments_service import PatientAppointmentsService
from app.modules.patient.clinical_records_schemas import (
    PatientMedicalRecordDetailResponse,
    PatientMedicalRecordListResponse,
    PatientPrescriptionListResponse,
    PatientPrescriptionSummary,
)
from app.modules.patient.clinical_records_service import PatientClinicalRecordsService
from app.modules.patient.dependencies import (
    get_patient_ai_service,
    get_patient_appointments_service,
    get_patient_clinical_records_service,
    get_patient_doctor_discovery_service,
    get_patient_hospital_discovery_service,
    get_patient_service,
    get_source_ip,
    require_patient_self_principal,
)
from app.modules.patient.doctor_discovery_schemas import (
    PatientDoctorDetailResponse,
    PatientDoctorDirectoryResponse,
)
from app.modules.patient.doctor_discovery_service import PatientDoctorDiscoveryService
from app.modules.patient.hospital_discovery_schemas import (
    PatientHospitalDetailResponse,
    PatientHospitalDirectoryResponse,
)
from app.modules.patient.hospital_discovery_service import PatientHospitalDiscoveryService
from app.modules.patient.schemas import (
    PatientConsentsResponse,
    PatientConsentUpdateRequest,
    PatientDashboardResponse,
    PatientNotificationItem,
    PatientNotificationsResponse,
    PatientOnboardingRequest,
    PatientProfileCompletionResponse,
    PatientProfileResponse,
    PatientProfileUpdateRequest,
)
from app.modules.patient.service import PatientService

router = APIRouter(prefix="/patients", tags=["Patients"])


@router.get(
    "/me",
    response_model=PatientProfileResponse,
    summary="Retrieve authenticated patient's own profile",
)
async def read_my_patient_profile(
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[PatientService, Depends(get_patient_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
) -> PatientProfileResponse:
    """Return the authenticated patient's profile and record a View access log."""
    return service.get_my_profile(principal, source_ip=source_ip)


@router.patch(
    "/me",
    response_model=PatientProfileResponse,
    summary="Update authenticated patient's own profile",
)
async def update_my_patient_profile(
    payload: PatientProfileUpdateRequest,
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[PatientService, Depends(get_patient_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PatientProfileResponse:
    """Update permitted patient demographic fields and record Update + AuditEvent logs."""
    return service.update_my_profile(
        principal,
        payload,
        source_ip=source_ip,
        correlation_id=correlation_id,
    )


@router.post(
    "/me/onboarding",
    response_model=PatientProfileResponse,
    summary="Complete multi-step patient profile onboarding",
)
async def complete_my_patient_onboarding(
    payload: PatientOnboardingRequest,
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[PatientService, Depends(get_patient_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PatientProfileResponse:
    """Save onboarding profile fields, record consents, and mark onboarding complete."""
    return service.complete_onboarding(
        principal,
        payload,
        source_ip=source_ip,
        correlation_id=correlation_id,
    )


@router.get(
    "/me/profile-completion",
    response_model=PatientProfileCompletionResponse,
    summary="Retrieve patient profile completion progress",
)
async def read_my_profile_completion(
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[PatientService, Depends(get_patient_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
) -> PatientProfileCompletionResponse:
    return service.get_profile_completion(principal, source_ip=source_ip)


@router.get(
    "/me/dashboard",
    response_model=PatientDashboardResponse,
    summary="Retrieve authenticated patient's dashboard summary",
)
async def read_my_patient_dashboard(
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[PatientService, Depends(get_patient_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
) -> PatientDashboardResponse:
    return service.get_dashboard(principal, source_ip=source_ip)


@router.get(
    "/me/notifications",
    response_model=PatientNotificationsResponse,
    summary="List authenticated patient's notifications",
)
async def read_my_patient_notifications(
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[PatientService, Depends(get_patient_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> PatientNotificationsResponse:
    return service.list_notifications(principal, limit=limit)


@router.patch(
    "/me/notifications/{notification_id}/read",
    response_model=PatientNotificationItem,
    summary="Mark a patient notification as read",
)
async def mark_my_notification_read(
    notification_id: int,
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[PatientService, Depends(get_patient_service)],
) -> PatientNotificationItem:
    return service.mark_notification_read(principal, notification_id)


@router.post(
    "/me/notifications/read-all",
    response_model=PatientNotificationsResponse,
    summary="Mark all patient notifications as read",
)
async def mark_all_my_notifications_read(
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[PatientService, Depends(get_patient_service)],
) -> PatientNotificationsResponse:
    return service.mark_all_notifications_read(principal)


@router.get(
    "/me/consents",
    response_model=PatientConsentsResponse,
    summary="Retrieve authenticated patient's consent preferences and history",
)
async def read_my_patient_consents(
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[PatientService, Depends(get_patient_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
) -> PatientConsentsResponse:
    """Return current consent preferences and full append-only consent history."""
    return service.get_my_consents(principal, source_ip=source_ip)


@router.put(
    "/me/consents",
    response_model=PatientConsentsResponse,
    summary="Append SMS/Email reminder consent decisions for authenticated patient",
)
async def update_my_patient_consents(
    payload: PatientConsentUpdateRequest,
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[PatientService, Depends(get_patient_service)],
    source_ip: Annotated[str, Depends(get_source_ip)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PatientConsentsResponse:
    """Append new consent decisions without overwriting historical consent records."""
    return service.update_my_consents(
        principal,
        payload,
        source_ip=source_ip,
        correlation_id=correlation_id,
    )


@router.get(
    "/hospitals",
    response_model=PatientHospitalDirectoryResponse,
    summary="Discover active participating hospitals (Patient read-only)",
)
async def list_patient_hospitals(
    _principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[
        PatientHospitalDiscoveryService,
        Depends(get_patient_hospital_discovery_service),
    ],
    q: Annotated[str | None, Query(max_length=120)] = None,
    city: Annotated[str | None, Query(max_length=100)] = None,
    district: Annotated[str | None, Query(max_length=100)] = None,
    hospital_type: Annotated[str | None, Query(max_length=80)] = None,
    department_id: Annotated[int | None, Query(ge=1)] = None,
    specialization_id: Annotated[int | None, Query(ge=1)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 12,
) -> PatientHospitalDirectoryResponse:
    """Return paginated active hospitals with approved public fields and filter options."""
    return service.list_hospitals(
        q=q,
        city=city,
        district=district,
        hospital_type=hospital_type,
        department_id=department_id,
        specialization_id=specialization_id,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/hospitals/{hospital_id}",
    response_model=PatientHospitalDetailResponse,
    summary="Retrieve public detail for an active participating hospital",
)
async def read_patient_hospital_detail(
    hospital_id: int,
    _principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[
        PatientHospitalDiscoveryService,
        Depends(get_patient_hospital_discovery_service),
    ],
) -> PatientHospitalDetailResponse:
    """Return approved public details, departments, and specializations for an active hospital."""
    return service.get_hospital_detail(hospital_id)


@router.get(
    "/doctors",
    response_model=PatientDoctorDirectoryResponse,
    summary="Discover active participating doctors (Patient read-only)",
)
async def list_patient_doctors(
    _principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[
        PatientDoctorDiscoveryService,
        Depends(get_patient_doctor_discovery_service),
    ],
    q: Annotated[str | None, Query(max_length=120)] = None,
    hospital_id: Annotated[int | None, Query(ge=1)] = None,
    department_id: Annotated[int | None, Query(ge=1)] = None,
    specialization_id: Annotated[int | None, Query(ge=1)] = None,
    online_only: bool = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 12,
) -> PatientDoctorDirectoryResponse:
    """Return paginated active doctors with approved public fields and filter options."""
    return service.list_doctors(
        q=q,
        hospital_id=hospital_id,
        department_id=department_id,
        specialization_id=specialization_id,
        online_only=online_only,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/doctors/{doctor_id}",
    response_model=PatientDoctorDetailResponse,
    summary="Retrieve public detail for an active participating doctor",
)
async def read_patient_doctor_detail(
    doctor_id: int,
    _principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[
        PatientDoctorDiscoveryService,
        Depends(get_patient_doctor_discovery_service),
    ],
) -> PatientDoctorDetailResponse:
    """Return approved public profile, hospitals, departments, and specializations for a doctor."""
    return service.get_doctor_detail(doctor_id)


@router.get(
    "/doctors/{doctor_id}/slots",
    response_model=PatientAvailableSlotsResponse,
    summary="List available appointment slots for a doctor at a hospital",
)
async def list_patient_doctor_slots(
    doctor_id: int,
    hospital_id: Annotated[int, Query(ge=1)],
    _principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[
        PatientAppointmentsService,
        Depends(get_patient_appointments_service),
    ],
    from_date: date | None = None,
    to_date: date | None = None,
) -> PatientAvailableSlotsResponse:
    return service.get_available_slots(
        doctor_id=doctor_id,
        hospital_id=hospital_id,
        from_date=from_date,
        to_date=to_date,
    )


@router.get(
    "/me/appointments",
    response_model=PatientAppointmentListResponse,
    summary="List authenticated patient's appointments",
)
async def list_my_patient_appointments(
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[
        PatientAppointmentsService,
        Depends(get_patient_appointments_service),
    ],
    timeframe: Literal["upcoming", "past", "all"] = "all",
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> PatientAppointmentListResponse:
    return service.list_my_appointments(
        principal,
        timeframe=timeframe,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/me/appointments",
    response_model=PatientAppointmentItem,
    status_code=status.HTTP_201_CREATED,
    summary="Book an available doctor appointment slot",
)
async def book_my_patient_appointment(
    payload: PatientBookAppointmentRequest,
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[
        PatientAppointmentsService,
        Depends(get_patient_appointments_service),
    ],
    source_ip: Annotated[str, Depends(get_source_ip)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PatientAppointmentItem:
    return service.book_appointment(
        principal,
        payload,
        source_ip=source_ip,
        correlation_id=correlation_id,
    )


@router.get(
    "/me/appointments/{appointment_id}",
    response_model=PatientAppointmentItem,
    summary="Retrieve details of one patient appointment",
)
async def read_my_patient_appointment(
    appointment_id: int,
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[
        PatientAppointmentsService,
        Depends(get_patient_appointments_service),
    ],
) -> PatientAppointmentItem:
    return service.get_my_appointment_detail(principal, appointment_id)


@router.post(
    "/me/appointments/{appointment_id}/cancel",
    response_model=PatientAppointmentItem,
    summary="Cancel a booked patient appointment",
)
async def cancel_my_patient_appointment(
    appointment_id: int,
    payload: PatientCancelAppointmentRequest,
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[
        PatientAppointmentsService,
        Depends(get_patient_appointments_service),
    ],
    source_ip: Annotated[str, Depends(get_source_ip)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> PatientAppointmentItem:
    return service.cancel_my_appointment(
        principal,
        appointment_id,
        payload,
        source_ip=source_ip,
        correlation_id=correlation_id,
    )


@router.get(
    "/me/medical-records",
    response_model=PatientMedicalRecordListResponse,
    summary="List completed consultation summaries for authenticated patient",
)
async def list_my_medical_records(
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[
        PatientClinicalRecordsService,
        Depends(get_patient_clinical_records_service),
    ],
    hospital_id: Annotated[int | None, Query(ge=1)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> PatientMedicalRecordListResponse:
    return service.list_medical_records(
        principal,
        hospital_id=hospital_id,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/me/medical-records/{consultation_id}",
    response_model=PatientMedicalRecordDetailResponse,
    summary="Retrieve full finalized summary for a completed consultation",
)
async def read_my_medical_record_detail(
    consultation_id: int,
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[
        PatientClinicalRecordsService,
        Depends(get_patient_clinical_records_service),
    ],
    source_ip: Annotated[str, Depends(get_source_ip)],
) -> PatientMedicalRecordDetailResponse:
    return service.get_medical_record_detail(
        principal,
        consultation_id,
        source_ip=source_ip,
    )


@router.get(
    "/me/prescriptions",
    response_model=PatientPrescriptionListResponse,
    summary="List issued/amended prescriptions for authenticated patient",
)
async def list_my_prescriptions(
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[
        PatientClinicalRecordsService,
        Depends(get_patient_clinical_records_service),
    ],
    hospital_id: Annotated[int | None, Query(ge=1)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> PatientPrescriptionListResponse:
    return service.list_prescriptions(
        principal,
        hospital_id=hospital_id,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/me/prescriptions/{prescription_id}",
    response_model=PatientPrescriptionSummary,
    summary="Retrieve details of an issued/amended prescription",
)
async def read_my_prescription_detail(
    prescription_id: int,
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[
        PatientClinicalRecordsService,
        Depends(get_patient_clinical_records_service),
    ],
    source_ip: Annotated[str, Depends(get_source_ip)],
) -> PatientPrescriptionSummary:
    return service.get_prescription_detail(
        principal,
        prescription_id,
        source_ip=source_ip,
    )


@router.get(
    "/me/prescriptions/{prescription_id}/pdf",
    summary="Download PDF for an issued/amended patient prescription",
)
async def download_my_prescription_pdf(
    prescription_id: int,
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[
        PatientClinicalRecordsService,
        Depends(get_patient_clinical_records_service),
    ],
    source_ip: Annotated[str, Depends(get_source_ip)],
) -> Response:
    rx_number, pdf_bytes = service.build_prescription_pdf_bytes(
        principal,
        prescription_id,
        source_ip=source_ip,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="prescription-{rx_number}.pdf"',
        },
    )


@router.get(
    "/me/ai/health-brief",
    response_model=PatientAiHealthBriefResponse,
    summary="Generate dynamic AI care brief from patient records",
)
async def get_my_ai_health_brief(
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[PatientAiService, Depends(get_patient_ai_service)],
) -> PatientAiHealthBriefResponse:
    return service.get_health_brief(principal)


@router.post(
    "/me/ai/chat",
    response_model=PatientAiChatResponse,
    summary="Chat with the dynamic AI Care Assistant grounded in live patient records",
)
async def chat_with_my_ai_assistant(
    payload: PatientAiChatRequest,
    principal: Annotated[
        AuthenticatedPrincipal,
        Depends(require_patient_self_principal),
    ],
    service: Annotated[PatientAiService, Depends(get_patient_ai_service)],
) -> PatientAiChatResponse:
    return service.chat(principal, payload)
