"""Cloud-only Azure SQL helpers for disposable integration test databases.

Replaces the removed local SQL Server `Settings.build_bootstrap_odbc_connection_string("master")`
and `CREATE DATABASE` / `DROP DATABASE` workflow after migrating to cloud-only Azure SQL Database.

Safety invariants:
- Strictly requires `AZURE_SQL_TEST_DATABASE_URL` pointing to a Microsoft Azure SQL host
  (`*.database.windows.net`).
- Refuses to target protected databases (`MediConnect`, `MediConnectDev`, `master`).
- Requires the target database name to contain `test` (case-insensitive).
- Resets schema objects *inside* the disposable database without connecting to `master` or
  enabling `DB_AUTO_CREATE`.
- Disables external Graph/email providers so integration tests never hit live Microsoft Graph.
"""

from __future__ import annotations

import os

from sqlalchemy import pool, text

from app.core.config import Settings, parse_azure_sql_url
from app.database.connection import create_database_engine

PROTECTED_AZURE_SQL_DATABASES: frozenset[str] = frozenset(
    {"mediconnect", "mediconnectdev", "master"}
)

_RESET_DISPOSABLE_SCHEMA_SQL = """
DECLARE @sql NVARCHAR(MAX) = N'';

SELECT @sql += N'DROP SECURITY POLICY '
    + QUOTENAME(SCHEMA_NAME(schema_id)) + N'.' + QUOTENAME(name) + N';' + CHAR(10)
FROM sys.security_policies;
IF LEN(@sql) > 0 EXEC sp_executesql @sql;

SET @sql = N'';
SELECT @sql += N'ALTER TABLE '
    + QUOTENAME(OBJECT_SCHEMA_NAME(parent_object_id)) + N'.'
    + QUOTENAME(OBJECT_NAME(parent_object_id))
    + N' DROP CONSTRAINT ' + QUOTENAME(name) + N';' + CHAR(10)
FROM sys.foreign_keys;
IF LEN(@sql) > 0 EXEC sp_executesql @sql;

SET @sql = N'';
SELECT @sql += N'DROP VIEW '
    + QUOTENAME(SCHEMA_NAME(schema_id)) + N'.' + QUOTENAME(name) + N';' + CHAR(10)
FROM sys.views
WHERE is_ms_shipped = 0;
IF LEN(@sql) > 0 EXEC sp_executesql @sql;

SET @sql = N'';
SELECT @sql += N'DROP PROCEDURE '
    + QUOTENAME(SCHEMA_NAME(schema_id)) + N'.' + QUOTENAME(name) + N';' + CHAR(10)
FROM sys.procedures
WHERE is_ms_shipped = 0;
IF LEN(@sql) > 0 EXEC sp_executesql @sql;

SET @sql = N'';
SELECT @sql += N'DROP FUNCTION '
    + QUOTENAME(SCHEMA_NAME(schema_id)) + N'.' + QUOTENAME(name) + N';' + CHAR(10)
FROM sys.objects
WHERE type IN ('FN', 'IF', 'TF', 'FS', 'FT') AND is_ms_shipped = 0;
IF LEN(@sql) > 0 EXEC sp_executesql @sql;

SET @sql = N'';
SELECT @sql += N'DROP TABLE '
    + QUOTENAME(SCHEMA_NAME(schema_id)) + N'.' + QUOTENAME(name) + N';' + CHAR(10)
FROM sys.tables
WHERE is_ms_shipped = 0;
IF LEN(@sql) > 0 EXEC sp_executesql @sql;
"""


def assert_disposable_azure_sql_database_name(database_name: str) -> None:
    """Ensure the target database is a dedicated disposable test database."""
    normalized = database_name.strip().casefold()
    if not normalized or normalized in PROTECTED_AZURE_SQL_DATABASES:
        raise ValueError(
            f"Refusing to run destructive test reset against protected database '{database_name}'."
        )
    if "test" not in normalized:
        raise ValueError(
            f"Disposable Azure SQL test database '{database_name}' must include 'test' in its name."
        )


def build_disposable_azure_sql_settings(
    *,
    env_var: str = "AZURE_SQL_TEST_DATABASE_URL",
) -> Settings:
    """Build cloud-only Settings for a pre-provisioned disposable Azure SQL test database."""
    raw_url = os.environ.get(env_var, "").strip()
    if not raw_url:
        raise RuntimeError(
            f"Set {env_var} to a dedicated disposable Azure SQL test database URL "
            "before running live Azure SQL integration tests."
        )
    target = parse_azure_sql_url(raw_url, field_name=env_var)
    assert_disposable_azure_sql_database_name(target.database)
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        environment="local",
        auth_mode="dev_mock",
        dev_auth_allow_insecure_local=True,
        database_provider="azure_sql",
        database_url=raw_url,
        database_migration_url=None,
        db_auth_mode="sql_password" if target.has_sql_credentials else "entra_default",
        db_encrypt=True,
        db_trust_server_certificate=False,
        db_auto_create=False,
        db_auto_migrate=True,
        db_auto_seed=True,
        mediconnect_bootstrap_admin_enabled=False,
        email_provider="none",
        email_branded_provider="none",
    )


def reset_disposable_azure_sql_database(settings: Settings) -> None:
    """Drop user schema objects inside the disposable Azure SQL test DB without touching master."""
    target = settings.validate_database_configuration()
    assert_disposable_azure_sql_database_name(target.database)

    engine = create_database_engine(settings, poolclass=pool.NullPool)
    try:
        with engine.begin() as conn:
            active_db = str(conn.execute(text("SELECT DB_NAME()")).scalar_one())
            assert_disposable_azure_sql_database_name(active_db)
            assert active_db.casefold() == target.database.casefold()
            conn.execute(text(_RESET_DISPOSABLE_SCHEMA_SQL))
    finally:
        engine.dispose()
