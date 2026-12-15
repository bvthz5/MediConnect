"""Read-only operational reporting and KPI aggregation route group (implemented in Phase 4+)."""

from fastapi import APIRouter

router = APIRouter(prefix="/reporting", tags=["Operational Reporting"])
