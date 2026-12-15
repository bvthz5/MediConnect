"""Non-destructive database connectivity probe used by /health/ready."""

import time
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.logging import get_logger
from app.database.connection import get_engine

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class DatabaseHealthResult:
    """Structured result from the SQL Server / Azure SQL readiness check."""

    status: str
    latency_ms: float | None = None
    detail: str | None = None


def check_database_health() -> DatabaseHealthResult:
    """Execute a lightweight read-only `SELECT 1` probe against Azure SQL / SQL Server."""
    start = time.perf_counter()
    try:
        engine = get_engine()
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return DatabaseHealthResult(status="healthy", latency_ms=latency_ms)
    except (SQLAlchemyError, OSError, RuntimeError) as exc:
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        logger.warning("database_health_check_failed", error=type(exc).__name__)
        return DatabaseHealthResult(
            status="unhealthy",
            latency_ms=latency_ms,
            detail=f"Database unreachable ({type(exc).__name__})",
        )
