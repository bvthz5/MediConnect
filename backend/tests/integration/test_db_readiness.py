"""Database integration test scaffold (requires a running SQL Server / Azure SQL instance)."""

import os

import pytest

from app.database.health import check_database_health


@pytest.mark.integration
@pytest.mark.skipif(
    os.getenv("RUN_DB_INTEGRATION_TESTS") != "1",
    reason="Set RUN_DB_INTEGRATION_TESTS=1 with a running SQL Server / Azure SQL instance.",
)
def test_live_sql_server_readiness_probe() -> None:
    result = check_database_health()
    assert result.status == "healthy"
    assert result.latency_ms is not None
