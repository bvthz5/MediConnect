"""SQLAlchemy 2.x read-only repository for Admin dashboard operational aggregations."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Protocol

from sqlalchemy import and_, case, cast, func, select, true
from sqlalchemy.dialects.mssql import DATE as MSSQL_DATE
from sqlalchemy.orm import Session

from app.modules.appointment.models import Appointment, WaitingListEntry
from app.modules.doctor.models import DoctorDepartment
from app.modules.hospital.context import validate_hospital_id_value
from app.modules.hospital.models import Department, HospitalDoctor, HospitalSpecialization
from app.modules.scheduling.models import AppointmentSlot
from app.shared.constants.statuses import (
    AppointmentStatus,
    DoctorStatus,
    SlotStatus,
    WaitingListStatus,
)


@dataclass(frozen=True)
class RawDepartmentDoctorCount:
    department_id: int
    department_name: str
    is_active: bool
    doctor_count: int


@dataclass(frozen=True)
class RawAdminDashboardData:
    total_doctors: int
    active_doctors: int
    pending_doctors: int
    total_departments: int
    active_departments: int
    total_specializations: int
    active_specializations: int
    upcoming_appointments: int
    todays_appointments: int
    total_slots: int
    available_slots: int
    reserved_slots: int
    blocked_slots: int
    waiting_list_entries: int
    doctors_by_department: list[RawDepartmentDoctorCount]
    appointment_counts_by_date: dict[date, int]


class ReportingRepositoryProtocol(Protocol):
    """Port for read-only operational reporting queries."""

    def get_admin_dashboard_data(
        self,
        *,
        hospital_id: int,
        now_utc_naive: datetime,
        trend_start_date: date,
        trend_end_date: date,
    ) -> RawAdminDashboardData: ...


class SqlReportingRepository:
    """SQL Server / Azure SQL implementation of tenant-scoped Admin dashboard queries."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_admin_dashboard_data(
        self,
        *,
        hospital_id: int,
        now_utc_naive: datetime,
        trend_start_date: date,
        trend_end_date: date,
    ) -> RawAdminDashboardData:
        scoped_hospital_id = validate_hospital_id_value(hospital_id)

        # 1. Doctor counts scoped via HospitalDoctor (Doctor profile itself is global)
        doctor_row = self._session.execute(
            select(
                func.count(func.distinct(HospitalDoctor.doctor_id)),
                func.coalesce(
                    func.sum(
                        case(
                            (HospitalDoctor.doctor_status == DoctorStatus.ACTIVE.value, 1),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case(
                            (HospitalDoctor.doctor_status == DoctorStatus.PENDING.value, 1),
                            else_=0,
                        )
                    ),
                    0,
                ),
            ).where(HospitalDoctor.hospital_id == scoped_hospital_id)
        ).one()
        total_doctors = int(doctor_row[0] or 0)
        active_doctors = int(doctor_row[1] or 0)
        pending_doctors = int(doctor_row[2] or 0)

        # 2. Department counts scoped to HospitalID
        dept_row = self._session.execute(
            select(
                func.count(Department.department_id),
                func.coalesce(
                    func.sum(case((Department.is_active == true(), 1), else_=0)),
                    0,
                ),
            ).where(Department.hospital_id == scoped_hospital_id)
        ).one()
        total_departments = int(dept_row[0] or 0)
        active_departments = int(dept_row[1] or 0)

        # 3. Specialization counts scoped via HospitalSpecialization
        spec_row = self._session.execute(
            select(
                func.count(func.distinct(HospitalSpecialization.specialization_id)),
                func.coalesce(
                    func.sum(case((HospitalSpecialization.is_active == true(), 1), else_=0)),
                    0,
                ),
            ).where(HospitalSpecialization.hospital_id == scoped_hospital_id)
        ).one()
        total_specializations = int(spec_row[0] or 0)
        active_specializations = int(spec_row[1] or 0)

        # 4. Appointment KPI counts (UTC day boundaries, both Appointment and Slot tenant-scoped)
        today_start = datetime(now_utc_naive.year, now_utc_naive.month, now_utc_naive.day, 0, 0, 0)
        tomorrow_start = today_start + timedelta(days=1)

        upcoming_appointments = int(
            self._session.execute(
                select(func.count(func.distinct(Appointment.appointment_id)))
                .select_from(Appointment)
                .join(
                    AppointmentSlot,
                    and_(
                        Appointment.slot_id == AppointmentSlot.slot_id,
                        AppointmentSlot.hospital_id == scoped_hospital_id,
                    ),
                )
                .where(
                    Appointment.hospital_id == scoped_hospital_id,
                    Appointment.appointment_status == AppointmentStatus.BOOKED.value,
                    AppointmentSlot.start_at >= now_utc_naive,
                )
            ).scalar_one()
            or 0
        )

        todays_appointments = int(
            self._session.execute(
                select(func.count(func.distinct(Appointment.appointment_id)))
                .select_from(Appointment)
                .join(
                    AppointmentSlot,
                    and_(
                        Appointment.slot_id == AppointmentSlot.slot_id,
                        AppointmentSlot.hospital_id == scoped_hospital_id,
                    ),
                )
                .where(
                    Appointment.hospital_id == scoped_hospital_id,
                    Appointment.appointment_status.in_(
                        (AppointmentStatus.BOOKED.value, AppointmentStatus.COMPLETED.value)
                    ),
                    AppointmentSlot.start_at >= today_start,
                    AppointmentSlot.start_at < tomorrow_start,
                )
            ).scalar_one()
            or 0
        )

        # 5. Slot capacity counts scoped to HospitalID
        slot_row = self._session.execute(
            select(
                func.count(AppointmentSlot.slot_id),
                func.coalesce(
                    func.sum(
                        case(
                            (AppointmentSlot.slot_status == SlotStatus.AVAILABLE.value, 1),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case((AppointmentSlot.slot_status == SlotStatus.RESERVED.value, 1), else_=0)
                    ),
                    0,
                ),
                func.coalesce(
                    func.sum(
                        case((AppointmentSlot.slot_status == SlotStatus.BLOCKED.value, 1), else_=0)
                    ),
                    0,
                ),
            ).where(
                AppointmentSlot.hospital_id == scoped_hospital_id,
                AppointmentSlot.start_at >= today_start,
            )
        ).one()
        total_slots = int(slot_row[0] or 0)
        available_slots = int(slot_row[1] or 0)
        reserved_slots = int(slot_row[2] or 0)
        blocked_slots = int(slot_row[3] or 0)

        # 6. Waiting list entries currently waiting scoped to HospitalID
        waiting_list_entries = int(
            self._session.execute(
                select(func.count(WaitingListEntry.waiting_list_id)).where(
                    WaitingListEntry.hospital_id == scoped_hospital_id,
                    WaitingListEntry.entry_status == WaitingListStatus.WAITING.value,
                )
            ).scalar_one()
            or 0
        )

        # 7. Active doctors grouped by department (every joined table tenant-scoped)
        dept_doctor_rows = self._session.execute(
            select(
                Department.department_id,
                Department.department_name,
                Department.is_active,
                func.count(func.distinct(HospitalDoctor.doctor_id)).label("doctor_count"),
            )
            .select_from(Department)
            .outerjoin(
                DoctorDepartment,
                and_(
                    Department.department_id == DoctorDepartment.department_id,
                    DoctorDepartment.hospital_id == scoped_hospital_id,
                ),
            )
            .outerjoin(
                HospitalDoctor,
                and_(
                    DoctorDepartment.doctor_id == HospitalDoctor.doctor_id,
                    HospitalDoctor.hospital_id == scoped_hospital_id,
                    HospitalDoctor.doctor_status == DoctorStatus.ACTIVE.value,
                ),
            )
            .where(Department.hospital_id == scoped_hospital_id)
            .group_by(Department.department_id, Department.department_name, Department.is_active)
            .order_by(
                func.count(func.distinct(HospitalDoctor.doctor_id)).desc(),
                Department.department_name.asc(),
            )
        ).all()

        doctors_by_department = [
            RawDepartmentDoctorCount(
                department_id=int(row[0]),
                department_name=str(row[1]),
                is_active=bool(row[2]),
                doctor_count=int(row[3] or 0),
            )
            for row in dept_doctor_rows
        ]

        # 8. Appointment trends over [trend_start_date, trend_end_date] UTC, tenant-scoped
        trend_start_dt = datetime(
            trend_start_date.year, trend_start_date.month, trend_start_date.day, 0, 0, 0
        )
        trend_end_exclusive_dt = datetime(
            trend_end_date.year, trend_end_date.month, trend_end_date.day, 0, 0, 0
        ) + timedelta(days=1)

        slot_date_expr = cast(AppointmentSlot.start_at, MSSQL_DATE)
        trend_rows = self._session.execute(
            select(
                slot_date_expr.label("slot_date"),
                func.count(func.distinct(Appointment.appointment_id)).label("total"),
            )
            .select_from(Appointment)
            .join(
                AppointmentSlot,
                and_(
                    Appointment.slot_id == AppointmentSlot.slot_id,
                    AppointmentSlot.hospital_id == scoped_hospital_id,
                ),
            )
            .where(
                Appointment.hospital_id == scoped_hospital_id,
                Appointment.appointment_status.in_(
                    (AppointmentStatus.BOOKED.value, AppointmentStatus.COMPLETED.value)
                ),
                AppointmentSlot.start_at >= trend_start_dt,
                AppointmentSlot.start_at < trend_end_exclusive_dt,
            )
            .group_by(slot_date_expr)
            .order_by(slot_date_expr.asc())
        ).all()

        appointment_counts_by_date: dict[date, int] = {
            row[0]: int(row[1] or 0) for row in trend_rows if row[0] is not None
        }

        return RawAdminDashboardData(
            total_doctors=total_doctors,
            active_doctors=active_doctors,
            pending_doctors=pending_doctors,
            total_departments=total_departments,
            active_departments=active_departments,
            total_specializations=total_specializations,
            active_specializations=active_specializations,
            upcoming_appointments=upcoming_appointments,
            todays_appointments=todays_appointments,
            total_slots=total_slots,
            available_slots=available_slots,
            reserved_slots=reserved_slots,
            blocked_slots=blocked_slots,
            waiting_list_entries=waiting_list_entries,
            doctors_by_department=doctors_by_department,
            appointment_counts_by_date=appointment_counts_by_date,
        )
