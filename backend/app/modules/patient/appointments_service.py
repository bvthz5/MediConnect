"""Patient Appointment Availability, Booking, Listing & Cancellation Service."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Literal, cast

from sqlalchemy import CursorResult, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, DomainValidationError, NotFoundError
from app.modules.appointment.models import Appointment
from app.modules.audit.models import AuditEvent, PatientRecordAccessLog
from app.modules.doctor.models import Doctor
from app.modules.hospital.models import Hospital, HospitalDoctor, HospitalPatient
from app.modules.identity.schemas import AuthenticatedPrincipal
from app.modules.notification.models import Notification
from app.modules.patient.appointments_schemas import (
    PatientAppointmentItem,
    PatientAppointmentListResponse,
    PatientAvailableSlotItem,
    PatientAvailableSlotsResponse,
    PatientBookAppointmentRequest,
    PatientCancelAppointmentRequest,
)
from app.modules.scheduling.availability_helpers import resolve_hospital_timezone
from app.modules.scheduling.models import AppointmentSlot
from app.shared.constants.statuses import (
    AccessAction,
    AppointmentMode,
    AppointmentStatus,
    DoctorStatus,
    HospitalStatus,
    NotificationChannel,
    NotificationStatus,
    NotificationType,
    SlotStatus,
)
from app.shared.utilities.pagination import PageParams, PaginatedResponse


def _naive_utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _format_doctor_name(doc: Doctor) -> str:
    full = f"{doc.first_name.strip()} {doc.last_name.strip()}".strip()
    return full if full.lower().startswith("dr.") else f"Dr. {full}"


def _parse_corr_uuid(raw: str | None) -> uuid.UUID | None:
    if not raw:
        return None
    try:
        return uuid.UUID(raw)
    except ValueError:
        return None


class PatientAppointmentsService:
    """Handles patient-owned slot discovery, atomic booking, listing, and cancellation."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _require_patient_id(self, principal: AuthenticatedPrincipal) -> int:
        if principal.patient_id is None or principal.patient_id <= 0:
            raise NotFoundError("Patient profile was not found.")
        return principal.patient_id

    def get_available_slots(
        self,
        *,
        doctor_id: int,
        hospital_id: int,
        from_date: date | None = None,
        to_date: date | None = None,
    ) -> PatientAvailableSlotsResponse:
        """Return upcoming Available slots for an active doctor at an active hospital."""
        hosp = self._session.execute(
            select(Hospital).where(
                Hospital.hospital_id == hospital_id,
                Hospital.hospital_status == HospitalStatus.ACTIVE.value,
            )
        ).scalar_one_or_none()
        if hosp is None:
            raise NotFoundError("Hospital was not found.")

        doc = self._session.execute(
            select(Doctor).where(
                Doctor.doctor_id == doctor_id,
                Doctor.doctor_status == DoctorStatus.ACTIVE.value,
            )
        ).scalar_one_or_none()
        if doc is None:
            raise NotFoundError("Doctor was not found.")

        hd = self._session.execute(
            select(HospitalDoctor).where(
                HospitalDoctor.hospital_id == hospital_id,
                HospitalDoctor.doctor_id == doctor_id,
                HospitalDoctor.doctor_status == DoctorStatus.ACTIVE.value,
            )
        ).scalar_one_or_none()
        if hd is None:
            raise NotFoundError("Doctor is not affiliated with the selected hospital.")

        now = _naive_utc_now()
        start_bound = now
        if from_date is not None:
            from_dt = datetime.combine(from_date, time.min)
            if from_dt > start_bound:
                start_bound = from_dt
        end_bound = (
            datetime.combine(to_date, time.max)
            if to_date is not None
            else now + timedelta(days=14)
        )
        if end_bound < start_bound:
            raise DomainValidationError("to_date must be on or after from_date.")
        if (end_bound - start_bound).days > 60:
            end_bound = start_bound + timedelta(days=60)

        booked_slot_ids = set(
            self._session.execute(
                select(Appointment.slot_id).where(
                    Appointment.doctor_id == doctor_id,
                    Appointment.hospital_id == hospital_id,
                    Appointment.appointment_status == AppointmentStatus.BOOKED.value,
                )
            ).scalars()
        )

        slots = self._session.execute(
            select(AppointmentSlot)
            .where(
                AppointmentSlot.doctor_id == doctor_id,
                AppointmentSlot.hospital_id == hospital_id,
                AppointmentSlot.slot_status == SlotStatus.AVAILABLE.value,
                AppointmentSlot.start_at >= start_bound,
                AppointmentSlot.start_at <= end_bound,
            )
            .order_by(AppointmentSlot.start_at.asc(), AppointmentSlot.slot_id.asc())
        ).scalars()

        items = [
            PatientAvailableSlotItem(
                slot_id=slot.slot_id,
                start_at=slot.start_at,
                end_at=slot.end_at,
            )
            for slot in slots
            if slot.slot_id not in booked_slot_ids
        ]

        return PatientAvailableSlotsResponse(
            doctor_id=doc.doctor_id,
            doctor_name=_format_doctor_name(doc),
            hospital_id=hosp.hospital_id,
            hospital_name=hosp.hospital_name,
            timezone=resolve_hospital_timezone(self._session, hosp.hospital_id),
            is_online_enabled=bool(doc.is_online_enabled) or bool(hd.is_online_enabled),
            items=items,
        )

    def book_appointment(
        self,
        principal: AuthenticatedPrincipal,
        payload: PatientBookAppointmentRequest,
        *,
        source_ip: str = "unknown",
        correlation_id: str | None = None,
    ) -> PatientAppointmentItem:
        """Atomically reserve an Available slot and create a Booked appointment."""
        patient_id = self._require_patient_id(principal)

        hosp = self._session.execute(
            select(Hospital).where(
                Hospital.hospital_id == payload.hospital_id,
                Hospital.hospital_status == HospitalStatus.ACTIVE.value,
            )
        ).scalar_one_or_none()
        if hosp is None:
            raise NotFoundError("Selected hospital was not found.")

        doc = self._session.execute(
            select(Doctor).where(
                Doctor.doctor_id == payload.doctor_id,
                Doctor.doctor_status == DoctorStatus.ACTIVE.value,
            )
        ).scalar_one_or_none()
        if doc is None:
            raise NotFoundError("Selected doctor was not found.")

        hd = self._session.execute(
            select(HospitalDoctor).where(
                HospitalDoctor.hospital_id == payload.hospital_id,
                HospitalDoctor.doctor_id == payload.doctor_id,
                HospitalDoctor.doctor_status == DoctorStatus.ACTIVE.value,
            )
        ).scalar_one_or_none()
        if hd is None:
            raise NotFoundError("Doctor is not affiliated with the selected hospital.")

        if payload.appointment_mode == AppointmentMode.ONLINE.value and not (
            bool(doc.is_online_enabled) or bool(hd.is_online_enabled)
        ):
            raise DomainValidationError(
                "This doctor does not currently offer online telehealth consultations "
                "at this hospital."
            )

        now = _naive_utc_now()

        # Atomically transition slot from Available -> Reserved
        updated = cast(
            CursorResult[Any],
            self._session.execute(
                update(AppointmentSlot)
                .where(
                    AppointmentSlot.slot_id == payload.slot_id,
                    AppointmentSlot.hospital_id == payload.hospital_id,
                    AppointmentSlot.doctor_id == payload.doctor_id,
                    AppointmentSlot.slot_status == SlotStatus.AVAILABLE.value,
                    AppointmentSlot.start_at > now,
                )
                .values(slot_status=SlotStatus.RESERVED.value)
            ),
        )
        if updated.rowcount != 1:
            self._session.rollback()
            raise ConflictError(
                "This time slot is no longer available. Please select another slot."
            )

        slot = self._session.get(AppointmentSlot, payload.slot_id)
        if slot is None:
            self._session.rollback()
            raise NotFoundError("Appointment slot was not found.")

        # Ensure HospitalPatient enrollment exists
        hp = self._session.execute(
            select(HospitalPatient).where(
                HospitalPatient.hospital_id == payload.hospital_id,
                HospitalPatient.patient_id == patient_id,
            )
        ).scalar_one_or_none()
        if hp is None:
            self._session.add(
                HospitalPatient(
                    hospital_id=payload.hospital_id,
                    patient_id=patient_id,
                    is_active=True,
                )
            )
        elif not hp.is_active:
            hp.is_active = True

        appt = Appointment(
            patient_id=patient_id,
            doctor_id=payload.doctor_id,
            slot_id=payload.slot_id,
            hospital_id=payload.hospital_id,
            appointment_mode=payload.appointment_mode,
            appointment_status=AppointmentStatus.BOOKED.value,
            created_at=now,
            updated_at=now,
        )
        self._session.add(appt)
        try:
            self._session.flush()
        except IntegrityError as exc:
            self._session.rollback()
            raise ConflictError(
                "This time slot has already been booked. Please choose another slot."
            ) from exc

        self._session.add(
            Notification(
                recipient_user_id=principal.user_id,
                appointment_id=appt.appointment_id,
                hospital_id=payload.hospital_id,
                notification_type=NotificationType.CONFIRMATION.value,
                channel=NotificationChannel.EMAIL.value,
                scheduled_at=now,
                notification_status=NotificationStatus.SENT.value,
                created_at=now,
            )
        )
        if doc.user_id != principal.user_id:
            self._session.add(
                Notification(
                    recipient_user_id=doc.user_id,
                    appointment_id=appt.appointment_id,
                    hospital_id=payload.hospital_id,
                    notification_type=NotificationType.CONFIRMATION.value,
                    channel=NotificationChannel.EMAIL.value,
                    scheduled_at=now,
                    notification_status=NotificationStatus.SENT.value,
                    created_at=now,
                )
            )
        if payload.appointment_mode == AppointmentMode.ONLINE.value:
            reminder_at = max(now, slot.start_at - timedelta(hours=24))
            reminder_status = (
                NotificationStatus.SENT.value
                if reminder_at <= now
                else NotificationStatus.QUEUED.value
            )
            self._session.add(
                Notification(
                    recipient_user_id=principal.user_id,
                    appointment_id=appt.appointment_id,
                    hospital_id=payload.hospital_id,
                    notification_type=NotificationType.REMINDER_24H.value,
                    channel=NotificationChannel.EMAIL.value,
                    scheduled_at=reminder_at,
                    notification_status=reminder_status,
                    created_at=now,
                )
            )
            if doc.user_id != principal.user_id:
                self._session.add(
                    Notification(
                        recipient_user_id=doc.user_id,
                        appointment_id=appt.appointment_id,
                        hospital_id=payload.hospital_id,
                        notification_type=NotificationType.REMINDER_24H.value,
                        channel=NotificationChannel.EMAIL.value,
                        scheduled_at=reminder_at,
                        notification_status=reminder_status,
                        created_at=now,
                    )
                )
        self._session.add(
            AuditEvent(
                actor_user_id=principal.user_id,
                hospital_id=payload.hospital_id,
                event_type="PatientAppointmentBooked",
                entity_name="Appointment",
                entity_id=str(appt.appointment_id),
                event_summary="Patient booked an appointment slot.",
                correlation_id=_parse_corr_uuid(correlation_id),
            )
        )
        self._session.add(
            PatientRecordAccessLog(
                patient_id=patient_id,
                actor_user_id=principal.user_id,
                actor_role="Patient",
                resource_type="Appointment",
                resource_id=str(appt.appointment_id),
                access_action=AccessAction.CREATE.value,
                source_ip_address=source_ip,
                hospital_id=payload.hospital_id,
            )
        )
        self._session.commit()

        return PatientAppointmentItem(
            appointment_id=appt.appointment_id,
            hospital_id=hosp.hospital_id,
            hospital_name=hosp.hospital_name,
            hospital_timezone=resolve_hospital_timezone(self._session, hosp.hospital_id),
            doctor_id=doc.doctor_id,
            doctor_name=_format_doctor_name(doc),
            doctor_qualifications=doc.qualifications,
            slot_id=slot.slot_id,
            start_at=slot.start_at,
            end_at=slot.end_at,
            appointment_mode=appt.appointment_mode,
            appointment_status=appt.appointment_status,
            created_at=appt.created_at,
            updated_at=appt.updated_at,
        )

    def list_my_appointments(
        self,
        principal: AuthenticatedPrincipal,
        *,
        timeframe: Literal["upcoming", "past", "all"] = "all",
        status_filter: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PatientAppointmentListResponse:
        """List the authenticated patient's own appointments across hospitals."""
        patient_id = self._require_patient_id(principal)
        params = PageParams(page=page, page_size=page_size)
        now = _naive_utc_now()

        stmt = (
            select(Appointment, AppointmentSlot, Doctor, Hospital)
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .join(Doctor, Doctor.doctor_id == Appointment.doctor_id)
            .join(Hospital, Hospital.hospital_id == Appointment.hospital_id)
            .where(Appointment.patient_id == patient_id)
        )
        if status_filter:
            stmt = stmt.where(Appointment.appointment_status == status_filter)
        if timeframe == "upcoming":
            stmt = stmt.where(
                Appointment.appointment_status == AppointmentStatus.BOOKED.value,
                AppointmentSlot.start_at >= now,
            ).order_by(AppointmentSlot.start_at.asc(), Appointment.appointment_id.asc())
        elif timeframe == "past":
            stmt = stmt.where(
                (AppointmentSlot.start_at < now)
                | (Appointment.appointment_status != AppointmentStatus.BOOKED.value)
            ).order_by(AppointmentSlot.start_at.desc(), Appointment.appointment_id.desc())
        else:
            stmt = stmt.order_by(AppointmentSlot.start_at.desc(), Appointment.appointment_id.desc())

        rows = self._session.execute(stmt).all()
        total_items = len(rows)
        page_rows = rows[params.offset : params.offset + params.page_size]

        tz_cache: dict[int, str] = {}
        items: list[PatientAppointmentItem] = []
        for appt, slot, doc, hosp in page_rows:
            if hosp.hospital_id not in tz_cache:
                tz_cache[hosp.hospital_id] = resolve_hospital_timezone(
                    self._session, hosp.hospital_id
                )
            items.append(
                PatientAppointmentItem(
                    appointment_id=appt.appointment_id,
                    hospital_id=hosp.hospital_id,
                    hospital_name=hosp.hospital_name,
                    hospital_timezone=tz_cache[hosp.hospital_id],
                    doctor_id=doc.doctor_id,
                    doctor_name=_format_doctor_name(doc),
                    doctor_qualifications=doc.qualifications,
                    slot_id=slot.slot_id,
                    start_at=slot.start_at,
                    end_at=slot.end_at,
                    appointment_mode=appt.appointment_mode,
                    appointment_status=appt.appointment_status,
                    created_at=appt.created_at,
                    updated_at=appt.updated_at,
                )
            )

        return PatientAppointmentListResponse(
            items=items,
            meta=PaginatedResponse.create(items=items, total_items=total_items, params=params).meta,
        )

    def get_my_appointment_detail(
        self,
        principal: AuthenticatedPrincipal,
        appointment_id: int,
    ) -> PatientAppointmentItem:
        """Return a single appointment owned by the authenticated patient."""
        patient_id = self._require_patient_id(principal)
        if appointment_id <= 0:
            raise NotFoundError("Appointment was not found.")

        row = self._session.execute(
            select(Appointment, AppointmentSlot, Doctor, Hospital)
            .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
            .join(Doctor, Doctor.doctor_id == Appointment.doctor_id)
            .join(Hospital, Hospital.hospital_id == Appointment.hospital_id)
            .where(
                Appointment.appointment_id == appointment_id,
                Appointment.patient_id == patient_id,
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError("Appointment was not found.")

        appt, slot, doc, hosp = row
        return PatientAppointmentItem(
            appointment_id=appt.appointment_id,
            hospital_id=hosp.hospital_id,
            hospital_name=hosp.hospital_name,
            hospital_timezone=resolve_hospital_timezone(self._session, hosp.hospital_id),
            doctor_id=doc.doctor_id,
            doctor_name=_format_doctor_name(doc),
            doctor_qualifications=doc.qualifications,
            slot_id=slot.slot_id,
            start_at=slot.start_at,
            end_at=slot.end_at,
            appointment_mode=appt.appointment_mode,
            appointment_status=appt.appointment_status,
            created_at=appt.created_at,
            updated_at=appt.updated_at,
        )

    def cancel_my_appointment(
        self,
        principal: AuthenticatedPrincipal,
        appointment_id: int,
        payload: PatientCancelAppointmentRequest,
        *,
        source_ip: str = "unknown",
        correlation_id: str | None = None,
    ) -> PatientAppointmentItem:
        """Cancel a Booked patient appointment and release its slot if in the future."""
        patient_id = self._require_patient_id(principal)
        if appointment_id <= 0:
            raise NotFoundError("Appointment was not found.")

        appt = self._session.execute(
            select(Appointment).where(
                Appointment.appointment_id == appointment_id,
                Appointment.patient_id == patient_id,
            )
        ).scalar_one_or_none()
        if appt is None:
            raise NotFoundError("Appointment was not found.")
        if appt.appointment_status != AppointmentStatus.BOOKED.value:
            raise DomainValidationError("Only booked appointments can be cancelled.")

        now = _naive_utc_now()
        appt.appointment_status = AppointmentStatus.CANCELLED.value
        appt.updated_at = now

        slot = self._session.get(AppointmentSlot, appt.slot_id)
        if (
            slot is not None
            and slot.slot_status == SlotStatus.RESERVED.value
            and slot.start_at > now
        ):
            slot.slot_status = SlotStatus.AVAILABLE.value

        self._session.add(
            Notification(
                recipient_user_id=principal.user_id,
                appointment_id=appt.appointment_id,
                hospital_id=appt.hospital_id,
                notification_type=NotificationType.CANCELLATION.value,
                channel=NotificationChannel.EMAIL.value,
                scheduled_at=now,
                notification_status=NotificationStatus.SENT.value,
                created_at=now,
            )
        )
        doc = self._session.get(Doctor, appt.doctor_id)
        if doc is not None and doc.user_id != principal.user_id:
            self._session.add(
                Notification(
                    recipient_user_id=doc.user_id,
                    appointment_id=appt.appointment_id,
                    hospital_id=appt.hospital_id,
                    notification_type=NotificationType.CANCELLATION.value,
                    channel=NotificationChannel.EMAIL.value,
                    scheduled_at=now,
                    notification_status=NotificationStatus.SENT.value,
                    created_at=now,
                )
            )
        reason_note = f" Reason: {payload.reason.strip()}" if payload.reason else ""
        self._session.add(
            AuditEvent(
                actor_user_id=principal.user_id,
                hospital_id=appt.hospital_id,
                event_type="PatientAppointmentCancelled",
                entity_name="Appointment",
                entity_id=str(appt.appointment_id),
                event_summary=f"Patient cancelled appointment.{reason_note}"[:500],
                correlation_id=_parse_corr_uuid(correlation_id),
            )
        )
        self._session.add(
            PatientRecordAccessLog(
                patient_id=patient_id,
                actor_user_id=principal.user_id,
                actor_role="Patient",
                resource_type="Appointment",
                resource_id=str(appt.appointment_id),
                access_action=AccessAction.UPDATE.value,
                source_ip_address=source_ip,
                hospital_id=appt.hospital_id,
            )
        )
        self._session.commit()

        return self.get_my_appointment_detail(principal, appointment_id)
