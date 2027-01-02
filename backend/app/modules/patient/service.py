"""Service layer for Patient Profile, Onboarding, Dashboard, Notifications & Consent."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import TYPE_CHECKING, TypeVar

from sqlalchemy import func, select

from app.core.exceptions import AuthorizationError, NotFoundError
from app.modules.appointment.models import Appointment
from app.modules.consultation.models import Consultation
from app.modules.doctor.models import Doctor
from app.modules.hospital.models import Hospital
from app.modules.identity.models import UserLocalCredential
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.notification.models import Notification
from app.modules.patient.repository import (
    PatientConsentRecord,
    PatientProfileRecord,
    PatientRepositoryProtocol,
)
from app.modules.patient.schemas import (
    ConsentRecordResponse,
    PatientConsentsResponse,
    PatientConsentUpdateRequest,
    PatientDashboardPatientSummary,
    PatientDashboardResponse,
    PatientDashboardStatistics,
    PatientNextAppointmentSummary,
    PatientNotificationItem,
    PatientNotificationsResponse,
    PatientOnboardingRequest,
    PatientProfileCompletionResponse,
    PatientProfileResponse,
    PatientProfileUpdateRequest,
)
from app.modules.prescription.models import Prescription
from app.modules.scheduling.models import AppointmentSlot
from app.shared.constants.roles import RoleName
from app.shared.constants.statuses import IdentityProvider
from app.shared.utilities.datetime_utils import utc_now

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

_T = TypeVar("_T")

_COMPLETION_FIELDS: tuple[tuple[str, str], ...] = (
    ("first_name", "First name"),
    ("last_name", "Last name"),
    ("date_of_birth", "Date of birth"),
    ("phone", "Phone number"),
    ("gender", "Gender"),
    ("address_line1", "Address line 1"),
    ("city", "City"),
    ("state", "State"),
    ("postal_code", "Postal code"),
    ("emergency_contact_name", "Emergency contact name"),
    ("emergency_contact_phone", "Emergency contact phone"),
)


def _require_owned_patient_id(principal: AuthenticatedPrincipal) -> int:
    if (
        principal.identity_provider != IdentityProvider.ENTRA_EXTERNAL_ID
        or not principal.has_role(RoleName.PATIENT)
        or principal.patient_id is None
    ):
        raise AuthorizationError("Authenticated patient profile is required.")
    return principal.patient_id


def _compute_profile_completion(rec: PatientProfileRecord) -> tuple[int, list[str], list[str]]:
    completed: list[str] = []
    missing: list[str] = []
    for attr, label in _COMPLETION_FIELDS:
        val = getattr(rec, attr, None)
        if val is not None and str(val).strip() != "":
            completed.append(label)
        else:
            missing.append(label)
    pct = round((len(completed) / len(_COMPLETION_FIELDS)) * 100)
    return pct, completed, missing


def _build_consents_response(
    *, patient_id: int, records: list[PatientConsentRecord]
) -> PatientConsentsResponse:
    effective: dict[str, bool] = {}
    for rec in records:
        if rec.consent_type not in effective:
            effective[rec.consent_type] = rec.is_granted

    history = [
        ConsentRecordResponse(
            consent_id=rec.consent_id,
            patient_id=rec.patient_id,
            consent_type=rec.consent_type,  # type: ignore[arg-type]
            policy_version=rec.policy_version,
            is_granted=rec.is_granted,
            recorded_at=rec.recorded_at,
        )
        for rec in records
    ]
    return PatientConsentsResponse(
        patient_id=patient_id,
        current_preferences=effective,
        history=history,
    )


def _to_profile_response(rec: PatientProfileRecord) -> PatientProfileResponse:
    pct, _, _ = _compute_profile_completion(rec)
    return PatientProfileResponse(
        patient_id=rec.patient_id,
        user_id=rec.user_id,
        first_name=rec.first_name,
        last_name=rec.last_name,
        date_of_birth=rec.date_of_birth,
        phone=rec.phone,
        gender=rec.gender,
        preferred_language=rec.preferred_language,
        address_line1=rec.address_line1,
        address_line2=rec.address_line2,
        city=rec.city,
        district=rec.district,
        state=rec.state,
        postal_code=rec.postal_code,
        country=rec.country,
        emergency_contact_name=rec.emergency_contact_name,
        emergency_contact_relationship=rec.emergency_contact_relationship,
        emergency_contact_phone=rec.emergency_contact_phone,
        blood_group=rec.blood_group,
        known_allergies_note=rec.known_allergies_note,
        chronic_conditions_note=rec.chronic_conditions_note,
        current_medications_note=rec.current_medications_note,
        onboarding_completed=rec.onboarding_completed_at is not None,
        onboarding_completed_at=rec.onboarding_completed_at,
        profile_completion=pct,
        is_active=rec.is_active,
        created_at=rec.created_at,
        updated_at=rec.updated_at,
    )


class PatientService:
    """Enforces patient ownership, append-only consent semantics, and audit logging."""

    def __init__(
        self,
        repository: PatientRepositoryProtocol,
        session: "Session | None" = None,
        *,
        manage_transactions: bool = True,
    ) -> None:
        self._repository = repository
        self._session = session
        self._manage_transactions = manage_transactions

    def _run_in_transaction(self, fn: Callable[[], _T]) -> _T:
        try:
            result = fn()
        except Exception:
            if self._manage_transactions and self._session is not None:
                self._session.rollback()
            raise
        if self._manage_transactions and self._session is not None:
            self._session.commit()
        return result

    def get_my_profile(
        self,
        principal: AuthenticatedPrincipal,
        *,
        source_ip: str,
    ) -> PatientProfileResponse:
        patient_id = _require_owned_patient_id(principal)
        record = self._run_in_transaction(
            lambda: self._repository.get_profile_and_log_view(
                patient_id=patient_id,
                actor_user_id=principal.user_id,
                actor_role=RoleName.PATIENT.value,
                source_ip=source_ip,
            )
        )
        return _to_profile_response(record)

    def update_my_profile(
        self,
        principal: AuthenticatedPrincipal,
        payload: PatientProfileUpdateRequest,
        *,
        source_ip: str,
        correlation_id: str | None,
    ) -> PatientProfileResponse:
        patient_id = _require_owned_patient_id(principal)
        fields_to_update: dict[str, object] = {}
        for field_name in payload.model_fields_set:
            fields_to_update[field_name] = getattr(payload, field_name)

        record = self._run_in_transaction(
            lambda: self._repository.update_profile_and_log(
                patient_id=patient_id,
                actor_user_id=principal.user_id,
                actor_role=RoleName.PATIENT.value,
                source_ip=source_ip,
                correlation_id=correlation_id,
                fields_to_update=fields_to_update,
            )
        )
        return _to_profile_response(record)

    def complete_onboarding(
        self,
        principal: AuthenticatedPrincipal,
        payload: PatientOnboardingRequest,
        *,
        source_ip: str,
        correlation_id: str | None,
    ) -> PatientProfileResponse:
        patient_id = _require_owned_patient_id(principal)
        now = utc_now()
        fields_to_update: dict[str, object] = {
            "first_name": payload.first_name,
            "last_name": payload.last_name,
            "date_of_birth": payload.date_of_birth,
            "phone": payload.phone,
            "gender": payload.gender,
            "preferred_language": payload.preferred_language,
            "address_line1": payload.address_line1,
            "address_line2": payload.address_line2,
            "city": payload.city,
            "district": payload.district,
            "state": payload.state,
            "postal_code": payload.postal_code,
            "country": payload.country,
            "emergency_contact_name": payload.emergency_contact_name,
            "emergency_contact_relationship": payload.emergency_contact_relationship,
            "emergency_contact_phone": payload.emergency_contact_phone,
            "blood_group": payload.blood_group,
            "known_allergies_note": payload.known_allergies_note,
            "chronic_conditions_note": payload.chronic_conditions_note,
            "current_medications_note": payload.current_medications_note,
            "onboarding_completed_at": now,
        }

        def _tx() -> PatientProfileRecord:
            rec = self._repository.update_profile_and_log(
                patient_id=patient_id,
                actor_user_id=principal.user_id,
                actor_role=RoleName.PATIENT.value,
                source_ip=source_ip,
                correlation_id=correlation_id,
                fields_to_update=fields_to_update,
            )
            self._repository.append_consents_and_log(
                patient_id=patient_id,
                actor_user_id=principal.user_id,
                actor_role=RoleName.PATIENT.value,
                source_ip=source_ip,
                correlation_id=correlation_id,
                policy_version="1.0",
                consent_updates=[
                    ("PrivacyNotice", payload.privacy_notice_accepted),
                    ("SmsReminders", payload.sms_reminders_consent),
                    ("EmailReminders", payload.email_reminders_consent),
                ],
            )
            return rec

        record = self._run_in_transaction(_tx)
        return _to_profile_response(record)

    def get_profile_completion(
        self,
        principal: AuthenticatedPrincipal,
        *,
        source_ip: str,
    ) -> PatientProfileCompletionResponse:
        patient_id = _require_owned_patient_id(principal)
        record = self._run_in_transaction(
            lambda: self._repository.get_profile_and_log_view(
                patient_id=patient_id,
                actor_user_id=principal.user_id,
                actor_role=RoleName.PATIENT.value,
                source_ip=source_ip,
            )
        )
        pct, completed, missing = _compute_profile_completion(record)
        return PatientProfileCompletionResponse(
            percentage=pct,
            onboarding_completed=record.onboarding_completed_at is not None,
            completed_fields=completed,
            missing_fields=missing,
        )

    def get_my_consents(
        self,
        principal: AuthenticatedPrincipal,
        *,
        source_ip: str,
    ) -> PatientConsentsResponse:
        patient_id = _require_owned_patient_id(principal)
        records = self._run_in_transaction(
            lambda: self._repository.get_consents_and_log_view(
                patient_id=patient_id,
                actor_user_id=principal.user_id,
                actor_role=RoleName.PATIENT.value,
                source_ip=source_ip,
            )
        )
        return _build_consents_response(patient_id=patient_id, records=records)

    def update_my_consents(
        self,
        principal: AuthenticatedPrincipal,
        payload: PatientConsentUpdateRequest,
        *,
        source_ip: str,
        correlation_id: str | None,
    ) -> PatientConsentsResponse:
        patient_id = _require_owned_patient_id(principal)
        updates: list[tuple[str, bool]] = []
        if payload.sms_reminders_consent is not None:
            updates.append(("SmsReminders", payload.sms_reminders_consent))
        if payload.email_reminders_consent is not None:
            updates.append(("EmailReminders", payload.email_reminders_consent))

        records = self._run_in_transaction(
            lambda: self._repository.append_consents_and_log(
                patient_id=patient_id,
                actor_user_id=principal.user_id,
                actor_role=RoleName.PATIENT.value,
                source_ip=source_ip,
                correlation_id=correlation_id,
                policy_version=payload.policy_version,
                consent_updates=updates,
            )
        )
        return _build_consents_response(patient_id=patient_id, records=records)

    def get_dashboard(
        self,
        principal: AuthenticatedPrincipal,
        *,
        source_ip: str,
    ) -> PatientDashboardResponse:
        patient_id = _require_owned_patient_id(principal)
        record = self._run_in_transaction(
            lambda: self._repository.get_profile_and_log_view(
                patient_id=patient_id,
                actor_user_id=principal.user_id,
                actor_role=RoleName.PATIENT.value,
                source_ip=source_ip,
            )
        )
        pct, _, _ = _compute_profile_completion(record)

        upcoming_appointments = 0
        total_appointments = 0
        prescriptions = 0
        medical_records = 0
        next_appt_summary: PatientNextAppointmentSummary | None = None
        recent_notifications: list[PatientNotificationItem] = []
        unread_count = 0
        email_verified = True

        if self._session is not None:
            now = datetime.now(UTC).replace(tzinfo=None)
            cred = self._session.execute(
                select(UserLocalCredential).where(
                    UserLocalCredential.user_id == principal.user_id
                )
            ).scalar_one_or_none()
            if cred is not None:
                email_verified = cred.email_verified_at is not None

            total_appointments = int(
                self._session.execute(
                    select(func.count())
                    .select_from(Appointment)
                    .where(Appointment.patient_id == patient_id)
                ).scalar_one()
            )
            upcoming_appointments = int(
                self._session.execute(
                    select(func.count())
                    .select_from(Appointment)
                    .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
                    .where(
                        Appointment.patient_id == patient_id,
                        Appointment.appointment_status == "Booked",
                        AppointmentSlot.start_at >= now,
                    )
                ).scalar_one()
            )
            prescriptions = int(
                self._session.execute(
                    select(func.count())
                    .select_from(Prescription)
                    .where(
                        Prescription.patient_id == patient_id,
                        Prescription.prescription_status.in_(("Issued", "Amended")),
                    )
                ).scalar_one()
            )
            medical_records = int(
                self._session.execute(
                    select(func.count())
                    .select_from(Consultation)
                    .where(
                        Consultation.patient_id == patient_id,
                        Consultation.consultation_status == "Completed",
                    )
                ).scalar_one()
            )

            next_row = self._session.execute(
                select(Appointment, AppointmentSlot, Doctor, Hospital)
                .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
                .join(Doctor, Doctor.doctor_id == Appointment.doctor_id)
                .join(Hospital, Hospital.hospital_id == Appointment.hospital_id)
                .where(
                    Appointment.patient_id == patient_id,
                    Appointment.appointment_status == "Booked",
                    AppointmentSlot.start_at >= now,
                )
                .order_by(AppointmentSlot.start_at.asc())
                .limit(1)
            ).first()
            if next_row is not None:
                appt, slot, doctor, hospital = next_row
                raw_doc_name = f"{doctor.first_name.strip()} {doctor.last_name.strip()}".strip()
                formatted_doc_name = (
                    raw_doc_name
                    if raw_doc_name.lower().startswith("dr.")
                    else f"Dr. {raw_doc_name}"
                )
                next_appt_summary = PatientNextAppointmentSummary(
                    appointment_id=appt.appointment_id,
                    doctor_name=formatted_doc_name,
                    hospital_name=hospital.hospital_name,
                    department_name=None,
                    scheduled_at=slot.start_at,
                    appointment_mode=appt.appointment_mode,
                    status=appt.appointment_status,
                )

            unread_count, recent_notifications = self._query_notifications(
                user_id=principal.user_id,
                limit=5,
            )

        display_name = f"{record.first_name} {record.last_name}".strip()
        return PatientDashboardResponse(
            patient=PatientDashboardPatientSummary(
                patient_id=record.patient_id,
                display_name=display_name,
                first_name=record.first_name,
                last_name=record.last_name,
                email=principal.email,
                email_verified=email_verified,
                onboarding_completed=record.onboarding_completed_at is not None,
                profile_completion=pct,
            ),
            statistics=PatientDashboardStatistics(
                upcoming_appointments=upcoming_appointments,
                total_appointments=total_appointments,
                prescriptions=prescriptions,
                medical_records=medical_records,
            ),
            next_appointment=next_appt_summary,
            unread_notifications_count=unread_count,
            recent_notifications=recent_notifications,
        )

    def _query_notifications(
        self,
        *,
        user_id: int,
        limit: int = 30,
    ) -> tuple[int, list[PatientNotificationItem]]:
        if self._session is None:
            return 0, []
        unread_count = int(
            self._session.execute(
                select(func.count())
                .select_from(Notification)
                .where(
                    Notification.recipient_user_id == user_id,
                    Notification.read_at.is_(None),
                )
            ).scalar_one()
        )
        rows = (
            self._session.execute(
                select(Notification)
                .where(Notification.recipient_user_id == user_id)
                .order_by(Notification.created_at.desc())
                .limit(limit)
            )
            .scalars()
            .all()
        )
        items = [
            PatientNotificationItem(
                notification_id=row.notification_id,
                notification_type=row.notification_type,
                channel=row.channel,
                status=row.notification_status,
                scheduled_at=row.scheduled_at,
                created_at=row.created_at,
                read_at=row.read_at,
                is_read=row.read_at is not None,
            )
            for row in rows
        ]
        return unread_count, items

    def list_notifications(
        self,
        principal: AuthenticatedPrincipal,
        *,
        limit: int = 30,
    ) -> PatientNotificationsResponse:
        _require_owned_patient_id(principal)
        unread_count, items = self._query_notifications(user_id=principal.user_id, limit=limit)
        return PatientNotificationsResponse(unread_count=unread_count, items=items)

    def mark_notification_read(
        self,
        principal: AuthenticatedPrincipal,
        notification_id: int,
    ) -> PatientNotificationItem:
        _require_owned_patient_id(principal)
        if self._session is None:
            raise NotFoundError("Notification was not found.")
        row = self._session.execute(
            select(Notification).where(
                Notification.notification_id == notification_id,
                Notification.recipient_user_id == principal.user_id,
            )
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError("Notification was not found.")
        if row.read_at is None:
            row.read_at = utc_now()
            self._session.commit()
            self._session.refresh(row)
        return PatientNotificationItem(
            notification_id=row.notification_id,
            notification_type=row.notification_type,
            channel=row.channel,
            status=row.notification_status,
            scheduled_at=row.scheduled_at,
            created_at=row.created_at,
            read_at=row.read_at,
            is_read=True,
        )

    def mark_all_notifications_read(
        self,
        principal: AuthenticatedPrincipal,
    ) -> PatientNotificationsResponse:
        _require_owned_patient_id(principal)
        if self._session is not None:
            now = utc_now()
            rows = (
                self._session.execute(
                    select(Notification).where(
                        Notification.recipient_user_id == principal.user_id,
                        Notification.read_at.is_(None),
                    )
                )
                .scalars()
                .all()
            )
            for row in rows:
                row.read_at = now
            self._session.commit()
        return self.list_notifications(principal)
