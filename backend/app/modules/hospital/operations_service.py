"""Hospital-scoped operational service layer for the HospitalAdmin Portal (/api/v1/hospital/*).

Every operation strictly enforces ``context.hospital_id`` from a DB-verified ``HospitalContext``.
Never trusts client-supplied hospital IDs, never exposes SuperAdmin/platform settings, and
explicitly redacts restricted patient PHI/PII (NationalID, Phone, ConsultationNote, Prescription,
MedicalDocument).
"""

from __future__ import annotations

import math
import threading
import uuid
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import func, inspect, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.core.config import get_settings
from app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    DomainValidationError,
    NotFoundError,
)
from app.integrations.email import (
    DisabledEntraInvitationProvider,
    EntraB2BInvitationProvider,
    GraphInvitationRequest,
    MicrosoftGraphInvitationProvider,
)
from app.integrations.email.circuit_breaker import (
    dispatch_graph_invitation_with_circuit_breaker,
)
from app.modules.appointment.models import Appointment, WaitingListEntry
from app.modules.audit.models import AuditEvent
from app.modules.doctor.models import Doctor, DoctorDepartment, DoctorSpecialization
from app.modules.hospital.context import HospitalContext
from app.modules.hospital.invitation_selector import (
    acquire_db_invitation_write_lock,
    acquire_identity_write_lock,
    acquire_invitation_resend_slot,
    build_graph_gateway_error,
    claim_invitation_dispatch_slot,
    derive_invitation_record_status,
    format_public_delivery_detail,
    make_dispatch_lock_detail,
    protect_redeem_url,
    release_invitation_dispatch_slot_if_unfinalized,
    select_current_hospital_admin_invitation,
)
from app.modules.hospital.models import (
    Department,
    DepartmentSpecialization,
    Hospital,
    HospitalAdminInvitation,
    HospitalConfiguration,
    HospitalDoctor,
    HospitalMembership,
    HospitalNameChangeRequest,
    HospitalPatient,
    HospitalSpecialization,
    Specialization,
)
from app.modules.hospital.operations_schemas import (
    AppointmentSlotItem,
    DailyVolumePoint,
    DepartmentPerformanceRow,
    DoctorLeaveCreateRequest,
    DoctorUtilizationRow,
    HospitalAppointmentDetailResponse,
    HospitalAppointmentListResponse,
    HospitalAppointmentRescheduleRequest,
    HospitalAppointmentStatusUpdateRequest,
    HospitalAvailabilityRequestAffectedAppointmentItem,
    HospitalAvailabilityRequestImpactResponse,
    HospitalAvailabilityRequestItem,
    HospitalAvailabilityRequestListResponse,
    HospitalAvailabilityRequestReviewRequest,
    HospitalAvailabilityRequestReviewResponse,
    HospitalAvailabilityRequestSummary,
    HospitalAvailabilityRequestWaitingListItem,
    HospitalDoctorAvailabilityItem,
    HospitalDoctorCreateRequest,
    HospitalDoctorDepartmentRef,
    HospitalDoctorDetailResponse,
    HospitalDoctorLeaveItem,
    HospitalDoctorListResponse,
    HospitalDoctorSpecializationRef,
    HospitalDoctorSummary,
    HospitalDoctorUpdateRequest,
    HospitalDoctorWorkingHourItem,
    HospitalHolidayCreateRequest,
    HospitalHolidayItem,
    HospitalNameChangeRequestCreate,
    HospitalNameChangeRequestItem,
    HospitalNameChangeRequestListResponse,
    HospitalNotificationItem,
    HospitalNotificationsResponse,
    HospitalOperationsOverviewResponse,
    HospitalPatientConsentFlag,
    HospitalPatientDetailResponse,
    HospitalPatientListResponse,
    HospitalPatientSummary,
    HospitalPatientUpdateRequest,
    HospitalPendingTaskItem,
    HospitalPreferencesResponse,
    HospitalPreferencesUpdateRequest,
    HospitalProfileResponse,
    HospitalProfileUpdateRequest,
    HospitalReportsResponse,
    HospitalRescheduleSlotItem,
    HospitalRescheduleSlotListResponse,
    HospitalScheduleBundleResponse,
    HospitalStaffInviteRequest,
    HospitalStaffInviteResponse,
    HospitalStaffListResponse,
    HospitalStaffMemberItem,
    HospitalUpcomingAppointmentItem,
    HospitalWaitingListCreateRequest,
    HospitalWaitingListItem,
    HospitalWaitingListPromoteRequest,
    HospitalWaitingListResponse,
    HospitalWaitingListUpdateRequest,
    SlotGenerateRequest,
    SlotGenerateResponse,
    StatusCountBucket,
    WorkingHourCreateRequest,
    WorkingHourUpdateRequest,
)
from app.modules.hospital.registry import (
    CANONICAL_CONFIG_REGISTRY,
    KEY_ADDRESS_CITY,
    KEY_ADDRESS_COUNTRY,
    KEY_ADDRESS_DISTRICT,
    KEY_ADDRESS_LINE1,
    KEY_ADDRESS_LINE2,
    KEY_ADDRESS_POSTAL_CODE,
    KEY_ADDRESS_STATE,
    KEY_APPT_ALLOW_ONLINE_BOOKING,
    KEY_APPT_ALLOW_WAITING_LIST,
    KEY_APPT_CANCELLATION_WINDOW_HOURS,
    KEY_APPT_DEFAULT_SLOT_MINUTES,
    KEY_APPT_MAX_ADVANCE_DAYS,
    KEY_BRAND_ACCENT_COLOR,
    KEY_BRAND_PRIMARY_COLOR,
    KEY_CONTACT_EMAIL,
    KEY_CONTACT_EMERGENCY_EMAIL,
    KEY_CONTACT_EMERGENCY_PHONE,
    KEY_CONTACT_PHONE,
    KEY_CONTACT_WEBSITE,
    KEY_LOCATION_LATITUDE,
    KEY_LOCATION_LONGITUDE,
    KEY_NOTIF_REMINDER_1H,
    KEY_NOTIF_REMINDER_24H,
    KEY_NOTIF_WAITING_LIST_ALERTS,
    KEY_OPS_CLOSING_TIME,
    KEY_OPS_OPENING_TIME,
    KEY_OPS_WORKING_DAYS,
    KEY_PROFILE_DESCRIPTION,
    KEY_PROFILE_LOGO_URL,
    KEY_PROFILE_NAME,
    KEY_PROFILE_REGISTRATION,
    KEY_PROFILE_TYPE,
    KEY_REGIONAL_DATE_FORMAT,
    KEY_REGIONAL_LOCALE,
    KEY_REGIONAL_TIMEZONE,
    KEY_SCHED_BUFFER_MINUTES,
    KEY_SEC_SESSION_IDLE_MINUTES,
    REQUIRED_DATA_KEYS,
)
from app.modules.identity.doctor_auth_service import DoctorAuthService
from app.modules.identity.models import (
    AuthActionToken,
    Role,
    UserAccount,
    UserLocalCredential,
    UserRole,
)
from app.modules.patient.models import Patient, PatientConsent
from app.modules.platform.schemas import AuditLogItem
from app.modules.platform.service import PENDING_INVITE_PREFIX, _derive_membership_status
from app.modules.scheduling.availability_helpers import (
    ACTIVE_BLOCKING_REQUEST_STATUSES,
    block_overlapping_available_slots,
    count_blocked_slots_in_window,
    has_active_blocking_request_for_slot,
    inclusive_request_date_span,
    is_slot_blocked_by_hospital_schedule,
    list_affected_booked_appointments,
    list_affected_waiting_list,
    list_alternative_slots,
    release_or_block_slot_after_appointment_release,
    resolve_hospital_timezone,
)
from app.modules.scheduling.models import (
    AppointmentSlot,
    DoctorAvailabilityRequest,
    DoctorLeave,
    DoctorWorkingHour,
    HospitalHoliday,
)
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import (
    AccountStatus,
    AvailabilityRequestStatus,
    AvailabilityRequestType,
    IdentityProvider,
)

_HOSPITAL_STAFF_ROLES = (RoleName.HOSPITAL_ADMIN.value, RoleName.DOCTOR.value)
_MANDATORY_CONFIG_KEYS = REQUIRED_DATA_KEYS


def _corr_uuid(value: str | None) -> uuid.UUID | None:
    if not value:
        return None
    try:
        return uuid.UUID(str(value))
    except ValueError:
        return None


def _ensure_hospital_admin_context(context: HospitalContext) -> HospitalContext:
    if context.effective_role != RoleName.HOSPITAL_ADMIN:
        raise AuthorizationError("HospitalAdmin role and verified hospital context are required.")
    return context


_STAFF_INVITE_EMAIL_LOCKS_GUARD = threading.Lock()
_STAFF_INVITE_EMAIL_LOCKS: dict[str, threading.Lock] = {}


def _get_staff_invite_email_lock(email: str) -> threading.Lock:
    key = email.strip().lower()
    with _STAFF_INVITE_EMAIL_LOCKS_GUARD:
        lock = _STAFF_INVITE_EMAIL_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _STAFF_INVITE_EMAIL_LOCKS[key] = lock
        return lock


class HospitalOperationsService:
    """Tenant-isolated service powering all HospitalAdmin workspace operations."""

    def __init__(
        self,
        session: Session,
        *,
        invitation_provider: EntraB2BInvitationProvider | None = None,
    ) -> None:
        self._session = session
        self._invitation_provider = invitation_provider

    @property
    def invitation_provider(self) -> EntraB2BInvitationProvider:
        if self._invitation_provider is None:
            settings = get_settings()
            self._invitation_provider = (
                MicrosoftGraphInvitationProvider(settings)
                if settings.is_graph_invitation_configured
                else DisabledEntraInvitationProvider()
            )
        return self._invitation_provider

    def _add_audit(
        self,
        context: HospitalContext,
        *,
        event_type: str,
        entity_name: str,
        entity_id: str | None,
        summary: str,
        correlation_id: str | None,
    ) -> None:
        self._session.add(
            AuditEvent(
                actor_user_id=context.user_id,
                event_type=event_type[:60],
                entity_name=entity_name[:128],
                entity_id=entity_id[:80] if entity_id else None,
                event_summary=summary[:500],
                correlation_id=_corr_uuid(correlation_id),
                hospital_id=context.hospital_id,
            )
        )

    def _get_hospital(self, hospital_id: int) -> Hospital:
        hosp = self._session.execute(
            select(Hospital).where(Hospital.hospital_id == hospital_id)
        ).scalar_one_or_none()
        if hosp is None:
            raise NotFoundError(f"Hospital {hospital_id} was not found.")
        return hosp

    # ------------------------------------------------------------------
    # Overview & Notifications
    # ------------------------------------------------------------------

    def get_operations_overview(
        self, context: HospitalContext
    ) -> HospitalOperationsOverviewResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        hosp = self._get_hospital(hid)
        today = datetime.now(UTC).date()
        today_start = datetime(today.year, today.month, today.day, 0, 0, 0)
        in_7d_end = today_start + timedelta(days=8)

        registered_patients = int(
            self._session.execute(
                select(func.count(HospitalPatient.hospital_patient_id)).where(
                    HospitalPatient.hospital_id == hid,
                    HospitalPatient.is_active == True,  # noqa: E712
                )
            ).scalar_one()
        )

        # Pending staff invitations for this hospital
        pending_staff_invitations = int(
            self._session.execute(
                select(func.count(HospitalMembership.membership_id))
                .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
                .join(Role, Role.role_id == HospitalMembership.role_id)
                .where(
                    HospitalMembership.hospital_id == hid,
                    Role.role_name.in_(_HOSPITAL_STAFF_ROLES),
                    UserAccount.external_subject_id.startswith(PENDING_INVITE_PREFIX)
                    | (UserAccount.account_status == AccountStatus.PENDING.value),
                )
            ).scalar_one()
        )

        # Configuration completeness
        cfg_rows = self._session.execute(
            select(HospitalConfiguration.config_key, HospitalConfiguration.config_value).where(
                HospitalConfiguration.hospital_id == hid
            )
        ).all()
        cfg_map = {str(k): str(v or "").strip() for k, v in cfg_rows}
        configuration_complete = all(bool(cfg_map.get(k)) for k in _MANDATORY_CONFIG_KEYS)

        # Upcoming holidays & active leaves
        upcoming_holidays_count = int(
            self._session.execute(
                select(func.count(HospitalHoliday.holiday_id)).where(
                    HospitalHoliday.hospital_id == hid,
                    HospitalHoliday.is_active == True,  # noqa: E712
                    HospitalHoliday.holiday_date >= today,
                )
            ).scalar_one()
        )
        active_leaves_count = int(
            self._session.execute(
                select(func.count(DoctorLeave.leave_id)).where(
                    DoctorLeave.hospital_id == hid,
                    DoctorLeave.is_active == True,  # noqa: E712
                    DoctorLeave.end_date >= today,
                )
            ).scalar_one()
        )

        # Doctor availability overview
        hd_rows = self._session.execute(
            select(HospitalDoctor, Doctor)
            .join(Doctor, Doctor.doctor_id == HospitalDoctor.doctor_id)
            .where(HospitalDoctor.hospital_id == hid)
            .order_by(Doctor.first_name.asc(), Doctor.last_name.asc())
        ).all()
        doc_ids = [d.doctor_id for _hd, d in hd_rows]

        dept_map: dict[int, list[str]] = defaultdict(list)
        wh_days_map: dict[int, set[int]] = defaultdict(set)
        leave_today_ids: set[int] = set()
        slots_7d_map: dict[int, int] = defaultdict(int)

        if doc_ids:
            for did, dname in self._session.execute(
                select(DoctorDepartment.doctor_id, Department.department_name)
                .join(Department, Department.department_id == DoctorDepartment.department_id)
                .where(
                    DoctorDepartment.hospital_id == hid,
                    DoctorDepartment.doctor_id.in_(doc_ids),
                    Department.hospital_id == hid,
                )
            ).all():
                dept_map[int(did)].append(str(dname))

            for did, dow in self._session.execute(
                select(DoctorWorkingHour.doctor_id, DoctorWorkingHour.day_of_week).where(
                    DoctorWorkingHour.hospital_id == hid,
                    DoctorWorkingHour.doctor_id.in_(doc_ids),
                    DoctorWorkingHour.is_active == True,  # noqa: E712
                )
            ).all():
                wh_days_map[int(did)].add(int(dow))

            for (did,) in self._session.execute(
                select(DoctorLeave.doctor_id).where(
                    DoctorLeave.hospital_id == hid,
                    DoctorLeave.doctor_id.in_(doc_ids),
                    DoctorLeave.is_active == True,  # noqa: E712
                    DoctorLeave.start_date <= today,
                    DoctorLeave.end_date >= today,
                )
            ).all():
                leave_today_ids.add(int(did))

            for did, cnt in self._session.execute(
                select(AppointmentSlot.doctor_id, func.count(AppointmentSlot.slot_id))
                .where(
                    AppointmentSlot.hospital_id == hid,
                    AppointmentSlot.doctor_id.in_(doc_ids),
                    AppointmentSlot.slot_status == "Available",
                    AppointmentSlot.start_at >= today_start,
                    AppointmentSlot.start_at < in_7d_end,
                )
                .group_by(AppointmentSlot.doctor_id)
            ).all():
                slots_7d_map[int(did)] = int(cnt)

        today_iso_dow = today.isoweekday()
        available_doctors_today = 0
        doctors_with_schedules = 0
        pending_doctors_count = 0
        unscheduled_active_doctors = 0
        doctor_availability: list[HospitalDoctorAvailabilityItem] = []

        for hd, d in hd_rows:
            days_set = wh_days_map.get(d.doctor_id, set())
            on_leave = d.doctor_id in leave_today_ids
            if days_set:
                doctors_with_schedules += 1
            if hd.doctor_status == "Pending":
                pending_doctors_count += 1
            if hd.doctor_status == "Active":
                if not days_set:
                    unscheduled_active_doctors += 1
                if (today_iso_dow in days_set) and not on_leave:
                    available_doctors_today += 1
            if len(doctor_availability) < 8:
                doctor_availability.append(
                    HospitalDoctorAvailabilityItem(
                        doctor_id=d.doctor_id,
                        full_name=f"Dr. {d.first_name} {d.last_name}".strip(),
                        doctor_status=hd.doctor_status,
                        is_online_enabled=bool(hd.is_online_enabled),
                        department_names=dept_map.get(d.doctor_id, []),
                        working_days_count=len(days_set),
                        on_leave_today=on_leave,
                        available_slots_7d=slots_7d_map.get(d.doctor_id, 0),
                    )
                )

        # Upcoming booked appointments (next 6)
        appt_rows = self._session.execute(
            select(Appointment, AppointmentSlot, Doctor, Patient, HospitalPatient)
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .join(Doctor, Doctor.doctor_id == Appointment.doctor_id)
            .join(Patient, Patient.patient_id == Appointment.patient_id)
            .outerjoin(
                HospitalPatient,
                (HospitalPatient.patient_id == Patient.patient_id)
                & (HospitalPatient.hospital_id == hid),
            )
            .where(
                Appointment.hospital_id == hid,
                Appointment.appointment_status == "Booked",
                AppointmentSlot.start_at >= today_start,
            )
            .order_by(AppointmentSlot.start_at.asc())
            .limit(6)
        ).all()

        upcoming_appointments: list[HospitalUpcomingAppointmentItem] = []
        for appt, slot, doc, pat, hp in appt_rows:
            doc_depts = dept_map.get(doc.doctor_id, [])
            upcoming_appointments.append(
                HospitalUpcomingAppointmentItem(
                    appointment_id=appt.appointment_id,
                    slot_id=slot.slot_id,
                    slot_date=slot.start_at.date(),
                    start_time=slot.start_at.time(),
                    end_time=slot.end_at.time(),
                    doctor_id=doc.doctor_id,
                    doctor_name=f"Dr. {doc.first_name} {doc.last_name}".strip(),
                    department_name=doc_depts[0] if doc_depts else None,
                    patient_id=pat.patient_id,
                    patient_name=f"{pat.first_name} {pat.last_name}".strip(),
                    medical_record_number=hp.medical_record_number if hp else None,
                    appointment_mode=appt.appointment_mode,
                    appointment_status=appt.appointment_status,
                    created_at=appt.created_at,
                )
            )

        # Recent hospital-scoped audit activity
        audit_rows = self._session.execute(
            select(AuditEvent, UserAccount)
            .outerjoin(UserAccount, UserAccount.user_id == AuditEvent.actor_user_id)
            .where(AuditEvent.hospital_id == hid)
            .order_by(AuditEvent.occurred_at.desc(), AuditEvent.audit_event_id.desc())
            .limit(8)
        ).all()
        recent_activity = [
            AuditLogItem(
                audit_event_id=a.audit_event_id,
                actor_user_id=a.actor_user_id,
                actor_display_name=u.display_name if u else None,
                actor_email=u.email if u else None,
                event_type=a.event_type,
                entity_name=a.entity_name,
                entity_id=a.entity_id,
                event_summary=a.event_summary,
                occurred_at=a.occurred_at,
                hospital_id=a.hospital_id,
                hospital_code=hosp.hospital_code,
                hospital_name=hosp.hospital_name,
                correlation_id=str(a.correlation_id) if a.correlation_id else None,
                outcome=(
                    "Failure"
                    if "Denied" in a.event_type or "Failed" in a.event_type
                    else "Success"
                ),
            )
            for a, u in audit_rows
        ]

        # Actionable pending administrative tasks from real DB state
        pending_tasks: list[HospitalPendingTaskItem] = []
        if not configuration_complete:
            pending_tasks.append(
                HospitalPendingTaskItem(
                    task_id="cfg-incomplete",
                    category="configuration",
                    severity="warning",
                    title="Complete Hospital Configuration",
                    description=(
                        "Mandatory hospital profile, contact, or address details are incomplete."
                    ),
                    target_path="/hospital/configuration",
                    count=1,
                )
            )
        if pending_staff_invitations > 0:
            pending_tasks.append(
                HospitalPendingTaskItem(
                    task_id="staff-pending",
                    category="staff",
                    severity="warning",
                    title="Pending Staff Invitations",
                    description=(
                        f"{pending_staff_invitations} invited staff member(s) awaiting Entra ID "
                        "redemption."
                    ),
                    target_path="/hospital/staff",
                    count=pending_staff_invitations,
                )
            )
        if pending_doctors_count > 0:
            pending_tasks.append(
                HospitalPendingTaskItem(
                    task_id="doctors-pending",
                    category="doctors",
                    severity="info",
                    title="Doctors Pending Activation",
                    description=(
                        f"{pending_doctors_count} doctor profile(s) are pending activation before "
                        "booking."
                    ),
                    target_path="/hospital/doctors",
                    count=pending_doctors_count,
                )
            )
        if unscheduled_active_doctors > 0:
            pending_tasks.append(
                HospitalPendingTaskItem(
                    task_id="schedules-missing",
                    category="schedules",
                    severity="info",
                    title="Active Doctors Missing Working Hours",
                    description=(
                        f"{unscheduled_active_doctors} active doctor(s) have no recurring weekly "
                        "schedule configured."
                    ),
                    target_path="/hospital/schedules",
                    count=unscheduled_active_doctors,
                )
            )

        if inspect(self._session.get_bind()).has_table("DoctorAvailabilityRequest"):
            emergency_unavail_count = int(
                self._session.execute(
                    select(func.count(DoctorAvailabilityRequest.request_id)).where(
                        DoctorAvailabilityRequest.hospital_id == hid,
                        DoctorAvailabilityRequest.request_status
                        == AvailabilityRequestStatus.EMERGENCY_REPORTED.value,
                    )
                ).scalar_one()
                or 0
            )
            if emergency_unavail_count > 0:
                pending_tasks.insert(
                    0,
                    HospitalPendingTaskItem(
                        task_id="emergency-unavailability",
                        category="schedules",
                        severity="critical",
                        title="Emergency Doctor Unavailability Reported",
                        description=(
                            f"{emergency_unavail_count} emergency unavailability report(s) require "
                            "affected appointment review and resolution."
                        ),
                        target_path="/hospital/schedules",
                        count=emergency_unavail_count,
                    ),
                )
            pending_avail_count = int(
                self._session.execute(
                    select(func.count(DoctorAvailabilityRequest.request_id)).where(
                        DoctorAvailabilityRequest.hospital_id == hid,
                        DoctorAvailabilityRequest.request_status
                        == AvailabilityRequestStatus.PENDING.value,
                    )
                ).scalar_one()
                or 0
            )
            if pending_avail_count > 0:
                pending_tasks.append(
                    HospitalPendingTaskItem(
                        task_id="availability-requests-pending",
                        category="schedules",
                        severity="warning",
                        title="Pending Doctor Availability Requests",
                        description=(
                            f"{pending_avail_count} planned unavailability or schedule-change "
                            "request(s) awaiting administrator review."
                        ),
                        target_path="/hospital/schedules",
                        count=pending_avail_count,
                    )
                )

        appt_status_rows = self._session.execute(
            select(Appointment.appointment_status, func.count(Appointment.appointment_id))
            .where(Appointment.hospital_id == hid)
            .group_by(Appointment.appointment_status)
        ).all()
        appt_status_counts = {str(st): int(cnt) for st, cnt in appt_status_rows}

        return HospitalOperationsOverviewResponse(
            hospital_id=hosp.hospital_id,
            hospital_code=hosp.hospital_code,
            hospital_name=hosp.hospital_name,
            registered_patients=registered_patients,
            pending_staff_invitations=pending_staff_invitations,
            available_doctors_today=available_doctors_today,
            doctors_with_schedules=doctors_with_schedules,
            upcoming_holidays_count=upcoming_holidays_count,
            active_leaves_count=active_leaves_count,
            configuration_complete=configuration_complete,
            completed_appointments=appt_status_counts.get("Completed", 0),
            cancelled_appointments=appt_status_counts.get("Cancelled", 0),
            pending_appointments=appt_status_counts.get("Booked", 0),
            upcoming_appointments=upcoming_appointments,
            doctor_availability=doctor_availability,
            recent_activity=recent_activity,
            pending_tasks=pending_tasks,
            generated_at_utc=datetime.now(UTC),
        )

    def get_notifications(self, context: HospitalContext) -> HospitalNotificationsResponse:
        overview = self.get_operations_overview(context)
        now = datetime.now(UTC)
        items: list[HospitalNotificationItem] = [
            HospitalNotificationItem(
                notification_id=f"task-{t.task_id}",
                category=t.category,
                severity=t.severity,
                title=t.title,
                description=t.description,
                occurred_at=now,
                target_path=t.target_path,
            )
            for t in overview.pending_tasks
        ]
        for ev in overview.recent_activity[:5]:
            items.append(
                HospitalNotificationItem(
                    notification_id=f"audit-{ev.audit_event_id}",
                    category="audit",
                    severity="warning" if ev.outcome != "Success" else "info",
                    title=ev.event_type,
                    description=ev.event_summary,
                    occurred_at=ev.occurred_at,
                    target_path="/hospital/audit-logs",
                )
            )
        return HospitalNotificationsResponse(items=items, total=len(items))

    # ------------------------------------------------------------------
    # Doctors Management (strictly scoped to context.hospital_id)
    # ------------------------------------------------------------------

    def _build_doctor_summary(
        self,
        hid: int,
        hd: HospitalDoctor,
        doc: Doctor,
        user: UserAccount,
        *,
        dept_map: dict[int, list[HospitalDoctorDepartmentRef]],
        spec_map: dict[int, list[HospitalDoctorSpecializationRef]],
        wh_count_map: dict[int, int],
        appt_count_map: dict[int, int],
    ) -> HospitalDoctorSummary:
        return HospitalDoctorSummary(
            doctor_id=doc.doctor_id,
            user_id=user.user_id,
            hospital_doctor_id=hd.hospital_doctor_id,
            first_name=doc.first_name,
            last_name=doc.last_name,
            full_name=f"Dr. {doc.first_name} {doc.last_name}".strip(),
            professional_registration_no=doc.professional_registration_no,
            profile_summary=doc.profile_summary,
            email=user.email,
            account_status=user.account_status,
            identity_linked=not user.external_subject_id.startswith(PENDING_INVITE_PREFIX),
            doctor_status=hd.doctor_status,
            is_online_enabled=bool(hd.is_online_enabled),
            joined_at=hd.joined_at,
            departments=dept_map.get(doc.doctor_id, []),
            specializations=spec_map.get(doc.doctor_id, []),
            working_hours_count=wh_count_map.get(doc.doctor_id, 0),
            upcoming_appointments_count=appt_count_map.get(doc.doctor_id, 0),
        )

    def _load_doctor_relations(
        self, hid: int, doc_ids: list[int]
    ) -> tuple[
        dict[int, list[HospitalDoctorDepartmentRef]],
        dict[int, list[HospitalDoctorSpecializationRef]],
        dict[int, int],
        dict[int, int],
    ]:
        dept_map: dict[int, list[HospitalDoctorDepartmentRef]] = defaultdict(list)
        spec_map: dict[int, list[HospitalDoctorSpecializationRef]] = defaultdict(list)
        wh_count_map: dict[int, int] = defaultdict(int)
        appt_count_map: dict[int, int] = defaultdict(int)
        if not doc_ids:
            return dept_map, spec_map, wh_count_map, appt_count_map

        for did, dept in self._session.execute(
            select(DoctorDepartment.doctor_id, Department)
            .join(Department, Department.department_id == DoctorDepartment.department_id)
            .where(
                DoctorDepartment.hospital_id == hid,
                Department.hospital_id == hid,
                DoctorDepartment.doctor_id.in_(doc_ids),
            )
            .order_by(Department.department_name.asc())
        ).all():
            dept_map[int(did)].append(
                HospitalDoctorDepartmentRef(
                    department_id=dept.department_id,
                    department_name=dept.department_name,
                    is_active=bool(dept.is_active),
                )
            )

        for did, spec in self._session.execute(
            select(DoctorSpecialization.doctor_id, Specialization)
            .join(
                Specialization,
                Specialization.specialization_id == DoctorSpecialization.specialization_id,
            )
            .where(DoctorSpecialization.doctor_id.in_(doc_ids))
            .order_by(Specialization.specialization_name.asc())
        ).all():
            spec_map[int(did)].append(
                HospitalDoctorSpecializationRef(
                    specialization_id=spec.specialization_id,
                    specialization_name=spec.specialization_name,
                    is_active=bool(spec.is_active),
                )
            )

        for did, cnt in self._session.execute(
            select(DoctorWorkingHour.doctor_id, func.count(DoctorWorkingHour.working_hour_id))
            .where(
                DoctorWorkingHour.hospital_id == hid,
                DoctorWorkingHour.doctor_id.in_(doc_ids),
                DoctorWorkingHour.is_active == True,  # noqa: E712
            )
            .group_by(DoctorWorkingHour.doctor_id)
        ).all():
            wh_count_map[int(did)] = int(cnt)

        today = datetime.now(UTC).date()
        today_start = datetime(today.year, today.month, today.day, 0, 0, 0)
        for did, cnt in self._session.execute(
            select(Appointment.doctor_id, func.count(Appointment.appointment_id))
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .where(
                Appointment.hospital_id == hid,
                Appointment.doctor_id.in_(doc_ids),
                Appointment.appointment_status == "Booked",
                AppointmentSlot.start_at >= today_start,
            )
            .group_by(Appointment.doctor_id)
        ).all():
            appt_count_map[int(did)] = int(cnt)

        return dept_map, spec_map, wh_count_map, appt_count_map

    def list_doctors(
        self,
        context: HospitalContext,
        *,
        search: str | None = None,
        doctor_status: str | None = None,
        department_id: int | None = None,
        specialization_id: int | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> HospitalDoctorListResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        filters: list[ColumnElement[bool]] = [HospitalDoctor.hospital_id == hid]

        if doctor_status:
            filters.append(HospitalDoctor.doctor_status == doctor_status)
        if search:
            term = search.strip().lower()
            if term:
                filters.append(
                    func.lower(Doctor.first_name).contains(term, autoescape=True)
                    | func.lower(Doctor.last_name).contains(term, autoescape=True)
                    | func.lower(Doctor.professional_registration_no).contains(
                        term, autoescape=True
                    )
                    | func.lower(func.coalesce(UserAccount.email, "")).contains(
                        term, autoescape=True
                    )
                )
        if department_id is not None:
            dept_doc_ids = select(DoctorDepartment.doctor_id).where(
                DoctorDepartment.hospital_id == hid,
                DoctorDepartment.department_id == department_id,
            )
            filters.append(Doctor.doctor_id.in_(dept_doc_ids))
        if specialization_id is not None:
            spec_doc_ids = select(DoctorSpecialization.doctor_id).where(
                DoctorSpecialization.specialization_id == specialization_id
            )
            filters.append(Doctor.doctor_id.in_(spec_doc_ids))

        total = int(
            self._session.execute(
                select(func.count(HospitalDoctor.hospital_doctor_id))
                .join(Doctor, Doctor.doctor_id == HospitalDoctor.doctor_id)
                .join(UserAccount, UserAccount.user_id == Doctor.user_id)
                .where(*filters)
            ).scalar_one()
        )
        rows = self._session.execute(
            select(HospitalDoctor, Doctor, UserAccount)
            .join(Doctor, Doctor.doctor_id == HospitalDoctor.doctor_id)
            .join(UserAccount, UserAccount.user_id == Doctor.user_id)
            .where(*filters)
            .order_by(Doctor.first_name.asc(), Doctor.last_name.asc(), Doctor.doctor_id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()

        doc_ids = [d.doctor_id for _hd, d, _u in rows]
        dept_map, spec_map, wh_map, appt_map = self._load_doctor_relations(hid, doc_ids)
        items = [
            self._build_doctor_summary(
                hid,
                hd,
                doc,
                user,
                dept_map=dept_map,
                spec_map=spec_map,
                wh_count_map=wh_map,
                appt_count_map=appt_map,
            )
            for hd, doc, user in rows
        ]
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return HospitalDoctorListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    def _get_hospital_doctor_row(
        self, hid: int, doctor_id: int
    ) -> tuple[HospitalDoctor, Doctor, UserAccount]:
        row = self._session.execute(
            select(HospitalDoctor, Doctor, UserAccount)
            .join(Doctor, Doctor.doctor_id == HospitalDoctor.doctor_id)
            .join(UserAccount, UserAccount.user_id == Doctor.user_id)
            .where(
                HospitalDoctor.hospital_id == hid,
                HospitalDoctor.doctor_id == doctor_id,
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"Doctor {doctor_id} was not found in this hospital.")
        return row[0], row[1], row[2]

    def get_doctor_detail(
        self, context: HospitalContext, doctor_id: int
    ) -> HospitalDoctorDetailResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        hd, doc, user = self._get_hospital_doctor_row(hid, doctor_id)
        dept_map, spec_map, wh_map, appt_map = self._load_doctor_relations(hid, [doctor_id])
        summary = self._build_doctor_summary(
            hid,
            hd,
            doc,
            user,
            dept_map=dept_map,
            spec_map=spec_map,
            wh_count_map=wh_map,
            appt_count_map=appt_map,
        )
        full_name = summary.full_name

        wh_rows = list(
            self._session.execute(
                select(DoctorWorkingHour)
                .where(
                    DoctorWorkingHour.hospital_id == hid,
                    DoctorWorkingHour.doctor_id == doctor_id,
                )
                .order_by(DoctorWorkingHour.day_of_week.asc(), DoctorWorkingHour.start_time.asc())
            ).scalars()
        )
        leave_rows = list(
            self._session.execute(
                select(DoctorLeave)
                .where(
                    DoctorLeave.hospital_id == hid,
                    DoctorLeave.doctor_id == doctor_id,
                )
                .order_by(DoctorLeave.start_date.desc())
            ).scalars()
        )
        slot_counts = Counter(
            str(s)
            for (s,) in self._session.execute(
                select(AppointmentSlot.slot_status).where(
                    AppointmentSlot.hospital_id == hid,
                    AppointmentSlot.doctor_id == doctor_id,
                )
            ).all()
        )
        appt_counts = Counter(
            str(s)
            for (s,) in self._session.execute(
                select(Appointment.appointment_status).where(
                    Appointment.hospital_id == hid,
                    Appointment.doctor_id == doctor_id,
                )
            ).all()
        )

        return HospitalDoctorDetailResponse(
            **summary.model_dump(),
            working_hours=[
                HospitalDoctorWorkingHourItem(
                    working_hour_id=w.working_hour_id,
                    doctor_id=w.doctor_id,
                    doctor_name=full_name,
                    day_of_week=w.day_of_week,
                    start_time=w.start_time,
                    end_time=w.end_time,
                    is_active=bool(w.is_active),
                )
                for w in wh_rows
            ],
            leaves=[
                HospitalDoctorLeaveItem(
                    leave_id=lv.leave_id,
                    doctor_id=lv.doctor_id,
                    doctor_name=full_name,
                    start_date=lv.start_date,
                    end_date=lv.end_date,
                    leave_reason=lv.leave_reason,
                    is_active=bool(lv.is_active),
                )
                for lv in leave_rows
            ],
            total_slots=sum(slot_counts.values()),
            available_slots=slot_counts.get("Available", 0),
            reserved_slots=slot_counts.get("Reserved", 0),
            booked_appointments=appt_counts.get("Booked", 0),
            completed_appointments=appt_counts.get("Completed", 0),
        )

    def _validate_hospital_departments(self, hid: int, department_ids: list[int]) -> list[int]:
        unique_ids = sorted({int(d) for d in department_ids})
        if not unique_ids:
            return []
        rows = self._session.execute(
            select(Department.department_id, Department.is_active).where(
                Department.hospital_id == hid,
                Department.department_id.in_(unique_ids),
            )
        ).all()
        if len(rows) != len(unique_ids):
            raise NotFoundError("One or more departments do not belong to this hospital.")
        inactive = [int(did) for did, active in rows if not bool(active)]
        if inactive:
            raise DomainValidationError(
                "Inactive departments cannot be assigned to a doctor.",
                error_code="inactive_department",
            )
        return unique_ids

    def _validate_hospital_specializations(
        self, hid: int, specialization_ids: list[int], department_ids: list[int]
    ) -> list[int]:
        unique_ids = sorted({int(s) for s in specialization_ids})
        if not unique_ids:
            return []
        found_specs = list(
            self._session.execute(
                select(
                    Specialization.specialization_id,
                    Specialization.is_active,
                    Specialization.source_type,
                    Specialization.hospital_id,
                ).where(
                    Specialization.specialization_id.in_(unique_ids),
                    (Specialization.hospital_id.is_(None))
                    | (Specialization.hospital_id == hid),
                )
            ).all()
        )
        if len(found_specs) != len(unique_ids):
            raise NotFoundError("One or more selected specializations were not found.")
        inactive_global = [int(sid) for sid, active, _, _ in found_specs if not bool(active)]
        if inactive_global:
            raise DomainValidationError(
                "Inactive specializations cannot be assigned to a doctor.",
                error_code="inactive_specialization",
            )

        # Check hospital-level adoption/activation if HospitalSpecialization rows exist
        hosp_rows = self._session.execute(
            select(
                HospitalSpecialization.specialization_id, HospitalSpecialization.is_active
            ).where(
                HospitalSpecialization.hospital_id == hid,
                HospitalSpecialization.specialization_id.in_(unique_ids),
            )
        ).all()
        hosp_map = {int(sid): bool(active) for sid, active in hosp_rows}
        for sid, _active, source_type, _owner_hid in found_specs:
            if source_type == "HospitalLocal" and sid not in hosp_map:
                raise NotFoundError("One or more selected specializations were not found.")
            if sid in hosp_map and not hosp_map[sid]:
                raise DomainValidationError(
                    "Inactive hospital specializations cannot be assigned to a doctor.",
                    error_code="inactive_hospital_specialization",
                )

        # Enforce Department-Specialization hierarchy when DepartmentSpecialization links exist
        try:
            any_hosp_links = (
                self._session.execute(
                    select(DepartmentSpecialization.department_specialization_id)
                    .where(
                        DepartmentSpecialization.hospital_id == hid,
                        DepartmentSpecialization.is_active == True,  # noqa: E712
                    )
                    .limit(1)
                ).scalar_one_or_none()
                is not None
            )
            if any_hosp_links:
                if not department_ids:
                    raise DomainValidationError(
                        "Select at least one department compatible with the chosen "
                        "specializations.",
                        error_code="department_specialization_mismatch",
                    )
                allowed_specs = set(
                    self._session.execute(
                        select(DepartmentSpecialization.specialization_id).where(
                            DepartmentSpecialization.hospital_id == hid,
                            DepartmentSpecialization.department_id.in_(department_ids),
                            DepartmentSpecialization.is_active == True,  # noqa: E712
                        )
                    ).scalars()
                )
                incompatible = [sid for sid in unique_ids if sid not in allowed_specs]
                if incompatible:
                    raise DomainValidationError(
                        "One or more specializations are not associated with the doctor's "
                        "selected departments.",
                        error_code="department_specialization_mismatch",
                    )
        except OperationalError:
            pass

        return unique_ids

    def create_doctor(
        self,
        context: HospitalContext,
        payload: HospitalDoctorCreateRequest,
        correlation_id: str | None,
    ) -> HospitalDoctorSummary:
        _ensure_hospital_admin_context(context)
        with _get_staff_invite_email_lock(payload.email):
            return self._create_doctor_locked(context, payload, correlation_id)

    def _create_doctor_locked(
        self,
        context: HospitalContext,
        payload: HospitalDoctorCreateRequest,
        correlation_id: str | None,
    ) -> HospitalDoctorSummary:
        hid = context.hospital_id
        dept_ids = self._validate_hospital_departments(hid, payload.department_ids)
        spec_ids = self._validate_hospital_specializations(
            hid, payload.specialization_ids, dept_ids
        )

        self._session.rollback()
        acquire_identity_write_lock(
            self._session,
            identity_provider=IdentityProvider.ENTRA_ID.value,
            email=payload.email,
        )

        role = self._session.execute(
            select(Role).where(Role.role_name == RoleName.DOCTOR.value)
        ).scalar_one_or_none()
        if role is None:
            raise NotFoundError("Doctor role was not found.")

        existing_doc = self._session.execute(
            select(Doctor).where(
                func.lower(Doctor.professional_registration_no)
                == payload.professional_registration_no.lower()
            )
        ).scalar_one_or_none()

        if existing_doc is not None:
            dup_aff = self._session.execute(
                select(HospitalDoctor.hospital_doctor_id).where(
                    HospitalDoctor.hospital_id == hid,
                    HospitalDoctor.doctor_id == existing_doc.doctor_id,
                )
            ).scalar_one_or_none()
            if dup_aff is not None:
                raise ConflictError(
                    "A doctor with this registration number is already in this hospital."
                )
            doc = existing_doc
            user = self._session.execute(
                select(UserAccount).where(UserAccount.user_id == doc.user_id)
            ).scalar_one()
            if user.email and user.email.strip().lower() != payload.email:
                raise ConflictError(
                    "A doctor with this registration number is already registered under a "
                    "different email address."
                )
            if user.account_status == AccountStatus.DEPROVISIONED.value:
                raise DomainValidationError(
                    "This user account is deprovisioned. Contact platform administration to "
                    "restore the account before granting hospital access."
                )
            if user.account_status in (
                AccountStatus.SUSPENDED.value,
                AccountStatus.DISABLED.value,
            ):
                raise DomainValidationError(
                    "This user account is suspended or disabled."
                )
        else:
            existing_user = self._session.execute(
                select(UserAccount).where(
                    UserAccount.identity_provider == IdentityProvider.ENTRA_ID.value,
                    func.lower(UserAccount.email) == payload.email,
                )
            ).scalar_one_or_none()
            if existing_user is None:
                user = UserAccount(
                    identity_provider=IdentityProvider.ENTRA_ID.value,
                    external_subject_id=f"{PENDING_INVITE_PREFIX}{uuid.uuid4()}",
                    email=payload.email,
                    display_name=f"Dr. {payload.first_name} {payload.last_name}".strip(),
                    account_status=AccountStatus.PENDING.value,
                )
                self._session.add(user)
                self._session.flush()
            else:
                user = existing_user
                has_super_admin = self._session.execute(
                    select(UserRole.user_role_id)
                    .join(Role, Role.role_id == UserRole.role_id)
                    .where(
                        UserRole.user_id == user.user_id,
                        UserRole.is_active == True,  # noqa: E712
                        Role.role_name == RoleName.SUPER_ADMIN.value,
                    )
                ).scalar_one_or_none()
                if has_super_admin is not None:
                    raise DomainValidationError(
                        "SuperAdmin accounts cannot be onboarded as Doctor. Keep platform "
                        "governance and clinical accounts separate."
                    )
                if user.account_status == AccountStatus.DEPROVISIONED.value:
                    raise DomainValidationError(
                        "This user account is deprovisioned. Contact platform administration "
                        "to restore the account before granting hospital access."
                    )
                if user.account_status in (
                    AccountStatus.SUSPENDED.value,
                    AccountStatus.DISABLED.value,
                ):
                    raise DomainValidationError(
                        "This user account is suspended or disabled."
                    )
                existing_user_doc = self._session.execute(
                    select(Doctor).where(Doctor.user_id == user.user_id)
                ).scalar_one_or_none()
                if existing_user_doc is not None:
                    raise ConflictError(
                        "A doctor profile already exists for this email address."
                    )

            doc = Doctor(
                user_id=user.user_id,
                first_name=payload.first_name,
                last_name=payload.last_name,
                professional_registration_no=payload.professional_registration_no,
                profile_summary=payload.profile_summary,
                is_online_enabled=payload.is_online_enabled,
                doctor_status=payload.doctor_status,
            )
            self._session.add(doc)
            self._session.flush()

        # Assign Doctor role only (never SuperAdmin)
        ur = self._session.execute(
            select(UserRole).where(
                UserRole.user_id == user.user_id, UserRole.role_id == role.role_id
            )
        ).scalar_one_or_none()
        if ur is None:
            self._session.add(UserRole(user_id=user.user_id, role_id=role.role_id, is_active=True))
        elif not ur.is_active:
            ur.is_active = True

        linked = not user.external_subject_id.startswith(PENDING_INVITE_PREFIX)
        effective_status = payload.doctor_status
        if payload.send_invitation and not linked:
            # Never activate a doctor before verified Entra identity onboarding
            effective_status = "Pending"

        hd = HospitalDoctor(
            hospital_id=hid,
            doctor_id=doc.doctor_id,
            doctor_status=effective_status,
            is_online_enabled=payload.is_online_enabled,
        )
        self._session.add(hd)

        hm = self._session.execute(
            select(HospitalMembership).where(
                HospitalMembership.hospital_id == hid,
                HospitalMembership.user_id == user.user_id,
                HospitalMembership.role_id == role.role_id,
            )
        ).scalar_one_or_none()
        if hm is None:
            hm = HospitalMembership(
                hospital_id=hid,
                user_id=user.user_id,
                role_id=role.role_id,
                is_active=effective_status == "Active" and linked,
            )
            self._session.add(hm)
            self._session.flush()
        else:
            hm.is_active = effective_status == "Active" and linked

        for dept_id in dept_ids:
            self._session.add(
                DoctorDepartment(doctor_id=doc.doctor_id, department_id=dept_id, hospital_id=hid)
            )
        for spec_id in spec_ids:
            exists_ds = self._session.execute(
                select(DoctorSpecialization.doctor_id).where(
                    DoctorSpecialization.doctor_id == doc.doctor_id,
                    DoctorSpecialization.specialization_id == spec_id,
                )
            ).scalar_one_or_none()
            if exists_ds is None:
                self._session.add(
                    DoctorSpecialization(doctor_id=doc.doctor_id, specialization_id=spec_id)
                )

        self._session.flush()
        inv_status: str | None = None
        del_status: str | None = None
        del_detail: str | None = None
        if payload.send_invitation:
            settings = get_settings()
            raw_methods = (
                list(dict.fromkeys(payload.auth_methods))
                if payload.auth_methods is not None
                else [payload.auth_method]
            )
            if not raw_methods:
                raise DomainValidationError(
                    "Select at least one authentication method when sending a doctor invitation."
                )
            now_utc = datetime.now(UTC)
            expires_at = now_utc + timedelta(days=settings.invitation_expiry_days)
            redirect_url = settings.mediconnect_invitation_redirect_url.strip()
            hosp = self._get_hospital(hid)
            if linked and user.account_status == AccountStatus.ACTIVE.value:
                inv_record = HospitalAdminInvitation(
                    hospital_id=hid,
                    membership_id=hm.membership_id,
                    user_id=user.user_id,
                    invited_email=payload.email,
                    display_name=user.display_name,
                    invitation_status="Accepted",
                    delivery_status="membership_active",
                    delivery_detail="Existing verified Microsoft Entra identity activated.",
                    invited_user_entra_oid=user.external_subject_id,
                    redirect_url=redirect_url,
                    send_count=0,
                    expires_at=expires_at,
                    redeemed_at=now_utc,
                    invited_by_user_id=context.user_id,
                )
                self._session.add(inv_record)
                self._session.flush()
                from app.modules.identity.models import DoctorInvitationAuthMethod

                for m in raw_methods:
                    self._session.add(
                        DoctorInvitationAuthMethod(
                            invitation_id=inv_record.invitation_id,
                            auth_method=m,
                            is_enabled=True,
                        )
                    )
            elif "local_password" in raw_methods or "google_oauth" in raw_methods:
                activation_redirect = (
                    f"{settings.doctor_portal_base_url.strip().rstrip('/')}/auth/activate"
                )
                inv_record = HospitalAdminInvitation(
                    hospital_id=hid,
                    membership_id=hm.membership_id,
                    user_id=user.user_id,
                    invited_email=payload.email,
                    display_name=user.display_name,
                    invitation_status="Pending",
                    delivery_status="not_configured",
                    delivery_detail="Issuing MediConnect Doctor activation link.",
                    redirect_url=activation_redirect,
                    send_count=0,
                    last_sent_at=None,
                    expires_at=expires_at,
                    invited_by_user_id=context.user_id,
                )
                self._session.add(inv_record)
                self._session.flush()
                from app.modules.identity.models import DoctorInvitationAuthMethod

                for m in raw_methods:
                    self._session.add(
                        DoctorInvitationAuthMethod(
                            invitation_id=inv_record.invitation_id,
                            auth_method=m,
                            is_enabled=True,
                        )
                    )
                DoctorAuthService(self._session).create_doctor_activation_token_and_send_email(
                    user=user,
                    hospital=hosp,
                    membership=hm,
                    invitation=inv_record,
                    inviter_name="Hospital Administrator",
                    invited_by_user_id=context.user_id,
                    correlation_id=correlation_id,
                )
                inv_status = inv_record.invitation_status
                del_status = inv_record.delivery_status
                del_detail = inv_record.delivery_detail
            else:
                # Commit doctor + membership + invitation reservation BEFORE calling Graph
                lease_token = uuid.uuid4().hex
                inv_record = HospitalAdminInvitation(
                    hospital_id=hid,
                    membership_id=hm.membership_id,
                    user_id=user.user_id,
                    invited_email=payload.email,
                    display_name=user.display_name,
                    invitation_status="Pending",
                    delivery_status="not_configured",
                    delivery_detail=make_dispatch_lock_detail(lease_token),
                    redirect_url=redirect_url,
                    send_count=0,
                    expires_at=expires_at,
                    invited_by_user_id=context.user_id,
                )
                self._session.add(inv_record)
                self._session.flush()
                from app.modules.identity.models import DoctorInvitationAuthMethod

                for m in raw_methods:
                    self._session.add(
                        DoctorInvitationAuthMethod(
                            invitation_id=inv_record.invitation_id,
                            auth_method=m,
                            is_enabled=True,
                        )
                    )
                self._session.commit()
                reserved_inv_id = inv_record.invitation_id
                doc_id = doc.doctor_id
                doc_first = doc.first_name
                doc_last = doc.last_name
                doc_reg = doc.professional_registration_no

                try:
                    graph_res = dispatch_graph_invitation_with_circuit_breaker(
                        self._session,
                        provider=self.invitation_provider,
                        request=GraphInvitationRequest(
                            invited_email=payload.email,
                            display_name=user.display_name,
                            hospital_name=hosp.hospital_name,
                            hospital_code=hosp.hospital_code,
                            redirect_url=redirect_url,
                            from_name=settings.email_from_name,
                            expires_at=expires_at,
                            role_label="Doctor",
                        ),
                        settings=settings,
                    )
                except Exception:
                    release_invitation_dispatch_slot_if_unfinalized(
                        self._session,
                        invitation_id=reserved_inv_id,
                        lease_token=lease_token,
                    )
                    raise

                if graph_res.outcome == "already_redeemed":
                    inv_db_status = "Pending"
                    deliv_status = "invitation_redeemed"
                elif graph_res.outcome == "invitation_created":
                    inv_db_status = "Pending"
                    deliv_status = "invitation_created"
                elif graph_res.outcome == "email_delivery_failed":
                    inv_db_status = "Pending"
                    deliv_status = "delivery_failed"
                elif graph_res.outcome == "not_configured":
                    inv_db_status = "Pending"
                    deliv_status = "not_configured"
                else:
                    inv_db_status = "Failed"
                    deliv_status = "delivery_failed"

                sent_ok = deliv_status in ("invitation_created", "invitation_redeemed")
                inv_record = self._session.execute(
                    select(HospitalAdminInvitation).where(
                        HospitalAdminInvitation.invitation_id == reserved_inv_id
                    )
                ).scalar_one()
                inv_record.invitation_status = inv_db_status
                inv_record.delivery_status = deliv_status
                inv_record.delivery_detail = (
                    graph_res.error_detail[:500] if graph_res.error_detail else None
                )
                inv_record.graph_invitation_id = graph_res.graph_invitation_id
                inv_record.graph_request_id = graph_res.graph_request_id
                inv_record.graph_correlation_id = graph_res.graph_correlation_id
                inv_record.graph_error_code = graph_res.graph_error_code or graph_res.error_code
                inv_record.invite_redeem_url_protected = protect_redeem_url(
                    graph_res.invite_redeem_url
                )
                inv_record.email_delivery_status = graph_res.email_delivery_status or (
                    "not_configured" if deliv_status == "not_configured" else "not_sent"
                )
                inv_record.email_provider = graph_res.email_provider
                inv_record.email_provider_message_id = graph_res.email_provider_message_id
                inv_record.email_delivery_detail = (
                    graph_res.email_delivery_detail[:500]
                    if graph_res.email_delivery_detail
                    else None
                )
                inv_record.email_last_attempt_at = (
                    now_utc
                    if graph_res.email_delivery_status in ("sent", "accepted", "email_failed")
                    else None
                )
                inv_record.invited_user_entra_oid = graph_res.invited_user_oid
                inv_record.send_count = (
                    1 if (sent_ok or bool(graph_res.graph_invitation_id)) else 0
                )
                inv_record.last_sent_at = (
                    now_utc if (sent_ok or bool(graph_res.graph_invitation_id)) else None
                )
                inv_record.updated_at = now_utc
                doc = self._session.execute(
                    select(Doctor).where(Doctor.doctor_id == doc_id)
                ).scalar_one()
                doc.first_name = doc_first
                doc.last_name = doc_last
                doc.professional_registration_no = doc_reg
            inv_status = inv_record.invitation_status
            del_status = inv_record.delivery_status
            del_detail = inv_record.delivery_detail

        self._add_audit(
            context,
            event_type="HospitalDoctorOnboarded",
            entity_name="Doctor",
            entity_id=str(doc.doctor_id),
            summary=(
                f"Onboarded Dr. {doc.first_name} {doc.last_name} "
                f"(reg={doc.professional_registration_no}) in hospital #{hid}."
            ),
            correlation_id=correlation_id,
        )
        self._session.commit()
        self._session.refresh(hd)
        dept_map, spec_map, wh_map, appt_map = self._load_doctor_relations(hid, [doc.doctor_id])
        summary = self._build_doctor_summary(
            hid,
            hd,
            doc,
            user,
            dept_map=dept_map,
            spec_map=spec_map,
            wh_count_map=wh_map,
            appt_count_map=appt_map,
        )
        if payload.send_invitation:
            summary.membership_id = hm.membership_id
            summary.invitation_status = inv_status  # type: ignore[assignment]
            summary.delivery_status = del_status  # type: ignore[assignment]
            summary.delivery_detail = del_detail
        return summary

    def update_doctor(
        self,
        context: HospitalContext,
        doctor_id: int,
        payload: HospitalDoctorUpdateRequest,
        correlation_id: str | None,
    ) -> HospitalDoctorSummary:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        hd, doc, user = self._get_hospital_doctor_row(hid, doctor_id)

        if payload.first_name is not None:
            doc.first_name = payload.first_name
        if payload.last_name is not None:
            doc.last_name = payload.last_name
        if payload.professional_registration_no is not None:
            dup = self._session.execute(
                select(Doctor.doctor_id).where(
                    func.lower(Doctor.professional_registration_no)
                    == payload.professional_registration_no.lower(),
                    Doctor.doctor_id != doc.doctor_id,
                )
            ).scalar_one_or_none()
            if dup is not None:
                raise ConflictError("Professional registration number is already in use.")
            doc.professional_registration_no = payload.professional_registration_no
        if "profile_summary" in payload.model_fields_set:
            doc.profile_summary = payload.profile_summary
        if payload.is_online_enabled is not None:
            hd.is_online_enabled = payload.is_online_enabled
            doc.is_online_enabled = payload.is_online_enabled
        if payload.doctor_status is not None:
            hd.doctor_status = payload.doctor_status

        self._add_audit(
            context,
            event_type="HospitalDoctorUpdated",
            entity_name="Doctor",
            entity_id=str(doc.doctor_id),
            summary=f"Updated doctor Dr. {doc.first_name} {doc.last_name} in hospital #{hid}.",
            correlation_id=correlation_id,
        )
        self._session.commit()
        dept_map, spec_map, wh_map, appt_map = self._load_doctor_relations(hid, [doc.doctor_id])
        return self._build_doctor_summary(
            hid,
            hd,
            doc,
            user,
            dept_map=dept_map,
            spec_map=spec_map,
            wh_count_map=wh_map,
            appt_count_map=appt_map,
        )

    def set_doctor_status(
        self,
        context: HospitalContext,
        doctor_id: int,
        doctor_status: str,
        correlation_id: str | None,
    ) -> HospitalDoctorSummary:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        hd, doc, user = self._get_hospital_doctor_row(hid, doctor_id)
        hd.doctor_status = doctor_status
        role = self._session.execute(
            select(Role).where(Role.role_name == RoleName.DOCTOR.value)
        ).scalar_one_or_none()
        if role is not None:
            hm = self._session.execute(
                select(HospitalMembership).where(
                    HospitalMembership.hospital_id == hid,
                    HospitalMembership.user_id == user.user_id,
                    HospitalMembership.role_id == role.role_id,
                )
            ).scalar_one_or_none()
            if hm is not None:
                hm.is_active = doctor_status == "Active"
        self._add_audit(
            context,
            event_type="HospitalDoctorStatusChanged",
            entity_name="Doctor",
            entity_id=str(doc.doctor_id),
            summary=f"Set Dr. {doc.first_name} {doc.last_name} status to '{doctor_status}'.",
            correlation_id=correlation_id,
        )
        self._session.commit()
        dept_map, spec_map, wh_map, appt_map = self._load_doctor_relations(hid, [doc.doctor_id])
        return self._build_doctor_summary(
            hid,
            hd,
            doc,
            user,
            dept_map=dept_map,
            spec_map=spec_map,
            wh_count_map=wh_map,
            appt_count_map=appt_map,
        )

    def revoke_doctor_invitation(
        self,
        context: HospitalContext,
        doctor_id: int,
        correlation_id: str | None,
    ) -> HospitalDoctorSummary:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        hd, doc, user = self._get_hospital_doctor_row(hid, doctor_id)
        now = datetime.now(UTC)

        inv = self._session.execute(
            select(HospitalAdminInvitation)
            .where(
                HospitalAdminInvitation.hospital_id == hid,
                HospitalAdminInvitation.user_id == user.user_id,
                HospitalAdminInvitation.revoked_at.is_(None),
                HospitalAdminInvitation.invitation_status.in_(("Pending", "Failed")),
            )
            .order_by(HospitalAdminInvitation.invitation_id.desc())
        ).scalar_one_or_none()
        if inv is None:
            raise ConflictError("No pending doctor invitation is active to revoke.")

        inv.invitation_status = "Revoked"
        inv.revoked_at = now
        inv.updated_at = now
        from app.modules.identity.models import AuthActionToken

        pending_tokens = self._session.execute(
            select(AuthActionToken).where(
                AuthActionToken.invitation_id == inv.invitation_id,
                AuthActionToken.status == "Pending",
            )
        ).scalars().all()
        for tok in pending_tokens:
            tok.status = "Revoked"
            tok.revoked_at = now

        self._add_audit(
            context,
            event_type="DoctorInvitationRevoked",
            entity_name="HospitalAdminInvitation",
            entity_id=str(inv.invitation_id),
            summary=f"Revoked pending doctor invitation for Dr. {doc.first_name} {doc.last_name}.",
            correlation_id=correlation_id,
        )
        self._session.commit()
        dept_map, spec_map, wh_map, appt_map = self._load_doctor_relations(hid, [doc.doctor_id])
        return self._build_doctor_summary(
            hid,
            hd,
            doc,
            user,
            dept_map=dept_map,
            spec_map=spec_map,
            wh_count_map=wh_map,
            appt_count_map=appt_map,
        )

    def replace_doctor_departments(
        self,
        context: HospitalContext,
        doctor_id: int,
        department_ids: list[int],
        correlation_id: str | None,
    ) -> HospitalDoctorSummary:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        hd, doc, user = self._get_hospital_doctor_row(hid, doctor_id)
        valid_ids = self._validate_hospital_departments(hid, department_ids)

        existing_specs = list(
            self._session.execute(
                select(DoctorSpecialization.specialization_id).where(
                    DoctorSpecialization.doctor_id == doctor_id
                )
            ).scalars()
        )
        if existing_specs:
            self._validate_hospital_specializations(hid, existing_specs, valid_ids)

        existing = list(
            self._session.execute(
                select(DoctorDepartment).where(
                    DoctorDepartment.hospital_id == hid,
                    DoctorDepartment.doctor_id == doctor_id,
                )
            ).scalars()
        )
        for row in existing:
            self._session.delete(row)
        self._session.flush()
        for dept_id in valid_ids:
            self._session.add(
                DoctorDepartment(doctor_id=doctor_id, department_id=dept_id, hospital_id=hid)
            )
        self._add_audit(
            context,
            event_type="HospitalDoctorDepartmentsUpdated",
            entity_name="Doctor",
            entity_id=str(doctor_id),
            summary=f"Updated department assignments ({len(valid_ids)}) for doctor #{doctor_id}.",
            correlation_id=correlation_id,
        )
        self._session.commit()
        dept_map, spec_map, wh_map, appt_map = self._load_doctor_relations(hid, [doctor_id])
        return self._build_doctor_summary(
            hid,
            hd,
            doc,
            user,
            dept_map=dept_map,
            spec_map=spec_map,
            wh_count_map=wh_map,
            appt_count_map=appt_map,
        )

    def replace_doctor_specializations(
        self,
        context: HospitalContext,
        doctor_id: int,
        specialization_ids: list[int],
        correlation_id: str | None,
    ) -> HospitalDoctorSummary:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        hd, doc, user = self._get_hospital_doctor_row(hid, doctor_id)
        doctor_dept_ids = list(
            self._session.execute(
                select(DoctorDepartment.department_id).where(
                    DoctorDepartment.hospital_id == hid,
                    DoctorDepartment.doctor_id == doctor_id,
                )
            ).scalars()
        )
        unique_ids = self._validate_hospital_specializations(
            hid, specialization_ids, doctor_dept_ids
        )

        existing = list(
            self._session.execute(
                select(DoctorSpecialization).where(DoctorSpecialization.doctor_id == doctor_id)
            ).scalars()
        )
        for row in existing:
            self._session.delete(row)
        self._session.flush()
        for sid in unique_ids:
            self._session.add(DoctorSpecialization(doctor_id=doctor_id, specialization_id=sid))
        self._add_audit(
            context,
            event_type="HospitalDoctorSpecializationsUpdated",
            entity_name="Doctor",
            entity_id=str(doctor_id),
            summary=f"Updated specializations ({len(unique_ids)}) for doctor #{doctor_id}.",
            correlation_id=correlation_id,
        )
        self._session.commit()
        dept_map, spec_map, wh_map, appt_map = self._load_doctor_relations(hid, [doctor_id])
        return self._build_doctor_summary(
            hid,
            hd,
            doc,
            user,
            dept_map=dept_map,
            spec_map=spec_map,
            wh_count_map=wh_map,
            appt_count_map=appt_map,
        )

    # ------------------------------------------------------------------
    # Staff & Access (HospitalAdmin + Doctor scoped to context.hospital_id)
    # ------------------------------------------------------------------

    def _build_staff_item(
        self,
        membership: HospitalMembership,
        user: UserAccount,
        role: Role,
        invitation: HospitalAdminInvitation | None,
    ) -> HospitalStaffMemberItem:
        inv_status, linked = _derive_membership_status(user, membership, invitation)
        if invitation is not None:
            delivery_status = invitation.delivery_status
            if inv_status == "Active" and delivery_status in (
                "invitation_created",
                "not_configured",
            ):
                delivery_status = "membership_active"
        else:
            delivery_status = "membership_active" if inv_status == "Active" else "not_configured"
        return HospitalStaffMemberItem(
            membership_id=membership.membership_id,
            user_id=user.user_id,
            email=user.email or "",
            display_name=user.display_name,
            role_name=role.role_name,
            account_status=user.account_status,
            invitation_status=inv_status,  # type: ignore[arg-type]
            delivery_status=delivery_status,  # type: ignore[arg-type]
            delivery_detail=format_public_delivery_detail(
                invitation.delivery_detail if invitation else None
            ),
            graph_invitation_id=invitation.graph_invitation_id if invitation else None,
            expires_at=invitation.expires_at if invitation else None,
            send_count=invitation.send_count if invitation else 0,
            last_sent_at=invitation.last_sent_at if invitation else None,
            identity_linked=linked,
            is_active=bool(membership.is_active),
            created_at=membership.created_at,
        )

    def list_staff(
        self,
        context: HospitalContext,
        *,
        search: str | None = None,
        role_name: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> HospitalStaffListResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        filters: list[ColumnElement[bool]] = [
            HospitalMembership.hospital_id == hid,
            Role.role_name.in_(_HOSPITAL_STAFF_ROLES),
        ]
        if role_name and role_name in _HOSPITAL_STAFF_ROLES:
            filters.append(Role.role_name == role_name)
        if search:
            term = search.strip().lower()
            if term:
                filters.append(
                    func.lower(UserAccount.display_name).contains(term, autoescape=True)
                    | func.lower(func.coalesce(UserAccount.email, "")).contains(
                        term, autoescape=True
                    )
                )

        total = int(
            self._session.execute(
                select(func.count(HospitalMembership.membership_id))
                .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
                .join(Role, Role.role_id == HospitalMembership.role_id)
                .where(*filters)
            ).scalar_one()
        )
        rows = self._session.execute(
            select(HospitalMembership, UserAccount, Role)
            .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
            .join(Role, Role.role_id == HospitalMembership.role_id)
            .where(*filters)
            .order_by(HospitalMembership.created_at.desc(), UserAccount.display_name.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()

        m_ids = [m.membership_id for m, _u, _r in rows]
        inv_map: dict[int, HospitalAdminInvitation] = {}
        if m_ids:
            for inv in self._session.execute(
                select(HospitalAdminInvitation)
                .where(HospitalAdminInvitation.membership_id.in_(m_ids))
                .order_by(HospitalAdminInvitation.invitation_id.desc())
            ).scalars():
                inv_map.setdefault(inv.membership_id, inv)

        items = [self._build_staff_item(m, u, r, inv_map.get(m.membership_id)) for m, u, r in rows]
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return HospitalStaffListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    def invite_staff(
        self,
        context: HospitalContext,
        payload: HospitalStaffInviteRequest,
        correlation_id: str | None,
    ) -> HospitalStaffInviteResponse:
        _ensure_hospital_admin_context(context)
        if payload.role_name not in _HOSPITAL_STAFF_ROLES:
            raise AuthorizationError(
                "HospitalAdmin may only assign HospitalAdmin or Doctor roles."
            )
        with _get_staff_invite_email_lock(payload.email):
            return self._invite_staff_locked(context, payload, correlation_id)

    def _invite_staff_locked(
        self,
        context: HospitalContext,
        payload: HospitalStaffInviteRequest,
        correlation_id: str | None,
    ) -> HospitalStaffInviteResponse:
        self._session.rollback()
        acquire_identity_write_lock(
            self._session,
            identity_provider=IdentityProvider.ENTRA_ID.value,
            email=payload.email,
        )
        hid = context.hospital_id
        hosp = self._get_hospital(hid)
        role = self._session.execute(
            select(Role).where(Role.role_name == payload.role_name)
        ).scalar_one_or_none()
        if role is None:
            raise NotFoundError(f"Role '{payload.role_name}' was not found.")

        user = self._session.execute(
            select(UserAccount).where(
                UserAccount.identity_provider == IdentityProvider.ENTRA_ID.value,
                func.lower(UserAccount.email) == payload.email,
            )
        ).scalar_one_or_none()
        if user is None:
            user = UserAccount(
                identity_provider=IdentityProvider.ENTRA_ID.value,
                external_subject_id=f"{PENDING_INVITE_PREFIX}{uuid.uuid4()}",
                email=payload.email,
                display_name=payload.full_name,
                account_status=AccountStatus.PENDING.value,
            )
            self._session.add(user)
            self._session.flush()
        else:
            has_super_admin = self._session.execute(
                select(UserRole.user_role_id)
                .join(Role, Role.role_id == UserRole.role_id)
                .where(
                    UserRole.user_id == user.user_id,
                    UserRole.is_active == True,  # noqa: E712
                    Role.role_name == RoleName.SUPER_ADMIN.value,
                )
            ).scalar_one_or_none()
            if has_super_admin is not None:
                raise DomainValidationError(
                    "SuperAdmin accounts cannot be invited as HospitalAdmin or Doctor. Keep "
                    "platform governance and hospital operations accounts separate."
                )
            if user.account_status == AccountStatus.DEPROVISIONED.value:
                raise DomainValidationError(
                    "This user account is deprovisioned. Contact platform administration to "
                    "restore the account before granting hospital access."
                )
            if user.account_status in (
                AccountStatus.SUSPENDED.value,
                AccountStatus.DISABLED.value,
            ):
                raise DomainValidationError("This user account is suspended or disabled.")

        linked = not user.external_subject_id.startswith(PENDING_INVITE_PREFIX)
        ur = self._session.execute(
            select(UserRole).where(
                UserRole.user_id == user.user_id, UserRole.role_id == role.role_id
            )
        ).scalar_one_or_none()
        if ur is None:
            self._session.add(UserRole(user_id=user.user_id, role_id=role.role_id, is_active=True))
        elif not ur.is_active:
            ur.is_active = True

        dup_m = self._session.execute(
            select(HospitalMembership).where(
                HospitalMembership.hospital_id == hid,
                HospitalMembership.user_id == user.user_id,
                HospitalMembership.role_id == role.role_id,
            )
        ).scalar_one_or_none()
        if dup_m is not None:
            raise ConflictError(
                f"A {payload.role_name} membership or invitation already exists for this email "
                "in this hospital."
            )

        membership_active = bool(linked and user.account_status == AccountStatus.ACTIVE.value)
        membership = HospitalMembership(
            hospital_id=hid,
            user_id=user.user_id,
            role_id=role.role_id,
            is_active=membership_active,
        )
        self._session.add(membership)
        self._session.flush()

        settings = get_settings()
        now = datetime.now(UTC)
        expires_at = now + timedelta(days=settings.invitation_expiry_days)
        redirect_url = settings.mediconnect_invitation_redirect_url.strip()

        if membership_active:
            inv_record = HospitalAdminInvitation(
                hospital_id=hid,
                membership_id=membership.membership_id,
                user_id=user.user_id,
                invited_email=payload.email,
                display_name=payload.full_name,
                invitation_status="Accepted",
                delivery_status="membership_active",
                delivery_detail="Existing verified Microsoft Entra identity activated.",
                invited_user_entra_oid=user.external_subject_id,
                redirect_url=redirect_url,
                send_count=0,
                expires_at=expires_at,
                redeemed_at=now,
                invited_by_user_id=context.user_id,
            )
            delivery_note = "Existing verified Microsoft Entra ID account activated for hospital."
            self._session.add(inv_record)
            self._session.flush()
        elif payload.auth_method == "local_password":
            if payload.role_name != RoleName.DOCTOR.value:
                raise DomainValidationError(
                    "Local password invitations are supported only for Doctor accounts."
                )
            activation_redirect = (
                f"{settings.doctor_portal_base_url.strip().rstrip('/')}/auth/activate"
            )
            inv_record = HospitalAdminInvitation(
                hospital_id=hid,
                membership_id=membership.membership_id,
                user_id=user.user_id,
                invited_email=payload.email,
                display_name=payload.full_name,
                invitation_status="Pending",
                delivery_status="not_configured",
                delivery_detail="Issuing MediConnect Doctor activation link.",
                redirect_url=activation_redirect,
                send_count=0,
                last_sent_at=None,
                expires_at=expires_at,
                invited_by_user_id=context.user_id,
            )
            self._session.add(inv_record)
            self._session.flush()
            DoctorAuthService(self._session).create_doctor_activation_token_and_send_email(
                user=user,
                hospital=hosp,
                membership=membership,
                invitation=inv_record,
                inviter_name="Hospital Administrator",
                invited_by_user_id=context.user_id,
                correlation_id=correlation_id,
            )
            delivery_note = (
                inv_record.delivery_detail
                or "MediConnect Doctor activation token issued."
            )
            self._session.flush()
        else:
            # Commit atomic DB reservation BEFORE calling Microsoft Graph
            lease_token = uuid.uuid4().hex
            hospital_name = hosp.hospital_name
            hospital_code = hosp.hospital_code
            membership_id = membership.membership_id
            inv_record = HospitalAdminInvitation(
                hospital_id=hid,
                membership_id=membership_id,
                user_id=user.user_id,
                invited_email=payload.email,
                display_name=payload.full_name,
                invitation_status="Pending",
                delivery_status="not_configured",
                delivery_detail=make_dispatch_lock_detail(lease_token),
                redirect_url=redirect_url,
                send_count=0,
                expires_at=expires_at,
                invited_by_user_id=context.user_id,
            )
            self._session.add(inv_record)
            self._session.commit()
            reserved_inv_id = inv_record.invitation_id

            try:
                graph_res = dispatch_graph_invitation_with_circuit_breaker(
                    self._session,
                    provider=self.invitation_provider,
                    request=GraphInvitationRequest(
                        invited_email=payload.email,
                        display_name=payload.full_name,
                        hospital_name=hospital_name,
                        hospital_code=hospital_code,
                        redirect_url=redirect_url,
                        from_name=settings.email_from_name,
                        expires_at=expires_at,
                        role_label=payload.role_name,
                    ),
                    settings=settings,
                )
            except Exception:
                release_invitation_dispatch_slot_if_unfinalized(
                    self._session,
                    invitation_id=reserved_inv_id,
                    lease_token=lease_token,
                )
                raise

            if graph_res.outcome == "already_redeemed":
                inv_db_status = "Pending"
                deliv_status = "invitation_redeemed"
                delivery_note = (
                    "Microsoft Entra guest invitation already redeemed. Waiting for the invitee "
                    "to sign in to MediConnect with MFA to activate hospital access."
                )
            elif graph_res.outcome == "invitation_created":
                inv_db_status = "Pending"
                deliv_status = "invitation_created"
                if graph_res.delivery_mode == "branded_html_email":
                    delivery_note = (
                        "Branded HTML invitation email submitted alongside Microsoft Graph B2B "
                        "invitation (provider acceptance does not guarantee recipient inbox "
                        "delivery)."
                    )
                else:
                    delivery_note = (
                        "Microsoft Graph B2B invitation submitted (native Microsoft invitation "
                        "email with MediConnect plain-text message; Graph acceptance does not "
                        "guarantee recipient inbox delivery)."
                    )
            elif graph_res.outcome == "email_delivery_failed":
                inv_db_status = "Pending"
                deliv_status = "delivery_failed"
                delivery_note = (
                    graph_res.error_detail
                    or "Invitation created — branded email delivery failed."
                )
            elif graph_res.outcome == "not_configured":
                inv_db_status = "Pending"
                deliv_status = "not_configured"
                delivery_note = (
                    "Invitation recorded. Automated Microsoft Graph email delivery is not "
                    "configured in this environment."
                )
            else:
                inv_db_status = "Failed"
                deliv_status = "delivery_failed"
                delivery_note = graph_res.error_detail or "Microsoft Graph submission failed."

            sent_ok = deliv_status in ("invitation_created", "invitation_redeemed")
            inv_record = self._session.execute(
                select(HospitalAdminInvitation).where(
                    HospitalAdminInvitation.invitation_id == reserved_inv_id
                )
            ).scalar_one()
            membership = self._session.execute(
                select(HospitalMembership).where(
                    HospitalMembership.membership_id == membership_id
                )
            ).scalar_one()
            hosp = self._get_hospital(hid)
            user = self._session.execute(
                select(UserAccount).where(UserAccount.user_id == inv_record.user_id)
            ).scalar_one()
            role = self._session.execute(
                select(Role).where(Role.role_id == membership.role_id)
            ).scalar_one()

            inv_record.invitation_status = inv_db_status
            inv_record.delivery_status = deliv_status
            inv_record.delivery_detail = (graph_res.error_detail or delivery_note)[:500]
            inv_record.graph_invitation_id = graph_res.graph_invitation_id
            inv_record.graph_request_id = graph_res.graph_request_id
            inv_record.graph_correlation_id = graph_res.graph_correlation_id
            inv_record.graph_error_code = graph_res.graph_error_code or graph_res.error_code
            inv_record.invite_redeem_url_protected = protect_redeem_url(
                graph_res.invite_redeem_url
            )
            inv_record.email_delivery_status = graph_res.email_delivery_status or (
                "not_configured" if deliv_status == "not_configured" else "not_sent"
            )
            inv_record.email_provider = graph_res.email_provider
            inv_record.email_provider_message_id = graph_res.email_provider_message_id
            inv_record.email_delivery_detail = (
                graph_res.email_delivery_detail[:500]
                if graph_res.email_delivery_detail
                else None
            )
            inv_record.email_last_attempt_at = (
                now
                if graph_res.email_delivery_status in ("sent", "accepted", "email_failed")
                else None
            )
            inv_record.invited_user_entra_oid = graph_res.invited_user_oid
            inv_record.send_count = 1 if (sent_ok or bool(graph_res.graph_invitation_id)) else 0
            inv_record.last_sent_at = (
                now if (sent_ok or bool(graph_res.graph_invitation_id)) else None
            )
            inv_record.updated_at = now
            self._session.flush()
        self._add_audit(
            context,
            event_type="HospitalStaffInvited",
            entity_name="HospitalMembership",
            entity_id=str(membership.membership_id),
            summary=(
                f"Invited {payload.role_name} '{payload.email}' for '{hosp.hospital_code}' "
                f"(delivery={inv_record.delivery_status})."
            ),
            correlation_id=correlation_id,
        )
        self._session.commit()
        self._session.refresh(membership)
        item = self._build_staff_item(membership, user, role, inv_record)
        return HospitalStaffInviteResponse(
            member=item,
            invitation_status=item.invitation_status,
            email_delivery_status=item.delivery_status,
            email_delivery_note=delivery_note,
        )

    def _get_hospital_staff_row(
        self, hid: int, membership_id: int
    ) -> tuple[HospitalMembership, UserAccount, Role]:
        row = self._session.execute(
            select(HospitalMembership, UserAccount, Role)
            .join(UserAccount, UserAccount.user_id == HospitalMembership.user_id)
            .join(Role, Role.role_id == HospitalMembership.role_id)
            .where(
                HospitalMembership.hospital_id == hid,
                HospitalMembership.membership_id == membership_id,
                Role.role_name.in_(_HOSPITAL_STAFF_ROLES),
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"Hospital staff membership {membership_id} was not found.")
        return row[0], row[1], row[2]

    def resend_staff_invitation(
        self,
        context: HospitalContext,
        membership_id: int,
        correlation_id: str | None,
    ) -> HospitalStaffInviteResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        hosp = self._get_hospital(hid)
        membership, user, role = self._get_hospital_staff_row(hid, membership_id)
        latest_inv = select_current_hospital_admin_invitation(
            self._session,
            membership_id=membership_id,
            hospital_id=hid,
        )
        latest_status = derive_invitation_record_status(latest_inv)
        if latest_status == "Accepted" or (
            latest_inv is not None and latest_inv.redeemed_at is not None
        ):
            raise ConflictError("This staff invitation has already been redeemed.")
        if latest_status == "Revoked":
            raise DomainValidationError("Cannot resend a revoked invitation.")
        if latest_status == "Expired":
            raise DomainValidationError(
                "This invitation has expired and cannot be resent."
            )
        if not user.external_subject_id.startswith(PENDING_INVITE_PREFIX):
            raise ConflictError(
                "This user already has a verified Microsoft Entra identity. Use Activate "
                "instead of resending an invitation."
            )
        if user.account_status in (
            AccountStatus.SUSPENDED.value,
            AccountStatus.DISABLED.value,
            AccountStatus.DEPROVISIONED.value,
        ):
            raise DomainValidationError(
                f"Cannot resend invitation while account status is '{user.account_status}'."
            )

        settings = get_settings()
        now = datetime.now(UTC)

        # Safe resend rate-limiting & max-send protection (immediate retry allowed after failure)
        if latest_inv is not None:
            if int(latest_inv.send_count or 0) >= settings.invitation_max_send_count:
                raise DomainValidationError(
                    f"Maximum invitation resend limit ({settings.invitation_max_send_count}) "
                    "reached for this invitation. Revoke and issue a fresh invitation if needed."
                )
            if (
                latest_inv.delivery_status
                in ("invitation_created", "invitation_redeemed", "local_activation_sent")
                and latest_inv.last_sent_at is not None
                and settings.invitation_resend_cooldown_seconds > 0
            ):
                last_sent = (
                    latest_inv.last_sent_at.replace(tzinfo=UTC)
                    if latest_inv.last_sent_at.tzinfo is None
                    else latest_inv.last_sent_at
                )
                elapsed = (now - last_sent).total_seconds()
                if elapsed < settings.invitation_resend_cooldown_seconds:
                    wait_sec = max(1, int(settings.invitation_resend_cooldown_seconds - elapsed))
                    raise DomainValidationError(
                        f"Please wait {wait_sec}s before resending this invitation to prevent "
                        "duplicate Microsoft Entra invitation emails."
                    )

        expires_at = now + timedelta(days=settings.invitation_expiry_days)
        redirect_url = settings.mediconnect_invitation_redirect_url.strip()
        invited_email = user.email or ""
        display_name = user.display_name
        hospital_name = hosp.hospital_name
        hospital_code = hosp.hospital_code
        role_name = role.role_name

        is_local_password_invite = (
            role_name == RoleName.DOCTOR.value
            and latest_inv is not None
            and (
                latest_inv.delivery_status in ("local_activation_sent", "local_activation_pending")
                or (latest_inv.redirect_url or "").rstrip("/").endswith("/auth/activate")
            )
        )

        self._session.rollback()
        with acquire_invitation_resend_slot(membership_id):
            if is_local_password_invite and latest_inv is not None:
                membership, user, role = self._get_hospital_staff_row(hid, membership_id)
                latest_inv = select_current_hospital_admin_invitation(
                    self._session,
                    membership_id=membership_id,
                    hospital_id=hid,
                    lock_for_update=True,
                )
                assert latest_inv is not None
                latest_inv.expires_at = expires_at
                DoctorAuthService(self._session).create_doctor_activation_token_and_send_email(
                    user=user,
                    hospital=hosp,
                    membership=membership,
                    invitation=latest_inv,
                    inviter_name="Hospital Administrator",
                    invited_by_user_id=context.user_id,
                    correlation_id=correlation_id,
                )
                delivery_note = (
                    latest_inv.delivery_detail
                    or "MediConnect Doctor activation link resent."
                )
                self._add_audit(
                    context,
                    event_type="HospitalStaffInvitationResent",
                    entity_name="HospitalMembership",
                    entity_id=str(membership_id),
                    summary=(
                        f"Resent Doctor activation link for '{user.email}' "
                        f"(delivery={latest_inv.delivery_status})."
                    ),
                    correlation_id=correlation_id,
                )
                self._session.commit()
                item = self._build_staff_item(membership, user, role, latest_inv)
                return HospitalStaffInviteResponse(
                    member=item,
                    invitation_status=item.invitation_status,
                    email_delivery_status=item.delivery_status,
                    email_delivery_note=delivery_note,
                )
            reserved_inv_id: int | None = None
            lease_token: str | None = None
            if latest_inv is not None:
                reserved_inv_id = latest_inv.invitation_id
                lease_token = claim_invitation_dispatch_slot(
                    self._session,
                    invitation_id=reserved_inv_id,
                )
            else:
                acquire_db_invitation_write_lock(
                    self._session,
                    f"membership:{membership_id}",
                )
                recheck_inv = select_current_hospital_admin_invitation(
                    self._session,
                    membership_id=membership_id,
                    hospital_id=hid,
                )
                if recheck_inv is not None:
                    reserved_inv_id = recheck_inv.invitation_id
                    lease_token = claim_invitation_dispatch_slot(
                        self._session,
                        invitation_id=reserved_inv_id,
                    )
                else:
                    lease_token = uuid.uuid4().hex
                    placeholder = HospitalAdminInvitation(
                        hospital_id=hid,
                        membership_id=membership_id,
                        user_id=user.user_id,
                        invited_email=invited_email,
                        display_name=display_name,
                        invitation_status="Pending",
                        delivery_status="not_configured",
                        delivery_detail=make_dispatch_lock_detail(lease_token),
                        redirect_url=redirect_url,
                        send_count=0,
                        expires_at=expires_at,
                        invited_by_user_id=context.user_id,
                    )
                    self._session.add(placeholder)
                    self._session.commit()
                    reserved_inv_id = placeholder.invitation_id

            try:
                graph_res = dispatch_graph_invitation_with_circuit_breaker(
                    self._session,
                    provider=self.invitation_provider,
                    request=GraphInvitationRequest(
                        invited_email=invited_email,
                        display_name=display_name,
                        hospital_name=hospital_name,
                        hospital_code=hospital_code,
                        redirect_url=redirect_url,
                        from_name=settings.email_from_name,
                        expires_at=expires_at,
                        role_label=role_name,
                    ),
                    settings=settings,
                )
            except Exception:
                if reserved_inv_id is not None and lease_token is not None:
                    release_invitation_dispatch_slot_if_unfinalized(
                        self._session,
                        invitation_id=reserved_inv_id,
                        lease_token=lease_token,
                    )
                raise
            membership, user, role = self._get_hospital_staff_row(hid, membership_id)
            latest_inv = select_current_hospital_admin_invitation(
                self._session,
                membership_id=membership_id,
                hospital_id=hid,
                lock_for_update=True,
            )
            if graph_res.outcome == "already_redeemed":
                inv_db_status = "Pending"
                deliv_status = "invitation_redeemed"
                delivery_note = (
                    "Microsoft Entra guest invitation is already redeemed. Waiting for the "
                    "invitee to sign in to MediConnect with MFA to activate hospital access."
                )
            elif graph_res.outcome == "invitation_created":
                inv_db_status = "Pending"
                deliv_status = "invitation_created"
                if graph_res.delivery_mode == "branded_html_email":
                    delivery_note = (
                        "Branded HTML invitation email resent alongside Microsoft Graph B2B "
                        "invitation (provider acceptance does not guarantee recipient inbox "
                        "delivery)."
                    )
                else:
                    delivery_note = (
                        "Microsoft Graph B2B invitation resent (native Microsoft invitation email "
                        "with MediConnect plain-text message; Graph acceptance does not guarantee "
                        "recipient inbox delivery)."
                    )
            elif graph_res.outcome == "email_delivery_failed":
                inv_db_status = "Pending"
                deliv_status = "delivery_failed"
                delivery_note = (
                    graph_res.error_detail
                    or "Invitation created — branded email delivery failed."
                )
            elif graph_res.outcome == "not_configured":
                inv_db_status = "Pending"
                deliv_status = "not_configured"
                delivery_note = "Invitation resend audited (email delivery not configured)."
            else:
                has_bound_graph_invite = bool(
                    (
                        latest_inv is not None
                        and latest_inv.invited_user_entra_oid
                        and latest_inv.graph_invitation_id
                    )
                    or (graph_res.invited_user_oid and graph_res.graph_invitation_id)
                )
                inv_db_status = "Pending" if has_bound_graph_invite else "Failed"
                deliv_status = "delivery_failed"
                delivery_note = graph_res.error_detail or "Microsoft Graph resend failed."

            sent_ok = deliv_status in ("invitation_created", "invitation_redeemed")
            if latest_inv is None:
                latest_inv = HospitalAdminInvitation(
                    hospital_id=hid,
                    membership_id=membership_id,
                    user_id=user.user_id,
                    invited_email=user.email or "",
                    display_name=user.display_name,
                    invitation_status=inv_db_status,
                    delivery_status=deliv_status,
                    delivery_detail=(graph_res.error_detail or delivery_note)[:500],
                    graph_invitation_id=graph_res.graph_invitation_id,
                    graph_request_id=graph_res.graph_request_id,
                    graph_correlation_id=graph_res.graph_correlation_id,
                    graph_error_code=graph_res.graph_error_code or graph_res.error_code,
                    invite_redeem_url_protected=protect_redeem_url(
                        graph_res.invite_redeem_url
                    ),
                    email_delivery_status=graph_res.email_delivery_status,
                    email_provider=graph_res.email_provider,
                    email_provider_message_id=graph_res.email_provider_message_id,
                    email_delivery_detail=(
                        graph_res.email_delivery_detail[:500]
                        if graph_res.email_delivery_detail
                        else None
                    ),
                    email_last_attempt_at=(
                        now
                        if graph_res.email_delivery_status in ("sent", "accepted", "email_failed")
                        else None
                    ),
                    invited_user_entra_oid=graph_res.invited_user_oid,
                    redirect_url=redirect_url,
                    send_count=1 if (sent_ok or bool(graph_res.graph_invitation_id)) else 0,
                    last_sent_at=(
                        now if (sent_ok or bool(graph_res.graph_invitation_id)) else None
                    ),
                    expires_at=expires_at,
                    invited_by_user_id=context.user_id,
                )
                self._session.add(latest_inv)
            else:
                latest_inv.invitation_status = inv_db_status
                latest_inv.delivery_status = deliv_status
                latest_inv.delivery_detail = (graph_res.error_detail or delivery_note)[:500]
                latest_inv.redirect_url = redirect_url
                latest_inv.graph_request_id = graph_res.graph_request_id
                latest_inv.graph_correlation_id = graph_res.graph_correlation_id
                latest_inv.graph_error_code = graph_res.graph_error_code or graph_res.error_code
                if graph_res.graph_invitation_id:
                    latest_inv.graph_invitation_id = graph_res.graph_invitation_id
                if graph_res.invite_redeem_url:
                    latest_inv.invite_redeem_url_protected = protect_redeem_url(
                        graph_res.invite_redeem_url
                    )
                if graph_res.email_delivery_status:
                    latest_inv.email_delivery_status = graph_res.email_delivery_status
                if graph_res.email_provider:
                    latest_inv.email_provider = graph_res.email_provider
                if graph_res.email_provider_message_id:
                    latest_inv.email_provider_message_id = graph_res.email_provider_message_id
                if graph_res.email_delivery_detail:
                    latest_inv.email_delivery_detail = graph_res.email_delivery_detail[:500]
                if graph_res.email_delivery_status in ("sent", "accepted", "email_failed"):
                    latest_inv.email_last_attempt_at = now
                if graph_res.invited_user_oid:
                    latest_inv.invited_user_entra_oid = graph_res.invited_user_oid
                if sent_ok or bool(graph_res.graph_invitation_id):
                    latest_inv.send_count = int(latest_inv.send_count or 0) + 1
                    latest_inv.last_sent_at = now
                latest_inv.expires_at = expires_at
                latest_inv.updated_at = now

            self._add_audit(
                context,
                event_type=(
                    "HospitalStaffInvitationDeliveryFailed"
                    if deliv_status == "delivery_failed"
                    else "HospitalStaffInvitationResent"
                ),
                entity_name="HospitalMembership",
                entity_id=str(membership_id),
                summary=f"Resent invitation for '{user.email}' (delivery={deliv_status}).",
                correlation_id=correlation_id,
            )
            self._session.commit()
            if graph_res.outcome not in (
                "invitation_created",
                "already_redeemed",
                "not_configured",
            ):
                raise build_graph_gateway_error(
                    graph_res,
                    delivery_note=delivery_note,
                    invitation_id=latest_inv.invitation_id,
                    graph_invitation_id=latest_inv.graph_invitation_id,
                )
            item = self._build_staff_item(membership, user, role, latest_inv)
            return HospitalStaffInviteResponse(
                member=item,
                invitation_status=item.invitation_status,
                email_delivery_status=item.delivery_status,
                email_delivery_note=delivery_note,
            )

    def set_staff_membership_action(
        self,
        context: HospitalContext,
        membership_id: int,
        action: str,
        correlation_id: str | None,
    ) -> HospitalStaffMemberItem:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        membership, user, role = self._get_hospital_staff_row(hid, membership_id)

        if action in ("suspend", "revoke") and membership.user_id == context.user_id:
            raise DomainValidationError("You cannot suspend or revoke your own hospital access.")

        latest_inv = self._session.execute(
            select(HospitalAdminInvitation)
            .where(
                HospitalAdminInvitation.hospital_id == hid,
                HospitalAdminInvitation.membership_id == membership_id,
            )
            .order_by(HospitalAdminInvitation.invitation_id.desc())
        ).scalar_one_or_none()

        now = datetime.now(UTC)
        if action == "activate":
            local_cred = self._session.execute(
                select(UserLocalCredential).where(UserLocalCredential.user_id == user.user_id)
            ).scalar_one_or_none()
            has_verified_local = bool(
                local_cred is not None
                and local_cred.is_enabled
                and local_cred.email_verified_at is not None
            )
            if (
                user.external_subject_id.startswith(PENDING_INVITE_PREFIX)
                and not has_verified_local
            ):
                raise DomainValidationError(
                    "Cannot activate access before the user completes "
                    "identity verification."
                )
            membership.is_active = True
            event_type = "HospitalStaffAccessActivated"
            summary = f"Activated {role.role_name} access for '{user.email}'."
        elif action == "suspend":
            membership.is_active = False
            event_type = "HospitalStaffAccessSuspended"
            summary = f"Suspended {role.role_name} access for '{user.email}'."
        else:
            membership.is_active = False
            if latest_inv is not None and latest_inv.invitation_status != "Revoked":
                latest_inv.invitation_status = "Revoked"
                latest_inv.revoked_at = now
                latest_inv.updated_at = now
            pending_action_tokens = self._session.execute(
                select(AuthActionToken).where(
                    AuthActionToken.membership_id == membership_id,
                    AuthActionToken.status == "Pending",
                )
            ).scalars().all()
            for tok in pending_action_tokens:
                tok.status = "Revoked"
                tok.revoked_at = now
            event_type = "HospitalStaffAccessRevoked"
            summary = f"Revoked {role.role_name} access/invitation for '{user.email}'."

        self._add_audit(
            context,
            event_type=event_type,
            entity_name="HospitalMembership",
            entity_id=str(membership_id),
            summary=summary,
            correlation_id=correlation_id,
        )
        self._session.commit()
        return self._build_staff_item(membership, user, role, latest_inv)

    # ------------------------------------------------------------------
    # Doctor Schedules (Working Hours, Leaves, Holidays, Slots)
    # ------------------------------------------------------------------

    def get_schedule_bundle(
        self,
        context: HospitalContext,
        *,
        doctor_id: int | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> HospitalScheduleBundleResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        start_d = date_from or datetime.now(UTC).date()
        end_d = date_to or (start_d + timedelta(days=30))
        start_dt = datetime.combine(start_d, time.min)
        end_dt = datetime.combine(end_d + timedelta(days=1), time.min)

        wh_stmt = (
            select(DoctorWorkingHour, Doctor)
            .join(Doctor, Doctor.doctor_id == DoctorWorkingHour.doctor_id)
            .where(DoctorWorkingHour.hospital_id == hid)
            .order_by(
                DoctorWorkingHour.day_of_week.asc(),
                DoctorWorkingHour.start_time.asc(),
            )
        )
        leave_stmt = (
            select(DoctorLeave, Doctor)
            .join(Doctor, Doctor.doctor_id == DoctorLeave.doctor_id)
            .where(DoctorLeave.hospital_id == hid)
            .order_by(DoctorLeave.start_date.desc())
        )
        slot_stmt = (
            select(AppointmentSlot, Doctor)
            .join(Doctor, Doctor.doctor_id == AppointmentSlot.doctor_id)
            .where(
                AppointmentSlot.hospital_id == hid,
                AppointmentSlot.start_at >= start_dt,
                AppointmentSlot.start_at < end_dt,
            )
            .order_by(AppointmentSlot.start_at.asc())
            .limit(400)
        )
        if doctor_id is not None:
            wh_stmt = wh_stmt.where(DoctorWorkingHour.doctor_id == doctor_id)
            leave_stmt = leave_stmt.where(DoctorLeave.doctor_id == doctor_id)
            slot_stmt = slot_stmt.where(AppointmentSlot.doctor_id == doctor_id)

        wh_items = [
            HospitalDoctorWorkingHourItem(
                working_hour_id=w.working_hour_id,
                doctor_id=w.doctor_id,
                doctor_name=f"Dr. {d.first_name} {d.last_name}".strip(),
                day_of_week=w.day_of_week,
                start_time=w.start_time,
                end_time=w.end_time,
                is_active=bool(w.is_active),
            )
            for w, d in self._session.execute(wh_stmt).all()
        ]
        leave_items = [
            HospitalDoctorLeaveItem(
                leave_id=lv.leave_id,
                doctor_id=lv.doctor_id,
                doctor_name=f"Dr. {d.first_name} {d.last_name}".strip(),
                start_date=lv.start_date,
                end_date=lv.end_date,
                leave_reason=lv.leave_reason,
                is_active=bool(lv.is_active),
            )
            for lv, d in self._session.execute(leave_stmt).all()
        ]
        holiday_items = [
            HospitalHolidayItem(
                holiday_id=h.holiday_id,
                holiday_date=h.holiday_date,
                holiday_name=h.holiday_name,
                is_active=bool(h.is_active),
            )
            for h in self._session.execute(
                select(HospitalHoliday)
                .where(HospitalHoliday.hospital_id == hid)
                .order_by(HospitalHoliday.holiday_date.asc())
            ).scalars()
        ]
        slot_items = [
            AppointmentSlotItem(
                slot_id=s.slot_id,
                doctor_id=s.doctor_id,
                doctor_name=f"Dr. {d.first_name} {d.last_name}".strip(),
                slot_date=s.start_at.date(),
                start_time=s.start_at.time(),
                end_time=s.end_at.time(),
                slot_status=s.slot_status,
            )
            for s, d in self._session.execute(slot_stmt).all()
        ]
        return HospitalScheduleBundleResponse(
            working_hours=wh_items,
            leaves=leave_items,
            holidays=holiday_items,
            slots=slot_items,
        )

    def _check_working_hour_conflict(
        self,
        hid: int,
        doctor_id: int,
        day_of_week: int,
        start_time: time,
        end_time: time,
        *,
        exclude_id: int | None = None,
    ) -> None:
        stmt = select(DoctorWorkingHour).where(
            DoctorWorkingHour.hospital_id == hid,
            DoctorWorkingHour.doctor_id == doctor_id,
            DoctorWorkingHour.day_of_week == day_of_week,
            DoctorWorkingHour.is_active == True,  # noqa: E712
            DoctorWorkingHour.start_time < end_time,
            DoctorWorkingHour.end_time > start_time,
        )
        if exclude_id is not None:
            stmt = stmt.where(DoctorWorkingHour.working_hour_id != exclude_id)
        conflict = self._session.execute(stmt).scalar_one_or_none()
        if conflict is not None:
            raise ConflictError(
                "Schedule conflict: this time window overlaps with an existing working-hour "
                "block for the doctor on the same weekday."
            )

    def create_working_hour(
        self,
        context: HospitalContext,
        payload: WorkingHourCreateRequest,
        correlation_id: str | None,
    ) -> HospitalDoctorWorkingHourItem:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        _hd, doc, _user = self._get_hospital_doctor_row(hid, payload.doctor_id)
        if payload.is_active:
            self._check_working_hour_conflict(
                hid, payload.doctor_id, payload.day_of_week, payload.start_time, payload.end_time
            )
        wh = DoctorWorkingHour(
            doctor_id=payload.doctor_id,
            hospital_id=hid,
            day_of_week=payload.day_of_week,
            start_time=payload.start_time,
            end_time=payload.end_time,
            is_active=payload.is_active,
        )
        self._session.add(wh)
        self._session.flush()
        self._add_audit(
            context,
            event_type="HospitalWorkingHourCreated",
            entity_name="DoctorWorkingHour",
            entity_id=str(wh.working_hour_id),
            summary=(
                f"Added working hours for Dr. {doc.first_name} {doc.last_name} "
                f"(day={wh.day_of_week}, {wh.start_time}-{wh.end_time})."
            ),
            correlation_id=correlation_id,
        )
        self._session.commit()
        return HospitalDoctorWorkingHourItem(
            working_hour_id=wh.working_hour_id,
            doctor_id=wh.doctor_id,
            doctor_name=f"Dr. {doc.first_name} {doc.last_name}".strip(),
            day_of_week=wh.day_of_week,
            start_time=wh.start_time,
            end_time=wh.end_time,
            is_active=bool(wh.is_active),
        )

    def update_working_hour(
        self,
        context: HospitalContext,
        working_hour_id: int,
        payload: WorkingHourUpdateRequest,
        correlation_id: str | None,
    ) -> HospitalDoctorWorkingHourItem:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        row = self._session.execute(
            select(DoctorWorkingHour, Doctor)
            .join(Doctor, Doctor.doctor_id == DoctorWorkingHour.doctor_id)
            .where(
                DoctorWorkingHour.hospital_id == hid,
                DoctorWorkingHour.working_hour_id == working_hour_id,
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"Working hour {working_hour_id} was not found.")
        wh, doc = row
        next_dow = payload.day_of_week if payload.day_of_week is not None else wh.day_of_week
        next_start = payload.start_time if payload.start_time is not None else wh.start_time
        next_end = payload.end_time if payload.end_time is not None else wh.end_time
        next_active = payload.is_active if payload.is_active is not None else bool(wh.is_active)
        if next_end <= next_start:
            raise DomainValidationError("End time must be after start time.")
        if next_active:
            self._check_working_hour_conflict(
                hid, wh.doctor_id, next_dow, next_start, next_end, exclude_id=wh.working_hour_id
            )
        wh.day_of_week = next_dow
        wh.start_time = next_start
        wh.end_time = next_end
        wh.is_active = next_active
        self._add_audit(
            context,
            event_type="HospitalWorkingHourUpdated",
            entity_name="DoctorWorkingHour",
            entity_id=str(wh.working_hour_id),
            summary=(
                f"Updated working hour #{wh.working_hour_id} "
                f"for Dr. {doc.first_name} {doc.last_name}."
            ),
            correlation_id=correlation_id,
        )
        self._session.commit()
        return HospitalDoctorWorkingHourItem(
            working_hour_id=wh.working_hour_id,
            doctor_id=wh.doctor_id,
            doctor_name=f"Dr. {doc.first_name} {doc.last_name}".strip(),
            day_of_week=wh.day_of_week,
            start_time=wh.start_time,
            end_time=wh.end_time,
            is_active=bool(wh.is_active),
        )

    def delete_working_hour(
        self, context: HospitalContext, working_hour_id: int, correlation_id: str | None
    ) -> None:
        _ensure_hospital_admin_context(context)
        wh = self._session.execute(
            select(DoctorWorkingHour).where(
                DoctorWorkingHour.hospital_id == context.hospital_id,
                DoctorWorkingHour.working_hour_id == working_hour_id,
            )
        ).scalar_one_or_none()
        if wh is None:
            raise NotFoundError(f"Working hour {working_hour_id} was not found.")
        self._session.delete(wh)
        self._add_audit(
            context,
            event_type="HospitalWorkingHourDeleted",
            entity_name="DoctorWorkingHour",
            entity_id=str(working_hour_id),
            summary=f"Removed working hour #{working_hour_id}.",
            correlation_id=correlation_id,
        )
        self._session.commit()

    def create_leave(
        self,
        context: HospitalContext,
        payload: DoctorLeaveCreateRequest,
        correlation_id: str | None,
    ) -> HospitalDoctorLeaveItem:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        _hd, doc, _user = self._get_hospital_doctor_row(hid, payload.doctor_id)
        overlap = self._session.execute(
            select(DoctorLeave.leave_id).where(
                DoctorLeave.hospital_id == hid,
                DoctorLeave.doctor_id == payload.doctor_id,
                DoctorLeave.is_active == True,  # noqa: E712
                DoctorLeave.start_date <= payload.end_date,
                DoctorLeave.end_date >= payload.start_date,
            )
        ).scalar_one_or_none()
        if overlap is not None:
            raise ConflictError("An active leave entry already overlaps these dates.")
        lv = DoctorLeave(
            doctor_id=payload.doctor_id,
            hospital_id=hid,
            start_date=payload.start_date,
            end_date=payload.end_date,
            leave_reason=payload.leave_reason,
            is_active=True,
        )
        self._session.add(lv)
        self._session.flush()
        self._add_audit(
            context,
            event_type="HospitalDoctorLeaveCreated",
            entity_name="DoctorLeave",
            entity_id=str(lv.leave_id),
            summary=(
                f"Recorded leave for Dr. {doc.first_name} {doc.last_name} "
                f"({lv.start_date} to {lv.end_date})."
            ),
            correlation_id=correlation_id,
        )
        self._session.commit()
        return HospitalDoctorLeaveItem(
            leave_id=lv.leave_id,
            doctor_id=lv.doctor_id,
            doctor_name=f"Dr. {doc.first_name} {doc.last_name}".strip(),
            start_date=lv.start_date,
            end_date=lv.end_date,
            leave_reason=lv.leave_reason,
            is_active=bool(lv.is_active),
        )

    def delete_leave(
        self, context: HospitalContext, leave_id: int, correlation_id: str | None
    ) -> None:
        _ensure_hospital_admin_context(context)
        lv = self._session.execute(
            select(DoctorLeave).where(
                DoctorLeave.hospital_id == context.hospital_id,
                DoctorLeave.leave_id == leave_id,
            )
        ).scalar_one_or_none()
        if lv is None:
            raise NotFoundError(f"Doctor leave {leave_id} was not found.")
        self._session.delete(lv)
        self._add_audit(
            context,
            event_type="HospitalDoctorLeaveDeleted",
            entity_name="DoctorLeave",
            entity_id=str(leave_id),
            summary=f"Removed doctor leave #{leave_id}.",
            correlation_id=correlation_id,
        )
        self._session.commit()

    def create_holiday(
        self,
        context: HospitalContext,
        payload: HospitalHolidayCreateRequest,
        correlation_id: str | None,
    ) -> HospitalHolidayItem:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        dup = self._session.execute(
            select(HospitalHoliday.holiday_id).where(
                HospitalHoliday.hospital_id == hid,
                HospitalHoliday.holiday_date == payload.holiday_date,
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise ConflictError("A hospital holiday is already configured for this date.")
        hol = HospitalHoliday(
            hospital_id=hid,
            holiday_date=payload.holiday_date,
            holiday_name=payload.holiday_name,
            is_active=True,
        )
        self._session.add(hol)
        self._session.flush()
        self._add_audit(
            context,
            event_type="HospitalHolidayCreated",
            entity_name="HospitalHoliday",
            entity_id=str(hol.holiday_id),
            summary=f"Added hospital holiday '{hol.holiday_name}' ({hol.holiday_date}).",
            correlation_id=correlation_id,
        )
        self._session.commit()
        return HospitalHolidayItem(
            holiday_id=hol.holiday_id,
            holiday_date=hol.holiday_date,
            holiday_name=hol.holiday_name,
            is_active=bool(hol.is_active),
        )

    def delete_holiday(
        self, context: HospitalContext, holiday_id: int, correlation_id: str | None
    ) -> None:
        _ensure_hospital_admin_context(context)
        hol = self._session.execute(
            select(HospitalHoliday).where(
                HospitalHoliday.hospital_id == context.hospital_id,
                HospitalHoliday.holiday_id == holiday_id,
            )
        ).scalar_one_or_none()
        if hol is None:
            raise NotFoundError(f"Holiday {holiday_id} was not found.")
        self._session.delete(hol)
        self._add_audit(
            context,
            event_type="HospitalHolidayDeleted",
            entity_name="HospitalHoliday",
            entity_id=str(holiday_id),
            summary=f"Removed hospital holiday #{holiday_id}.",
            correlation_id=correlation_id,
        )
        self._session.commit()

    def generate_slots(
        self,
        context: HospitalContext,
        payload: SlotGenerateRequest,
        correlation_id: str | None,
    ) -> SlotGenerateResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        _hd, doc, _user = self._get_hospital_doctor_row(hid, payload.doctor_id)

        wh_rows = list(
            self._session.execute(
                select(DoctorWorkingHour).where(
                    DoctorWorkingHour.hospital_id == hid,
                    DoctorWorkingHour.doctor_id == payload.doctor_id,
                    DoctorWorkingHour.is_active == True,  # noqa: E712
                )
            ).scalars()
        )
        if not wh_rows:
            raise DomainValidationError(
                "Configure at least one active weekly working-hour block before generating slots."
            )

        holidays = set(
            self._session.execute(
                select(HospitalHoliday.holiday_date).where(
                    HospitalHoliday.hospital_id == hid,
                    HospitalHoliday.is_active == True,  # noqa: E712
                    HospitalHoliday.holiday_date >= payload.start_date,
                    HospitalHoliday.holiday_date <= payload.end_date,
                )
            ).scalars()
        )
        leaves = list(
            self._session.execute(
                select(DoctorLeave).where(
                    DoctorLeave.hospital_id == hid,
                    DoctorLeave.doctor_id == payload.doctor_id,
                    DoctorLeave.is_active == True,  # noqa: E712
                    DoctorLeave.start_date <= payload.end_date,
                    DoctorLeave.end_date >= payload.start_date,
                )
            ).scalars()
        )
        start_dt = datetime.combine(payload.start_date, time.min)
        end_dt = datetime.combine(payload.end_date + timedelta(days=1), time.min)
        existing_starts = set(
            self._session.execute(
                select(AppointmentSlot.start_at).where(
                    AppointmentSlot.hospital_id == hid,
                    AppointmentSlot.doctor_id == payload.doctor_id,
                    AppointmentSlot.start_at >= start_dt,
                    AppointmentSlot.start_at < end_dt,
                )
            ).scalars()
        )

        by_dow: dict[int, list[DoctorWorkingHour]] = defaultdict(list)
        for w in wh_rows:
            by_dow[int(w.day_of_week)].append(w)

        has_avail_table = inspect(self._session.get_bind()).has_table("DoctorAvailabilityRequest")
        created = 0
        skipped = 0
        delta = timedelta(minutes=payload.slot_duration_minutes)
        cur_date = payload.start_date
        while cur_date <= payload.end_date:
            on_leave = any(lv.start_date <= cur_date <= lv.end_date for lv in leaves)
            if cur_date not in holidays and not on_leave:
                for w in by_dow.get(cur_date.isoweekday(), []):
                    cursor = datetime.combine(cur_date, w.start_time)
                    limit_dt = datetime.combine(cur_date, w.end_time)
                    while cursor + delta <= limit_dt:
                        slot_start = cursor
                        slot_end = cursor + delta
                        blocked_by_req = has_avail_table and has_active_blocking_request_for_slot(
                            self._session,
                            hospital_id=hid,
                            doctor_id=payload.doctor_id,
                            slot_start_at=slot_start,
                            slot_end_at=slot_end,
                        )
                        if slot_start in existing_starts or blocked_by_req:
                            skipped += 1
                        else:
                            self._session.add(
                                AppointmentSlot(
                                    doctor_id=payload.doctor_id,
                                    hospital_id=hid,
                                    start_at=slot_start,
                                    end_at=slot_end,
                                    slot_status="Available",
                                )
                            )
                            existing_starts.add(slot_start)
                            created += 1
                        cursor += delta
            cur_date += timedelta(days=1)

        self._add_audit(
            context,
            event_type="HospitalSlotsGenerated",
            entity_name="AppointmentSlot",
            entity_id=str(doc.doctor_id),
            summary=(
                f"Generated {created} slots (skipped {skipped}) for Dr. {doc.first_name} "
                f"{doc.last_name} ({payload.start_date} to {payload.end_date})."
            ),
            correlation_id=correlation_id,
        )
        self._session.commit()
        return SlotGenerateResponse(
            doctor_id=payload.doctor_id,
            created_count=created,
            skipped_count=skipped,
        )

    # ------------------------------------------------------------------
    # Appointments (Hospital-scoped operational queue; zero clinical PHI)
    # ------------------------------------------------------------------

    def list_appointments(
        self,
        context: HospitalContext,
        *,
        search: str | None = None,
        appointment_status: str | None = None,
        appointment_mode: str | None = None,
        doctor_id: int | None = None,
        department_id: int | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> HospitalAppointmentListResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        filters: list[ColumnElement[bool]] = [Appointment.hospital_id == hid]

        if appointment_status:
            filters.append(Appointment.appointment_status == appointment_status)
        if appointment_mode:
            filters.append(Appointment.appointment_mode == appointment_mode)
        if doctor_id is not None:
            filters.append(Appointment.doctor_id == doctor_id)
        if department_id is not None:
            dept_docs = select(DoctorDepartment.doctor_id).where(
                DoctorDepartment.hospital_id == hid,
                DoctorDepartment.department_id == department_id,
            )
            filters.append(Appointment.doctor_id.in_(dept_docs))
        if date_from is not None:
            filters.append(AppointmentSlot.start_at >= datetime.combine(date_from, time.min))
        if date_to is not None:
            filters.append(
                AppointmentSlot.start_at
                < datetime.combine(date_to + timedelta(days=1), time.min)
            )
        if search:
            term = search.strip().lower()
            if term:
                filters.append(
                    func.lower(Doctor.first_name).contains(term, autoescape=True)
                    | func.lower(Doctor.last_name).contains(term, autoescape=True)
                    | func.lower(Patient.first_name).contains(term, autoescape=True)
                    | func.lower(Patient.last_name).contains(term, autoescape=True)
                    | func.lower(func.coalesce(HospitalPatient.medical_record_number, "")).contains(
                        term, autoescape=True
                    )
                )

        total = int(
            self._session.execute(
                select(func.count(Appointment.appointment_id))
                .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
                .join(Doctor, Doctor.doctor_id == Appointment.doctor_id)
                .join(Patient, Patient.patient_id == Appointment.patient_id)
                .outerjoin(
                    HospitalPatient,
                    (HospitalPatient.patient_id == Patient.patient_id)
                    & (HospitalPatient.hospital_id == hid),
                )
                .where(*filters)
            ).scalar_one()
        )
        rows = self._session.execute(
            select(Appointment, AppointmentSlot, Doctor, Patient, HospitalPatient)
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .join(Doctor, Doctor.doctor_id == Appointment.doctor_id)
            .join(Patient, Patient.patient_id == Appointment.patient_id)
            .outerjoin(
                HospitalPatient,
                (HospitalPatient.patient_id == Patient.patient_id)
                & (HospitalPatient.hospital_id == hid),
            )
            .where(*filters)
            .order_by(AppointmentSlot.start_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()

        doc_ids = list({d.doctor_id for _a, _s, d, _p, _hp in rows})
        dept_map: dict[int, str] = {}
        if doc_ids:
            for did, dname in self._session.execute(
                select(DoctorDepartment.doctor_id, Department.department_name)
                .join(Department, Department.department_id == DoctorDepartment.department_id)
                .where(
                    DoctorDepartment.hospital_id == hid,
                    DoctorDepartment.doctor_id.in_(doc_ids),
                )
            ).all():
                dept_map.setdefault(int(did), str(dname))

        items = [
            HospitalUpcomingAppointmentItem(
                appointment_id=a.appointment_id,
                slot_id=s.slot_id,
                slot_date=s.start_at.date(),
                start_time=s.start_at.time(),
                end_time=s.end_at.time(),
                doctor_id=d.doctor_id,
                doctor_name=f"Dr. {d.first_name} {d.last_name}".strip(),
                department_name=dept_map.get(d.doctor_id),
                patient_id=p.patient_id,
                patient_name=f"{p.first_name} {p.last_name}".strip(),
                medical_record_number=hp.medical_record_number if hp else None,
                appointment_mode=a.appointment_mode,
                appointment_status=a.appointment_status,
                created_at=a.created_at,
            )
            for a, s, d, p, hp in rows
        ]
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return HospitalAppointmentListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    def get_appointment_detail(
        self, context: HospitalContext, appointment_id: int
    ) -> HospitalAppointmentDetailResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        row = self._session.execute(
            select(Appointment, AppointmentSlot, Doctor, Patient, UserAccount, HospitalPatient)
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .join(Doctor, Doctor.doctor_id == Appointment.doctor_id)
            .join(Patient, Patient.patient_id == Appointment.patient_id)
            .join(UserAccount, UserAccount.user_id == Patient.user_id)
            .outerjoin(
                HospitalPatient,
                (HospitalPatient.patient_id == Patient.patient_id)
                & (HospitalPatient.hospital_id == hid),
            )
            .where(
                Appointment.hospital_id == hid,
                Appointment.appointment_id == appointment_id,
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"Appointment {appointment_id} was not found in this hospital.")
        a, s, d, p, u, hp = row
        dept_name = self._session.execute(
            select(Department.department_name)
            .join(DoctorDepartment, DoctorDepartment.department_id == Department.department_id)
            .where(
                DoctorDepartment.hospital_id == hid,
                DoctorDepartment.doctor_id == d.doctor_id,
            )
            .limit(1)
        ).scalar_one_or_none()
        return HospitalAppointmentDetailResponse(
            appointment_id=a.appointment_id,
            slot_id=s.slot_id,
            slot_date=s.start_at.date(),
            start_time=s.start_at.time(),
            end_time=s.end_at.time(),
            doctor_id=d.doctor_id,
            doctor_name=f"Dr. {d.first_name} {d.last_name}".strip(),
            department_name=str(dept_name) if dept_name else None,
            patient_id=p.patient_id,
            patient_name=f"{p.first_name} {p.last_name}".strip(),
            medical_record_number=hp.medical_record_number if hp else None,
            appointment_mode=a.appointment_mode,
            appointment_status=a.appointment_status,
            created_at=a.created_at,
            doctor_registration_no=d.professional_registration_no,
            patient_email=u.email,
            updated_at=a.updated_at,
        )

    def update_appointment_status(
        self,
        context: HospitalContext,
        appointment_id: int,
        payload: HospitalAppointmentStatusUpdateRequest,
        correlation_id: str | None,
    ) -> HospitalAppointmentDetailResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        row = self._session.execute(
            select(Appointment, AppointmentSlot)
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .where(
                Appointment.hospital_id == hid,
                Appointment.appointment_id == appointment_id,
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"Appointment {appointment_id} was not found in this hospital.")
        appt, slot = row
        prev = appt.appointment_status
        if prev != "Booked":
            raise DomainValidationError(
                f"Cannot change appointment status from '{prev}' to "
                f"'{payload.appointment_status}'. Only Booked appointments can be updated."
            )
        appt.appointment_status = payload.appointment_status
        appt.updated_at = datetime.now(UTC)
        if payload.appointment_status == "Cancelled":
            release_or_block_slot_after_appointment_release(
                self._session,
                hospital_id=hid,
                slot=slot,
            )
        self._add_audit(
            context,
            event_type="HospitalAppointmentStatusUpdated",
            entity_name="Appointment",
            entity_id=str(appointment_id),
            summary=(
                f"Updated appointment #{appointment_id} from '{prev}' to "
                f"'{payload.appointment_status}'"
                + (f" ({payload.reason})" if payload.reason else ".")
            ),
            correlation_id=correlation_id,
        )
        try:
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            raise ConflictError("Selected slot is no longer available.") from exc
        return self.get_appointment_detail(context, appointment_id)

    # ------------------------------------------------------------------
    # Patients (Hospital-scoped enrollment directory; restricted PHI redacted)
    # ------------------------------------------------------------------

    def list_patients(
        self,
        context: HospitalContext,
        *,
        search: str | None = None,
        is_active: bool | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> HospitalPatientListResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        filters: list[ColumnElement[bool]] = [HospitalPatient.hospital_id == hid]
        if is_active is not None:
            filters.append(HospitalPatient.is_active == bool(is_active))
        if search:
            term = search.strip().lower()
            if term:
                filters.append(
                    func.lower(Patient.first_name).contains(term, autoescape=True)
                    | func.lower(Patient.last_name).contains(term, autoescape=True)
                    | func.lower(func.coalesce(HospitalPatient.medical_record_number, "")).contains(
                        term, autoescape=True
                    )
                    | func.lower(func.coalesce(UserAccount.email, "")).contains(
                        term, autoescape=True
                    )
                )

        total = int(
            self._session.execute(
                select(func.count(HospitalPatient.hospital_patient_id))
                .join(Patient, Patient.patient_id == HospitalPatient.patient_id)
                .join(UserAccount, UserAccount.user_id == Patient.user_id)
                .where(*filters)
            ).scalar_one()
        )
        rows = self._session.execute(
            select(HospitalPatient, Patient, UserAccount)
            .join(Patient, Patient.patient_id == HospitalPatient.patient_id)
            .join(UserAccount, UserAccount.user_id == Patient.user_id)
            .where(*filters)
            .order_by(HospitalPatient.enrolled_at.desc(), Patient.last_name.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()

        p_ids = [p.patient_id for _hp, p, _u in rows]
        total_appts: dict[int, int] = defaultdict(int)
        upcoming_appts: dict[int, int] = defaultdict(int)
        if p_ids:
            today = datetime.now(UTC).date()
            today_start = datetime(today.year, today.month, today.day, 0, 0, 0)
            for pid, cnt in self._session.execute(
                select(Appointment.patient_id, func.count(Appointment.appointment_id))
                .where(Appointment.hospital_id == hid, Appointment.patient_id.in_(p_ids))
                .group_by(Appointment.patient_id)
            ).all():
                total_appts[int(pid)] = int(cnt)
            for pid, cnt in self._session.execute(
                select(Appointment.patient_id, func.count(Appointment.appointment_id))
                .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
                .where(
                    Appointment.hospital_id == hid,
                    Appointment.patient_id.in_(p_ids),
                    Appointment.appointment_status == "Booked",
                    AppointmentSlot.start_at >= today_start,
                )
                .group_by(Appointment.patient_id)
            ).all():
                upcoming_appts[int(pid)] = int(cnt)

        items = [
            HospitalPatientSummary(
                patient_id=p.patient_id,
                hospital_patient_id=hp.hospital_patient_id,
                medical_record_number=hp.medical_record_number,
                first_name=p.first_name,
                last_name=p.last_name,
                full_name=f"{p.first_name} {p.last_name}".strip(),
                email=u.email,
                date_of_birth=p.date_of_birth,
                is_active=bool(hp.is_active),
                enrolled_at=hp.enrolled_at,
                appointment_count=total_appts.get(p.patient_id, 0),
                upcoming_appointments_count=upcoming_appts.get(p.patient_id, 0),
            )
            for hp, p, u in rows
        ]
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return HospitalPatientListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    def get_patient_detail(
        self, context: HospitalContext, patient_id: int
    ) -> HospitalPatientDetailResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        row = self._session.execute(
            select(HospitalPatient, Patient, UserAccount)
            .join(Patient, Patient.patient_id == HospitalPatient.patient_id)
            .join(UserAccount, UserAccount.user_id == Patient.user_id)
            .where(
                HospitalPatient.hospital_id == hid,
                HospitalPatient.patient_id == patient_id,
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"Patient {patient_id} is not enrolled in this hospital.")
        hp, p, u = row

        # Latest consent preference per consent_type (non-clinical)
        consent_rows = list(
            self._session.execute(
                select(PatientConsent)
                .where(PatientConsent.patient_id == patient_id)
                .order_by(PatientConsent.consent_id.desc())
            ).scalars()
        )
        seen_types: set[str] = set()
        consents: list[HospitalPatientConsentFlag] = []
        for c in consent_rows:
            if c.consent_type not in seen_types:
                seen_types.add(c.consent_type)
                consents.append(
                    HospitalPatientConsentFlag(
                        consent_type=c.consent_type,
                        is_granted=bool(c.is_granted),
                        policy_version=c.policy_version,
                        updated_at=c.recorded_at,
                    )
                )

        # Filter strictly for this patient in this hospital
        p_appt_rows = self._session.execute(
            select(Appointment, AppointmentSlot, Doctor)
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .join(Doctor, Doctor.doctor_id == Appointment.doctor_id)
            .where(
                Appointment.hospital_id == hid,
                Appointment.patient_id == patient_id,
            )
            .order_by(AppointmentSlot.start_at.desc())
            .limit(10)
        ).all()
        today = datetime.now(UTC).date()
        today_start = datetime(today.year, today.month, today.day, 0, 0, 0)
        recent_appts = [
            HospitalUpcomingAppointmentItem(
                appointment_id=a.appointment_id,
                slot_id=s.slot_id,
                slot_date=s.start_at.date(),
                start_time=s.start_at.time(),
                end_time=s.end_at.time(),
                doctor_id=d.doctor_id,
                doctor_name=f"Dr. {d.first_name} {d.last_name}".strip(),
                patient_id=p.patient_id,
                patient_name=f"{p.first_name} {p.last_name}".strip(),
                medical_record_number=hp.medical_record_number,
                appointment_mode=a.appointment_mode,
                appointment_status=a.appointment_status,
                created_at=a.created_at,
            )
            for a, s, d in p_appt_rows
        ]
        total_cnt = int(
            self._session.execute(
                select(func.count(Appointment.appointment_id)).where(
                    Appointment.hospital_id == hid,
                    Appointment.patient_id == patient_id,
                )
            ).scalar_one()
        )
        upcoming_cnt = int(
            self._session.execute(
                select(func.count(Appointment.appointment_id))
                .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
                .where(
                    Appointment.hospital_id == hid,
                    Appointment.patient_id == patient_id,
                    Appointment.appointment_status == "Booked",
                    AppointmentSlot.start_at >= today_start,
                )
            ).scalar_one()
        )
        return HospitalPatientDetailResponse(
            patient_id=p.patient_id,
            hospital_patient_id=hp.hospital_patient_id,
            medical_record_number=hp.medical_record_number,
            first_name=p.first_name,
            last_name=p.last_name,
            full_name=f"{p.first_name} {p.last_name}".strip(),
            email=u.email,
            date_of_birth=p.date_of_birth,
            is_active=bool(hp.is_active),
            enrolled_at=hp.enrolled_at,
            appointment_count=total_cnt,
            upcoming_appointments_count=upcoming_cnt,
            restricted_clinical_phi_redacted=True,
            consents=consents,
            recent_appointments=recent_appts,
        )

    def update_patient_enrollment(
        self,
        context: HospitalContext,
        patient_id: int,
        payload: HospitalPatientUpdateRequest,
        correlation_id: str | None,
    ) -> HospitalPatientDetailResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        hp = self._session.execute(
            select(HospitalPatient).where(
                HospitalPatient.hospital_id == hid,
                HospitalPatient.patient_id == patient_id,
            )
        ).scalar_one_or_none()
        if hp is None:
            raise NotFoundError(f"Patient {patient_id} is not enrolled in this hospital.")
        if "medical_record_number" in payload.model_fields_set:
            if payload.medical_record_number:
                dup = self._session.execute(
                    select(HospitalPatient.hospital_patient_id).where(
                        HospitalPatient.hospital_id == hid,
                        HospitalPatient.medical_record_number == payload.medical_record_number,
                        HospitalPatient.patient_id != patient_id,
                    )
                ).scalar_one_or_none()
                if dup is not None:
                    raise ConflictError(
                        "This MRN is already assigned to another patient in this hospital."
                    )
            hp.medical_record_number = payload.medical_record_number
        if payload.is_active is not None:
            hp.is_active = payload.is_active

        self._add_audit(
            context,
            event_type="HospitalPatientEnrollmentUpdated",
            entity_name="HospitalPatient",
            entity_id=str(hp.hospital_patient_id),
            summary=f"Updated hospital enrollment/MRN for patient #{patient_id}.",
            correlation_id=correlation_id,
        )
        self._session.commit()
        return self.get_patient_detail(context, patient_id)

    # ------------------------------------------------------------------
    # Reports & Analytics (Hospital-scoped operational metrics)
    # ------------------------------------------------------------------

    def get_reports(self, context: HospitalContext, *, days: int = 30) -> HospitalReportsResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        hosp = self._get_hospital(hid)
        today = datetime.now(UTC).date()
        since = today - timedelta(days=days - 1)
        since_dt = datetime.combine(since, time.min)
        until_dt = datetime.combine(today + timedelta(days=31), time.min)

        appt_rows = self._session.execute(
            select(
                Appointment.doctor_id,
                Appointment.appointment_status,
                Appointment.appointment_mode,
                AppointmentSlot.start_at,
            )
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .where(
                Appointment.hospital_id == hid,
                AppointmentSlot.start_at >= since_dt,
                AppointmentSlot.start_at < until_dt,
            )
        ).all()

        status_counter: Counter[str] = Counter()
        mode_counter: Counter[str] = Counter()
        daily_map: dict[date, Counter[str]] = defaultdict(Counter)
        doc_appt_status: dict[int, Counter[str]] = defaultdict(Counter)

        for did, st, mode, start_at in appt_rows:
            st_s = str(st)
            sdate = start_at.date()
            status_counter[st_s] += 1
            mode_counter[str(mode)] += 1
            doc_appt_status[int(did)][st_s] += 1
            if since <= sdate <= today:
                daily_map[sdate][st_s] += 1

        total_appts = sum(status_counter.values())
        completed = status_counter.get("Completed", 0)
        cancelled = status_counter.get("Cancelled", 0)
        no_show = status_counter.get("NoShow", 0)
        completion_pct = round((completed / total_appts) * 100, 1) if total_appts else 0.0
        no_show_pct = round((no_show / total_appts) * 100, 1) if total_appts else 0.0

        # Slot utilization in window
        slot_rows = self._session.execute(
            select(AppointmentSlot.doctor_id, AppointmentSlot.slot_status).where(
                AppointmentSlot.hospital_id == hid,
                AppointmentSlot.start_at >= since_dt,
                AppointmentSlot.start_at < until_dt,
            )
        ).all()
        total_slots = len(slot_rows)
        reserved_slots = sum(1 for _d, st in slot_rows if st == "Reserved")
        slot_util_pct = round((reserved_slots / total_slots) * 100, 1) if total_slots else 0.0

        doc_slot_counts: dict[int, Counter[str]] = defaultdict(Counter)
        for did, st in slot_rows:
            doc_slot_counts[int(did)][str(st)] += 1

        # Daily points
        daily_volume: list[DailyVolumePoint] = []
        cursor_d = since
        while cursor_d <= today:
            c = daily_map.get(cursor_d, Counter())
            daily_volume.append(
                DailyVolumePoint(
                    date_label=cursor_d.strftime("%d %b"),
                    booked=c.get("Booked", 0),
                    completed=c.get("Completed", 0),
                    cancelled=c.get("Cancelled", 0),
                    no_show=c.get("NoShow", 0),
                )
            )
            cursor_d += timedelta(days=1)

        # Department performance
        depts = list(
            self._session.execute(
                select(Department)
                .where(Department.hospital_id == hid)
                .order_by(Department.department_name.asc())
            ).scalars()
        )
        dept_doc_map: dict[int, list[int]] = defaultdict(list)
        for dept_id, did in self._session.execute(
            select(DoctorDepartment.department_id, DoctorDepartment.doctor_id).where(
                DoctorDepartment.hospital_id == hid
            )
        ).all():
            dept_doc_map[int(dept_id)].append(int(did))

        department_performance: list[DepartmentPerformanceRow] = []
        for dept in depts:
            dids = dept_doc_map.get(dept.department_id, [])
            b_cnt = sum(doc_appt_status[did].get("Booked", 0) for did in dids)
            c_cnt = sum(doc_appt_status[did].get("Completed", 0) for did in dids)
            x_cnt = sum(doc_appt_status[did].get("Cancelled", 0) for did in dids)
            department_performance.append(
                DepartmentPerformanceRow(
                    department_id=dept.department_id,
                    department_name=dept.department_name,
                    is_active=bool(dept.is_active),
                    doctor_count=len(dids),
                    booked_appointments=b_cnt,
                    completed_appointments=c_cnt,
                    cancelled_appointments=x_cnt,
                )
            )

        # Doctor utilization
        hd_rows = self._session.execute(
            select(HospitalDoctor, Doctor)
            .join(Doctor, Doctor.doctor_id == HospitalDoctor.doctor_id)
            .where(HospitalDoctor.hospital_id == hid)
            .order_by(Doctor.first_name.asc(), Doctor.last_name.asc())
        ).all()
        active_doctors = sum(1 for hd, _d in hd_rows if hd.doctor_status == "Active")
        doctor_utilization: list[DoctorUtilizationRow] = []
        for hd, d in hd_rows:
            sc = doc_slot_counts.get(d.doctor_id, Counter())
            tot_s = sum(sc.values())
            res_s = sc.get("Reserved", 0)
            avail_s = sc.get("Available", 0)
            util = round((res_s / tot_s) * 100, 1) if tot_s else 0.0
            ac = doc_appt_status.get(d.doctor_id, Counter())
            doctor_utilization.append(
                DoctorUtilizationRow(
                    doctor_id=d.doctor_id,
                    doctor_name=f"Dr. {d.first_name} {d.last_name}".strip(),
                    doctor_status=hd.doctor_status,
                    total_slots=tot_s,
                    reserved_slots=res_s,
                    available_slots=avail_s,
                    utilization_pct=util,
                    completed_appointments=ac.get("Completed", 0),
                    no_show_appointments=ac.get("NoShow", 0),
                )
            )

        registered_patients = int(
            self._session.execute(
                select(func.count(HospitalPatient.hospital_patient_id)).where(
                    HospitalPatient.hospital_id == hid,
                    HospitalPatient.is_active == True,  # noqa: E712
                )
            ).scalar_one()
        )

        return HospitalReportsResponse(
            hospital_id=hosp.hospital_id,
            hospital_code=hosp.hospital_code,
            hospital_name=hosp.hospital_name,
            days=days,
            total_appointments=total_appts,
            completed_appointments=completed,
            cancelled_appointments=cancelled,
            no_show_appointments=no_show,
            completion_rate_pct=completion_pct,
            no_show_rate_pct=no_show_pct,
            slot_utilization_pct=slot_util_pct,
            registered_patients=registered_patients,
            active_doctors=active_doctors,
            status_distribution=[
                StatusCountBucket(label=st, count=status_counter.get(st, 0))
                for st in ("Booked", "Completed", "Cancelled", "NoShow")
            ],
            mode_distribution=[
                StatusCountBucket(label=m, count=mode_counter.get(m, 0))
                for m in ("InPerson", "Online")
            ],
            daily_volume=daily_volume,
            department_performance=department_performance,
            doctor_utilization=doctor_utilization,
            generated_at_utc=datetime.now(UTC),
        )

    # ------------------------------------------------------------------
    # Appointment Rescheduling (Concurrency-safe)
    # ------------------------------------------------------------------

    def list_available_slots_for_reschedule(
        self,
        context: HospitalContext,
        *,
        doctor_id: int | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> HospitalRescheduleSlotListResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        start_d = date_from or datetime.now(UTC).date()
        end_d = date_to or (start_d + timedelta(days=14))
        start_dt = datetime.combine(start_d, time(0, 0, 0))
        end_dt = datetime.combine(end_d, time(23, 59, 59))
        filters: list[ColumnElement[bool]] = [
            AppointmentSlot.hospital_id == hid,
            AppointmentSlot.slot_status == "Available",
            AppointmentSlot.start_at >= start_dt,
            AppointmentSlot.start_at <= end_dt,
        ]
        if doctor_id is not None:
            filters.append(AppointmentSlot.doctor_id == doctor_id)

        rows = self._session.execute(
            select(AppointmentSlot, Doctor)
            .join(Doctor, Doctor.doctor_id == AppointmentSlot.doctor_id)
            .where(*filters)
            .order_by(AppointmentSlot.start_at.asc())
            .limit(100)
        ).all()
        filtered_rows = [
            (slot, doc)
            for slot, doc in rows
            if not is_slot_blocked_by_hospital_schedule(
                self._session,
                hospital_id=hid,
                doctor_id=slot.doctor_id,
                slot_start_at=slot.start_at,
                slot_end_at=slot.end_at,
            )
        ]
        return HospitalRescheduleSlotListResponse(
            items=[
                HospitalRescheduleSlotItem(
                    slot_id=slot.slot_id,
                    doctor_id=slot.doctor_id,
                    doctor_name=f"Dr. {doc.first_name} {doc.last_name}".strip(),
                    slot_date=slot.start_at.date(),
                    start_time=slot.start_at.time(),
                    end_time=slot.end_at.time(),
                    slot_status=slot.slot_status,
                )
                for slot, doc in filtered_rows
            ]
        )

    def reschedule_appointment(
        self,
        context: HospitalContext,
        appointment_id: int,
        payload: HospitalAppointmentRescheduleRequest,
        correlation_id: str | None,
    ) -> HospitalAppointmentDetailResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        row = self._session.execute(
            select(Appointment, AppointmentSlot)
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .where(
                Appointment.hospital_id == hid,
                Appointment.appointment_id == appointment_id,
            )
            .with_for_update()
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"Appointment {appointment_id} was not found in this hospital.")
        appt, old_slot = row
        if appt.appointment_status != "Booked":
            raise DomainValidationError(
                f"Cannot reschedule an appointment with status '{appt.appointment_status}'."
            )
        if payload.new_slot_id == old_slot.slot_id:
            raise DomainValidationError("Select a different slot to reschedule this appointment.")

        new_slot = self._session.execute(
            select(AppointmentSlot)
            .where(
                AppointmentSlot.hospital_id == hid,
                AppointmentSlot.slot_id == payload.new_slot_id,
            )
            .with_for_update()
        ).scalar_one_or_none()
        if new_slot is None:
            raise NotFoundError("Target slot was not found in this hospital.")
        if new_slot.slot_status != "Available":
            raise ConflictError("Selected target slot is no longer available.")

        new_slot_date = new_slot.start_at.date()
        holiday = self._session.execute(
            select(HospitalHoliday.holiday_id).where(
                HospitalHoliday.hospital_id == hid,
                HospitalHoliday.holiday_date == new_slot_date,
                HospitalHoliday.is_active == True,  # noqa: E712
            )
        ).scalar_one_or_none()
        if holiday is not None:
            raise ConflictError("Cannot reschedule onto a hospital holiday.")

        leave = self._session.execute(
            select(DoctorLeave.leave_id).where(
                DoctorLeave.hospital_id == hid,
                DoctorLeave.doctor_id == new_slot.doctor_id,
                DoctorLeave.is_active == True,  # noqa: E712
                DoctorLeave.start_date <= new_slot_date,
                DoctorLeave.end_date >= new_slot_date,
            )
        ).scalar_one_or_none()
        if leave is not None:
            raise ConflictError("Target doctor is on approved leave on that date.")

        if inspect(self._session.get_bind()).has_table(
            "DoctorAvailabilityRequest"
        ) and has_active_blocking_request_for_slot(
            self._session,
            hospital_id=hid,
            doctor_id=new_slot.doctor_id,
            slot_start_at=new_slot.start_at,
            slot_end_at=new_slot.end_at,
        ):
            raise ConflictError(
                "Target doctor has an approved or emergency unavailability during this slot."
            )

        existing_booked = self._session.execute(
            select(Appointment.appointment_id).where(
                Appointment.slot_id == new_slot.slot_id,
                Appointment.appointment_status == "Booked",
            )
        ).scalar_one_or_none()
        if existing_booked is not None:
            raise ConflictError("Selected slot already has an active booked appointment.")

        release_or_block_slot_after_appointment_release(
            self._session,
            hospital_id=hid,
            slot=old_slot,
        )
        new_slot.slot_status = "Reserved"
        appt.slot_id = new_slot.slot_id
        appt.doctor_id = new_slot.doctor_id
        appt.updated_at = datetime.now(UTC)

        self._add_audit(
            context,
            event_type="HospitalAppointmentRescheduled",
            entity_name="Appointment",
            entity_id=str(appointment_id),
            summary=(
                f"Rescheduled appointment #{appointment_id} from slot #{old_slot.slot_id} "
                f"({old_slot.start_at.date()} {old_slot.start_at.time()}) to slot "
                f"#{new_slot.slot_id} ({new_slot_date} {new_slot.start_at.time()})"
                + (f" ({payload.reason})" if payload.reason else ".")
            ),
            correlation_id=correlation_id,
        )
        try:
            self._session.commit()
        except IntegrityError as exc:
            self._session.rollback()
            raise ConflictError("Selected slot is no longer available.") from exc
        return self.get_appointment_detail(context, appointment_id)

    # ------------------------------------------------------------------
    # Doctor Availability & Unavailability Requests
    # ------------------------------------------------------------------

    def _hydrate_hospital_availability_request(
        self,
        req: DoctorAvailabilityRequest,
        doc: Doctor,
        reviewer_names: dict[int, str],
    ) -> HospitalAvailabilityRequestItem:
        blocked_count = 0
        if req.request_status in (
            *ACTIVE_BLOCKING_REQUEST_STATUSES,
            AvailabilityRequestStatus.RESOLVED.value,
        ):
            blocked_count = count_blocked_slots_in_window(
                self._session,
                hospital_id=req.hospital_id,
                doctor_id=req.doctor_id,
                start_at=req.start_at,
                end_at=req.end_at,
            )

        affected_booked = 0
        affected_waiting = 0
        if req.request_status != AvailabilityRequestStatus.WITHDRAWN.value:
            affected_booked = len(
                list_affected_booked_appointments(
                    self._session,
                    hospital_id=req.hospital_id,
                    doctor_id=req.doctor_id,
                    start_at=req.start_at,
                    end_at=req.end_at,
                )
            )
            start_d, end_d = inclusive_request_date_span(req)
            affected_waiting = len(
                list_affected_waiting_list(
                    self._session,
                    hospital_id=req.hospital_id,
                    doctor_id=req.doctor_id,
                    start_date=start_d,
                    end_date=end_d,
                )
            )

        reviewer_name = (
            reviewer_names.get(req.reviewed_by_user_id)
            if req.reviewed_by_user_id is not None
            else None
        )
        return HospitalAvailabilityRequestItem(
            request_id=req.request_id,
            doctor_id=req.doctor_id,
            doctor_name=f"Dr. {doc.first_name} {doc.last_name}".strip(),
            registration_no=doc.professional_registration_no,
            hospital_id=req.hospital_id,
            request_type=req.request_type,
            request_date=req.request_date,
            start_at=req.start_at,
            end_at=req.end_at,
            is_full_day=bool(req.is_full_day),
            reason=req.reason,
            request_status=req.request_status,
            submitted_at=req.submitted_at,
            reviewed_by_user_id=req.reviewed_by_user_id,
            reviewed_by_name=reviewer_name,
            reviewed_at=req.reviewed_at,
            admin_comment=req.admin_comment,
            updated_at=req.updated_at,
            blocked_slots_count=blocked_count,
            affected_booked_appointments_count=affected_booked,
            affected_waiting_list_count=affected_waiting,
        )

    def list_availability_requests(
        self,
        context: HospitalContext,
        *,
        request_status: str | None = None,
        request_type: str | None = None,
        doctor_id: int | None = None,
    ) -> HospitalAvailabilityRequestListResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        tz_name = resolve_hospital_timezone(self._session, hid)

        stmt = (
            select(DoctorAvailabilityRequest, Doctor)
            .join(Doctor, Doctor.doctor_id == DoctorAvailabilityRequest.doctor_id)
            .where(DoctorAvailabilityRequest.hospital_id == hid)
        )
        if request_status:
            stmt = stmt.where(DoctorAvailabilityRequest.request_status == request_status)
        if request_type:
            stmt = stmt.where(DoctorAvailabilityRequest.request_type == request_type)
        if doctor_id is not None:
            stmt = stmt.where(DoctorAvailabilityRequest.doctor_id == doctor_id)

        rows = self._session.execute(
            stmt.order_by(
                DoctorAvailabilityRequest.submitted_at.desc(),
                DoctorAvailabilityRequest.request_id.desc(),
            )
        ).all()

        reviewer_ids = sorted(
            {req.reviewed_by_user_id for req, _ in rows if req.reviewed_by_user_id is not None}
        )
        reviewer_names: dict[int, str] = {}
        if reviewer_ids:
            rev_rows = self._session.execute(
                select(UserAccount.user_id, UserAccount.display_name).where(
                    UserAccount.user_id.in_(reviewer_ids)
                )
            ).all()
            reviewer_names = {int(uid): str(name) for uid, name in rev_rows}

        all_status_rows = self._session.execute(
            select(
                DoctorAvailabilityRequest.request_status,
                func.count(DoctorAvailabilityRequest.request_id),
            )
            .where(DoctorAvailabilityRequest.hospital_id == hid)
            .group_by(DoctorAvailabilityRequest.request_status)
        ).all()
        status_counts = {str(st): int(cnt) for st, cnt in all_status_rows}

        items = [
            self._hydrate_hospital_availability_request(req, doc, reviewer_names)
            for req, doc in rows
        ]
        summary = HospitalAvailabilityRequestSummary(
            pending_count=status_counts.get(AvailabilityRequestStatus.PENDING.value, 0),
            emergency_reported_count=status_counts.get(
                AvailabilityRequestStatus.EMERGENCY_REPORTED.value, 0
            ),
            approved_count=status_counts.get(AvailabilityRequestStatus.APPROVED.value, 0),
            rejected_count=status_counts.get(AvailabilityRequestStatus.REJECTED.value, 0),
            resolved_count=status_counts.get(AvailabilityRequestStatus.RESOLVED.value, 0),
            withdrawn_count=status_counts.get(AvailabilityRequestStatus.WITHDRAWN.value, 0),
        )
        return HospitalAvailabilityRequestListResponse(
            hospital_timezone=tz_name,
            items=items,
            summary=summary,
        )

    def get_availability_request_impact(
        self,
        context: HospitalContext,
        request_id: int,
    ) -> HospitalAvailabilityRequestImpactResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        row = self._session.execute(
            select(DoctorAvailabilityRequest, Doctor)
            .join(Doctor, Doctor.doctor_id == DoctorAvailabilityRequest.doctor_id)
            .where(
                DoctorAvailabilityRequest.hospital_id == hid,
                DoctorAvailabilityRequest.request_id == request_id,
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"Availability request #{request_id} was not found.")
        req, doc = row

        reviewer_names: dict[int, str] = {}
        if req.reviewed_by_user_id is not None:
            name = self._session.execute(
                select(UserAccount.display_name).where(
                    UserAccount.user_id == req.reviewed_by_user_id
                )
            ).scalar_one_or_none()
            if name is not None:
                reviewer_names[req.reviewed_by_user_id] = str(name)

        item = self._hydrate_hospital_availability_request(req, doc, reviewer_names)
        affected_appts = list_affected_booked_appointments(
            self._session,
            hospital_id=hid,
            doctor_id=req.doctor_id,
            start_at=req.start_at,
            end_at=req.end_at,
        )
        start_d, end_d = inclusive_request_date_span(req)
        affected_wait = list_affected_waiting_list(
            self._session,
            hospital_id=hid,
            doctor_id=req.doctor_id,
            start_date=start_d,
            end_date=end_d,
        )
        alt_slots = list_alternative_slots(
            self._session,
            hospital_id=hid,
            anchor_date=start_d,
            limit=30,
        )
        return HospitalAvailabilityRequestImpactResponse(
            request=item,
            affected_appointments=[
                HospitalAvailabilityRequestAffectedAppointmentItem(
                    appointment_id=a.appointment_id,
                    patient_id=a.patient_id,
                    patient_name=a.patient_name,
                    medical_record_number=a.medical_record_number,
                    slot_id=a.slot_id,
                    slot_date=a.slot_date,
                    start_time=a.start_time,
                    end_time=a.end_time,
                    appointment_mode=a.appointment_mode,
                    appointment_status=a.appointment_status,
                )
                for a in affected_appts
            ],
            affected_waiting_list=[
                HospitalAvailabilityRequestWaitingListItem(
                    waiting_list_id=w.waiting_list_id,
                    patient_id=w.patient_id,
                    patient_name=w.patient_name,
                    medical_record_number=w.medical_record_number,
                    preferred_date=w.preferred_date,
                    entry_status=w.entry_status,
                    queue_position=w.queue_position,
                    created_at=w.created_at,
                )
                for w in affected_wait
            ],
            alternative_slots=[
                HospitalRescheduleSlotItem(
                    slot_id=s.slot_id,
                    doctor_id=s.doctor_id,
                    doctor_name=s.doctor_name,
                    slot_date=s.slot_date,
                    start_time=s.start_time,
                    end_time=s.end_time,
                    slot_status=s.slot_status,
                )
                for s in alt_slots
            ],
        )

    def review_availability_request(
        self,
        context: HospitalContext,
        request_id: int,
        payload: HospitalAvailabilityRequestReviewRequest,
        correlation_id: str | None,
    ) -> HospitalAvailabilityRequestReviewResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        row = self._session.execute(
            select(DoctorAvailabilityRequest, Doctor)
            .join(Doctor, Doctor.doctor_id == DoctorAvailabilityRequest.doctor_id)
            .where(
                DoctorAvailabilityRequest.hospital_id == hid,
                DoctorAvailabilityRequest.request_id == request_id,
            )
            .with_for_update()
            .with_hint(
                DoctorAvailabilityRequest, "WITH (UPDLOCK, ROWLOCK)", dialect_name="mssql"
            )
        ).one_or_none()
        if row is None:
            self._session.rollback()
            raise NotFoundError(f"Availability request #{request_id} was not found.")
        req, doc = row

        blocked_created = 0
        preserved_count = 0
        if payload.decision == "approve":
            if req.request_status != AvailabilityRequestStatus.PENDING.value:
                self._session.rollback()
                raise ConflictError(
                    f"Cannot approve request with status '{req.request_status}'. "
                    "Only Pending requests can be approved."
                )
            req.request_status = AvailabilityRequestStatus.APPROVED.value
            should_block = (
                payload.block_overlapping_slots
                if payload.block_overlapping_slots is not None
                else (req.request_type == AvailabilityRequestType.PLANNED_UNAVAILABILITY.value)
            )
            if should_block:
                outcome = block_overlapping_available_slots(
                    self._session,
                    hospital_id=hid,
                    doctor_id=req.doctor_id,
                    start_at=req.start_at,
                    end_at=req.end_at,
                )
                blocked_created = outcome.newly_blocked_count
                preserved_count = outcome.preserved_booked_or_reserved_count
            event_type = "HospitalAvailabilityRequestApproved"
        elif payload.decision == "reject":
            if req.request_status != AvailabilityRequestStatus.PENDING.value:
                self._session.rollback()
                raise ConflictError(
                    f"Cannot reject request with status '{req.request_status}'. "
                    "Only Pending requests can be rejected."
                )
            req.request_status = AvailabilityRequestStatus.REJECTED.value
            event_type = "HospitalAvailabilityRequestRejected"
        else:
            if req.request_status != AvailabilityRequestStatus.EMERGENCY_REPORTED.value:
                self._session.rollback()
                raise ConflictError(
                    f"Cannot resolve request with status '{req.request_status}'. "
                    "Only EmergencyReported records can be marked Resolved."
                )
            req.request_status = AvailabilityRequestStatus.RESOLVED.value
            event_type = "HospitalEmergencyUnavailabilityResolved"

        now_utc = datetime.now(UTC)
        req.reviewed_by_user_id = context.user_id
        req.reviewed_at = now_utc
        req.admin_comment = payload.admin_comment
        req.updated_at = now_utc

        summary_msg = (
            f"Admin {payload.decision}d {req.request_type} request #{req.request_id} for "
            f"Dr. {doc.first_name} {doc.last_name} ({req.request_date})"
            + (f" — {payload.admin_comment}" if payload.admin_comment else ".")
        )
        self._add_audit(
            context,
            event_type=event_type,
            entity_name="DoctorAvailabilityRequest",
            entity_id=str(req.request_id),
            summary=summary_msg,
            correlation_id=correlation_id,
        )
        self._session.commit()
        self._session.refresh(req)

        reviewer_name = self._session.execute(
            select(UserAccount.display_name).where(UserAccount.user_id == context.user_id)
        ).scalar_one_or_none()
        reviewer_map = (
            {context.user_id: str(reviewer_name)} if reviewer_name is not None else {}
        )
        item = self._hydrate_hospital_availability_request(req, doc, reviewer_map)
        return HospitalAvailabilityRequestReviewResponse(
            request=item,
            blocked_slots_created=blocked_created,
            preserved_slots_count=preserved_count,
            affected_booked_appointments_count=item.affected_booked_appointments_count,
            affected_waiting_list_count=item.affected_waiting_list_count,
            message=summary_msg,
        )

    # ------------------------------------------------------------------
    # Waiting List Management
    # ------------------------------------------------------------------

    def list_waiting_list(
        self,
        context: HospitalContext,
        *,
        entry_status: str | None = None,
        doctor_id: int | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> HospitalWaitingListResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        filters: list[ColumnElement[bool]] = [WaitingListEntry.hospital_id == hid]
        if entry_status:
            filters.append(WaitingListEntry.entry_status == entry_status)
        if doctor_id is not None:
            filters.append(WaitingListEntry.doctor_id == doctor_id)
        if search:
            term = search.strip().lower()
            if term:
                filters.append(
                    func.lower(Patient.first_name).contains(term, autoescape=True)
                    | func.lower(Patient.last_name).contains(term, autoescape=True)
                    | func.lower(Doctor.first_name).contains(term, autoescape=True)
                    | func.lower(Doctor.last_name).contains(term, autoescape=True)
                )

        total = int(
            self._session.execute(
                select(func.count(WaitingListEntry.waiting_list_id))
                .join(Patient, Patient.patient_id == WaitingListEntry.patient_id)
                .join(Doctor, Doctor.doctor_id == WaitingListEntry.doctor_id)
                .where(*filters)
            ).scalar_one()
        )
        rows = self._session.execute(
            select(WaitingListEntry, Patient, Doctor, HospitalPatient.medical_record_number)
            .join(Patient, Patient.patient_id == WaitingListEntry.patient_id)
            .join(Doctor, Doctor.doctor_id == WaitingListEntry.doctor_id)
            .outerjoin(
                HospitalPatient,
                (HospitalPatient.hospital_id == hid)
                & (HospitalPatient.patient_id == WaitingListEntry.patient_id),
            )
            .where(*filters)
            .order_by(WaitingListEntry.preferred_date.asc(), WaitingListEntry.created_at.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        items = [
            HospitalWaitingListItem(
                waiting_list_id=entry.waiting_list_id,
                patient_id=entry.patient_id,
                patient_name=f"{pat.first_name} {pat.last_name}".strip(),
                medical_record_number=mrn,
                doctor_id=entry.doctor_id,
                doctor_name=f"Dr. {doc.first_name} {doc.last_name}".strip(),
                preferred_date=entry.preferred_date,
                entry_status=entry.entry_status,
                created_at=entry.created_at,
            )
            for entry, pat, doc, mrn in rows
        ]
        total_pages = max(1, math.ceil(total / page_size)) if total else 1
        return HospitalWaitingListResponse(
            items=items, total=total, page=page, page_size=page_size, total_pages=total_pages
        )

    def create_waiting_list_entry(
        self,
        context: HospitalContext,
        payload: HospitalWaitingListCreateRequest,
        correlation_id: str | None,
    ) -> HospitalWaitingListItem:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        hp_row = self._session.execute(
            select(HospitalPatient, Patient)
            .join(Patient, Patient.patient_id == HospitalPatient.patient_id)
            .where(
                HospitalPatient.hospital_id == hid,
                HospitalPatient.patient_id == payload.patient_id,
                HospitalPatient.is_active == True,  # noqa: E712
            )
        ).one_or_none()
        if hp_row is None:
            raise NotFoundError("Active patient enrollment was not found in this hospital.")
        hp, pat = hp_row

        hd, doc, _user = self._get_hospital_doctor_row(hid, payload.doctor_id)
        if hd.doctor_status != "Active":
            raise DomainValidationError("Doctor must be Active in this hospital for waiting list.")

        dup = self._session.execute(
            select(WaitingListEntry.waiting_list_id).where(
                WaitingListEntry.hospital_id == hid,
                WaitingListEntry.patient_id == payload.patient_id,
                WaitingListEntry.doctor_id == payload.doctor_id,
                WaitingListEntry.preferred_date == payload.preferred_date,
                WaitingListEntry.entry_status.in_(("Waiting", "Notified")),
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise ConflictError(
                "An active waiting list entry already exists for this patient, doctor, and date."
            )

        entry = WaitingListEntry(
            hospital_id=hid,
            patient_id=payload.patient_id,
            doctor_id=payload.doctor_id,
            preferred_date=payload.preferred_date,
            entry_status="Waiting",
        )
        self._session.add(entry)
        self._session.flush()
        self._add_audit(
            context,
            event_type="HospitalWaitingListCreated",
            entity_name="WaitingListEntry",
            entity_id=str(entry.waiting_list_id),
            summary=(
                f"Added patient #{payload.patient_id} to waiting list for "
                f"Dr. {doc.first_name} {doc.last_name} on {payload.preferred_date}."
            ),
            correlation_id=correlation_id,
        )
        self._session.commit()
        self._session.refresh(entry)
        return HospitalWaitingListItem(
            waiting_list_id=entry.waiting_list_id,
            patient_id=entry.patient_id,
            patient_name=f"{pat.first_name} {pat.last_name}".strip(),
            medical_record_number=hp.medical_record_number,
            doctor_id=entry.doctor_id,
            doctor_name=f"Dr. {doc.first_name} {doc.last_name}".strip(),
            preferred_date=entry.preferred_date,
            entry_status=entry.entry_status,
            created_at=entry.created_at,
        )

    def update_waiting_list_entry(
        self,
        context: HospitalContext,
        waiting_list_id: int,
        payload: HospitalWaitingListUpdateRequest,
        correlation_id: str | None,
    ) -> HospitalWaitingListItem:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        row = self._session.execute(
            select(WaitingListEntry, Patient, Doctor, HospitalPatient.medical_record_number)
            .join(Patient, Patient.patient_id == WaitingListEntry.patient_id)
            .join(Doctor, Doctor.doctor_id == WaitingListEntry.doctor_id)
            .outerjoin(
                HospitalPatient,
                (HospitalPatient.hospital_id == hid)
                & (HospitalPatient.patient_id == WaitingListEntry.patient_id),
            )
            .where(
                WaitingListEntry.hospital_id == hid,
                WaitingListEntry.waiting_list_id == waiting_list_id,
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError(f"Waiting list entry {waiting_list_id} was not found.")
        entry, pat, doc, mrn = row
        prev = entry.entry_status
        entry.entry_status = payload.entry_status
        self._add_audit(
            context,
            event_type="HospitalWaitingListUpdated",
            entity_name="WaitingListEntry",
            entity_id=str(waiting_list_id),
            summary=(
                f"Updated waiting list entry #{waiting_list_id} from '{prev}' to "
                f"'{payload.entry_status}'."
            ),
            correlation_id=correlation_id,
        )
        self._session.commit()
        return HospitalWaitingListItem(
            waiting_list_id=entry.waiting_list_id,
            patient_id=entry.patient_id,
            patient_name=f"{pat.first_name} {pat.last_name}".strip(),
            medical_record_number=mrn,
            doctor_id=entry.doctor_id,
            doctor_name=f"Dr. {doc.first_name} {doc.last_name}".strip(),
            preferred_date=entry.preferred_date,
            entry_status=entry.entry_status,
            created_at=entry.created_at,
        )

    def promote_waiting_list_entry(
        self,
        context: HospitalContext,
        waiting_list_id: int,
        payload: HospitalWaitingListPromoteRequest,
        correlation_id: str | None,
    ) -> HospitalAppointmentDetailResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        entry = self._session.execute(
            select(WaitingListEntry).where(
                WaitingListEntry.hospital_id == hid,
                WaitingListEntry.waiting_list_id == waiting_list_id,
            )
        ).scalar_one_or_none()
        if entry is None:
            raise NotFoundError(f"Waiting list entry {waiting_list_id} was not found.")
        if entry.entry_status not in ("Waiting", "Notified"):
            raise DomainValidationError(
                f"Cannot promote a waiting list entry with status '{entry.entry_status}'."
            )

        hp_row = self._session.execute(
            select(HospitalPatient).where(
                HospitalPatient.hospital_id == hid,
                HospitalPatient.patient_id == entry.patient_id,
                HospitalPatient.is_active == True,  # noqa: E712
            )
        ).scalar_one_or_none()
        if hp_row is None:
            raise NotFoundError("Active patient enrollment was not found in this hospital.")

        hd, doc, _user = self._get_hospital_doctor_row(hid, entry.doctor_id)
        if hd.doctor_status != "Active":
            raise DomainValidationError("Doctor must be Active in this hospital to book a slot.")

        slot = self._session.execute(
            select(AppointmentSlot)
            .where(
                AppointmentSlot.hospital_id == hid,
                AppointmentSlot.slot_id == payload.slot_id,
            )
            .with_for_update()
        ).scalar_one_or_none()
        if slot is None:
            raise NotFoundError("Selected slot was not found in this hospital.")
        if slot.doctor_id != entry.doctor_id:
            raise DomainValidationError("Selected slot does not belong to the queued doctor.")
        if slot.slot_status != "Available":
            raise ConflictError("Selected slot is no longer available.")

        slot_date = slot.start_at.date()
        holiday = self._session.execute(
            select(HospitalHoliday.holiday_id).where(
                HospitalHoliday.hospital_id == hid,
                HospitalHoliday.holiday_date == slot_date,
                HospitalHoliday.is_active == True,  # noqa: E712
            )
        ).scalar_one_or_none()
        if holiday is not None:
            raise ConflictError("Cannot book an appointment on a hospital holiday.")

        leave = self._session.execute(
            select(DoctorLeave.leave_id).where(
                DoctorLeave.hospital_id == hid,
                DoctorLeave.doctor_id == entry.doctor_id,
                DoctorLeave.is_active == True,  # noqa: E712
                DoctorLeave.start_date <= slot_date,
                DoctorLeave.end_date >= slot_date,
            )
        ).scalar_one_or_none()
        if leave is not None:
            raise ConflictError("Doctor is on approved leave on the selected slot date.")

        if has_active_blocking_request_for_slot(
            self._session,
            hospital_id=hid,
            doctor_id=entry.doctor_id,
            slot_start_at=slot.start_at,
            slot_end_at=slot.end_at,
        ):
            raise ConflictError(
                "Doctor has an approved or emergency unavailability during this slot."
            )

        existing_booked = self._session.execute(
            select(Appointment.appointment_id).where(
                Appointment.slot_id == slot.slot_id,
                Appointment.appointment_status == "Booked",
            )
        ).scalar_one_or_none()
        if existing_booked is not None:
            raise ConflictError("Selected slot already has an active booked appointment.")

        slot.slot_status = "Reserved"
        appt = Appointment(
            hospital_id=hid,
            patient_id=entry.patient_id,
            doctor_id=entry.doctor_id,
            slot_id=slot.slot_id,
            appointment_mode=payload.appointment_mode,
            appointment_status="Booked",
        )
        self._session.add(appt)
        entry.entry_status = "Fulfilled"
        try:
            self._session.flush()
        except IntegrityError as exc:
            self._session.rollback()
            raise ConflictError("Selected slot is no longer available.") from exc

        self._add_audit(
            context,
            event_type="HospitalWaitingListPromoted",
            entity_name="WaitingListEntry",
            entity_id=str(waiting_list_id),
            summary=(
                f"Promoted waiting list entry #{waiting_list_id} to appointment "
                f"#{appt.appointment_id} with Dr. {doc.first_name} {doc.last_name} "
                f"on {slot_date}."
            ),
            correlation_id=correlation_id,
        )
        self._session.commit()
        return self.get_appointment_detail(context, appt.appointment_id)

    # ------------------------------------------------------------------
    # Hospital Profile & Location + Extended Preferences
    # ------------------------------------------------------------------

    def _upsert_config_entries(
        self,
        *,
        hospital_id: int,
        updates: dict[str, str | None],
    ) -> datetime:
        now = datetime.now(UTC).replace(tzinfo=None)
        keys = list(updates.keys())
        existing_rows = (
            self._session.execute(
                select(HospitalConfiguration)
                .where(
                    HospitalConfiguration.hospital_id == hospital_id,
                    HospitalConfiguration.config_key.in_(keys),
                )
                .with_for_update()
            )
            .scalars()
            .all()
        )
        by_key = {row.config_key: row for row in existing_rows}
        for key, val in updates.items():
            if val is None:
                row = by_key.get(key)
                if row is not None:
                    self._session.delete(row)
                continue
            spec = CANONICAL_CONFIG_REGISTRY[key]
            row = by_key.get(key)
            if row is not None:
                row.config_value = val
                row.description = spec.description
                row.updated_at = now
            else:
                self._session.add(
                    HospitalConfiguration(
                        hospital_id=hospital_id,
                        config_key=key,
                        config_value=val,
                        description=spec.description,
                        updated_at=now,
                    )
                )
        return now

    def get_hospital_profile(self, context: HospitalContext) -> HospitalProfileResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        hosp = self._get_hospital(hid)
        rows = self._session.execute(
            select(HospitalConfiguration).where(HospitalConfiguration.hospital_id == hid)
        ).scalars().all()
        by_key = {r.config_key: r.config_value for r in rows}
        last_updated = max((r.updated_at for r in rows), default=hosp.updated_at)

        def _float_or_none(k: str) -> float | None:
            raw = by_key.get(k)
            if raw is None or not raw.strip():
                return None
            try:
                return float(raw)
            except ValueError:
                return None

        return HospitalProfileResponse(
            hospital_id=hosp.hospital_id,
            hospital_code=hosp.hospital_code,
            hospital_name=hosp.hospital_name,
            registration_number=hosp.registration_number,
            hospital_status=hosp.hospital_status,
            hospital_type=by_key.get(KEY_PROFILE_TYPE),
            description=by_key.get(KEY_PROFILE_DESCRIPTION),
            logo_url=by_key.get(KEY_PROFILE_LOGO_URL),
            email=by_key.get(KEY_CONTACT_EMAIL),
            phone=by_key.get(KEY_CONTACT_PHONE),
            website=by_key.get(KEY_CONTACT_WEBSITE),
            emergency_phone=by_key.get(KEY_CONTACT_EMERGENCY_PHONE),
            emergency_email=by_key.get(KEY_CONTACT_EMERGENCY_EMAIL),
            line1=by_key.get(KEY_ADDRESS_LINE1),
            line2=by_key.get(KEY_ADDRESS_LINE2),
            city=by_key.get(KEY_ADDRESS_CITY),
            district=by_key.get(KEY_ADDRESS_DISTRICT),
            state=by_key.get(KEY_ADDRESS_STATE),
            country=by_key.get(KEY_ADDRESS_COUNTRY),
            postal_code=by_key.get(KEY_ADDRESS_POSTAL_CODE),
            latitude=_float_or_none(KEY_LOCATION_LATITUDE),
            longitude=_float_or_none(KEY_LOCATION_LONGITUDE),
            timezone=by_key.get(KEY_REGIONAL_TIMEZONE) or "UTC",
            last_updated_at=last_updated,
        )

    def update_hospital_profile(
        self,
        context: HospitalContext,
        payload: HospitalProfileUpdateRequest,
        correlation_id: str | None,
    ) -> HospitalProfileResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        hosp = self._session.execute(
            select(Hospital).where(Hospital.hospital_id == hid)
        ).scalar_one_or_none()
        if hosp is None:
            raise NotFoundError(f"Hospital {hid} was not found.")
        # Official HospitalName and RegistrationNumber are SuperAdmin-governed and cannot
        # be modified directly by HospitalAdmin; preserve authoritative dbo.Hospital values.
        updates: dict[str, str | None] = {
            KEY_PROFILE_NAME: hosp.hospital_name,
            KEY_PROFILE_REGISTRATION: hosp.registration_number,
            KEY_PROFILE_TYPE: payload.hospital_type,
            KEY_PROFILE_DESCRIPTION: payload.description,
            KEY_PROFILE_LOGO_URL: payload.logo_url,
            KEY_CONTACT_EMAIL: payload.email,
            KEY_CONTACT_PHONE: payload.phone,
            KEY_CONTACT_WEBSITE: payload.website,
            KEY_CONTACT_EMERGENCY_PHONE: payload.emergency_phone,
            KEY_CONTACT_EMERGENCY_EMAIL: payload.emergency_email,
            KEY_ADDRESS_LINE1: payload.line1,
            KEY_ADDRESS_LINE2: payload.line2,
            KEY_ADDRESS_CITY: payload.city,
            KEY_ADDRESS_DISTRICT: payload.district,
            KEY_ADDRESS_STATE: payload.state,
            KEY_ADDRESS_COUNTRY: payload.country,
            KEY_ADDRESS_POSTAL_CODE: payload.postal_code,
            KEY_LOCATION_LATITUDE: (
                f"{payload.latitude:.6f}" if payload.latitude is not None else None
            ),
            KEY_LOCATION_LONGITUDE: (
                f"{payload.longitude:.6f}" if payload.longitude is not None else None
            ),
            KEY_REGIONAL_TIMEZONE: payload.timezone,
        }
        self._upsert_config_entries(hospital_id=hid, updates=updates)
        self._add_audit(
            context,
            event_type="HospitalProfileUpdated",
            entity_name="Hospital",
            entity_id=str(hid),
            summary=f"Updated hospital profile & location for {hosp.hospital_code}.",
            correlation_id=correlation_id,
        )
        self._session.commit()
        return self.get_hospital_profile(context)

    def get_hospital_preferences(self, context: HospitalContext) -> HospitalPreferencesResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        rows = self._session.execute(
            select(HospitalConfiguration).where(HospitalConfiguration.hospital_id == hid)
        ).scalars().all()
        by_key = {r.config_key: r.config_value for r in rows}
        last_updated = max((r.updated_at for r in rows), default=None)

        def _int(k: str, default: int) -> int:
            raw = by_key.get(k)
            if raw is None:
                return default
            try:
                return int(raw)
            except ValueError:
                return default

        def _bool(k: str, default: bool) -> bool:
            raw = by_key.get(k)
            if raw is None:
                return default
            return raw.strip().lower() == "true"

        raw_days = by_key.get(KEY_OPS_WORKING_DAYS)
        working_days = (
            [d.strip() for d in raw_days.split(",") if d.strip()]
            if raw_days
            else ["Mon", "Tue", "Wed", "Thu", "Fri"]
        )
        return HospitalPreferencesResponse(
            timezone=by_key.get(KEY_REGIONAL_TIMEZONE) or "UTC",
            locale=by_key.get(KEY_REGIONAL_LOCALE) or "en-US",
            date_format=by_key.get(KEY_REGIONAL_DATE_FORMAT) or "YYYY-MM-DD",
            opening_time=by_key.get(KEY_OPS_OPENING_TIME) or "08:00",
            closing_time=by_key.get(KEY_OPS_CLOSING_TIME) or "20:00",
            working_days=working_days,
            default_slot_minutes=_int(KEY_APPT_DEFAULT_SLOT_MINUTES, 30),
            max_advance_days=_int(KEY_APPT_MAX_ADVANCE_DAYS, 30),
            cancellation_window_hours=_int(KEY_APPT_CANCELLATION_WINDOW_HOURS, 24),
            allow_online_booking=_bool(KEY_APPT_ALLOW_ONLINE_BOOKING, True),
            allow_waiting_list=_bool(KEY_APPT_ALLOW_WAITING_LIST, True),
            buffer_minutes=_int(KEY_SCHED_BUFFER_MINUTES, 0),
            reminder_24h_enabled=_bool(KEY_NOTIF_REMINDER_24H, True),
            reminder_1h_enabled=_bool(KEY_NOTIF_REMINDER_1H, True),
            waiting_list_alerts_enabled=_bool(KEY_NOTIF_WAITING_LIST_ALERTS, True),
            session_idle_minutes=_int(KEY_SEC_SESSION_IDLE_MINUTES, 30),
            primary_color=by_key.get(KEY_BRAND_PRIMARY_COLOR) or "#06272E",
            accent_color=by_key.get(KEY_BRAND_ACCENT_COLOR) or "#0D9488",
            last_updated_at=last_updated,
        )

    def update_hospital_preferences(
        self,
        context: HospitalContext,
        payload: HospitalPreferencesUpdateRequest,
        correlation_id: str | None,
    ) -> HospitalPreferencesResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        updates: dict[str, str | None] = {
            KEY_REGIONAL_TIMEZONE: payload.timezone,
            KEY_REGIONAL_LOCALE: payload.locale,
            KEY_REGIONAL_DATE_FORMAT: payload.date_format,
            KEY_OPS_OPENING_TIME: payload.opening_time,
            KEY_OPS_CLOSING_TIME: payload.closing_time,
            KEY_OPS_WORKING_DAYS: ",".join(payload.working_days),
            KEY_APPT_DEFAULT_SLOT_MINUTES: str(payload.default_slot_minutes),
            KEY_APPT_MAX_ADVANCE_DAYS: str(payload.max_advance_days),
            KEY_APPT_CANCELLATION_WINDOW_HOURS: str(payload.cancellation_window_hours),
            KEY_APPT_ALLOW_ONLINE_BOOKING: "true" if payload.allow_online_booking else "false",
            KEY_APPT_ALLOW_WAITING_LIST: "true" if payload.allow_waiting_list else "false",
            KEY_SCHED_BUFFER_MINUTES: str(payload.buffer_minutes),
            KEY_NOTIF_REMINDER_24H: "true" if payload.reminder_24h_enabled else "false",
            KEY_NOTIF_REMINDER_1H: "true" if payload.reminder_1h_enabled else "false",
            KEY_NOTIF_WAITING_LIST_ALERTS: (
                "true" if payload.waiting_list_alerts_enabled else "false"
            ),
            KEY_SEC_SESSION_IDLE_MINUTES: str(payload.session_idle_minutes),
            KEY_BRAND_PRIMARY_COLOR: payload.primary_color,
            KEY_BRAND_ACCENT_COLOR: payload.accent_color,
        }
        self._upsert_config_entries(hospital_id=hid, updates=updates)
        self._add_audit(
            context,
            event_type="HospitalPreferencesUpdated",
            entity_name="HospitalConfiguration",
            entity_id=str(hid),
            summary="Updated hospital operational, scheduling, and notification preferences.",
            correlation_id=correlation_id,
        )
        self._session.commit()
        return self.get_hospital_preferences(context)

    # ------------------------------------------------------------------
    # Hospital Name Change Requests (HospitalAdmin submission & listing)
    # ------------------------------------------------------------------

    def _to_name_change_item(
        self,
        req: HospitalNameChangeRequest,
        hosp: Hospital,
        requester: UserAccount,
        reviewer: UserAccount | None,
    ) -> HospitalNameChangeRequestItem:
        return HospitalNameChangeRequestItem(
            request_id=req.request_id,
            hospital_id=req.hospital_id,
            hospital_code=hosp.hospital_code,
            requested_by_user_id=req.requested_by_user_id,
            requested_by_name=requester.display_name,
            requested_by_email=requester.email or "",
            current_hospital_name=req.current_hospital_name,
            proposed_hospital_name=req.proposed_hospital_name,
            reason=req.reason,
            supporting_document_ref=req.supporting_document_ref,
            request_status=req.request_status,
            reviewed_by_user_id=req.reviewed_by_user_id,
            reviewed_by_name=reviewer.display_name if reviewer else None,
            decision_reason=req.decision_reason,
            reviewed_at=req.reviewed_at,
            created_at=req.created_at,
            updated_at=req.updated_at,
        )

    def list_name_change_requests(
        self, context: HospitalContext
    ) -> HospitalNameChangeRequestListResponse:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        hosp = self._get_hospital(hid)
        rows = (
            self._session.execute(
                select(HospitalNameChangeRequest)
                .where(HospitalNameChangeRequest.hospital_id == hid)
                .order_by(HospitalNameChangeRequest.created_at.desc())
            )
            .scalars()
            .all()
        )
        user_ids = {
            uid
            for r in rows
            for uid in (r.requested_by_user_id, r.reviewed_by_user_id)
            if uid is not None
        }
        users_by_id: dict[int, UserAccount] = {}
        if user_ids:
            for u in (
                self._session.execute(
                    select(UserAccount).where(UserAccount.user_id.in_(user_ids))
                )
                .scalars()
                .all()
            ):
                users_by_id[u.user_id] = u
        items = [
            self._to_name_change_item(
                r,
                hosp,
                users_by_id[r.requested_by_user_id],
                users_by_id.get(r.reviewed_by_user_id) if r.reviewed_by_user_id else None,
            )
            for r in rows
            if r.requested_by_user_id in users_by_id
        ]
        return HospitalNameChangeRequestListResponse(items=items, total=len(items))

    def create_name_change_request(
        self,
        context: HospitalContext,
        payload: HospitalNameChangeRequestCreate,
        correlation_id: str | None,
    ) -> HospitalNameChangeRequestItem:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        hosp = self._get_hospital(hid)
        if payload.proposed_hospital_name.strip().lower() == hosp.hospital_name.strip().lower():
            raise DomainValidationError(
                "Proposed hospital name must be different from the current hospital name."
            )

        target_status = "Draft" if payload.save_as_draft else "Pending"
        if target_status == "Pending":
            existing_active = self._session.execute(
                select(HospitalNameChangeRequest.request_id).where(
                    HospitalNameChangeRequest.hospital_id == hid,
                    HospitalNameChangeRequest.request_status.in_(("Pending", "UnderReview")),
                )
            ).scalar_one_or_none()
            if existing_active is not None:
                raise ConflictError(
                    "An active hospital name change request is already pending SuperAdmin review."
                )

        req = HospitalNameChangeRequest(
            hospital_id=hid,
            requested_by_user_id=context.user_id,
            current_hospital_name=hosp.hospital_name,
            proposed_hospital_name=payload.proposed_hospital_name,
            reason=payload.reason,
            supporting_document_ref=payload.supporting_document_ref,
            request_status=target_status,
        )
        self._session.add(req)
        self._session.flush()
        self._add_audit(
            context,
            event_type="HospitalNameChangeRequested",
            entity_name="HospitalNameChangeRequest",
            entity_id=str(req.request_id),
            summary=(
                f"Submitted hospital name change request ({target_status}): "
                f"'{hosp.hospital_name}' -> '{payload.proposed_hospital_name}'."
            ),
            correlation_id=correlation_id,
        )
        self._session.commit()
        self._session.refresh(req)
        requester = self._session.execute(
            select(UserAccount).where(UserAccount.user_id == context.user_id)
        ).scalar_one()
        return self._to_name_change_item(req, hosp, requester, None)

    def cancel_name_change_request(
        self,
        context: HospitalContext,
        request_id: int,
        correlation_id: str | None,
    ) -> HospitalNameChangeRequestItem:
        _ensure_hospital_admin_context(context)
        hid = context.hospital_id
        hosp = self._get_hospital(hid)
        req = self._session.execute(
            select(HospitalNameChangeRequest).where(
                HospitalNameChangeRequest.request_id == request_id,
                HospitalNameChangeRequest.hospital_id == hid,
            )
        ).scalar_one_or_none()
        if req is None:
            raise NotFoundError(f"Name change request {request_id} was not found.")
        if req.request_status not in ("Draft", "Pending"):
            raise DomainValidationError(
                f"Cannot cancel a name change request in '{req.request_status}' status."
            )
        req.request_status = "Cancelled"
        req.updated_at = datetime.now(UTC).replace(tzinfo=None)
        self._add_audit(
            context,
            event_type="HospitalNameChangeCancelled",
            entity_name="HospitalNameChangeRequest",
            entity_id=str(req.request_id),
            summary=f"Cancelled hospital name change request #{req.request_id}.",
            correlation_id=correlation_id,
        )
        self._session.commit()
        requester = self._session.execute(
            select(UserAccount).where(UserAccount.user_id == req.requested_by_user_id)
        ).scalar_one()
        return self._to_name_change_item(req, hosp, requester, None)
