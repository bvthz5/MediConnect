"""Notification history and Doctor Notification Center route group."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import false, or_, select, true
from sqlalchemy.orm import Session

from app.core.exceptions import AuthorizationError
from app.database.session import get_db_session
from app.modules.appointment.models import Appointment
from app.modules.audit.models import AuditEvent
from app.modules.documents.models import InvestigationRequest
from app.modules.hospital.context import HospitalContext
from app.modules.hospital.dependencies import (
    require_doctor_hospital_context,
    require_hospital_admin_context,
)
from app.modules.messaging.models import ConversationThread, ThreadMessage
from app.modules.notification.models import HospitalAnnouncement, Notification
from app.modules.notification.schemas import (
    DoctorNotificationItem,
    DoctorNotificationsResponse,
    HospitalAnnouncementCreateRequest,
    HospitalAnnouncementItem,
    HospitalAnnouncementListResponse,
)
from app.modules.patient.models import Patient
from app.modules.scheduling.models import AppointmentSlot, DoctorAvailabilityRequest
from app.shared.constants.roles import RoleName

router = APIRouter(prefix="/notifications", tags=["Notifications"])


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _patient_name(patient: Patient) -> str:
    return f"{patient.first_name} {patient.last_name}".strip()


@router.get("/me", response_model=DoctorNotificationsResponse)
def list_my_doctor_notifications(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
    category: Annotated[
        Literal["All", "Appointments", "Schedule", "Investigations", "Reminders"],
        Query(),
    ] = "All",
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> DoctorNotificationsResponse:
    """Return doctor-specific, hospital-scoped notifications aggregated from clinical events."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")

    doctor_id = context.doctor_id
    hospital_id = context.hospital_id
    now_utc = datetime.now(UTC)
    items: list[DoctorNotificationItem] = []

    # 1. Appointments & upcoming consultation reminders
    appt_rows = db.execute(
        select(Appointment, AppointmentSlot, Patient)
        .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
        .join(Patient, Patient.patient_id == Appointment.patient_id)
        .where(
            Appointment.hospital_id == hospital_id,
            Appointment.doctor_id == doctor_id,
        )
        .order_by(Appointment.created_at.desc())
        .limit(20)
    ).all()

    for appt, slot, patient in appt_rows:
        slot_start = _ensure_utc(slot.start_at)
        time_label = slot_start.strftime("%Y-%m-%d %H:%M UTC")
        if appt.appointment_status == "Cancelled":
            ts = _ensure_utc(appt.cancelled_at or appt.created_at)
            items.append(
                DoctorNotificationItem(
                    notification_id=f"appt-cancel-{appt.appointment_id}",
                    notification_type="AppointmentCancellation",
                    category="Appointments",
                    title="Appointment Cancelled",
                    message=(
                        f"{_patient_name(patient)} ({appt.appointment_mode}) for {time_label} "
                        "was cancelled."
                    ),
                    timestamp=ts,
                    target_route="/appointments",
                    severity="warning",
                )
            )
        elif appt.appointment_status == "Booked":
            items.append(
                DoctorNotificationItem(
                    notification_id=f"appt-booked-{appt.appointment_id}",
                    notification_type="NewAppointment",
                    category="Appointments",
                    title="New Booked Appointment",
                    message=(
                        f"{_patient_name(patient)} booked {appt.appointment_mode} "
                        f"visit on {time_label}."
                    ),
                    timestamp=_ensure_utc(appt.created_at),
                    target_route="/appointments",
                    severity="info",
                )
            )
            if now_utc <= slot_start <= now_utc + timedelta(hours=24):
                items.append(
                    DoctorNotificationItem(
                        notification_id=f"consult-reminder-{appt.appointment_id}",
                        notification_type="ConsultationReminder",
                        category="Reminders",
                        title="Upcoming Consultation Reminder",
                        message=(
                            f"Scheduled {appt.appointment_mode} consultation with "
                            f"{_patient_name(patient)} at {time_label}."
                        ),
                        timestamp=slot_start,
                        target_route="/consultations",
                        severity="info",
                    )
                )

    # 2. Hospital leave / availability request decisions
    avail_rows = (
        db.execute(
            select(DoctorAvailabilityRequest)
            .where(
                DoctorAvailabilityRequest.hospital_id == hospital_id,
                DoctorAvailabilityRequest.doctor_id == doctor_id,
                DoctorAvailabilityRequest.request_status.in_(
                    ("Approved", "Rejected", "EmergencyReported", "Resolved")
                ),
            )
            .order_by(DoctorAvailabilityRequest.updated_at.desc())
            .limit(15)
        )
        .scalars()
        .all()
    )

    for req in avail_rows:
        status_val = req.request_status
        severity = (
            "success"
            if status_val in ("Approved", "Resolved")
            else "danger"
            if status_val == "Rejected"
            else "warning"
        )
        items.append(
            DoctorNotificationItem(
                notification_id=f"avail-{req.request_id}-{status_val.lower()}",
                notification_type="AvailabilityDecision",
                category="Schedule",
                title=f"{req.request_type}: {status_val}",
                message=(
                    f"Request for {req.request_date.isoformat()} is {status_val}."
                    + (f" Note: {req.admin_comment}" if req.admin_comment else "")
                ),
                timestamp=_ensure_utc(req.reviewed_at or req.updated_at),
                target_route="/schedule",
                severity=severity,
            )
        )

    # 3. Investigation result availability
    inv_rows = db.execute(
        select(InvestigationRequest, Patient)
        .join(Patient, Patient.patient_id == InvestigationRequest.patient_id)
        .where(
            InvestigationRequest.hospital_id == hospital_id,
            InvestigationRequest.doctor_id == doctor_id,
            InvestigationRequest.investigation_status.in_(("Completed", "Reviewed")),
        )
        .order_by(
            InvestigationRequest.completed_at.desc(),
            InvestigationRequest.requested_at.desc(),
        )
        .limit(15)
    ).all()

    for inv, patient in inv_rows:
        items.append(
            DoctorNotificationItem(
                notification_id=f"inv-{inv.investigation_request_id}-{inv.investigation_status.lower()}",
                notification_type="InvestigationResult",
                category="Investigations",
                title=f"Investigation {inv.investigation_status}: {inv.test_name}",
                message=(
                    f"{inv.investigation_category} result for {_patient_name(patient)} is "
                    f"{inv.investigation_status}."
                ),
                timestamp=_ensure_utc(inv.completed_at or inv.updated_at or inv.requested_at),
                target_route="/investigations",
                severity="success" if inv.investigation_status == "Completed" else "info",
            )
        )

    # 4. Active Hospital Announcements
    now_naive = now_utc.replace(tzinfo=None)
    ann_rows = (
        db.execute(
            select(HospitalAnnouncement)
            .where(
                HospitalAnnouncement.hospital_id == hospital_id,
                HospitalAnnouncement.is_active == true(),
                HospitalAnnouncement.target_audience.in_(("All", "Doctors")),
                or_(
                    HospitalAnnouncement.expires_at.is_(None),
                    HospitalAnnouncement.expires_at > now_naive,
                ),
            )
            .order_by(HospitalAnnouncement.published_at.desc())
            .limit(10)
        )
        .scalars()
        .all()
    )
    for ann in ann_rows:
        ann_severity = (
            "danger"
            if ann.priority == "Urgent"
            else "warning"
            if ann.priority == "Important"
            else "info"
        )
        items.append(
            DoctorNotificationItem(
                notification_id=f"announcement-{ann.announcement_id}",
                notification_type="HospitalAnnouncement",
                category="Reminders",
                title=f"Announcement: {ann.title}",
                message=ann.body[:200],
                timestamp=_ensure_utc(ann.published_at),
                target_route="/",
                severity=ann_severity,
            )
        )

    # 5. Unread patient messages in secure messaging threads
    unread_msg_rows = db.execute(
        select(ThreadMessage, ConversationThread, Patient)
        .join(ConversationThread, ConversationThread.thread_id == ThreadMessage.thread_id)
        .join(Patient, Patient.patient_id == ConversationThread.patient_id)
        .where(
            ConversationThread.hospital_id == hospital_id,
            ConversationThread.doctor_id == doctor_id,
            ThreadMessage.sender_role == "Patient",
            ThreadMessage.is_read == false(),
        )
        .order_by(ThreadMessage.sent_at.desc())
        .limit(10)
    ).all()
    for msg, thread, patient in unread_msg_rows:
        items.append(
            DoctorNotificationItem(
                notification_id=f"msg-{msg.message_id}",
                notification_type="SecureMessage",
                category="Reminders",
                title=f"New Message from {_patient_name(patient)}",
                message=f"{thread.subject}: {msg.body[:120]}",
                timestamp=_ensure_utc(msg.sent_at),
                target_route="/messages",
                severity="info",
            )
        )

    # 6. Outbound Notification table entries targeted to this doctor user
    notif_rows = (
        db.execute(
            select(Notification)
            .where(
                Notification.hospital_id == hospital_id,
                Notification.recipient_user_id == context.user_id,
            )
            .order_by(Notification.created_at.desc())
            .limit(10)
        )
        .scalars()
        .all()
    )
    for notif in notif_rows:
        items.append(
            DoctorNotificationItem(
                notification_id=f"notif-{notif.notification_id}",
                notification_type=notif.notification_type,
                category="Reminders" if "Reminder" in notif.notification_type else "Appointments",
                title=f"{notif.notification_type} ({notif.channel})",
                message=f"Notification status: {notif.notification_status}.",
                timestamp=_ensure_utc(notif.scheduled_at),
                target_route="/appointments",
                severity="info",
            )
        )

    if category != "All":
        items = [item for item in items if item.category == category]

    items.sort(key=lambda x: x.timestamp, reverse=True)
    trimmed = items[:limit]
    return DoctorNotificationsResponse(
        hospital_id=hospital_id,
        total=len(trimmed),
        items=trimmed,
    )


@router.get("/me/announcements", response_model=HospitalAnnouncementListResponse)
def list_my_hospital_announcements(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
) -> HospitalAnnouncementListResponse:
    """Return active hospital announcements targeted to doctors or all staff."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")
    now_naive = datetime.now(UTC).replace(tzinfo=None)
    rows = (
        db.execute(
            select(HospitalAnnouncement)
            .where(
                HospitalAnnouncement.hospital_id == context.hospital_id,
                HospitalAnnouncement.is_active == true(),
                HospitalAnnouncement.target_audience.in_(("All", "Doctors")),
                or_(
                    HospitalAnnouncement.expires_at.is_(None),
                    HospitalAnnouncement.expires_at > now_naive,
                ),
            )
            .order_by(HospitalAnnouncement.published_at.desc())
            .limit(20)
        )
        .scalars()
        .all()
    )
    items = [
        HospitalAnnouncementItem(
            announcement_id=int(r.announcement_id),
            hospital_id=int(r.hospital_id),
            title=r.title,
            body=r.body,
            target_audience=r.target_audience,  # type: ignore[arg-type]
            priority=r.priority,  # type: ignore[arg-type]
            published_at=_ensure_utc(r.published_at),
            expires_at=_ensure_utc(r.expires_at) if r.expires_at else None,
        )
        for r in rows
    ]
    return HospitalAnnouncementListResponse(
        hospital_id=context.hospital_id,
        total=len(items),
        items=items,
    )


@router.post(
    "/hospital-announcements",
    response_model=HospitalAnnouncementItem,
    status_code=status.HTTP_201_CREATED,
)
def create_hospital_announcement(
    payload: HospitalAnnouncementCreateRequest,
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    db: Annotated[Session, Depends(get_db_session)],
) -> HospitalAnnouncementItem:
    """Publish a hospital-scoped announcement (HospitalAdmin only)."""
    if context.effective_role != RoleName.HOSPITAL_ADMIN:
        raise AuthorizationError("HospitalAdmin role within active hospital context is required.")
    row = HospitalAnnouncement(
        hospital_id=context.hospital_id,
        created_by_user_id=context.user_id,
        title=payload.title.strip(),
        body=payload.body.strip(),
        target_audience=payload.target_audience,
        priority=payload.priority,
        is_active=True,
        expires_at=payload.expires_at.astimezone(UTC).replace(tzinfo=None)
        if payload.expires_at
        else None,
    )
    db.add(row)
    db.flush()
    db.add(
        AuditEvent(
            actor_user_id=context.user_id,
            event_type="HospitalAnnouncementPublished",
            entity_name="HospitalAnnouncement",
            entity_id=str(row.announcement_id),
            event_summary=f"Published announcement '{row.title}' for {row.target_audience}."[:500],
            hospital_id=context.hospital_id,
        )
    )
    db.commit()
    db.refresh(row)
    return HospitalAnnouncementItem(
        announcement_id=int(row.announcement_id),
        hospital_id=int(row.hospital_id),
        title=row.title,
        body=row.body,
        target_audience=row.target_audience,  # type: ignore[arg-type]
        priority=row.priority,  # type: ignore[arg-type]
        published_at=_ensure_utc(row.published_at),
        expires_at=_ensure_utc(row.expires_at) if row.expires_at else None,
    )
