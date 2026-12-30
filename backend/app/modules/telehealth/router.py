"""Telehealth video session metadata and ACS join-token route group (/api/v1/telehealth/*)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.dependencies import get_correlation_id
from app.core.exceptions import AuthorizationError, DomainValidationError, NotFoundError
from app.database.session import get_db_session
from app.modules.appointment.models import Appointment
from app.modules.audit.models import AuditEvent
from app.modules.consultation.models import Consultation
from app.modules.hospital.context import HospitalContext
from app.modules.hospital.dependencies import require_doctor_hospital_context
from app.modules.hospital.models import HospitalPatient
from app.modules.patient.models import Patient
from app.modules.scheduling.models import AppointmentSlot
from app.modules.telehealth.models import TelehealthSession
from app.modules.telehealth.schemas import (
    DoctorTelehealthJoinTokenResponse,
    DoctorTelehealthSessionCreateRequest,
    DoctorTelehealthSessionItem,
    DoctorTelehealthSessionListResponse,
    DoctorTelehealthSessionStatusUpdateRequest,
    TelehealthSessionStatus,
)
from app.shared.constants.roles import RoleName

router = APIRouter(prefix="/telehealth", tags=["Telehealth"])

_ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "Scheduled": {"Started", "Failed"},
    "Started": {"Completed", "Failed"},
    "Completed": set(),
    "Failed": set(),
}


def _to_naive_utc(dt: datetime) -> datetime:
    if dt.tzinfo is not None:
        return dt.astimezone(UTC).replace(tzinfo=None)
    return dt


def _parse_corr_uuid(raw: str | None) -> uuid.UUID | None:
    if not raw:
        return None
    try:
        return uuid.UUID(raw)
    except ValueError:
        return None


def _is_acs_video_configured() -> tuple[bool, str]:
    settings = get_settings()
    endpoint = settings.azure_communication_endpoint.strip()
    conn_str = (settings.acs_email_connection_string or "").strip()
    if not endpoint and not conn_str:
        return (
            False,
            "Azure Communication Services is not configured in this environment. "
            "You can manage session lifecycle, verify local camera/microphone devices, "
            "and open the clinical consultation workspace.",
        )
    try:
        import azure.communication.identity  # noqa: F401
    except ImportError:
        return (
            False,
            "Azure Communication Services endpoint is configured, but the "
            "azure-communication-identity SDK is not installed in this backend environment.",
        )
    return (
        True,
        "Azure Communication Services is configured for short-lived VoIP join tokens "
        "(session recording disabled by default).",
    )


def _build_session_item(
    *,
    appt: Appointment,
    slot: AppointmentSlot,
    patient: Patient,
    hp: HospitalPatient | None,
    session_row: TelehealthSession | None,
    consult: Consultation | None,
) -> DoctorTelehealthSessionItem:
    return DoctorTelehealthSessionItem(
        appointment_id=int(appt.appointment_id),
        telehealth_session_id=(
            int(session_row.telehealth_session_id) if session_row is not None else None
        ),
        consultation_id=int(consult.consultation_id) if consult is not None else None,
        patient_id=int(patient.patient_id),
        patient_name=f"{patient.first_name} {patient.last_name}".strip(),
        medical_record_number=hp.medical_record_number if hp is not None else None,
        slot_date=slot.start_at.date(),
        start_time=slot.start_at.time(),
        end_time=slot.end_at.time(),
        start_at=slot.start_at,
        end_at=slot.end_at,
        appointment_status=appt.appointment_status,
        session_status=(
            session_row.session_status if session_row is not None else None  # type: ignore[arg-type]
        ),
        provider_session_ref=session_row.provider_session_ref if session_row is not None else None,
        scheduled_start_at=session_row.scheduled_start_at if session_row is not None else None,
        started_at=session_row.started_at if session_row is not None else None,
        ended_at=session_row.ended_at if session_row is not None else None,
        recording_enabled=False,
    )


@router.get("/me/sessions", response_model=DoctorTelehealthSessionListResponse)
def list_my_telehealth_sessions(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
    session_status: Annotated[TelehealthSessionStatus | None, Query()] = None,
) -> DoctorTelehealthSessionListResponse:
    """List doctor-owned Online appointments and their TelehealthSession metadata."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")

    rows = db.execute(
        select(
            Appointment,
            AppointmentSlot,
            Patient,
            HospitalPatient,
            TelehealthSession,
            Consultation,
        )
        .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
        .join(Patient, Patient.patient_id == Appointment.patient_id)
        .outerjoin(
            HospitalPatient,
            (HospitalPatient.patient_id == Patient.patient_id)
            & (HospitalPatient.hospital_id == context.hospital_id),
        )
        .outerjoin(
            TelehealthSession,
            TelehealthSession.appointment_id == Appointment.appointment_id,
        )
        .outerjoin(
            Consultation,
            Consultation.appointment_id == Appointment.appointment_id,
        )
        .where(
            Appointment.hospital_id == context.hospital_id,
            Appointment.doctor_id == context.doctor_id,
            Appointment.appointment_mode == "Online",
        )
        .order_by(AppointmentSlot.start_at.desc())
    ).all()

    items = [
        _build_session_item(
            appt=appt,
            slot=slot,
            patient=patient,
            hp=hp,
            session_row=session_row,
            consult=consult,
        )
        for appt, slot, patient, hp, session_row, consult in rows
        if session_status is None
        or (session_row is not None and session_row.session_status == session_status)
    ]
    acs_configured, acs_message = _is_acs_video_configured()
    return DoctorTelehealthSessionListResponse(
        hospital_id=context.hospital_id,
        acs_configured=acs_configured,
        acs_status_message=acs_message,
        total=len(items),
        items=items,
    )


@router.post(
    "/me/sessions",
    response_model=DoctorTelehealthSessionItem,
    status_code=status.HTTP_201_CREATED,
)
def create_or_get_telehealth_session(
    payload: DoctorTelehealthSessionCreateRequest,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DoctorTelehealthSessionItem:
    """Create (or retrieve existing) TelehealthSession for an eligible Online appointment."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")

    row = db.execute(
        select(Appointment, AppointmentSlot, Patient, HospitalPatient, Consultation)
        .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
        .join(Patient, Patient.patient_id == Appointment.patient_id)
        .outerjoin(
            HospitalPatient,
            (HospitalPatient.patient_id == Patient.patient_id)
            & (HospitalPatient.hospital_id == context.hospital_id),
        )
        .outerjoin(Consultation, Consultation.appointment_id == Appointment.appointment_id)
        .where(
            Appointment.appointment_id == payload.appointment_id,
            Appointment.hospital_id == context.hospital_id,
            Appointment.doctor_id == context.doctor_id,
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError("Appointment was not found for your roster in the active hospital.")

    appt, slot, patient, hp, consult = row
    if appt.appointment_mode != "Online":
        raise DomainValidationError(
            "Only Online appointments are eligible for telehealth video sessions."
        )
    if appt.appointment_status not in ("Booked", "Completed"):
        raise DomainValidationError(
            "Cannot initialize telehealth for an appointment with status "
            f"'{appt.appointment_status}'."
        )

    existing = db.execute(
        select(TelehealthSession).where(
            TelehealthSession.appointment_id == appt.appointment_id,
            TelehealthSession.hospital_id == context.hospital_id,
        )
    ).scalar_one_or_none()
    if existing is not None:
        return _build_session_item(
            appt=appt,
            slot=slot,
            patient=patient,
            hp=hp,
            session_row=existing,
            consult=consult,
        )

    room_ref = f"mc-h{context.hospital_id}-a{appt.appointment_id}-{uuid.uuid4().hex[:12]}"
    session_row = TelehealthSession(
        appointment_id=appt.appointment_id,
        provider_session_ref=room_ref,
        session_status="Scheduled",
        scheduled_start_at=slot.start_at,
        hospital_id=context.hospital_id,
    )
    db.add(session_row)
    db.flush()
    db.add(
        AuditEvent(
            actor_user_id=context.user_id,
            event_type="TelehealthSessionCreated",
            entity_name="TelehealthSession",
            entity_id=str(session_row.telehealth_session_id),
            event_summary=(
                f"Doctor initialized telehealth session #{session_row.telehealth_session_id} "
                f"for Online appointment #{appt.appointment_id}."
            ),
            correlation_id=_parse_corr_uuid(correlation_id),
            hospital_id=context.hospital_id,
        )
    )
    db.commit()
    db.refresh(session_row)
    return _build_session_item(
        appt=appt,
        slot=slot,
        patient=patient,
        hp=hp,
        session_row=session_row,
        consult=consult,
    )


@router.patch(
    "/me/sessions/{telehealth_session_id}/status",
    response_model=DoctorTelehealthSessionItem,
)
def update_telehealth_session_status(
    telehealth_session_id: int,
    payload: DoctorTelehealthSessionStatusUpdateRequest,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
    correlation_id: Annotated[str, Depends(get_correlation_id)],
) -> DoctorTelehealthSessionItem:
    """Transition a doctor-owned telehealth session (Scheduled -> Started -> Completed/Failed)."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")

    row = db.execute(
        select(
            TelehealthSession,
            Appointment,
            AppointmentSlot,
            Patient,
            HospitalPatient,
            Consultation,
        )
        .join(Appointment, Appointment.appointment_id == TelehealthSession.appointment_id)
        .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
        .join(Patient, Patient.patient_id == Appointment.patient_id)
        .outerjoin(
            HospitalPatient,
            (HospitalPatient.patient_id == Patient.patient_id)
            & (HospitalPatient.hospital_id == context.hospital_id),
        )
        .outerjoin(Consultation, Consultation.appointment_id == Appointment.appointment_id)
        .where(
            TelehealthSession.telehealth_session_id == telehealth_session_id,
            TelehealthSession.hospital_id == context.hospital_id,
            Appointment.doctor_id == context.doctor_id,
        )
        .with_for_update()
    ).one_or_none()
    if row is None:
        raise NotFoundError("Telehealth session was not found in your active hospital.")

    session_row, appt, slot, patient, hp, consult = row
    allowed = _ALLOWED_TRANSITIONS.get(session_row.session_status, set())
    if payload.session_status not in allowed:
        raise DomainValidationError(
            f"Cannot transition telehealth session from '{session_row.session_status}' "
            f"to '{payload.session_status}'."
        )

    now_utc = _to_naive_utc(datetime.now(UTC))
    session_row.session_status = payload.session_status
    if payload.session_status == "Started":
        session_row.started_at = now_utc
    elif payload.session_status in ("Completed", "Failed"):
        if session_row.started_at is not None and now_utc < _to_naive_utc(session_row.started_at):
            session_row.ended_at = _to_naive_utc(session_row.started_at)
        else:
            session_row.ended_at = now_utc

    db.add(
        AuditEvent(
            actor_user_id=context.user_id,
            event_type=f"TelehealthSession{payload.session_status}",
            entity_name="TelehealthSession",
            entity_id=str(session_row.telehealth_session_id),
            event_summary=(
                f"Doctor marked telehealth session #{session_row.telehealth_session_id} "
                f"as {payload.session_status}."
            ),
            correlation_id=_parse_corr_uuid(correlation_id),
            hospital_id=context.hospital_id,
        )
    )
    db.commit()
    db.refresh(session_row)
    return _build_session_item(
        appt=appt,
        slot=slot,
        patient=patient,
        hp=hp,
        session_row=session_row,
        consult=consult,
    )


@router.post(
    "/me/sessions/{telehealth_session_id}/join-token",
    response_model=DoctorTelehealthJoinTokenResponse,
)
def issue_telehealth_join_token(
    telehealth_session_id: int,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
) -> DoctorTelehealthJoinTokenResponse:
    """Issue a short-lived ACS VoIP token when ACS is configured; fail explicitly otherwise."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")

    row = db.execute(
        select(TelehealthSession, Appointment)
        .join(Appointment, Appointment.appointment_id == TelehealthSession.appointment_id)
        .where(
            TelehealthSession.telehealth_session_id == telehealth_session_id,
            TelehealthSession.hospital_id == context.hospital_id,
            Appointment.doctor_id == context.doctor_id,
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError("Telehealth session was not found in your active hospital.")

    session_row, appt = row
    if session_row.session_status not in ("Scheduled", "Started"):
        raise DomainValidationError(
            f"Cannot join a telehealth session with status '{session_row.session_status}'."
        )

    acs_configured, acs_message = _is_acs_video_configured()
    if not acs_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=acs_message,
        )

    from azure.communication.identity import (
        CommunicationIdentityClient,
        CommunicationTokenScope,
    )

    settings = get_settings()
    conn_str = (settings.acs_email_connection_string or "").strip()
    if conn_str:
        client = CommunicationIdentityClient.from_connection_string(conn_str)
    else:
        from azure.identity import DefaultAzureCredential

        client = CommunicationIdentityClient(
            settings.azure_communication_endpoint.strip(),
            DefaultAzureCredential(),
        )

    acs_user, token_response = client.create_user_and_token(
        scopes=[CommunicationTokenScope.VOIP],
        token_expires_in=timedelta(minutes=60),
    )
    return DoctorTelehealthJoinTokenResponse(
        telehealth_session_id=int(session_row.telehealth_session_id),
        appointment_id=int(appt.appointment_id),
        provider_session_ref=session_row.provider_session_ref or "",
        acs_user_id=str(acs_user.properties["id"]),
        token=str(token_response.token),
        expires_on=token_response.expires_on,
        recording_enabled=False,
    )
