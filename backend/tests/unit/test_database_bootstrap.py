"""Unit tests for automatic SQL Server database provisioning and initialization."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.core.config import Settings
from app.database import bootstrap
from app.main import create_app


def _local_settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "environment": "local",
        "db_auth_mode": "sql_password",
        "db_host": "127.0.0.1",
        "db_port": 1435,
        "db_name": "MediConnectUnitTest",
        "db_user": "mediconnect_app",
        "db_password": "app-secret-value",
        "db_migration_user": "mediconnect_migrator",
        "db_migration_password": "mig-secret-value",
        "db_encrypt": True,
        "db_trust_server_certificate": True,
        "db_auto_create": True,
        "db_auto_migrate": True,
        "db_auto_seed": True,
        "db_bootstrap_auth_mode": "windows_integrated",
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


def test_1_database_already_exists_does_not_recreate() -> None:
    cfg = _local_settings()
    conn = MagicMock()
    conn.execute.return_value.scalar.return_value = 7  # DB_ID exists
    engine = _mock_engine_with_conn(conn)

    with (
        patch.object(bootstrap, "create_engine", return_value=engine),
        patch.object(bootstrap, "_map_least_privilege_principals") as map_mock,
    ):
        created = bootstrap.ensure_database_exists(cfg)

    assert created is False
    map_mock.assert_not_called()
    engine.dispose.assert_called_once()


def test_2_database_missing_when_auto_create_disabled_fails_clearly() -> None:
    cfg = _local_settings(db_auto_create=False)
    conn = MagicMock()
    conn.execute.return_value.scalar.return_value = None
    engine = _mock_engine_with_conn(conn)

    with (
        patch.object(bootstrap, "create_engine", return_value=engine),
        pytest.raises(bootstrap.DatabaseInitializationError, match="DB_AUTO_CREATE is false"),
    ):
        bootstrap.ensure_database_exists(cfg)


def test_3_database_creation_succeeds_and_maps_principals() -> None:
    cfg = _local_settings()
    conn = MagicMock()
    conn.execute.side_effect = [MagicMock(scalar=MagicMock(return_value=None)), MagicMock()]
    engine = _mock_engine_with_conn(conn)

    with (
        patch.object(bootstrap, "create_engine", return_value=engine),
        patch.object(bootstrap, "_map_least_privilege_principals") as map_mock,
    ):
        created = bootstrap.ensure_database_exists(cfg)

    assert created is True
    map_mock.assert_called_once_with(cfg)
    engine.dispose.assert_called_once()


def test_4_database_creation_permission_denied_is_actionable_and_never_retries() -> None:
    cfg = _local_settings(db_init_max_retries=3)
    conn = MagicMock()
    perm_exc = ProgrammingError(
        "CREATE DATABASE",
        {},
        Exception("CREATE DATABASE permission denied in database 'master'. (262)"),
    )
    conn.execute.side_effect = [MagicMock(scalar=MagicMock(return_value=None)), perm_exc]
    engine = _mock_engine_with_conn(conn)

    with (
        patch.object(bootstrap, "create_engine", return_value=engine),
        pytest.raises(bootstrap.DatabaseInitializationError, match="CREATE DATABASE permission"),
    ):
        bootstrap.ensure_database_exists(cfg)

    assert conn.execute.call_count == 2  # No retries on permission error


def test_5_sql_server_unavailable_retries_then_fails_clearly() -> None:
    cfg = _local_settings(db_init_max_retries=2, db_init_retry_delay_seconds=0.0)
    op_err = OperationalError("SELECT DB_ID", {}, Exception("Login timeout expired"))
    engine = MagicMock()
    engine.connect.side_effect = op_err

    with (
        patch.object(bootstrap, "create_engine", return_value=engine),
        pytest.raises(bootstrap.DatabaseInitializationError, match="SQL Server unavailable"),
    ):
        bootstrap.ensure_database_exists(cfg)

    assert engine.connect.call_count == 2


def test_6_invalid_connection_configuration_rejected() -> None:
    with pytest.raises(ValidationError, match="DB_NAME"):
        _local_settings(db_name="Bad;DROP TABLE dbo.Hospital;--")

    with pytest.raises(ValidationError, match="DB_PORT"):
        _local_settings(db_port=70000)

    with pytest.raises(ValidationError, match="DB_BOOTSTRAP_USER"):
        _local_settings(
            db_bootstrap_auth_mode="sql_password",
            db_bootstrap_user=None,
            db_bootstrap_password=None,
            db_auto_create=True,
        )


def test_7_alembic_behind_head_acquires_lock_and_upgrades() -> None:
    cfg = _local_settings()
    conn = MagicMock()
    conn.execute.side_effect = [
        MagicMock(scalar_one=MagicMock(return_value=0)),  # sp_getapplock ok
        MagicMock(scalar=MagicMock(return_value="a3c9e1b72f04")),  # behind head
        MagicMock(),  # sp_releaseapplock
    ]
    engine = _mock_engine_with_conn(conn)

    with (
        patch.object(bootstrap, "get_alembic_head_revision", return_value="b7e3d9c14a22"),
        patch.object(bootstrap, "create_database_engine", return_value=engine),
        patch.object(bootstrap.alembic_command, "upgrade") as upg_mock,
    ):
        ran = bootstrap.run_alembic_migrations_locked(cfg)

    assert ran is True
    upg_mock.assert_called_once()
    engine.dispose.assert_called_once()


def test_8_alembic_already_at_head_skips_upgrade() -> None:
    cfg = _local_settings()
    conn = MagicMock()
    conn.execute.side_effect = [
        MagicMock(scalar_one=MagicMock(return_value=0)),
        MagicMock(scalar=MagicMock(return_value="b7e3d9c14a22")),
        MagicMock(),
    ]
    engine = _mock_engine_with_conn(conn)

    with (
        patch.object(bootstrap, "get_alembic_head_revision", return_value="b7e3d9c14a22"),
        patch.object(bootstrap, "create_database_engine", return_value=engine),
        patch.object(bootstrap.alembic_command, "upgrade") as upg_mock,
    ):
        ran = bootstrap.run_alembic_migrations_locked(cfg)

    assert ran is False
    upg_mock.assert_not_called()


def test_9_fresh_empty_database_without_alembic_version_upgrades_to_head() -> None:
    cfg = _local_settings()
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
        patch.object(bootstrap, "get_alembic_head_revision", return_value="b7e3d9c14a22"),
        patch.object(bootstrap, "create_database_engine", return_value=engine),
        patch.object(bootstrap.alembic_command, "upgrade") as upg_mock,
    ):
        ran = bootstrap.run_alembic_migrations_locked(cfg)

    assert ran is True
    upg_mock.assert_called_once()


def test_10_missing_schema_objects_fail_startup_verification() -> None:
    cfg = _local_settings()
    degraded = bootstrap.DatabaseInitStatus(
        status="degraded",
        database_exists=True,
        database_online=True,
        schemas_verified=False,
        detail="missing required schemas",
    )

    with (
        patch.object(bootstrap, "ensure_database_exists", return_value=False),
        patch.object(bootstrap, "run_alembic_migrations_locked", return_value=False),
        patch.object(bootstrap, "ensure_reference_data", return_value=0),
        patch.object(bootstrap, "verify_database_initialization", return_value=degraded),
        pytest.raises(bootstrap.DatabaseInitializationError, match="missing required schemas"),
    ):
        bootstrap.initialize_database_on_startup(cfg)


def test_11_reference_data_seeding_is_idempotent() -> None:
    cfg = _local_settings()
    # First run: none exist -> inserts 4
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
    # Second run: all 4 exist -> inserts 0
    conn2 = MagicMock()
    conn2.execute.side_effect = [MagicMock(scalar_one=MagicMock(return_value=1)) for _ in range(4)]

    with patch.object(
        bootstrap,
        "create_database_engine",
        side_effect=[_mock_engine_with_conn(conn1), _mock_engine_with_conn(conn2)],
    ):
        assert bootstrap.ensure_reference_data(cfg) == 4
        assert bootstrap.ensure_reference_data(cfg) == 0


def test_12_repeated_startup_is_safe_and_idempotent() -> None:
    cfg = _local_settings()
    ready = bootstrap.DatabaseInitStatus(
        status="ready",
        database_exists=True,
        database_online=True,
        current_revision="b7e3d9c14a22",
        head_revision="b7e3d9c14a22",
        schemas_verified=True,
        tables_verified=True,
        procedures_verified=True,
        roles_verified=True,
    )
    with (
        patch.object(bootstrap, "ensure_database_exists", return_value=False),
        patch.object(bootstrap, "run_alembic_migrations_locked", return_value=False),
        patch.object(bootstrap, "ensure_reference_data", return_value=0),
        patch.object(bootstrap, "verify_database_initialization", return_value=ready),
    ):
        r1 = bootstrap.initialize_database_on_startup(cfg)
        r2 = bootstrap.initialize_database_on_startup(cfg)
    assert r1.status == "ready"
    assert r2.status == "ready"
    assert r2.database_created is False


def test_13_concurrent_creation_error_1801_is_handled_safely() -> None:
    cfg = _local_settings()
    conn = MagicMock()
    race_exc = ProgrammingError(
        "CREATE DATABASE", {}, Exception("Database 'MediConnectUnitTest' already exists. (1801)")
    )
    conn.execute.side_effect = [MagicMock(scalar=MagicMock(return_value=None)), race_exc]
    engine = _mock_engine_with_conn(conn)

    with patch.object(bootstrap, "create_engine", return_value=engine):
        created = bootstrap.ensure_database_exists(cfg)

    assert created is False


def test_14_production_auto_create_and_auto_migrate_prohibited() -> None:
    prod_base: dict[str, object] = {
        "environment": "production",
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


def test_15_health_db_endpoint_reports_status_without_leaking_secrets() -> None:
    cfg = _local_settings(db_auto_create=False, db_auto_migrate=False, db_auto_seed=False)
    app = create_app(cfg)
    ready = bootstrap.DatabaseInitStatus(
        status="ready",
        database_exists=True,
        database_online=True,
        current_revision="b7e3d9c14a22",
        head_revision="b7e3d9c14a22",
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
    assert body["alembic_revision"] == "b7e3d9c14a22"
    assert body["roles_verified"] is True
    assert "app-secret-value" not in resp.text
    assert "mig-secret-value" not in resp.text
    assert "PWD=" not in resp.text
