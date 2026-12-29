"""Read-only operational reporting and KPI aggregation route group."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db_session
from app.modules.hospital.context import HospitalContext
from app.modules.hospital.dependencies import (
    require_doctor_hospital_context,
    require_hospital_admin_context,
)
from app.modules.reporting.doctor_analytics import get_doctor_analytics
from app.modules.reporting.repository import ReportingRepositoryProtocol, SqlReportingRepository
from app.modules.reporting.schemas import AdminDashboardResponse, DoctorAnalyticsResponse
from app.modules.reporting.service import ReportingService

router = APIRouter(prefix="/reporting", tags=["Operational Reporting"])


def get_reporting_repository(
    session: Annotated[Session, Depends(get_db_session)],
) -> ReportingRepositoryProtocol:
    """Provide the default SQLAlchemy-backed operational reporting repository."""
    return SqlReportingRepository(session=session)


def get_reporting_service(
    repository: Annotated[ReportingRepositoryProtocol, Depends(get_reporting_repository)],
) -> ReportingService:
    """Provide the ReportingService for read-only dashboard aggregations."""
    return ReportingService(repository=repository)


@router.get("/admin-dashboard", response_model=AdminDashboardResponse)
def get_admin_dashboard(
    context: Annotated[HospitalContext, Depends(require_hospital_admin_context)],
    service: Annotated[ReportingService, Depends(get_reporting_service)],
) -> AdminDashboardResponse:
    """Return read-only operational KPIs scoped to the verified HospitalAdmin's hospital."""
    return service.get_admin_dashboard(context)


@router.get("/me/analytics", response_model=DoctorAnalyticsResponse)
def get_my_doctor_analytics(
    context: Annotated[HospitalContext, Depends(require_doctor_hospital_context)],
    db: Annotated[Session, Depends(get_db_session)],
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
) -> DoctorAnalyticsResponse:
    """Return doctor-specific consultation, follow-up, and appointment utilization analytics."""
    return get_doctor_analytics(
        context=context,
        db=db,
        date_from=date_from,
        date_to=date_to,
    )
