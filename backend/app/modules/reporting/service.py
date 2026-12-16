"""Business logic for read-only Admin operational reporting."""

from datetime import UTC, datetime, timedelta

from app.modules.reporting.repository import ReportingRepositoryProtocol
from app.modules.reporting.schemas import (
    AdminDashboardKpis,
    AdminDashboardResponse,
    AppointmentTrendPoint,
    DepartmentDoctorCount,
    OperationalOverview,
)


class ReportingService:
    """Assembles read-only operational KPIs and analytics for Hospital Administrators."""

    def __init__(self, repository: ReportingRepositoryProtocol) -> None:
        self._repository = repository

    def get_admin_dashboard(self, *, now_utc: datetime | None = None) -> AdminDashboardResponse:
        """Build the 7-day Admin dashboard summary in UTC without exposing clinical/PHI data."""
        current_utc = now_utc or datetime.now(UTC)
        now_utc_naive = current_utc.astimezone(UTC).replace(tzinfo=None)
        trend_end_date = now_utc_naive.date()
        trend_start_date = trend_end_date - timedelta(days=6)

        raw = self._repository.get_admin_dashboard_data(
            now_utc_naive=now_utc_naive,
            trend_start_date=trend_start_date,
            trend_end_date=trend_end_date,
        )

        doctors_by_department = [
            DepartmentDoctorCount(
                department_id=item.department_id,
                department_name=item.department_name,
                is_active=item.is_active,
                doctor_count=item.doctor_count,
            )
            for item in raw.doctors_by_department
        ]

        appointment_trends: list[AppointmentTrendPoint] = []
        for offset in range(7):
            day = trend_start_date + timedelta(days=offset)
            appointment_trends.append(
                AppointmentTrendPoint(
                    trend_date=day,
                    label=day.strftime("%a"),
                    total_appointments=raw.appointment_counts_by_date.get(day, 0),
                )
            )

        return AdminDashboardResponse(
            generated_at_utc=current_utc.astimezone(UTC),
            kpis=AdminDashboardKpis(
                total_doctors=raw.total_doctors,
                active_doctors=raw.active_doctors,
                total_departments=raw.total_departments,
                total_specializations=raw.total_specializations,
                upcoming_appointments=raw.upcoming_appointments,
                todays_appointments=raw.todays_appointments,
            ),
            doctors_by_department=doctors_by_department,
            appointment_trends=appointment_trends,
            operational_overview=OperationalOverview(
                total_slots=raw.total_slots,
                available_slots=raw.available_slots,
                reserved_slots=raw.reserved_slots,
                blocked_slots=raw.blocked_slots,
                pending_doctors=raw.pending_doctors,
                active_departments=raw.active_departments,
                active_specializations=raw.active_specializations,
                waiting_list_entries=raw.waiting_list_entries,
            ),
        )
