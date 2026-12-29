"""Secure Doctor-Patient Messaging routes (/api/v1/messaging/*)."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AuthorizationError, ConflictError, NotFoundError
from app.database.session import get_db_session
from app.modules.appointment.models import Appointment
from app.modules.audit.models import AuditEvent, PatientRecordAccessLog
from app.modules.consultation.models import Consultation
from app.modules.hospital.context import HospitalContext
from app.modules.hospital.dependencies import require_doctor_hospital_context
from app.modules.hospital.models import HospitalPatient
from app.modules.messaging.models import ConversationThread, ThreadMessage
from app.modules.messaging.schemas import (
    DoctorMessageSendRequest,
    DoctorMessageThreadCreateRequest,
    DoctorMessageThreadDetailResponse,
    DoctorMessageThreadListResponse,
    DoctorMessageThreadSummary,
    ThreadMessageItem,
)
from app.modules.patient.dependencies import get_source_ip
from app.modules.patient.models import Patient
from app.shared.constants.roles import RoleName

router = APIRouter(prefix="/messaging", tags=["Secure Messaging"])


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _verify_patient_entitlement(
    db: Session,
    *,
    hospital_id: int,
    doctor_id: int,
    patient_id: int,
) -> tuple[Patient, str | None]:
    patient = db.execute(
        select(Patient).where(Patient.patient_id == patient_id)
    ).scalar_one_or_none()
    if patient is None:
        raise NotFoundError(f"Patient #{patient_id} was not found.")

    has_appt = db.execute(
        select(Appointment.appointment_id).where(
            Appointment.hospital_id == hospital_id,
            Appointment.doctor_id == doctor_id,
            Appointment.patient_id == patient_id,
        )
    ).first()
    has_consult = db.execute(
        select(Consultation.consultation_id).where(
            Consultation.hospital_id == hospital_id,
            Consultation.doctor_id == doctor_id,
            Consultation.patient_id == patient_id,
        )
    ).first()
    if has_appt is None and has_consult is None:
        raise AuthorizationError(
            "You are not entitled to message this patient in the active hospital."
        )

    enrollment = db.execute(
        select(HospitalPatient).where(
            HospitalPatient.hospital_id == hospital_id,
            HospitalPatient.patient_id == patient_id,
        )
    ).scalar_one_or_none()
    return patient, enrollment.medical_record_number if enrollment else None


def _build_thread_summary(
    db: Session,
    thread: ConversationThread,
    patient: Patient,
    mrn: str | None,
) -> DoctorMessageThreadSummary:
    msgs = (
        db.execute(
            select(ThreadMessage)
            .where(ThreadMessage.thread_id == thread.thread_id)
            .order_by(ThreadMessage.sent_at.asc(), ThreadMessage.message_id.asc())
        )
        .scalars()
        .all()
    )
    unread = sum(1 for m in msgs if m.sender_role == "Patient" and not m.is_read)
    preview = msgs[-1].body[:120] if msgs else None
    return DoctorMessageThreadSummary(
        thread_id=int(thread.thread_id),
        hospital_id=int(thread.hospital_id),
        doctor_id=int(thread.doctor_id),
        patient_id=int(thread.patient_id),
        patient_name=f"{patient.first_name} {patient.last_name}".strip(),
        medical_record_number=mrn,
        consultation_id=int(thread.consultation_id) if thread.consultation_id else None,
        subject=thread.subject,
        thread_status=thread.thread_status,  # type: ignore[arg-type]
        unread_count=unread,
        last_message_preview=preview,
        created_at=_ensure_utc(thread.created_at),
        last_message_at=_ensure_utc(thread.last_message_at),
    )


@router.get("/me/threads", response_model=DoctorMessageThreadListResponse)
def list_my_message_threads(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
) -> DoctorMessageThreadListResponse:
    """List hospital-scoped secure conversation threads owned by the doctor."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")

    rows = db.execute(
        select(ConversationThread, Patient)
        .join(Patient, Patient.patient_id == ConversationThread.patient_id)
        .where(
            ConversationThread.hospital_id == context.hospital_id,
            ConversationThread.doctor_id == context.doctor_id,
        )
        .order_by(ConversationThread.last_message_at.desc())
    ).all()

    items: list[DoctorMessageThreadSummary] = []
    for thread, patient in rows:
        enrollment = db.execute(
            select(HospitalPatient).where(
                HospitalPatient.hospital_id == context.hospital_id,
                HospitalPatient.patient_id == patient.patient_id,
            )
        ).scalar_one_or_none()
        mrn = enrollment.medical_record_number if enrollment else None
        items.append(_build_thread_summary(db, thread, patient, mrn))

    return DoctorMessageThreadListResponse(items=items, total=len(items))


@router.post(
    "/me/threads",
    response_model=DoctorMessageThreadDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_my_message_thread(
    payload: DoctorMessageThreadCreateRequest,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
) -> DoctorMessageThreadDetailResponse:
    """Start a secure conversation thread with an entitled patient."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")

    patient, mrn = _verify_patient_entitlement(
        db,
        hospital_id=context.hospital_id,
        doctor_id=context.doctor_id,
        patient_id=payload.patient_id,
    )
    now_naive = datetime.now(UTC).replace(tzinfo=None)
    thread = ConversationThread(
        hospital_id=context.hospital_id,
        doctor_id=context.doctor_id,
        patient_id=payload.patient_id,
        consultation_id=payload.consultation_id,
        subject=payload.subject,
        thread_status="Open",
        created_at=now_naive,
        last_message_at=now_naive,
    )
    db.add(thread)
    db.flush()

    msg = ThreadMessage(
        thread_id=thread.thread_id,
        sender_user_id=context.user_id,
        sender_role="Doctor",
        body=payload.initial_message,
        is_read=True,
        sent_at=now_naive,
    )
    db.add(msg)
    db.add(
        AuditEvent(
            actor_user_id=context.user_id,
            event_type="DoctorMessageThreadCreated",
            entity_name="ConversationThread",
            entity_id=str(thread.thread_id),
            event_summary=(
                f"Doctor opened secure thread #{thread.thread_id} "
                f"with patient #{payload.patient_id}."
            )[:500],
            hospital_id=context.hospital_id,
        )
    )
    db.commit()
    db.refresh(thread)
    db.refresh(msg)

    summary = _build_thread_summary(db, thread, patient, mrn)
    return DoctorMessageThreadDetailResponse(
        **summary.model_dump(),
        messages=[
            ThreadMessageItem(
                message_id=int(msg.message_id),
                thread_id=int(msg.thread_id),
                sender_user_id=int(msg.sender_user_id),
                sender_role="Doctor",
                body=msg.body,
                is_read=bool(msg.is_read),
                sent_at=_ensure_utc(msg.sent_at),
            )
        ],
    )


@router.get("/me/threads/{thread_id}", response_model=DoctorMessageThreadDetailResponse)
def get_my_message_thread(
    thread_id: int,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
    source_ip: Annotated[str, Depends(get_source_ip)],
) -> DoctorMessageThreadDetailResponse:
    """Fetch a secure thread and its messages, marking patient messages read and logging access."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")

    row = db.execute(
        select(ConversationThread, Patient)
        .join(Patient, Patient.patient_id == ConversationThread.patient_id)
        .where(
            ConversationThread.thread_id == thread_id,
            ConversationThread.hospital_id == context.hospital_id,
            ConversationThread.doctor_id == context.doctor_id,
        )
    ).first()
    if row is None:
        raise NotFoundError(f"Conversation thread #{thread_id} was not found.")
    thread, patient = row

    msgs = (
        db.execute(
            select(ThreadMessage)
            .where(ThreadMessage.thread_id == thread.thread_id)
            .order_by(ThreadMessage.sent_at.asc(), ThreadMessage.message_id.asc())
        )
        .scalars()
        .all()
    )
    for m in msgs:
        if m.sender_role == "Patient" and not m.is_read:
            m.is_read = True

    db.add(
        PatientRecordAccessLog(
            patient_id=patient.patient_id,
            actor_user_id=context.user_id,
            actor_role=RoleName.DOCTOR.value,
            resource_type="ThreadMessage",
            resource_id=str(thread.thread_id),
            access_action="View",
            source_ip_address=source_ip,
            hospital_id=context.hospital_id,
        )
    )
    db.commit()

    enrollment = db.execute(
        select(HospitalPatient).where(
            HospitalPatient.hospital_id == context.hospital_id,
            HospitalPatient.patient_id == patient.patient_id,
        )
    ).scalar_one_or_none()
    mrn = enrollment.medical_record_number if enrollment else None
    summary = _build_thread_summary(db, thread, patient, mrn)
    return DoctorMessageThreadDetailResponse(
        **summary.model_dump(),
        messages=[
            ThreadMessageItem(
                message_id=int(m.message_id),
                thread_id=int(m.thread_id),
                sender_user_id=int(m.sender_user_id),
                sender_role=m.sender_role,  # type: ignore[arg-type]
                body=m.body,
                is_read=bool(m.is_read),
                sent_at=_ensure_utc(m.sent_at),
            )
            for m in msgs
        ],
    )


@router.post(
    "/me/threads/{thread_id}/messages",
    response_model=ThreadMessageItem,
    status_code=status.HTTP_201_CREATED,
)
def send_my_thread_message(
    thread_id: int,
    payload: DoctorMessageSendRequest,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
) -> ThreadMessageItem:
    """Append a secure doctor reply to an Open conversation thread."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")

    thread = db.execute(
        select(ConversationThread).where(
            ConversationThread.thread_id == thread_id,
            ConversationThread.hospital_id == context.hospital_id,
            ConversationThread.doctor_id == context.doctor_id,
        )
    ).scalar_one_or_none()
    if thread is None:
        raise NotFoundError(f"Conversation thread #{thread_id} was not found.")
    if thread.thread_status != "Open":
        raise ConflictError("Cannot send messages to a Closed conversation thread.")

    now_naive = datetime.now(UTC).replace(tzinfo=None)
    msg = ThreadMessage(
        thread_id=thread.thread_id,
        sender_user_id=context.user_id,
        sender_role="Doctor",
        body=payload.body,
        is_read=True,
        sent_at=now_naive,
    )
    thread.last_message_at = now_naive
    db.add(msg)
    db.flush()
    db.add(
        AuditEvent(
            actor_user_id=context.user_id,
            event_type="DoctorMessageSent",
            entity_name="ConversationThread",
            entity_id=str(thread.thread_id),
            event_summary=f"Doctor sent message #{msg.message_id} in thread #{thread.thread_id}.",
            hospital_id=context.hospital_id,
        )
    )
    db.commit()
    db.refresh(msg)

    return ThreadMessageItem(
        message_id=int(msg.message_id),
        thread_id=int(msg.thread_id),
        sender_user_id=int(msg.sender_user_id),
        sender_role="Doctor",
        body=msg.body,
        is_read=bool(msg.is_read),
        sent_at=_ensure_utc(msg.sent_at),
    )
