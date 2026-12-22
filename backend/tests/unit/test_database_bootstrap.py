"""Unit tests for Azure SQL database migration locking, verification, and startup guards."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.core.config import Settings
from app.database import bootstrap
from app.main import create_app

AZURE_TEST_SQL_URL = (
    "mssql+pyodbc://mediconnect_app:app-secret-value@"
    "sql-mediconnect-dev.database.windows.net:1433/MediConnectUnitTest"
    "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no"
)
AZURE_TEST_MIG_URL = (
    "mssql+pyodbc://@sql-mediconnect-dev.database.windows.net:1433/MediConnectUnitTest"
    "?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no"
)


def _azure_dev_settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "environment": "local",
        "database_provider": "azure_sql",
        "database_url": AZURE_TEST_SQL_URL,
        "database_migration_url": AZURE_TEST_MIG_URL,
        "db_auth_mode": "sql_password",
        "db_encrypt": True,
        "db_trust_server_certificate": False,
        "db_auto_create": False,
        "db_auto_migrate": True,
        "db_auto_seed": True,
        "db_init_max_retries": 2,
        "db_init_retry_delay_seconds": 0.0,
    }
    base.update(overrides)
    return Settings(_env_file=None, **base)  # type: ignore[arg-type]


def _mock_engine_with_conn(conn: MagicMock) -> MagicMock:
    engine = MagicMock()
    cm = MagicMock()
    cm.__enter__.return_value = conn
    cm.__exit__.return_value = False
    engine.connect.return_value = cm
    engine.begin.return_value = cm
    return engine


def test_1_db_auto_create_is_prohibited_in_cloud_only_architecture() -> None:
    with pytest.raises(ValidationError, match="DB_AUTO_CREATE"):
        _azure_dev_settings(db_auto_create=True)


def test_2_unreachable_azure_sql_retries_then_fails_clearly() -> None:
    cfg = _azure_dev_settings(db_init_max_retries=2, db_init_retry_delay_seconds=0.0)
    op_err = OperationalError("SELECT 1", {}, Exception("Database is currently resuming (40613)"))
    engine = MagicMock()
    engine.connect.side_effect = op_err

    with (
        patch.object(bootstrap, "create_database_engine", return_value=engine),
        pytest.raises(bootstrap.DatabaseInitializationError, match="unreachable"),
    ):
        bootstrap.initialize_database_on_startup(cfg)

    assert engine.connect.call_count == 2


def test_3_invalid_database_url_rejected() -> None:
    with pytest.raises(ValidationError, match="valid Azure SQL database name"):
        _azure_dev_settings(
            database_url="mssql+pyodbc://u:p@sql-mc.database.windows.net:1433/Bad;DROP"
        )

    with pytest.raises(ValidationError, match="Local SQL Server"):
        _azure_dev_settings(
            database_url="mssql+pyodbc://u:p@127.0.0.1:1435/MediConnectDev"
        )


def test_4_alembic_behind_head_acquires_lock_and_upgrades() -> None:
    cfg = _azure_dev_settings()
    conn = MagicMock()
    conn.execute.side_effect = [
        MagicMock(scalar_one=MagicMock(return_value=0)),  # sp_getapplock ok
        MagicMock(scalar=MagicMock(return_value="a3c9e1b72f04")),  # behind head
        MagicMock(),  # sp_releaseapplock
    ]
    engine = _mock_engine_with_conn(conn)

    with (
        patch.object(bootstrap, "get_alembic_head_revision", return_value="b3c4d5e6f7a8"),
        patch.object(bootstrap, "create_database_engine", return_value=engine),
        patch.object(bootstrap.alembic_command, "upgrade") as upg_mock,
    ):
        ran = bootstrap.run_alembic_migrations_locked(cfg)

    assert ran is True
    upg_mock.assert_called_once()
    engine.dispose.assert_called_once()


def test_5_alembic_already_at_head_skips_upgrade() -> None:
    cfg = _azure_dev_settings()
    conn = MagicMock()
    conn.execute.side_effect = [
        MagicMock(scalar_one=MagicMock(return_value=0)),
        MagicMock(scalar=MagicMock(return_value="b3c4d5e6f7a8")),
        MagicMock(),
    ]
    engine = _mock_engine_with_conn(conn)

    with (
        patch.object(bootstrap, "get_alembic_head_revision", return_value="b3c4d5e6f7a8"),
        patch.object(bootstrap, "create_database_engine", return_value=engine),
        patch.object(bootstrap.alembic_command, "upgrade") as upg_mock,
    ):
        ran = bootstrap.run_alembic_migrations_locked(cfg)

    assert ran is False
    upg_mock.assert_not_called()


def test_6_fresh_empty_azure_database_without_alembic_version_upgrades_to_head() -> None:
    cfg = _azure_dev_settings()
    conn = MagicMock()
    conn.execute.side_effect = [
        MagicMock(scalar_one=MagicMock(return_value=0)),
        ProgrammingError(
            "SELECT version_num", {}, Exception("Invalid object name 'dbo.alembic_version'")
        ),
        MagicMock(),
    ]
    engine = _mock_engine_with_conn(conn)

    with (
        patch.object(bootstrap, "get_alembic_head_revision", return_value="b3c4d5e6f7a8"),
        patch.object(bootstrap, "create_database_engine", return_value=engine),
        patch.object(bootstrap.alembic_command, "upgrade") as upg_mock,
    ):
        ran = bootstrap.run_alembic_migrations_locked(cfg)

    assert ran is True
    upg_mock.assert_called_once()


def test_7_missing_schema_objects_fail_startup_verification() -> None:
    cfg = _azure_dev_settings()
    degraded = bootstrap.DatabaseInitStatus(
        status="degraded",
        database_exists=True,
        database_online=True,
        schemas_verified=False,
        detail="missing required schemas",
    )

    with (
        patch.object(bootstrap, "_can_connect_target_database", return_value=True),
        patch.object(bootstrap, "run_alembic_migrations_locked", return_value=False),
        patch.object(bootstrap, "ensure_reference_data", return_value=0),
        patch.object(bootstrap, "verify_database_initialization", return_value=degraded),
        pytest.raises(bootstrap.DatabaseInitializationError, match="missing required schemas"),
    ):
        bootstrap.initialize_database_on_startup(cfg)


def test_8_reference_data_seeding_is_idempotent() -> None:
    cfg = _azure_dev_settings()
    conn1 = MagicMock()
    conn1.execute.side_effect = [
        MagicMock(scalar_one=MagicMock(return_value=0)),
        MagicMock(),
        MagicMock(scalar_one=MagicMock(return_value=0)),
        MagicMock(),
        MagicMock(scalar_one=MagicMock(return_value=0)),
        MagicMock(),
        MagicMock(scalar_one=MagicMock(return_value=0)),
        MagicMock(),
    ]
    conn2 = MagicMock()
    conn2.execute.side_effect = [MagicMock(scalar_one=MagicMock(return_value=1)) for _ in range(4)]

    with patch.object(
        bootstrap,
        "create_database_engine",
        side_effect=[_mock_engine_with_conn(conn1), _mock_engine_with_conn(conn2)],
    ):
        assert bootstrap.ensure_reference_data(cfg) == 4
        assert bootstrap.ensure_reference_data(cfg) == 0


def test_9_repeated_startup_is_safe_and_idempotent() -> None:
    cfg = _azure_dev_settings()
    ready = bootstrap.DatabaseInitStatus(
        status="ready",
        database_exists=True,
        database_online=True,
        current_revision="b3c4d5e6f7a8",
        head_revision="b3c4d5e6f7a8",
        schemas_verified=True,
        tables_verified=True,
        procedures_verified=True,
        roles_verified=True,
    )
    with (
        patch.object(bootstrap, "_can_connect_target_database", return_value=True),
        patch.object(bootstrap, "run_alembic_migrations_locked", return_value=False),
        patch.object(bootstrap, "ensure_reference_data", return_value=0),
        patch.object(bootstrap, "verify_database_initialization", return_value=ready),
    ):
        r1 = bootstrap.initialize_database_on_startup(cfg)
        r2 = bootstrap.initialize_database_on_startup(cfg)
    assert r1.status == "ready"
    assert r2.status == "ready"
    assert r2.database_created is False


def test_10_production_auto_create_and_auto_migrate_prohibited() -> None:
    prod_base: dict[str, object] = {
        "environment": "production",
        "database_url": AZURE_TEST_MIG_URL,
        "db_auth_mode": "entra_managed_identity",
        "db_trust_server_certificate": False,
        "debug": False,
        "entra_staff_issuer": "https://login.microsoftonline.com/11111111-1111-1111-1111-111111111111/v2.0",
        "entra_staff_audience": "api://staff",
        "entra_patient_issuer": "https://22222222-2222-2222-2222-222222222222.ciamlogin.com/22222222-2222-2222-2222-222222222222/v2.0",
        "entra_patient_audience": "api://patient",
    }
    with pytest.raises(ValidationError, match="DB_AUTO_CREATE"):
        Settings(_env_file=None, db_auto_create=True, **prod_base)  # type: ignore[arg-type]

    with pytest.raises(ValidationError, match="DB_AUTO_MIGRATE"):
        Settings(_env_file=None, db_auto_migrate=True, **prod_base)  # type: ignore[arg-type]


def test_11_health_db_endpoint_reports_status_without_leaking_secrets() -> None:
    cfg = _azure_dev_settings(db_auto_create=False, db_auto_migrate=False, db_auto_seed=False)
    app = create_app(cfg)
    ready = bootstrap.DatabaseInitStatus(
        status="ready",
        database_exists=True,
        database_online=True,
        current_revision="b3c4d5e6f7a8",
        head_revision="b3c4d5e6f7a8",
        schemas_verified=True,
        tables_verified=True,
        procedures_verified=True,
        roles_verified=True,
        latency_ms=12.4,
    )

    with patch("app.main.verify_database_initialization", return_value=ready):
        client = TestClient(app)
        resp = client.get("/health/db")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ready"
    assert body["database_provider"] == "azure_sql"
    assert body["alembic_revision"] == "b3c4d5e6f7a8"
    assert body["roles_verified"] is True
    assert "app-secret-value" not in resp.text
    assert "PWD=" not in resp.text
