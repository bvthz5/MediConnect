"""Non-destructive Azure SQL Database connectivity & schema readiness probe for /health/ready."""

import time
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.core.logging import get_logger
from app.database.bootstrap import DatabaseInitializationError, get_alembic_head_revision
from app.database.connection import (
    classify_azure_sql_error,
    connect_with_serverless_retry,
    create_database_engine,
    get_engine,
)

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class DatabaseHealthResult:
    """Structured secret-free result from the Azure SQL Database readiness check."""

    status: str
    latency_ms: float | None = None
    alembic_revision: str | None = None
    alembic_head: str | None = None
    schema_ready: bool | None = None
    detail: str | None = None


def check_database_health(settings: Settings | None = None) -> DatabaseHealthResult:
    """Verify Azure SQL connectivity, `SELECT 1`, and Alembic HEAD schema readiness."""
    start = time.perf_counter()
    head_rev: str | None = None
    try:
        head_rev = get_alembic_head_revision()
    except DatabaseInitializationError:
        head_rev = None

    dispose_temp_engine = False
    try:
        if settings is not None:
            engine = create_database_engine(settings)
            dispose_temp_engine = True
        else:
            engine = get_engine()
        connection, _attempts = connect_with_serverless_retry(
            engine,
            max_attempts=2,
            base_delay_seconds=1.5,
        )
        try:
            current_rev_raw = connection.execute(
                text("SELECT version_num FROM dbo.alembic_version")
            ).scalar()
            current_rev = str(current_rev_raw) if current_rev_raw is not None else None
        except SQLAlchemyError:
            current_rev = None
        finally:
            connection.close()

        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        schema_ready = head_rev is not None and current_rev == head_rev
        if not schema_ready:
            return DatabaseHealthResult(
                status="connected",
                latency_ms=latency_ms,
                alembic_revision=current_rev,
                alembic_head=head_rev,
                schema_ready=False,
                detail=(
                    f"Azure SQL connected, but schema revision mismatch "
                    f"(current={current_rev}, expected={head_rev}). "
                    "Run 'uv run alembic upgrade head' with migration privileges."
                ),
            )
        return DatabaseHealthResult(
            status="healthy",
            latency_ms=latency_ms,
            alembic_revision=current_rev,
            alembic_head=head_rev,
            schema_ready=True,
        )
    except ValueError as exc:
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        logger.warning("database_health_check_misconfigured", error=type(exc).__name__)
        return DatabaseHealthResult(
            status="unhealthy",
            latency_ms=latency_ms,
            alembic_head=head_rev,
            schema_ready=False,
            detail="Azure SQL DATABASE_URL is missing or invalid.",
        )
    except (SQLAlchemyError, OSError, RuntimeError) as exc:
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        logger.warning("database_health_check_failed", error=type(exc).__name__)
        return DatabaseHealthResult(
            status="unhealthy",
            latency_ms=latency_ms,
            alembic_head=head_rev,
            schema_ready=False,
            detail=classify_azure_sql_error(exc),
        )
    finally:
        if dispose_temp_engine:
            engine.dispose()
