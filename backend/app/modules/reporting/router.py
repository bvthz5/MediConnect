"""Read-only operational reporting and KPI aggregation route group."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.session import get_db_session
from app.modules.identity.dependencies import require_admin_mfa
from app.modules.identity.schemas import AuthenticatedPrincipal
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
    _principal: Annotated[AuthenticatedPrincipal, Depends(require_admin_mfa)],
    service: Annotated[ReportingService, Depends(get_reporting_service)],
) -> AdminDashboardResponse:
    """Return read-only operational KPIs and analytics for MFA-verified Hospital Administrators."""
    return service.get_admin_dashboard()
