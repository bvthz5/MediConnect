"""Notification history and Doctor Notification Center route group."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Body, Depends, Query, status
from sqlalchemy import false, or_, select, true
from sqlalchemy.orm import Session

from app.core.exceptions import AuthorizationError
from app.database.session import get_db_session
from app.modules.appointment.models import Appointment
from app.modules.audit.models import AuditEvent
from app.modules.documents.models import DoctorCredentialDocument, InvestigationRequest
from app.modules.hospital.context import HospitalContext
from app.modules.hospital.dependencies import (
    require_doctor_hospital_context,
    require_hospital_admin_context,
)
from app.modules.messaging.models import ConversationThread, ThreadMessage
from app.modules.notification.models import (
    DoctorNotificationReceipt,
    DoctorPreference,
    HospitalAnnouncement,
    Notification,
)
from app.modules.notification.schemas import (
    DoctorNotificationItem,
    DoctorNotificationReadAllRequest,
    DoctorNotificationReadResponse,
    DoctorNotificationsResponse,
    DoctorPreferenceResponse,
    DoctorPreferenceUpdateRequest,
    HospitalAnnouncementCreateRequest,
    HospitalAnnouncementItem,
    HospitalAnnouncementListResponse,
    NotificationSeverity,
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
        Literal["All", "Appointments", "Schedule", "Investigations", "Credentials", "Reminders"],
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
            ts = _ensure_utc(appt.updated_at or appt.created_at)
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
        severity: NotificationSeverity = (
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
        ann_severity: NotificationSeverity = (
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

    # 7. Credential verification decisions by Hospital Admin
    cred_rows = (
        db.execute(
            select(DoctorCredentialDocument)
            .where(
                DoctorCredentialDocument.hospital_id == hospital_id,
                DoctorCredentialDocument.doctor_id == doctor_id,
                DoctorCredentialDocument.verification_status.in_(("Verified", "Rejected")),
            )
            .order_by(DoctorCredentialDocument.reviewed_at.desc())
            .limit(10)
        )
        .scalars()
        .all()
    )
    for cred in cred_rows:
        is_verified = cred.verification_status == "Verified"
        reason_suffix = f" Note: {cred.reviewer_notes}" if cred.reviewer_notes else ""
        items.append(
            DoctorNotificationItem(
                notification_id=f"cred-{cred.credential_document_id}-{cred.verification_status.lower()}",
                notification_type=f"Credential{cred.verification_status}",
                category="Credentials",
                title=f"Credential {cred.verification_status}: {cred.title}",
                message=(
                    f"Your {cred.document_category} document was "
                    f"{cred.verification_status.lower()} by Hospital Administration.{reason_suffix}"
                )[:240],
                timestamp=_ensure_utc(cred.reviewed_at or cred.uploaded_at),
                target_route="/settings",
                severity="success" if is_verified else "danger",
            )
        )

    # Hydrate persistent read receipts from DoctorNotificationReceipt
    receipt_rows = (
        db.execute(
            select(DoctorNotificationReceipt).where(
                DoctorNotificationReceipt.hospital_id == hospital_id,
                DoctorNotificationReceipt.doctor_id == doctor_id,
            )
        )
        .scalars()
        .all()
    )
    receipt_map = {r.notification_key: _ensure_utc(r.read_at) for r in receipt_rows}

    hydrated: list[DoctorNotificationItem] = []
    for item in items:
        read_at = receipt_map.get(item.notification_id)
        hydrated.append(
            item.model_copy(
                update={
                    "is_read": read_at is not None,
                    "read_at": read_at,
                }
            )
        )

    if category != "All":
        hydrated = [item for item in hydrated if item.category == category]

    hydrated.sort(key=lambda x: x.timestamp, reverse=True)
    trimmed = hydrated[:limit]
    unread_count = sum(1 for item in trimmed if not item.is_read)
    return DoctorNotificationsResponse(
        hospital_id=hospital_id,
        total=len(trimmed),
        unread_count=unread_count,
        items=trimmed,
    )


@router.post("/me/{notification_id}/read", response_model=DoctorNotificationReadResponse)
def mark_doctor_notification_read(
    notification_id: str,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
) -> DoctorNotificationReadResponse:
    """Persistently mark a single doctor notification as read in the active hospital."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")

    key = notification_id.strip()[:120]
    now_utc = datetime.now(UTC).replace(tzinfo=None)
    existing = db.execute(
        select(DoctorNotificationReceipt).where(
            DoctorNotificationReceipt.doctor_id == context.doctor_id,
            DoctorNotificationReceipt.hospital_id == context.hospital_id,
            DoctorNotificationReceipt.notification_key == key,
        )
    ).scalar_one_or_none()
    if existing is None:
        db.add(
            DoctorNotificationReceipt(
                doctor_id=context.doctor_id,
                hospital_id=context.hospital_id,
                notification_key=key,
                read_at=now_utc,
            )
        )
        db.commit()
        return DoctorNotificationReadResponse(marked_count=1, read_at=_ensure_utc(now_utc))
    return DoctorNotificationReadResponse(marked_count=0, read_at=_ensure_utc(existing.read_at))


@router.post("/me/read-all", response_model=DoctorNotificationReadResponse)
def mark_all_doctor_notifications_read(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
    payload: Annotated[DoctorNotificationReadAllRequest | None, Body()] = None,
) -> DoctorNotificationReadResponse:
    """Persistently mark all provided (or currently active) doctor notifications as read."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")

    keys = [k.strip()[:120] for k in (payload.notification_ids if payload else []) if k.strip()]
    if not keys:
        current = list_my_doctor_notifications(context=context, db=db, category="All", limit=100)
        keys = [item.notification_id for item in current.items]

    existing_keys = set(
        db.execute(
            select(DoctorNotificationReceipt.notification_key).where(
                DoctorNotificationReceipt.doctor_id == context.doctor_id,
                DoctorNotificationReceipt.hospital_id == context.hospital_id,
            )
        )
        .scalars()
        .all()
    )
    now_utc = datetime.now(UTC).replace(tzinfo=None)
    marked = 0
    for key in set(keys):
        if key not in existing_keys:
            db.add(
                DoctorNotificationReceipt(
                    doctor_id=context.doctor_id,
                    hospital_id=context.hospital_id,
                    notification_key=key,
                    read_at=now_utc,
                )
            )
            marked += 1
    if marked > 0:
        db.commit()
    return DoctorNotificationReadResponse(marked_count=marked, read_at=_ensure_utc(now_utc))


@router.get("/me/preferences", response_model=DoctorPreferenceResponse)
def get_my_doctor_preferences(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
) -> DoctorPreferenceResponse:
    """Return persisted doctor notification and display preferences for the active hospital."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")

    pref = db.execute(
        select(DoctorPreference).where(
            DoctorPreference.doctor_id == context.doctor_id,
            DoctorPreference.hospital_id == context.hospital_id,
        )
    ).scalar_one_or_none()
    if pref is None:
        return DoctorPreferenceResponse(hospital_id=context.hospital_id)

    return DoctorPreferenceResponse(
        hospital_id=context.hospital_id,
        notify_appointments=bool(pref.notify_appointments),
        notify_investigations=bool(pref.notify_investigations),
        notify_leave_decisions=bool(pref.notify_leave_decisions),
        notify_credentials=bool(pref.notify_credentials),
        compact_schedule_view=bool(pref.compact_schedule_view),
        preferred_language=pref.preferred_language,
        date_format=pref.date_format,
        time_format=pref.time_format,  # type: ignore[arg-type]
        theme_preference=pref.theme_preference,  # type: ignore[arg-type]
        updated_at=_ensure_utc(pref.updated_at),
    )


@router.put("/me/preferences", response_model=DoctorPreferenceResponse)
def update_my_doctor_preferences(
    payload: DoctorPreferenceUpdateRequest,
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
) -> DoctorPreferenceResponse:
    """Create or update persisted doctor notification and display preferences."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")

    now_utc = datetime.now(UTC).replace(tzinfo=None)
    pref = db.execute(
        select(DoctorPreference).where(
            DoctorPreference.doctor_id == context.doctor_id,
            DoctorPreference.hospital_id == context.hospital_id,
        )
    ).scalar_one_or_none()
    if pref is None:
        pref = DoctorPreference(
            doctor_id=context.doctor_id,
            hospital_id=context.hospital_id,
            notify_appointments=payload.notify_appointments,
            notify_investigations=payload.notify_investigations,
            notify_leave_decisions=payload.notify_leave_decisions,
            notify_credentials=payload.notify_credentials,
            compact_schedule_view=payload.compact_schedule_view,
            preferred_language=payload.preferred_language.strip(),
            date_format=payload.date_format.strip(),
            time_format=payload.time_format,
            theme_preference=payload.theme_preference,
            updated_at=now_utc,
        )
        db.add(pref)
    else:
        pref.notify_appointments = payload.notify_appointments
        pref.notify_investigations = payload.notify_investigations
        pref.notify_leave_decisions = payload.notify_leave_decisions
        pref.notify_credentials = payload.notify_credentials
        pref.compact_schedule_view = payload.compact_schedule_view
        pref.preferred_language = payload.preferred_language.strip()
        pref.date_format = payload.date_format.strip()
        pref.time_format = payload.time_format
        pref.theme_preference = payload.theme_preference
        pref.updated_at = now_utc

    db.add(
        AuditEvent(
            actor_user_id=context.user_id,
            event_type="DoctorPreferencesUpdated",
            entity_name="DoctorPreference",
            entity_id=str(context.doctor_id),
            event_summary="Doctor updated notification and portal display preferences.",
            hospital_id=context.hospital_id,
        )
    )
    db.commit()
    return DoctorPreferenceResponse(
        hospital_id=context.hospital_id,
        notify_appointments=bool(pref.notify_appointments),
        notify_investigations=bool(pref.notify_investigations),
        notify_leave_decisions=bool(pref.notify_leave_decisions),
        notify_credentials=bool(pref.notify_credentials),
        compact_schedule_view=bool(pref.compact_schedule_view),
        preferred_language=pref.preferred_language,
        date_format=pref.date_format,
        time_format=pref.time_format,  # type: ignore[arg-type]
        theme_preference=pref.theme_preference,  # type: ignore[arg-type]
        updated_at=_ensure_utc(pref.updated_at),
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
