"""Read-only operational reporting and KPI aggregation route group."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.session import get_db_session
from app.modules.hospital.context import HospitalContext
from app.modules.hospital.dependencies import require_hospital_admin_context
from app.modules.reporting.repository import ReportingRepositoryProtocol, SqlReportingRepository
from app.modules.reporting.schemas import AdminDashboardResponse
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
