"""Doctor-specific real database aggregation for Reports & Analytics."""

from collections import Counter
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AuthorizationError, DomainValidationError
from app.modules.appointment.models import Appointment
from app.modules.consultation.models import Consultation
from app.modules.hospital.context import HospitalContext
from app.modules.reporting.schemas import (
    ConsultationVolumePoint,
    DoctorAnalyticsResponse,
    DoctorAppointmentUtilization,
    DoctorFollowUpTrends,
)
from app.modules.scheduling.models import AppointmentSlot
from app.shared.constants.roles import RoleName

MAX_ANALYTICS_WINDOW_DAYS = 366


def get_doctor_analytics(
    *,
    context: HospitalContext,
    db: Session,
    date_from: date | None = None,
    date_to: date | None = None,
) -> DoctorAnalyticsResponse:
    """Aggregate consultation volume, follow-up trends, and slot utilization for one doctor."""
    if context.effective_role != RoleName.DOCTOR or context.doctor_id is None:
        raise AuthorizationError("Authenticated doctor hospital context is required.")

    today = datetime.now(UTC).date()
    effective_to = date_to or today
    effective_from = date_from or (effective_to - timedelta(days=29))

    if effective_from > effective_to:
        raise DomainValidationError("date_from must be on or before date_to.")
    if (effective_to - effective_from).days > MAX_ANALYTICS_WINDOW_DAYS:
        raise DomainValidationError(
            f"Analytics date range cannot exceed {MAX_ANALYTICS_WINDOW_DAYS} days."
        )

    window_start = datetime.combine(effective_from, time.min)
    window_end = datetime.combine(effective_to, time.max)
    doctor_id = context.doctor_id
    hospital_id = context.hospital_id

    # 1. Consultations in window
    consult_rows = (
        db.execute(
            select(Consultation).where(
                Consultation.hospital_id == hospital_id,
                Consultation.doctor_id == doctor_id,
                Consultation.started_at >= window_start,
                Consultation.started_at <= window_end,
            )
        )
        .scalars()
        .all()
    )

    daily_counts: Counter[str] = Counter()
    weekly_counts: Counter[str] = Counter()
    monthly_counts: Counter[str] = Counter()
    patient_visit_counts: Counter[int] = Counter()

    completed_consultations = 0
    open_consultations = 0

    for consult in consult_rows:
        if consult.consultation_status == "Completed":
            completed_consultations += 1
        elif consult.consultation_status == "Open":
            open_consultations += 1

        dt = consult.started_at
        daily_counts[dt.strftime("%Y-%m-%d")] += 1
        iso_year, iso_week, _ = dt.isocalendar()
        weekly_counts[f"{iso_year}-W{iso_week:02d}"] += 1
        monthly_counts[dt.strftime("%Y-%m")] += 1
        patient_visit_counts[int(consult.patient_id)] += 1

    total_unique = len(patient_visit_counts)
    repeat_patients = sum(1 for c in patient_visit_counts.values() if c >= 2)
    single_patients = total_unique - repeat_patients
    follow_up_rate = round((repeat_patients / total_unique) * 100, 1) if total_unique > 0 else 0.0

    # 2. Appointments & slots in window
    appt_rows = db.execute(
        select(Appointment, AppointmentSlot)
        .join(AppointmentSlot, AppointmentSlot.slot_id == Appointment.slot_id)
        .where(
            Appointment.hospital_id == hospital_id,
            Appointment.doctor_id == doctor_id,
            AppointmentSlot.start_at >= window_start,
            AppointmentSlot.start_at <= window_end,
        )
    ).all()

    booked_appts = 0
    completed_appts = 0
    cancelled_appts = 0
    no_show_appts = 0
    for appt, _slot in appt_rows:
        if appt.appointment_status == "Booked":
            booked_appts += 1
        elif appt.appointment_status == "Completed":
            completed_appts += 1
        elif appt.appointment_status == "Cancelled":
            cancelled_appts += 1
        elif appt.appointment_status == "NoShow":
            no_show_appts += 1

    slot_rows = (
        db.execute(
            select(AppointmentSlot).where(
                AppointmentSlot.hospital_id == hospital_id,
                AppointmentSlot.doctor_id == doctor_id,
                AppointmentSlot.start_at >= window_start,
                AppointmentSlot.start_at <= window_end,
            )
        )
        .scalars()
        .all()
    )

    booked_slot_ids = {
        int(appt.slot_id)
        for appt, _slot in appt_rows
        if appt.appointment_status in ("Booked", "Completed")
    }
    available_slots = sum(
        1
        for s in slot_rows
        if s.slot_status == "Available" and int(s.slot_id) not in booked_slot_ids
    )
    booked_slots = len(booked_slot_ids)
    blocked_slots = sum(1 for s in slot_rows if s.slot_status == "Blocked")
    capacity = available_slots + booked_slots
    utilization_rate = round((booked_slots / capacity) * 100, 1) if capacity > 0 else 0.0

    return DoctorAnalyticsResponse(
        doctor_id=doctor_id,
        hospital_id=hospital_id,
        date_from=effective_from,
        date_to=effective_to,
        total_consultations=len(consult_rows),
        completed_consultations=completed_consultations,
        open_consultations=open_consultations,
        daily_volume=[
            ConsultationVolumePoint(period_label=k, count=daily_counts[k])
            for k in sorted(daily_counts)
        ],
        weekly_volume=[
            ConsultationVolumePoint(period_label=k, count=weekly_counts[k])
            for k in sorted(weekly_counts)
        ],
        monthly_volume=[
            ConsultationVolumePoint(period_label=k, count=monthly_counts[k])
            for k in sorted(monthly_counts)
        ],
        follow_up_trends=DoctorFollowUpTrends(
            total_unique_patients=total_unique,
            repeat_visit_patients=repeat_patients,
            single_visit_patients=single_patients,
            follow_up_rate_percent=follow_up_rate,
        ),
        utilization=DoctorAppointmentUtilization(
            total_appointments=len(appt_rows),
            booked_appointments=booked_appts,
            completed_appointments=completed_appts,
            cancelled_appointments=cancelled_appts,
            no_show_appointments=no_show_appts,
            available_slots=available_slots,
            booked_slots=booked_slots,
            blocked_slots=blocked_slots,
            utilization_rate_percent=utilization_rate,
        ),
    )
