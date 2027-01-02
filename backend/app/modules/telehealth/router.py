"""Telehealth video session metadata and ACS join-token route group (/api/v1/telehealth/*)."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.dependencies import _get_jwks_provider, get_correlation_id
from app.core.exceptions import AuthorizationError, DomainValidationError, NotFoundError
from app.core.security import TokenVerifier
from app.database.session import get_db_session
from app.modules.appointment.models import Appointment
from app.modules.audit.models import AuditEvent
from app.modules.consultation.models import Consultation
from app.modules.doctor.models import Doctor
from app.modules.hospital.context import HospitalContext
from app.modules.hospital.dependencies import require_doctor_hospital_context
from app.modules.hospital.models import Hospital, HospitalPatient
from app.modules.identity.models import UserAccount
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.patient.dependencies import require_patient_self_principal
from app.modules.patient.models import Patient
from app.modules.scheduling.models import AppointmentSlot
from app.modules.telehealth.models import TelehealthSession
from app.modules.telehealth.schemas import (
    DoctorTelehealthJoinTokenResponse,
    DoctorTelehealthSessionCreateRequest,
    DoctorTelehealthSessionItem,
    DoctorTelehealthSessionListResponse,
    DoctorTelehealthSessionStatusUpdateRequest,
    PatientTelehealthSessionListResponse,
    PatientTelehealthSessionResponse,
    TelehealthSessionStatus,
)
from app.shared.constants.roles import RoleName

router = APIRouter(prefix="/telehealth", tags=["Telehealth"])

# In-memory WebRTC signaling rooms keyed by appointment_id -> {role: WebSocket}
_TELEHEALTH_SIGNALING_ROOMS: dict[int, dict[str, WebSocket]] = {}
# Active patient incoming-call notification sockets keyed by patient_id
_PATIENT_CALL_SOCKETS: dict[int, set[WebSocket]] = {}


def _format_doc_name(doc: Doctor) -> str:
    raw_doc = f"{doc.first_name.strip()} {doc.last_name.strip()}".strip()
    return raw_doc if raw_doc.lower().startswith("dr.") else f"Dr. {raw_doc}"


async def _push_patient_call_event(patient_id: int, payload: dict[str, object]) -> None:
    sockets = list(_PATIENT_CALL_SOCKETS.get(patient_id, set()))
    if not sockets:
        return
    encoded = json.dumps(payload, default=str)
    for ws in sockets:
        try:
            await ws.send_text(encoded)
        except Exception:
            _PATIENT_CALL_SOCKETS.get(patient_id, set()).discard(ws)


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
async def update_telehealth_session_status(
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

    if payload.session_status == "Started":
        doc = db.get(Doctor, context.doctor_id)
        hosp = db.get(Hospital, context.hospital_id)
        await _push_patient_call_event(
            int(patient.patient_id),
            {
                "type": "incoming-call",
                "appointment_id": int(appt.appointment_id),
                "telehealth_session_id": int(session_row.telehealth_session_id),
                "provider_session_ref": session_row.provider_session_ref or "",
                "doctor_name": _format_doc_name(doc) if doc else "Your Doctor",
                "hospital_name": hosp.hospital_name if hosp else "MediConnect Hospital",
                "start_at": slot.start_at.isoformat(),
            },
        )
    elif payload.session_status in ("Completed", "Failed"):
        await _push_patient_call_event(
            int(patient.patient_id),
            {
                "type": "call-ended",
                "appointment_id": int(appt.appointment_id),
            },
        )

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


@router.get(
    "/patient/sessions",
    response_model=PatientTelehealthSessionListResponse,
)
def list_patient_telehealth_sessions(
    principal: Annotated[AuthenticatedPrincipal, Depends(require_patient_self_principal)],
    db: Annotated[Session, Depends(get_db_session)],
) -> PatientTelehealthSessionListResponse:
    """List the authenticated patient's Online telehealth visits and any active incoming call."""
    if principal.patient_id is None or principal.patient_id <= 0:
        raise NotFoundError("Patient profile was not found.")

    rows = db.execute(
        select(Appointment, AppointmentSlot, Doctor, Hospital, TelehealthSession)
        .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
        .join(Doctor, Doctor.doctor_id == Appointment.doctor_id)
        .join(Hospital, Hospital.hospital_id == Appointment.hospital_id)
        .outerjoin(
            TelehealthSession,
            TelehealthSession.appointment_id == Appointment.appointment_id,
        )
        .where(
            Appointment.patient_id == principal.patient_id,
            Appointment.appointment_mode == "Online",
            Appointment.appointment_status.in_(("Booked", "Completed")),
        )
        .order_by(AppointmentSlot.start_at.desc())
    ).all()

    items: list[PatientTelehealthSessionResponse] = []
    active_incoming: PatientTelehealthSessionResponse | None = None
    for appt, slot, doc, hosp, session_row in rows:
        sess_status: TelehealthSessionStatus = (
            session_row.session_status  # type: ignore[assignment]
            if session_row is not None
            else "Scheduled"
        )
        item = PatientTelehealthSessionResponse(
            telehealth_session_id=(
                int(session_row.telehealth_session_id) if session_row is not None else 0
            ),
            appointment_id=int(appt.appointment_id),
            provider_session_ref=(
                session_row.provider_session_ref or ""
                if session_row is not None
                else f"mc-h{appt.hospital_id}-a{appt.appointment_id}"
            ),
            session_status=sess_status,
            doctor_name=_format_doc_name(doc),
            hospital_name=hosp.hospital_name,
            start_at=slot.start_at,
            end_at=slot.end_at,
            recording_enabled=False,
        )
        items.append(item)
        if (
            active_incoming is None
            and appt.appointment_status == "Booked"
            and sess_status == "Started"
        ):
            active_incoming = item

    return PatientTelehealthSessionListResponse(
        total=len(items),
        active_incoming_call=active_incoming,
        items=items,
    )


@router.websocket("/patient/ws/calls")
async def patient_incoming_calls_ws(
    websocket: WebSocket,
    db: Annotated[Session, Depends(get_db_session)],
    token: Annotated[str, Query()] = "",
) -> None:
    """Real-time WebSocket notifying a signed-in patient when a doctor starts a video call."""
    if not token.strip():
        await websocket.close(code=4401, reason="Missing authentication token.")
        return

    settings = get_settings()
    verifier = TokenVerifier(
        settings=settings,
        jwks_provider=_get_jwks_provider(settings.jwks_cache_ttl_seconds),
    )
    try:
        auth_user = await verifier.verify_bearer_token(token.strip())
    except Exception:
        await websocket.close(code=4401, reason="Invalid or expired token.")
        return

    if auth_user.local_user_id is not None:
        user = db.get(UserAccount, auth_user.local_user_id)
    else:
        user = db.execute(
            select(UserAccount).where(
                UserAccount.identity_provider == auth_user.identity_provider.value,
                UserAccount.external_subject_id == auth_user.subject_id,
            )
        ).scalar_one_or_none()
    if user is None:
        await websocket.close(code=4403, reason="User account not found.")
        return

    patient = db.execute(
        select(Patient).where(Patient.user_id == user.user_id)
    ).scalar_one_or_none()
    if patient is None:
        await websocket.close(code=4403, reason="Patient profile not found.")
        return

    patient_id = int(patient.patient_id)
    await websocket.accept()
    _PATIENT_CALL_SOCKETS.setdefault(patient_id, set()).add(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        bucket = _PATIENT_CALL_SOCKETS.get(patient_id)
        if bucket is not None:
            bucket.discard(websocket)
            if not bucket:
                _PATIENT_CALL_SOCKETS.pop(patient_id, None)


@router.get(
    "/patient/appointments/{appointment_id}",
    response_model=PatientTelehealthSessionResponse,
)
def get_patient_appointment_telehealth_session(
    appointment_id: int,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_patient_self_principal)],
    db: Annotated[Session, Depends(get_db_session)],
) -> PatientTelehealthSessionResponse:
    """Return (or initialize) the telehealth video room for the patient's Online appointment."""
    if principal.patient_id is None or principal.patient_id <= 0:
        raise NotFoundError("Patient profile was not found.")

    row = db.execute(
        select(Appointment, AppointmentSlot, Doctor, Hospital)
        .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
        .join(Doctor, Doctor.doctor_id == Appointment.doctor_id)
        .join(Hospital, Hospital.hospital_id == Appointment.hospital_id)
        .where(
            Appointment.appointment_id == appointment_id,
            Appointment.patient_id == principal.patient_id,
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError("Appointment was not found.")

    appt, slot, doc, hosp = row
    if appt.appointment_mode != "Online":
        raise DomainValidationError("Only Online appointments support telehealth video calls.")
    if appt.appointment_status not in ("Booked", "Completed"):
        raise DomainValidationError(
            f"Cannot join telehealth for an appointment with status '{appt.appointment_status}'."
        )

    session_row = db.execute(
        select(TelehealthSession).where(
            TelehealthSession.appointment_id == appt.appointment_id,
            TelehealthSession.hospital_id == appt.hospital_id,
        )
    ).scalar_one_or_none()
    if session_row is None:
        room_ref = f"mc-h{appt.hospital_id}-a{appt.appointment_id}-{uuid.uuid4().hex[:12]}"
        session_row = TelehealthSession(
            appointment_id=appt.appointment_id,
            provider_session_ref=room_ref,
            session_status="Scheduled",
            scheduled_start_at=slot.start_at,
            hospital_id=appt.hospital_id,
        )
        db.add(session_row)
        db.commit()
        db.refresh(session_row)

    raw_doc = f"{doc.first_name.strip()} {doc.last_name.strip()}".strip()
    doc_name = raw_doc if raw_doc.lower().startswith("dr.") else f"Dr. {raw_doc}"
    return PatientTelehealthSessionResponse(
        telehealth_session_id=int(session_row.telehealth_session_id),
        appointment_id=int(appt.appointment_id),
        provider_session_ref=session_row.provider_session_ref or "",
        session_status=session_row.session_status,  # type: ignore[arg-type]
        doctor_name=doc_name,
        hospital_name=hosp.hospital_name,
        start_at=slot.start_at,
        end_at=slot.end_at,
        recording_enabled=False,
    )


@router.websocket("/ws/{appointment_id}")
async def telehealth_signaling_ws(
    websocket: WebSocket,
    appointment_id: int,
    db: Annotated[Session, Depends(get_db_session)],
    token: Annotated[str, Query()] = "",
) -> None:
    """In-app WebRTC signaling WebSocket relaying offers, answers, and ICE candidates."""
    if not token.strip():
        await websocket.close(code=4401, reason="Missing authentication token.")
        return

    settings = get_settings()
    verifier = TokenVerifier(
        settings=settings,
        jwks_provider=_get_jwks_provider(settings.jwks_cache_ttl_seconds),
    )
    try:
        auth_user = await verifier.verify_bearer_token(token.strip())
    except Exception:
        await websocket.close(code=4401, reason="Invalid or expired token.")
        return

    if auth_user.local_user_id is not None:
        user = db.get(UserAccount, auth_user.local_user_id)
    else:
        user = db.execute(
            select(UserAccount).where(
                UserAccount.identity_provider == auth_user.identity_provider.value,
                UserAccount.external_subject_id == auth_user.subject_id,
            )
        ).scalar_one_or_none()
    if user is None:
        await websocket.close(code=4403, reason="User account not found.")
        return

    appt = db.get(Appointment, appointment_id)
    if appt is None or appt.appointment_mode != "Online" or appt.appointment_status != "Booked":
        await websocket.close(code=4404, reason="Eligible Online appointment not found.")
        return

    doc = db.get(Doctor, appt.doctor_id)
    pat = db.get(Patient, appt.patient_id)
    if doc is not None and user.user_id == doc.user_id:
        peer_role = "doctor"
    elif pat is not None and user.user_id == pat.user_id:
        peer_role = "patient"
    else:
        await websocket.close(code=4403, reason="Not authorized for this telehealth room.")
        return

    await websocket.accept()
    room = _TELEHEALTH_SIGNALING_ROOMS.setdefault(appointment_id, {})
    existing_peers = [r for r in room if r != peer_role]
    room[peer_role] = websocket

    await websocket.send_text(
        json.dumps(
            {
                "type": "room-state",
                "selfRole": peer_role,
                "peers": existing_peers,
            }
        )
    )
    for other_role, other_ws in list(room.items()):
        if other_role != peer_role:
            try:
                await other_ws.send_text(
                    json.dumps(
                        {
                            "type": "peer-joined",
                            "role": peer_role,
                            "displayName": user.display_name,
                        }
                    )
                )
            except Exception:
                room.pop(other_role, None)

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                payload = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(payload, dict):
                continue
            payload["fromRole"] = peer_role
            encoded = json.dumps(payload)
            for other_role, other_ws in list(room.items()):
                if other_role != peer_role:
                    try:
                        await other_ws.send_text(encoded)
                    except Exception:
                        room.pop(other_role, None)
    except WebSocketDisconnect:
        pass
    finally:
        if room.get(peer_role) is websocket:
            room.pop(peer_role, None)
        if not room:
            _TELEHEALTH_SIGNALING_ROOMS.pop(appointment_id, None)
        else:
            for other_role, other_ws in list(room.items()):
                try:
                    await other_ws.send_text(json.dumps({"type": "peer-left", "role": peer_role}))
                except Exception:
                    room.pop(other_role, None)
